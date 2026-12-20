"""Calibration on a tiny dump whose answer is checked by eye: one common module, its callers written in every form.

Run it before trusting a number from a big dump: if a server or an adapter is wrong here, the series is wrong too.
The dump and the server's home are temporary and are removed at the end.

    python tools/minicase.py regsorm 1.20.0 [--ask regsorm+glob] [--raw]
"""
import argparse
import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bench import env, serverprobe as sp          # noqa: E402
from bench.mcp_client import StdioClient          # noqa: E402
from generators import bsl                        # noqa: E402

ALPHA = """Procedure Fill(Data) Export
EndProcedure

Procedure FillAll(Data) Export
EndProcedure

Procedure OwnCall()
\tFill(1);
EndProcedure

Procedure Job() Export
EndProcedure
"""
GAMMA = "Procedure Fill(Data) Export\nEndProcedure\n"
COMMON = "Function CommonModule(Name) Export\n\tReturn Eval(Name);\nEndFunction\n"
BETA = """Procedure Direct()
\tAlpha.Fill(1);
EndProcedure

Procedure OtherCase()
\tALPHA.FILL(1);
EndProcedure

Procedure ByVariable()
\tModuleAlpha = Common.CommonModule("Alpha");
\tModuleAlpha.Fill(1);
EndProcedure

Procedure ByString(Handlers)
\tHandler = Handlers.Add();
\tHandler.Procedure = "Alpha.Fill";
EndProcedure

Procedure JobByString(JobParameters)
\tJobParameters.Insert("MethodName", "Alpha.Job");
EndProcedure

Procedure InComment()
\t// Alpha.Fill(1);
\tReturn;
EndProcedure

Procedure Namesake()
\tGamma.Fill(1);
EndProcedure

Procedure LongerName()
\tAlpha.FillAll(1);
EndProcedure
"""
MODULES = {"Alpha": ALPHA, "Beta": BETA, "Common": COMMON, "Gamma": GAMMA}
CALLERS = {"Direct", "OtherCase", "ByVariable", "OwnCall"}          # by eye, not from the generator
# --traps: the same question, callers of Alpha.Fill; the name says the truth: Yes... calls it, No... does not
TRAPS = """Procedure YesPlain()
\tAlpha.Fill(1);
EndProcedure

Procedure YesAfterUrlInString()
\tAddress = "http://site"; Alpha.Fill(1);
EndProcedure

Procedure YesSecondStatementInLine()
\tA = 1; Alpha.Fill(1); B = 2;
EndProcedure

Procedure YesSpaces()
\tAlpha . Fill (1);
EndProcedure

Procedure YesSplitAfterDot()
\tAlpha.
\t\tFill(1);
EndProcedure

Procedure YesSplitBeforeDot()
\tAlpha
\t\t.Fill(1);
EndProcedure

Procedure YesInsideIf()
\t#If Server Then
\tAlpha.Fill(1);
\t#EndIf
EndProcedure

Procedure YesAsArgument()
\tMessage(?(True, Alpha.Fill(1), 0));
EndProcedure

Procedure YesTailComment()
\tAlpha.Fill(1); // Gamma.Fill(1)
EndProcedure

Async Procedure YesAsync()
\tAwait Alpha.Fill(1);
EndProcedure

Procedure YesVariable()
\tM = Common.CommonModule("Alpha");
\tM.Fill(1);
EndProcedure

Procedure YesVariableReassigned()
\tM = Common.CommonModule("Gamma");
\tM = Common.CommonModule("Alpha");
\tM.Fill(1);
EndProcedure

Procedure YesChain()
\tCommon.CommonModule("Alpha").Fill(1);
EndProcedure

Procedure NoVariableOfOther()
\tM = Common.CommonModule("Gamma");
\tM.Fill(1);
EndProcedure

Procedure NoVariableReassigned()
\tM = Common.CommonModule("Alpha");
\tM = Common.CommonModule("Gamma");
\tM.Fill(1);
EndProcedure

Procedure NoChainOfOther()
\tCommon.CommonModule("Gamma").Fill(1);
EndProcedure

Procedure NoParameterNamedAlike(Alpha)
\tAlpha.Fill(1);
EndProcedure

Procedure NoLocalNamedAlike()
\tAlpha = New Structure;
\tAlpha.Fill(1);
EndProcedure

Procedure NoCatalogNamedAlike()
\tCatalogs.Alpha.Fill(1);
EndProcedure

Procedure NoAttributeNamedAlike()
\tObject.Alpha.Fill(1);
EndProcedure

Procedure NoInString()
\tText = "Alpha.Fill(1)";
EndProcedure

Procedure NoInMultilineString()
\tText = "first
\t|Alpha.Fill(1)
\t|last";
EndProcedure

Procedure NoInQuotedString()
\tText = "a ""Alpha.Fill(1)"" b";
EndProcedure

Procedure NoComment()
\t// Alpha.Fill(1);
\tReturn;
EndProcedure

Procedure NoUnknownVariable(M)
\tM.Fill(1);
EndProcedure

Procedure NoTableFill()
\tTable = New ValueTable;
\tTable.Fill(1);
EndProcedure
"""
OWN_FILL = """Procedure Fill(Data)
EndProcedure

Procedure NoOwnMethodOfSameName()
\tFill(1);
EndProcedure
"""
HEAD = '<?xml version="1.0" encoding="UTF-8"?>\n<MetaDataObject xmlns="http://v8.1c.ru/8.3/MDClasses" version="2.17">\n'


