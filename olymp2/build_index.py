"""Build the indexes of the four MCP on Accounting 3.0.210.11 through the bench, in two variants kept apart:
main = the main configuration only, ext = the same plus one extension.

    python olymp2/build_index.py --variant main --dry-run
    python olymp2/build_index.py --variant ext --ext-dir <folder of the extension dump>

Without --ext-dir the extension is taken from the line ext of machine.yaml: python olymp2/build_index.py --variant ext [--only regsorm,rlm] [--mask 3F000]

--dry-run only prints: no server, no git, no machine.yaml, no walk over the main dump, nothing written.
A real run writes build_index-<variant>.json next to this file and builds in the bench directories of its own
configuration id (bp-3.0.210.11-main / bp-3.0.210.11-ext); bp-3.0.210.11 of the earlier articles is never touched, only the path of its
dump is taken from machine.yaml. The versions of configs/server-versions.yaml are added to servers/ in memory.
"""
import argparse
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import time
import traceback
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
BENCH = HERE.parent
sys.path.insert(0, str(BENCH))
from bench import env  # noqa: E402  (bench.run and bench.fetch are imported by a real run only)

TAKEN = "bp-3.0.210.11"   # the earlier articles: never a target of this script
CFG = {"main": "bp-3.0.210.11-main", "ext": "bp-3.0.210.11-ext"}
# "+base" and "+cf" are the same builds with the dump one directory lower
# (configs\server-versions.yaml), both variants use the same layout, so A and B differ by the extension alone
VER = {"regsorm": "1.28.0+base", "rlm": "1.53.0+cf", "feenlace": "1.30.1", "unica": "0.18.0+readme+fix+src+owner"}
VER_OF = {"main": VER, "ext": VER}
# sources of the main configuration and of the extension, relative to the workspace
LAYOUT = {"regsorm": ("base", "extensions/{name}"), "rlm": ("cf", "cfe/{name}"),
          "feenlace": ("", "cfe/{name}"), "unica": ("src/cf", "src/cfe/{name}")}

# disk space, GB: the dump and the indexes as written in REPRODUCE.md (earlier versions)
DUMP_GB, INDEX_GB = 4.3, {"regsorm": 7.0, "rlm": 1.7, "feenlace": 0.4, "unica": 8.0}
GIT_GB = 1.5   # the git objects of one workspace: an assumption, not measured

DIRECTIVE = re.compile(r"^[ \t]*&(Перед|После|Вместо|ИзменениеИКонтроль)[ \t]*\(", re.M | re.I)
METHOD = re.compile(r"^[ \t]*(?:Асинх[ \t]+)?(?:Процедура|Функция)[ \t]+(\w+)[ \t]*\(", re.M | re.I)


def log(msg):
    print(time.strftime("%H:%M:%S"), msg, flush=True)


# --- the extension -----------------------------------------------------------------------------

def _local(tag):
    return tag.rsplit("}", 1)[-1]


def read_extension(path: Path) -> dict:
    """Name and signs of an extension from its Configuration.xml. mcp-1c recognises an extension by
    ObjectBelonging=Adopted, rlm-tools-bsl by ConfigurationExtensionPurpose: without either one of them would take
    the directory for a configuration."""
    f = path / "Configuration.xml"
    if not f.is_file():
        raise SystemExit(f"--ext-dir: no {f}")
    conf = next((e for e in ET.parse(f).getroot() if _local(e.tag) == "Configuration"), None)
    props = next((e for e in conf if _local(e.tag) == "Properties"), None) if conf is not None else None
    if props is None:
        raise SystemExit(f"--ext-dir: {f} has no Configuration/Properties")
    p = {_local(e.tag): (e.text or "").strip() for e in props}
    name = p.get("Name", "")
    if p.get("ObjectBelonging") != "Adopted" or not p.get("ConfigurationExtensionPurpose"):
        raise SystemExit(f"--ext-dir: {f} is not an extension (ObjectBelonging={p.get('ObjectBelonging')!r}, "
                         f"ConfigurationExtensionPurpose={p.get('ConfigurationExtensionPurpose')!r})")
    if not re.fullmatch(r"\w+", name) or name.lower() == "main":
        raise SystemExit(f"--ext-dir: extension name {name!r} cannot name a directory and a unica source set")
    return {"dir": path, "name": name, "purpose": p["ConfigurationExtensionPurpose"], "prefix": p.get("NamePrefix", ""),
            **scan_extension(path)}


