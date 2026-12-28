"""Вопросы о внешних отчётах и обработках, одному MCP за раз. Что проверялось и по каким правилам - раздел METHODOLOGY.md.

    python olymp2/external_run.py <mcp> --questions my.json --out olymp2/runs/my-external/<mcp>-1.json
                                  [--objects ПАПКА] [--main ВЫГРУЗКА | --alone] [--work ПАПКА] [--ready-method Модуль.Метод]

mcp: regsorm | rlm | feenlace | unica | bslan (путь к bsl-analyzer - в переменной BSL_ANALYZER).
--objects  внешние объекты, выгруженные конфигуратором в XML: <Имя>.xml и рядом папка <Имя>. Без ключа - строка external в machine.yaml
--main     выгрузка конфигурации в XML, без ключа - строка xml в machine.yaml
--work     место для рабочих папок, без ключа - папка external внутри work из machine.yaml. Выгрузка копируется туда вместе с объектами:
           для типовой это несколько гигабайт на каждый MCP
--alone    вместо --main: обработка без конфигурации, в --objects должен лежать один объект
--ready-method  общий модуль и его метод, по которым видно, что граф вызовов unica построен; нужен только unica с --main

Первый запуск собирает рабочую папку и строит индекс, следующие берут готовое. Каждый запуск поднимает MCP заново и задаёт вопросы один раз.
Имя файла ответов - <mcp>-<номер запуска>.json: так его ждёт external_count.py. Формат вопросов тот же, что в example/README.md, а путь
внешнего объекта считается от папки --objects: «Имя/Ext/ObjectModule.bsl», part - ext, вид - ExternalDataProcessor или ExternalReport.
Операция, для которой у MCP нет инструмента, записывается как «нет возможности» без запроса.
"""
import argparse
import collections
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import external as X  # noqa: E402

MCP = ("regsorm", "rlm", "feenlace", "unica", "bslan")
# лучшая раскладка каждого MCP: inside - среди обработок конфигурации, own - своя папка. У rlm own и есть «внутри»
LAYOUT = {"regsorm": "inside", "rlm": "own", "feenlace": "inside", "unica": "own", "bslan": "inside"}
LAYOUT_ALONE = {**LAYOUT, "bslan": "own"}
READY_LIMIT = 4 * 3600                                       # сколько ждать готовности до первого вопроса, одно на все MCP


# ---------------------------------------------------------------- рабочая папка

def settings(server, names, alone):
    """{файл: текст} настроек в корне рабочей папки"""
    if server == "bslan" and server in X.INSIDE:
        return {"bsl-analyzer.toml": '[source]\nroot = "src/cf"\nextensions = []\n'}
    if server == "bslan":
        rows = "".join(f'  {{ name = "{n}", path = "{X.PLACE[server][k].format(name=n)}" }},\n' for n, k in names.items())
        return {"bsl-analyzer.toml": "[source]\n" + ("" if alone else 'root = "src/cf"\n') + f"extensions = []\nexternals = [\n{rows}]\n"}
    if server == "unica":
        rows = [] if alone else [("main", "CONFIGURATION", "src/cf")]
        rows += [(X.SETS[k], t, X.PLACE[server][k]) for k, t in (("ExternalDataProcessor", "EXTERNAL_DATA_PROCESSORS"), ("ExternalReport", "EXTERNAL_REPORTS"))
                 if k in names.values()]
        return {"v8project.yaml": "format: DESIGNER\nsource-set:\n" + "".join(f"  - name: {s}\n    type: {t}\n    path: '{p}'\n" for s, t, p in rows)}
    return {}


def digest(objects):
    """сумма всех файлов объектов: папка со старыми объектами не должна сойти за готовую"""
    h = hashlib.sha256()
    for f in sorted(p for p in objects.rglob("*") if p.is_file()):
        h.update(f.relative_to(objects).as_posix().encode("utf-8") + f.read_bytes())
    return h.hexdigest()