def write_dump(root: Path) -> None:
    def w(p: Path, text: str):
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"\xef\xbb\xbf" + text.replace("\n", "\r\n").encode("utf-8"))
    uid = "00000000-0000-4000-8000-0000000000{:02d}"
    w(root / "Configuration.xml", HEAD + f'\t<Configuration uuid="{uid.format(1)}">\n\t\t<Properties>\n\t\t\t<Name>Demo</Name>\n'
      "\t\t\t<ScriptVariant>English</ScriptVariant>\n\t\t</Properties>\n\t\t<ChildObjects>\n"
      + "".join(f"\t\t\t<CommonModule>{m}</CommonModule>\n" for m in MODULES)
      + "\t\t</ChildObjects>\n\t</Configuration>\n</MetaDataObject>\n")
    for i, (m, text) in enumerate(MODULES.items(), 2):
        w(root / "CommonModules" / f"{m}.xml", HEAD + f'\t<CommonModule uuid="{uid.format(i)}">\n\t\t<Properties>\n\t\t\t<Name>{m}</Name>\n'
          "\t\t\t<Server>true</Server>\n\t\t</Properties>\n\t</CommonModule>\n</MetaDataObject>\n")
        w(root / "CommonModules" / m / "Ext" / "Module.bsl", text)


def procedure_names(root: Path, items) -> set[str]:
    """Items are (file, procedure), or (module key, line) from a text search."""
    out = set()
    by_key = {sp.feenlace_key(f"CommonModules/{m}/Ext/Module.bsl"): root / "CommonModules" / m / "Ext" / "Module.bsl" for m in MODULES}
    for a, b in items:
        if isinstance(b, int):
            p = by_key.get(a)
            b = bsl.enclosing(bsl.procedures(str(p)), b) if p else f"{a}:{b}"
        out.add(str(b))
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("server"); ap.add_argument("version"); ap.add_argument("--ask")
    ap.add_argument("--config", default="erp-we-2.6.3.45"); ap.add_argument("--mask", default="3F000")
    ap.add_argument("--raw", action="store_true")
    ap.add_argument("--traps", action="store_true", help="many traps for the callers question instead of the basic forms")
    a = ap.parse_args()
    env.set_affinity(os.getpid(), "0x" + a.mask)
    callers = CALLERS
    if a.traps:
        MODULES.update(Beta=TRAPS, Delta=OWN_FILL)
        callers = {"OwnCall"} | {w.split("(")[0] for w in TRAPS.split("Procedure ") if w.startswith("Yes")}
    s = env.Server(a.server, a.version, a.config)
    s.load_secrets()   # a variant with a key (rlm+llm) does not start without it
    tmp = Path(tempfile.mkdtemp(prefix="mini-", dir=env.machine()["work"]))
    big_ws, sub = s.ws, s.v.get("ws_subdir", "")
    s.ws, s.home = tmp / "ws", tmp / "home"
    s.src = s.ws / sub
    s.home.mkdir()
    write_dump(s.src)
    for f in big_ws.glob("*.yaml"):                  # a project file some servers need next to the sources
        shutil.copy(f, s.ws / f.name)
    truth = [{"file": f"CommonModules/{'Alpha' if p == 'OwnCall' else 'Beta'}/Ext/Module.bsl", "procedure": p, "line": 0} for p in callers]
    gen = {c["procedure"] for c in bsl.callers(s.src, "Alpha", "Fill")}
    print(f"generator {'agrees with the eye' if gen == callers else 'DIFFERS: ' + str(sorted(gen ^ callers))}")
    ok = False
    try:
        s.index(a.mask)
        s.start_daemon(a.mask)
        e = s.client_entry()
        with StdioClient(e["command"], cwd=e["cwd"], env=e["env"]) as c:
            c.initialize()
            names = {t["name"] for t in c.list_tools()}
            ready = sp.READY.get(a.server)
            for _ in range(120 if ready else 0):
                if c.call(ready["tool"], ready["args"], timeout=120).ok:
                    break
                time.sleep(1)
            repo = sp.START[a.server](c, s.ws) if a.server in sp.START else "default"
            for method, want in (("Fill", callers),) + (() if a.traps else (("Job", set()),)):
                r = sp.ask(c, a.ask or a.server, sp.Question("mini", "callers", {"module": "Alpha", "method": method}, truth if want else []), repo, names)
                got = procedure_names(s.src, r.items)
                ok = not r.error
                print(f"{a.ask or a.server} {a.version} {method}: missed {sorted(want - got)} extra {sorted(got - want)} "
                      f"warned={r.warned} hint={sp._has_hint(r.raw)}" + (f" ERROR {r.error[:300]}" if r.error else ""))
                if a.raw:
                    print("   ", json.dumps(r.args, ensure_ascii=False), "\n   ", r.raw[:1500])
            if a.server in sp.END:
                c.call(sp.END[a.server], {"session_id": repo}, timeout=60)
    finally:
        s.stop_daemon()
        s.stop_spawned()
        for _ in range(10):
            shutil.rmtree(tmp, ignore_errors=True)
            if not tmp.exists():
                break
            time.sleep(1)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