def scan_extension(path: Path) -> dict:
    """One pass over the extension: size, modules, interceptions, and a method to look for in the finished index."""
    size = modules = directives = 0
    own = intercepting = None
    for root, _, files in os.walk(path):
        for n in files:
            f = Path(root) / n
            size += f.stat().st_size
            if n.lower().endswith(".bsl"):
                modules += 1
                text = f.read_text(encoding="utf-8-sig", errors="replace")
                directives += len(DIRECTIVE.findall(text))
                m = METHOD.search(text)
                if m and DIRECTIVE.search(text):
                    intercepting = intercepting or m.group(1)
                elif m:
                    own = own or m.group(1)
    return {"bytes": size, "modules": modules, "directives": directives, "probe": own or intercepting}


def count_modules(path: Path) -> int:
    return sum(n.lower().endswith(".bsl") for _, _, files in os.walk(path) for n in files)


# --- what the bench lacks, added in memory --------------------------------------------------------

def overlay():
    """Server versions and configuration paths of configs\\ on top of the bench's own files. An entry already copied
    into the bench must be the same: two different descriptions under one name would mix their indexes."""
    versions = env.load_yaml(HERE / "configs" / "server-versions.yaml")
    manifest, machine = env.manifest, env.machine

    def merge(have, add, what):
        for k, v in add.items():
            if have.setdefault(k, v) != v:
                raise SystemExit(f"{what} {k}: the bench has another entry than configs\\ here; compare them first")

    def manifest2(kind, ident):
        if kind == "configs" and ident in CFG.values():
            return env.load_yaml(HERE / "configs" / f"{ident}.yaml")
        m = manifest(kind, ident)
        if kind == "servers":
            merge(m["versions"], versions.get(ident, {}), f"{ident} version")
        return m

    def machine2():
        m = machine()
        for cid in CFG.values():     # both variants are built from the dump of the earlier articles
            m["configs"].setdefault(cid, {"xml": m["configs"][TAKEN]["xml"]})
        for k in ("bin_cache", "work", "workspaces"):     # a relative path is counted from the root of the repository
            if k in m:
                m[k] = str(BENCH / m[k])
        for c in m["configs"].values():
            c.update({k: str(BENCH / c[k]) for k in ("xml", "ext", "external") if c.get(k)})
        return m

    env.manifest, env.machine = manifest2, machine2


def dump_dir(key="xml"):
    """the folder machine.yaml names for the configuration: xml, ext (the extension) or external (reports and processors);
    None without the line"""
    d = env.machine()["configs"][TAKEN].get(key)
    return Path(d) if d else None


def unica_project(name):
    """v8project.yaml with the extension as a second source set (type EXTENSION: references/tooling/v8project.md)."""
    text = env.manifest("servers", "unica")["versions"][VER["unica"]]["ws_project"]["v8project.yaml"]
    main, rel = LAYOUT["unica"]
    if f"path: '{main}'" not in text:
        raise SystemExit("unica: v8project.yaml of the bench no longer points to " + main)
    return text.rstrip("\n") + f"\n  - name: {name}\n    type: EXTENSION\n    path: '{rel.format(name=name)}'\n"


# --- dry run -----------------------------------------------------------------------------------

def need_gb(sid, ext):
    ext_gb = ext["bytes"] / 1e9 if ext else 0
    k = 1 + ext_gb / DUMP_GB   # the index grows with the sources
    return (DUMP_GB + GIT_GB) * k, INDEX_GB[sid] * k