def build(server, main, objects, work):
    """-> рабочая папка: выгрузка конфигурации (main может быть None) и внешние объекты там, где их видит этот MCP"""
    names, ws = X.external_names(objects), work / f"{server}-{'config' if main else 'alone'}"
    mark, label = ws.with_name(ws.name + ".ready"), f"{main}\n{objects}\n{digest(objects)}\n"
    if ws.exists():
        if mark.is_file() and mark.read_text(encoding="utf-8") == label:
            return ws
        raise SystemExit(f"{ws}: не закончена или собрана из других файлов. Удалите папку и повторите")
    if main:
        if not (main / "Configuration.xml").is_file():
            raise SystemExit(f"{main}: нет Configuration.xml")
        if work == main or main in work.parents:
            raise SystemExit("--work лежит внутри выгрузки")
        rc = subprocess.run(["robocopy", str(main), str(ws / X.MAIN_DIR[server]), "/E", "/XD", ".git", ".code-index", ".claude", "/XF", "CLAUDE.md",
                             "/NFL", "/NDL", "/NJH", "/NJS", "/NP"], capture_output=True).returncode
        if rc >= 8:
            raise SystemExit(f"robocopy {main} -> {ws}: код {rc}, копия неполная")
    for n, kind in names.items():
        rel = X.PLACE[server][kind].format(name=n)
        to = ws / (rel.removeprefix("cf/") if server == "rlm" and not main else rel)      # без конфигурации корень rlm - вся папка
        if (to / f"{n}.xml").exists() or (to / n).exists():
            raise SystemExit(f"{to}: в выгрузке уже есть {n}")
        to.mkdir(parents=True, exist_ok=True)
        shutil.copy2(objects / f"{n}.xml", to)
        shutil.copytree(objects / n, to / n)
    for name, text in settings(server, names, not main).items():
        (ws / name).write_text(text, encoding="utf-8", newline="\n")
    mark.write_text(label, encoding="utf-8", newline="\n")
    return ws


# ---------------------------------------------------------------- запуск

def split(server, qs):
    """-> (вопросы для MCP, строки «нет возможности»)"""
    ask, rows = [], []
    for q in qs:
        why = X.no_way(server, q)
        if why:
            rows.append({"server": server, "id": q["id"], "op": q["op"], "class": q["class"], "verdict": "нет возможности", "note": why})
        else:
            ask.append(q)
    return ask, rows


def wait_ready(server, c, names, method, limit=READY_LIMIT):
    """до первого вопроса: probe.py ждёт 15 минут и идёт дальше, а у unica спрашивает один набор исходников из трёх"""
    import build_index
    import wire as hp
    ready, t0 = hp.sp.READY.get(server), time.monotonic()

    def late(what):
        if time.monotonic() - t0 > limit:
            raise SystemExit(f"{server}: {what}")
    if not ready:
        return
    for s in ["main", *sorted({X.SETS[k] for k in names.values()})] if server == "unica" else [None]:
        while True:
            try:
                build_index.ask(c, ready["tool"], {**ready["args"], **({"scope": f"{s}:Configuration"} if s else {})})
                break
            except RuntimeError as e:
                late(f"индекс не готов: {e}")
                time.sleep(3)
    if server != "unica":
        return
    module, _, name = method.partition(".")
    graph = f"main:CommonModule.{module}.Method.{name}.Caller"
    while "is not ready" in hp.text_of(c.call("unica.view", {"at": graph, "limit": 1}, timeout=300)):
        late("граф вызовов не готов")
        time.sleep(5)
    # первый разбор пути на полной выгрузке занимает минуты: ждать его до вопросов
    for p in (f"src/cf/CommonModules/{module}/Ext/Module.bsl:1", *(f"{X.PLACE[server][k].format(name=n)}/{n}/Ext/ObjectModule.bsl:1" for n, k in names.items())):
        while not c.call("unica.resolve", {"paths": [p]}, timeout=900).ok:
            late(f"путь не разбирается: {p}")
            time.sleep(3)


def steady(Client, note, tries=3, pause=5):
    """клиент, который поднимает процесс MCP заново, если тот закрылся до первого ответа: unica после простоя так делает"""
    class Steady(Client):
        def __init__(self, *a, **k):
            self._how = a, k
            super().__init__(*a, **k)

        def initialize(self):
            for n in range(1, tries + 1):
                try:
                    return super().initialize()
                except Exception as e:
                    if n == tries or "initialize failed: None" not in str(e):
                        raise
                    note(n, str(e))
                    self.close()
                    time.sleep(pause)
                    super().__init__(*self._how[0], **self._how[1])
    return Steady


def start_failed(n, why):
    print(f"unica не поднялась, попытка {n}: {why}", flush=True)
    with open(X.RESTARTS, "a", encoding="utf-8") as f:
        f.write(json.dumps({"at": time.strftime("%Y-%m-%d %H:%M:%S"), "try": n, "why": why, "tool": "initialize"}, ensure_ascii=False) + "\n")


