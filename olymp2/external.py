"""Внешние отчёты и обработки: где лежат у каждого MCP, как называются в ответах, чего не умеют адаптеры. EDT-MCP здесь не измерялся.

    install(server, names)     правит scoring, layout и адаптер в памяти, файлы не меняются
    ask_vars(server, v, names) вопрос с путями и видами, понятными этому MCP
    no_way(server, q)          причина «нет возможности» или None
Вызов нужен до первого вопроса: см. external_run.py и раздел METHODOLOGY.md. names - {имя объекта: вид}.
"""
import importlib
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import external_ways

HERE = Path(__file__).resolve().parent
SERVERS = ("regsorm", "rlm", "feenlace", "unica", "bslan", "edt")
PLAIN = {"ExternalDataProcessor": "DataProcessor", "ExternalReport": "Report"}
KINDS_RU = {"ВнешняяОбработка": "ExternalDataProcessor", "ВнешнийОтчет": "ExternalReport", "ВнешнийОтчёт": "ExternalReport"}
SETS = {"ExternalDataProcessor": "epf", "ExternalReport": "erf"}

# место основной выгрузки и папка, в которой лежат <Имя>.xml и <Имя>/ внешнего объекта
MAIN_DIR = {"regsorm": "base", "rlm": "cf", "feenlace": "", "unica": "src/cf", "bslan": "src/cf", "edt": "config"}
PLACE = {
    "regsorm": {k: "external" for k in PLAIN},
    "rlm": {"ExternalDataProcessor": "cf/DataProcessors", "ExternalReport": "cf/Reports"},
    "feenlace": {"ExternalDataProcessor": "ExternalDataProcessors", "ExternalReport": "ExternalReports"},
    "unica": {"ExternalDataProcessor": "src/epf", "ExternalReport": "src/erf"},
    "bslan": {"ExternalDataProcessor": "src/epf/{name}", "ExternalReport": "src/erf/{name}"},
    "edt": {k: "externals" for k in PLAIN},
}

# внешние объекты лежат среди обработок и отчётов самой конфигурации, и MCP зовёт их обычными; у rlm другой раскладки нет
INSIDE = {"rlm"}


def use_layout(name):
    """inside: положить внешние объекты внутрь конфигурации и у тех, кому обычно отведена отдельная папка"""
    if name == "inside":
        for s, top in (("regsorm", "base/"), ("feenlace", ""), ("bslan", "src/cf/"), ("unica", "src/cf/")):
            PLACE[s] = {"ExternalDataProcessor": top + "DataProcessors", "ExternalReport": top + "Reports"}
            INSIDE.add(s)


RESTARTS = HERE / "runs" / "unica-restarts.jsonl"            # повторы после перезапуска процесса unica; external_run.py кладёт их рядом с ответами
NO_LIMIT = 10 ** 6
NO_OP = "в адаптере нет такой операции: у MCP не нашли инструмента"
NO_XML = "описания внешних объектов этот MCP не читает"
# операции без способа вовсе и операции, невозможные только для внешнего объекта
NO_TOOL = {
    "regsorm": (),
    "rlm": (),
    "feenlace": ("O3.7", "O8.3", "O12.2", "O12.3"),
    "unica": ("O3.7",),
    "bslan": ("O3.7",),
    "edt": ("O3.7",),
}
NO_EXTERNAL = {
    "feenlace": ("O2.1", "O2.2", "O11.1", "O11.2", "O12.1"),                  # dump/metadata_types.go:186
    "bslan": ("O11.1", "O11.2", "O12.1", "O12.2", "O12.3"),                   # tools/metadata.rs:1797, inspection_cards.rs:32
}


def external_names(root):
    """{имя: вид} по корневым XML"""
    out = {}
    for f in sorted(Path(root).glob("*.xml")):
        m = re.search(r"<(ExternalDataProcessor|ExternalReport) uuid=", f.read_text(encoding="utf-8-sig"))
        if m:
            out[f.stem] = m.group(1)
    return out


def canon(p, names):
    """путь из ответа -> путь эталона «Имя/Ext/ObjectModule.bsl»; None, если это не файл внешнего объекта"""
    s = str(p).replace("\\", "/")
    alt = "|".join(map(re.escape, names))
    m = re.search(rf"(?:^|/)(?P<x>(?:{alt})/(?:Ext|Forms|Templates|Commands)/.+|(?:{alt})\.xml)$", s) if alt else None
    return m.group("x") if m else None


def owner(path_or_object, names):
    """имя внешнего объекта, о котором путь или «Вид.Имя»; None для объектов конфигурации"""
    s = str(path_or_object or "")
    if s.split(".")[0] in (*PLAIN, *PLAIN.values()):
        s = s.split(".", 1)[1].split(".")[0]
    s = s.split("/")[0].removesuffix(".xml")
    return s if s in names else None