def dry_run(variant, ext, only, mask):
    cid = CFG[variant]
    print(f"variant {variant}: configuration id {cid}, core mask {mask}")
    print(f"main configuration: configs.{TAKEN}.xml of machine.yaml (not opened in a dry run)")
    if ext:
        print(f"extension: {ext['dir']}\n  name {ext['name']}, purpose {ext['purpose']}, prefix {ext['prefix'] or '-'}, "
              f"{ext['modules']} module(s), {ext['directives']} interception(s), {ext['bytes'] / 1e6:.2f} MB")
    print("<workspaces>, <work>, <bin_cache>: keys of machine.yaml, which a dry run does not read")
    total = 0
    for sid in only:
        ver = VER_OF[variant][sid]
        m = env.manifest("servers", sid)
        v = m["versions"][ver]
        main, rel = LAYOUT[sid]
        if (v.get("ws_subdir") or "") != main:
            raise SystemExit(f"{sid} {ver}: ws_subdir is {v.get('ws_subdir')!r}, the layout here says {main!r}")
        ws, home = rf"<workspaces>\{cid}\{sid}-{ver}", rf"<work>\homes\{cid}\{sid}-{ver}"
        built = m["versions"][v.get("same_build_as", ver)]
        bin_ = rf"<bin_cache>\{sid}-v{v.get('same_build_as', ver)}"
        exe = bin_ + "\\" + built.get("exe", "").replace("/", "\\")
        index_exe = bin_ + "\\" + built["index_exe"].replace("/", "\\") if built.get("index_exe") else exe
        agent = rf"<bin_cache>\{sid}-v{ver}-agent"

        def fmt(cmd):
            subst = {"{index_exe}": index_exe, "{exe}": exe, "{ws}": ws, "{home}": home, "{agent}": agent, "{bench}": str(BENCH)}
            out = []
            for part in cmd:
                for a, b in subst.items():
                    part = part.replace(a, b)
                out.append(part)
            return " ".join(out)

        copy, index = need_gb(sid, ext)
        total += copy + index
        print(f"\n== {sid} {ver}")
        print(f"  workspace  {ws}")
        print(f"  home       {home}")
        print(f"  layout     main configuration: <ws>\\{main.replace('/', chr(92))}")
        if ext:
            print(f"             extension:          <ws>\\{rel.format(name=ext['name']).replace('/', chr(92))}")
        if sid == "unica":
            text = unica_project(ext["name"]) if ext else v["ws_project"]["v8project.yaml"]
            print("  <ws>\\v8project.yaml\n" + "\n".join("             " + x for x in text.rstrip("\n").splitlines()))
            print("  analyzer   <home>\\runtimes\\bsl-analyzer: if absent, copied from an earlier home of the same version")
        d = v.get("daemon", m.get("daemon"))
        if d and d.get("before_warmup"):
            print(f"  daemon     {fmt(d['command'])}")
        print(f"  index      {fmt(m['index']) if m.get('index') else 'no command of its own: built during the warm-up'}")
        w = v.get("warmup", m.get("warmup"))
        if w:
            print(f"  warm-up    server: {fmt(v.get('mcp', m['mcp'])['command'])}")
            print(f"             call:   {w['tool']} {json.dumps(w.get('args', {}), ensure_ascii=False)}, "
                  f"up to {w.get('timeout', 900)} s")
        else:
            print("  warm-up    none")
        print(f"  disk       {copy:.1f} GB workspace with git + {index:.1f} GB index")
    print(f"\ndisk, all of the above: about {total:.0f} GB. Basis: dump and index sizes of REPRODUCE.md ("
          f"earlier versions); {GIT_GB} GB of git objects per workspace is an assumption")


# --- build ---------------------------------------------------------------------------------------

def install_extension(s, ext) -> bool:
    """The extension at its place in the workspace, in a commit of its own, so resets between sessions keep it.
    Returns whether the baseline changed: then an index built earlier is out of date."""
    dest = s.ws / LAYOUT[s.id][1].format(name=ext["name"])
    others = [p.name for p in dest.parent.iterdir() if p.name != ext["name"]] if dest.parent.exists() else []
    if others:
        raise RuntimeError(f"{dest.parent} already holds {', '.join(others)}: the variant is built for one extension")
    rc = subprocess.run(["robocopy", str(ext["dir"]), str(dest), "/MIR", "/XD", ".git", ".code-index", ".claude",
                         "/XF", "CLAUDE.md", "/NFL", "/NDL", "/NJH", "/NJS", "/NP"], capture_output=True).returncode
    if rc >= 8:
        raise RuntimeError(f"robocopy {ext['dir']} -> {dest} failed with code {rc}")
    if s.id == "unica":
        (s.ws / "v8project.yaml").write_text(unica_project(ext["name"]), encoding="utf-8")
    env._git(s.ws, "add", "-A")
    if not env._git(s.ws, "diff", "--cached", "--name-only", "-z"):
        return False
    env._git(s.ws, "commit", "-q", "-m", f"bench: extension {ext['name']}")
    return True