def patch_probe(P, server, ws, names, home, main, method):
    """probe.py рассчитан на выгрузку конфигурации и расширение: рабочая папка, запуск и вопрос подменяются здесь, в памяти"""
    old_ask, old_use, rounds = P.ask, P.use_dump, P.run_rounds
    P.ask = lambda c, s, q, variant, ctx: old_ask(c, s, {**q, "vars": X.ask_vars(server, q["vars"], names)}, variant, ctx)
    if server == "bslan":
        def bslan_server(dump, ext, project_file):
            home.mkdir(parents=True, exist_ok=True)
            return ws, [str(P.BSLAN), "mcp", "serve", "--profile", "workspace", "--mode", "stdio", "--source-dir", str(ws),
                        "--enable-tool", "references"], {**os.environ, "BSL_CACHE_DIR": str(home),
                                                         "BSL_MCP_DIAG_BUILD_TIMEOUT_SECS": str(READY_LIMIT)}      # по умолчанию 600 с, потом «failed»
        P.bslan_server, wait = bslan_server, P.bslan_wait
        P.bslan_wait = lambda c, ready, is_ready: wait(c, ready, is_ready, limit=READY_LIMIT)
        return
    import build_index
    env, real = P.env, P.env.machine
    shared = Path(real()["work"])                            # отсюда unica берёт свой анализатор, если он уже скачан
    env.workspace = lambda *a, **k: ws                       # обычно env.Server сам копирует выгрузку и заводит git
    env.machine = lambda: {**real(), "work": str(home)}
    build_index.overlay()
    P.stand_server = lambda a: env.Server(server, build_index.VER[server], build_index.CFG["main"])

    def use_dump(s, dump):
        if not main:                                         # папки конфигурации нет: исходники - вся рабочая папка
            s.src = s.xml_src = s.ws
        old_use(s, dump)
        if server == "unica" and not (dest := s.home / "runtimes" / "bsl-analyzer").exists():
            found = sorted((shared / "homes").glob(f"*/{s.id}-{s.version}/runtimes/bsl-analyzer"))
            if not found:
                raise SystemExit(f"нет runtimes/bsl-analyzer ни в одном доме unica {s.version}: положите его в {dest}")
            shutil.copytree(found[0], dest)
        if server == "rlm" and not main:                     # без Configuration.xml сборка индекса просит этот флаг
            s.m = {**s.m, "index": [*s.m["index"], "--allow-unsupported-format"]}
    P.use_dump = use_dump
    if server == "unica":
        P.StdioClient = steady(P.StdioClient, start_failed)
    if main:
        def run_rounds(c, *a):
            wait_ready(server, c, names, method)
            rounds(c, *a)
        P.run_rounds = run_rounds


def from_settings(a):
    """чего нет в команде, берётся из machine.yaml"""
    if a.objects and a.work and (a.main or a.alone):
        return
    import build_index
    build_index.overlay()
    a.objects = a.objects or build_index.dump_dir("external")
    a.main = a.main or (None if a.alone else build_index.dump_dir())
    a.work = a.work or Path(build_index.env.machine()["work"]) / "external"


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mcp", choices=MCP)
    for k in ("objects", "questions", "work", "out"):
        ap.add_argument(f"--{k}", required=k in ("questions", "out"), type=Path)
    ap.add_argument("--main", type=Path); ap.add_argument("--alone", action="store_true"); ap.add_argument("--ready-method", default="")
    a = ap.parse_args()
    if a.main and a.alone:
        ap.error("нужно одно из двух: --main ВЫГРУЗКА или --alone")
    from_settings(a)
    if not a.objects:
        ap.error("где внешние объекты: ключ --objects или строка external в machine.yaml")
    if a.mcp == "unica" and a.main and "." not in a.ready_method:
        ap.error("unica: нужен --ready-method Модуль.Метод")
    objects, work, out, main_dir = a.objects.resolve(), a.work.resolve(), a.out.resolve(), a.main and a.main.resolve()
    names = X.external_names(objects)
    if not names or a.alone and len(names) != 1:
        raise SystemExit(f"{objects}: внешних объектов {len(names)}: {', '.join(names) or 'нет ни одного <Имя>.xml'}")
    if out.exists():
        raise SystemExit(f"{out} уже есть: возьмите другой номер запуска")
    X.use_layout((LAYOUT_ALONE if a.alone else LAYOUT)[a.mcp])
    ask, rows = split(a.mcp, json.loads(a.questions.read_text(encoding="utf-8")))
    ws = build(a.mcp, main_dir, objects, work)
    out.parent.mkdir(parents=True, exist_ok=True)
    X.RESTARTS = out.parent / "unica-restarts.jsonl"
    qfile, raw = out.with_suffix(".questions.json"), out.with_suffix(".rows.json")
    qfile.write_text(json.dumps(ask, ensure_ascii=False), encoding="utf-8")
    import probe as P
    X.install(a.mcp, names)
    patch_probe(P, a.mcp, ws, names, work / "homes" / ws.name, main_dir, a.ready_method)
    sys.argv = ["probe.py", a.mcp, "--rounds", "1", "--dump", str(ws), "--replies", "--questions", str(qfile), "--out", str(raw)]
    if a.mcp != "bslan":
        sys.argv += ["--version", "-", "--config", "-"]      # версия и конфигурация уже выбраны в patch_probe
    P.main()
    rows = json.loads(raw.read_text(encoding="utf-8")) + rows
    out.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    print("итог:", dict(collections.Counter(r["verdict"] for r in rows)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