def place(server, path, names):
    """путь эталона -> путь от рабочей папки"""
    n = owner(path, names)
    return f"{PLACE[server][names[n]].format(name=n)}/{path}" if n else path


def ask_vars(server, v, names):
    v = dict(v)
    if server in ("rlm", "feenlace", "edt"):                 # путь идёт в инструмент как есть
        for k in ("path", "from_path"):
            n = owner(v.get(k), names)
            if n and server == "rlm":
                v[k] = place(server, v[k], names).removeprefix("cf/")              # корень rlm - сама папка cf
            elif n and server == "feenlace":
                v[k] = place(server, v[k], names)
            elif n:
                v[k] = f"{names[n]}s/{v[k]}"
    if server in INSIDE:                                     # для него это обычные обработки и отчёты
        v.update({k: PLAIN[v[k]] for k in ("kind",) if v.get(k) in PLAIN})
        for k in ("object", "owner"):
            kind, _, name = str(v.get(k, "")).partition(".")
            if kind in PLAIN:
                v[k] = f"{PLAIN[kind]}.{name}"
    return v


def no_way(server, q):
    if q["op"] in NO_TOOL[server]:
        return NO_OP
    if server not in INSIDE and q["op"] in NO_EXTERNAL.get(server, ()) and q["vars"].get("part") == "ext":
        return NO_XML
    return None


def outward(x, names):
    """«Обработка.Имя», «DataProcessor.Имя» -> «ExternalDataProcessor.Имя»"""
    m = re.fullmatch(r"(\w+)\.(\w+)", str(x).strip())
    return f"{names[m.group(2)]}.{m.group(2)}" if m and m.group(2) in names else x


# ---------------------------------------------------------------- scoring, layout и адаптер

def load(server):
    if str(HERE) not in sys.path:
        sys.path.insert(0, str(HERE))
    return importlib.import_module("scoring"), importlib.import_module("layout"), importlib.import_module(f"adapters_{server}")


def install(server, names):
    """-> uninstall()"""
    W, L, A = load(server)
    saved = []

    def put(obj, attr, val):
        if isinstance(obj, dict):
            saved.append((obj, attr, obj.get(attr), attr in obj))
            obj[attr] = val
        else:
            saved.append((obj, attr, getattr(obj, attr), True))
            setattr(obj, attr, val)

    c = lambda p: canon(p, names)
    rel_path, path_origin, rel, origin, same, score = W.rel_path, W.path_origin, L.rel, L.origin, L.same_file, W.score
    put(W, "rel_path", lambda p, ws=None: c(p) or rel_path(p, ws))
    put(W, "path_origin", lambda p, ws=None: "ext" if c(p) else path_origin(p, ws))
    put(L, "rel", lambda raw, ctx: c(raw) or rel(raw, ctx))
    put(L, "origin", lambda raw, ctx: "ext" if raw and c(raw) and L.ext_name(ctx) else origin(raw, ctx))
    put(L, "same_file", lambda raw, path, v, ctx: c(raw) == c(path) if c(raw) or c(path) else same(raw, path, v, ctx))
    for ru, en in KINDS_RU.items():
        put(W._KIND_RU_CF, ru.casefold().replace("ё", "е"), en)

    def scored(q, ans):
        """чьё место, видно по пути: внешний объект лежит в своей папке. Имена видов приводятся к эталону"""
        items, origins = W.unwrap(ans)
        if isinstance(items, list):
            if q["unit"] in W.FILE_UNITS:
                origins = ["ext" if c(x[0] if isinstance(x, (list, tuple)) else x) else "main" for x in items]
            elif q["class"] in ("data-refs-in", "list-by-prefix"):
                items = [outward(x, names) for x in items]
                if q["class"] == "data-refs-in":
                    origins = ["ext" if str(x).split(".")[0] in PLAIN else "main" for x in items]
            ans = items if origins is None else {"items": items, "origins": origins}
        return score(q, ans)
    put(W, "score", scored)
    PATCH.get(server, lambda *a: None)(A, W, L, names, put)
    external_ways.extend(server, A, W, L, names, put, sys.modules[__name__])

    def uninstall():
        for obj, attr, old, was in reversed(saved):
            if not isinstance(obj, dict):
                setattr(obj, attr, old)
            elif was:
                obj[attr] = old
            else:
                obj.pop(attr, None)
    return uninstall


def _regsorm(A, W, L, names, put):
    here = A.here

    def here2(path, v, ctx):
        """o62_run просит папку пустым путём и сам дописывает v["path"]"""
        n = owner(path or v.get("path"), names)
        return PLACE["regsorm"][names[n]] + "/" + path if n else here(path, v, ctx)
    put(A, "here", here2)

    def templates(call, v, ctx):
        n = owner(v["owner"], names)
        top = f"{PLACE['regsorm'][names[n]]}/{n}/Templates/"
        ok, t, _ = call("list_files", {"pattern": top + "*.xml", "limit": 5000})
        return sorted(Path(p).stem for p in A.listed(t) if "/" not in p.replace("\\", "/").split(top)[-1])     # без <Макет>/Ext/Template.xml
    old = A.ADAPTERS["O12.1"]
    put(A.ADAPTERS, "O12.1", [{**x, "run": lambda call, v, ctx, r=x["run"]: (templates if owner(v["owner"], names) else r)(call, v, ctx)} for x in old])