def bring_analyzer(s):
    """A new home answers "bundled_tool_missing: bsl-analyzer" (see servers/unica/server.yaml):
    the directory is copied from a home where the same unica version already ran. That home is only read."""
    dest = s.home / "runtimes" / "bsl-analyzer"
    if dest.exists():
        return
    found = sorted(s.home.parent.parent.glob(f"*/{s.id}-{s.version}/runtimes/bsl-analyzer"))
    if not found:
        raise RuntimeError(f"no runtimes/bsl-analyzer in any home of unica {s.version}: put it into {dest}")
    part = dest.with_name("bsl-analyzer.part")
    shutil.rmtree(part, ignore_errors=True)
    shutil.copytree(found[0], part)
    part.rename(dest)   # complete or absent: an interrupted copy is not taken for a finished one
    log(f"unica: bsl-analyzer copied from {found[0]}")


def build(sid, variant, ext, mask, warmup_timeout, dump_modules):
    from bench import run
    from bench.fetch import fetch_agent, verify
    ver, cid = VER_OF[variant][sid], CFG[variant]
    verify(sid, ver)
    s = env.Server(sid, ver, cid)
    if cid == TAKEN or cid not in s.ws.parts or cid not in s.home.parts:
        raise RuntimeError(f"unexpected directories: {s.ws}, {s.home}")
    spec = s.warmup_spec()
    if spec and warmup_timeout:
        spec = {**spec, "timeout": warmup_timeout}
        s.warmup_spec = lambda: spec
    if s.v.get("agent"):
        fetch_agent(sid, ver)
    s.load_secrets()
    env.reset(s.ws, s.m.get("ignore_in_ws", []), code=s.src)
    run.prepare_workspace(s, log)
    done = s.home / "index.done"
    if ext and install_extension(s, ext) and done.exists():
        log(f"{sid}: the extension changed, the index of {cid} is built again")
        done.unlink()
    if sid == "unica":
        bring_analyzer(s)
    early = (s.v.get("daemon", s.m.get("daemon")) or {}).get("before_warmup")
    probe = {}
    t0 = time.time()
    try:
        if early:
            s.start_daemon(mask)
        run.ensure_index(s, mask, log)
        wall = time.time() - t0
        if ext and sid in PROBES:   # these two show the extension in answers only, not in a readable index file
            try:
                probe = PROBES[sid](s, ext)
            except Exception as exc:
                probe = {"extension_seen": False, "probe_error": f"{type(exc).__name__}: {exc}"}
    finally:
        s.stop_daemon()
        s.stop_spawned()
    try:
        check = {**COUNTS[sid](s, ext), **probe}
    except Exception as exc:
        check = {**probe, "count_error": f"{type(exc).__name__}: {exc}"}
    # rlm-tools-bsl keeps the main configuration alone in the index and reads the extension live
    expected = dump_modules + (ext["modules"] if ext and sid != "rlm" else 0)
    check = {"modules_expected": expected, **check}
    problems = [check[k] for k in ("count_error", "probe_error") if k in check]
    if check.get("modules_in_index") not in (None, expected):
        problems.append(f"modules: {check['modules_in_index']} in the index, {expected} in the sources; if the dump has changed, delete the workspace and the home and build again")
    if ext and "extension_seen" in check and check["extension_seen"] is None:
        problems.append("the extension intercepts nothing, so this index cannot show it: check with a call")
    elif ext and not check.get("extension_seen"):
        problems.append("the extension was not found")
    if ext and sid == "rlm" and check.get("interceptions", 0) < ext["directives"]:
        problems.append(f"interceptions: {check.get('interceptions')} in the index, {ext['directives']} in the sources")
    info = json.loads(done.read_text(encoding="utf-8")) if done.exists() else {}
    return {"version": ver, "wall_s": round(wall, 1), **info, "home": str(s.home), "ws": str(s.ws),
            "check": check, "problems": problems}