def server_of(A):
    return A.__name__.removeprefix("adapters_")


def _feenlace(A, W, L, names, put):
    args, old = A.mq_args, A.ADAPTERS["O14.1"]

    def mq_args(v, ctx):
        a = args(v, ctx)
        drop = canon(v["path"], names) and server_of(A) not in INSIDE                                              # такой категории у сервера нет
        return {k: x for k, x in a.items() if k not in ("category", "module")} if drop else a
    put(A.ADAPTERS, "O14.1", [{**x, **A.PG(mq_args, A.norm_mq)} for x in old])
    # 10 страниц по 500 строк - предел адаптера (MAX_PAGES), сам mcp-1c отдаёт следующую страницу по offset, пока она есть
    put(A.search_paged, "__defaults__", (NO_LIMIT, False))


def _unica(A, W, L, names, put):
    sets, file_set, path2addr, addr2path, ws_path = A.sets, A.file_set, A.path2addr, A.addr2path, A.ws_path
    put(A, "ws_path", lambda v, c: place("unica", v["path"], names) if owner(v["path"], names) else ws_path(v, c))
    if "unica" in INSIDE:                                    # обычные обработки набора main
        put(A, "path2addr", lambda p: path2addr(f"{W.KIND_DIR[PLAIN[names[owner(p, names)]]]}/{p}" if owner(p, names) else p))
        return
    in_use = sorted({SETS[k] for k in names.values()})

    def about(v):
        n = next((n for k in ("path", "from_path", "object", "owner", "name") for n in [owner((v or {}).get(k), names)] if n), None)
        return SETS[names[n]] if n else SETS.get((v or {}).get("kind"))

    def sets2(v, c):
        if about(v):
            return [about(v)]
        return sets(v, c) + in_use if set(v) == {"object"} else sets(v, c)      # где используется объект: спросить все наборы

    def path2addr2(path):
        n = owner(path, names)
        if not n:
            return path2addr(path)
        plain = PLAIN[names[n]]
        a = path2addr(f"{W.KIND_DIR[plain]}/{path}")
        return a and a.replace(f"main:{plain}.", f"main:{names[n]}.", 1)      # набор подставит file_set

    def addr2path2(at):
        m = re.match(r"(?:\w+:)?(External\w+)\.", at)
        return W.rel_path(addr2path(at.replace(m.group(1), PLAIN[m.group(1)], 1)) or "") or None if m and m.group(1) in PLAIN else addr2path(at)
    put(A, "sets", sets2)
    put(A, "file_set", lambda v, c: about(v) or file_set(v, c))
    put(A, "path2addr", path2addr2)
    put(A, "addr2path", addr2path2)

    def role_args(a, c):
        """role=symbol без scope читает один набор, первый по имени (epf раньше main): назвать все"""
        rs = [{**a, "scope": f"{s}:Configuration"} for s in ["main", *in_use]]
        return {**rs[0], "_also": rs[1:]}
    if len(names) > 1:
        put(A, "role_args", role_args)
    else:                                                     # обработка без конфигурации: набор один, а сверять имена таблиц запроса не с чем
        put(A, "existing", lambda call, found, c: sorted(found))


def _bslan(A, W, L, names, put):
    modules, outline = A.modules, A.outline

    def modules2(path, v, ctx):
        n = owner(path, names)
        if not n:
            return modules(path, v, ctx)
        kind = PLAIN[names[n]] if "bslan" in INSIDE else names[n]
        spare = [f"object/{kind}/{n}"] if canon(path, names) == f"{n}/Ext/ObjectModule.bsl" else []      # у модуля формы запасного адреса нет
        return [f"file/{place('bslan', path, names)}", *spare]

    def outline2(call, path, root):
        n = owner(path, names)
        if n and "bslan" in INSIDE:
            return outline(call, place("bslan", path, names).removeprefix("src/cf/"), root)
        return outline(call, path, PLACE["bslan"][names[n]].format(name=n) if n else root)
    put(A, "modules", modules2)
    put(A, "outline", outline2)


def _edt(A, W, L, names, put):
    edt_path = A.edt_path
    put(A, "edt_path", lambda p: f"{names[owner(c, names)]}s/" + edt_path(c) if (c := canon(p, names)) else edt_path(p))


PATCH = {"regsorm": _regsorm, "feenlace": _feenlace, "unica": _unica, "bslan": _bslan, "edt": _edt}