# --- checks of the finished index ------------------------------------------------------------------

def open_ro(db: Path):
    """Read-only. Without a write-ahead log to replay the file is opened as immutable: a plain read-only open of a
    WAL database fails when it may not create the -shm file."""
    wal = Path(str(db) + "-wal")
    mode = "mode=ro" if wal.exists() and wal.stat().st_size else "immutable=1"
    return sqlite3.connect(f"{db.as_uri()}?{mode}", uri=True)


def count_regsorm(s, ext):
    con = open_ro(s.ws / ".code-index" / "index.db")
    try:
        paths = [r[0].replace("\\", "/") for r in con.execute("select path from files")]
        bsl = [p for p in paths if p.lower().endswith(".bsl")]
        out = {"modules_in_index": len(bsl)}
        if ext:
            prefix = LAYOUT["regsorm"][1].format(name=ext["name"]) + "/"
            out["extension_modules"] = sum(p.startswith(prefix) for p in bsl)
            out["extension_seen"] = out["extension_modules"] == ext["modules"] > 0
            # names of columns are those of the 1.19.2 sources; 1.22.0 has no published source here
            try:
                out["interceptions"] = con.execute("select count(*) from functions where override_type is not null").fetchone()[0]
                out["interceptions_in_sources"] = ext["directives"]
                out["extension_names"] = [r[0] for r in con.execute(
                    "select distinct extension_name from metadata_modules where coalesce(extension_name, '') <> ''")]
                out["own_objects"] = con.execute(
                    "select count(*) from metadata_objects where coalesce(sub_config, '') <> ''").fetchone()[0]
            except sqlite3.Error as exc:
                out["details_error"] = str(exc)
        return out
    finally:
        con.close()


def count_rlm(s, ext):
    dbs = list(s.home.rglob("bsl_index.db"))
    if len(dbs) != 1:
        raise RuntimeError(f"expected one index file under {s.home}, found {len(dbs)}")
    con = open_ro(dbs[0])
    try:
        out = {"modules_in_index": con.execute("select count(*) from modules").fetchone()[0]}
        if ext:
            n = con.execute("select count(*) from extension_overrides where extension_name = ?", (ext["name"],)).fetchone()[0]
            out.update(interceptions=n, interceptions_in_sources=ext["directives"],
                       extension_seen=None if not n and not ext["directives"] else n > 0,
                       note="the index holds only the interceptions of the extension; its own objects are read live")
        return out
    finally:
        con.close()


def count_feenlace(s, ext):
    infos = sorted(s.home.rglob("dump.json"), key=lambda p: p.stat().st_mtime)
    if not infos:
        raise RuntimeError(f"no dump.json under {s.home}")
    return {"modules_in_index": json.loads(infos[-1].read_text(encoding="utf-8"))["modules"]}


def count_unica(s, ext):
    return {"modules_in_index": None, "note": "no module count found in the plugin's documentation"}


def ask(client, tool, args, timeout=300):
    """One call; a receipt "still working" is followed to its result, as the warm-up of the bench does."""
    from bench import run
    end = time.time() + timeout
    r = client.call(tool, args, timeout=timeout)
    while r.ok and (nxt := run._receipt_next(r)) and time.time() < end:
        r = client.call(nxt[0], {**nxt[1], "waitMs": 5000}, timeout=max(1, end - time.time()))
    if not r.ok:
        raise RuntimeError(f"{tool}: {(r.protocol_error or r.text or 'no answer')[:300]}")
    return (r.text or "") + json.dumps(r.structured or {}, ensure_ascii=False)


def session(s):
    from bench.mcp_client import StdioClient
    e = s.client_entry()
    c = StdioClient(e["command"], cwd=e["cwd"], env=e["env"])
    try:
        c.initialize()
    except BaseException:
        c.close()
        raise
    return c


def probe_feenlace(s, ext):
    if not ext["probe"]:
        raise RuntimeError("the extension has no method to look for")
    with session(s) as c:
        end = time.time() + 300
        while True:   # after the start the server is still opening its index and refuses in 10 s
            try:
                text = ask(c, "search_code", {"query": ext["probe"], "mode": "exact", "namespace": "ext", "limit": 5})
                break
            except RuntimeError:
                if time.time() > end:
                    raise
                time.sleep(2)
    return {"probe": ext["probe"], "extension_seen": f"ext.{ext['name']}." in text}


def probe_unica(s, ext):
    if not ext["probe"]:
        raise RuntimeError("the extension has no method to look for")
    with session(s) as c:
        listed = ext["name"] in ask(c, "unica.view", {})
        text = ask(c, "unica.search", {"query": ext["probe"], "scope": f"{ext['name']}:Configuration", "limit": 5})
    return {"probe": ext["probe"], "source_set_listed": listed,
            "extension_seen": listed and f"{ext['name']}:" in text}


COUNTS = {"regsorm": count_regsorm, "rlm": count_rlm, "feenlace": count_feenlace, "unica": count_unica}
PROBES = {"feenlace": probe_feenlace, "unica": probe_unica}


def check_space(only, ext):
    """Both directories may lie on one volume; what is already built counts as still needed (a cautious estimate)."""
    mach, need = env.machine(), {}
    for sid in only:
        copy, index = need_gb(sid, ext)
        for key, gb in (("workspaces", copy), ("work", index)):
            drive = Path(mach[key]).anchor
            need[drive] = need.get(drive, 0) + gb
    for drive, gb in need.items():
        free = shutil.disk_usage(drive).free / 1e9
        log(f"{drive} needs about {gb:.0f} GB, free {free:.0f} GB")
        if free < gb:
            raise SystemExit("not enough disk space (--skip-space-check when part of it is already built)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--variant", required=True, choices=list(CFG))
    ap.add_argument("--ext-dir", type=Path, help="extension dump (Configuration.xml inside); by default the line ext of machine.yaml")
    ap.add_argument("--only", default=",".join(VER))
    ap.add_argument("--mask", default=os.environ.get("OLYMP2_MASK", "3F000"), help="logical processors (hex), the variable OLYMP2_MASK by default")
    ap.add_argument("--warmup-timeout", type=int, help="seconds; overrides the warm-up limit of the bench")
    ap.add_argument("--skip-space-check", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    if a.variant != "ext" and a.ext_dir:
        ap.error("--ext-dir goes with --variant ext only")
    only = a.only.split(",")
    if unknown := [x for x in only if x not in VER]:
        ap.error(f"--only: unknown {', '.join(unknown)}; known: {', '.join(VER)}")
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    overlay()
    if a.variant == "ext" and not (a.ext_dir or dump_dir("ext")):
        ap.error("--variant ext: no extension, give --ext-dir or the line ext in machine.yaml")
    ext = read_extension((a.ext_dir or dump_dir("ext")).resolve()) if a.variant == "ext" else None
    if a.dry_run:
        dry_run(a.variant, ext, only, a.mask)
        return 0
    if not (dump_dir() / "Configuration.xml").is_file():
        raise SystemExit(f"no Configuration.xml in {dump_dir()}")
    if not a.skip_space_check:
        check_space(only, ext)
    dump_modules = count_modules(dump_dir())
    log(f"modules: {dump_modules} in the main dump" + (f", {ext['modules']} in the extension" if ext else ""))
    out = HERE / f"build_index-{a.variant}.json"
    res = json.loads(out.read_text(encoding="utf-8")) if out.exists() else {}
    for sid in only:
        log(f"{sid}: start")
        try:
            res[sid] = build(sid, a.variant, ext, a.mask, a.warmup_timeout, dump_modules)
            log(f"{sid}: done {json.dumps(res[sid], ensure_ascii=False)}")
        except Exception as exc:
            res[sid] = {"version": VER_OF[a.variant][sid], "problems": [f"{type(exc).__name__}: {exc}"], "trace": traceback.format_exc()[-2000:]}
            log(f"{sid}: FAILED {exc}")
        out.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    bad = [sid for sid in only if res[sid]["problems"]]
    log("all checks passed" if not bad else "PROBLEMS: " + "; ".join(f"{b}: {', '.join(res[b]['problems'])}" for b in bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
