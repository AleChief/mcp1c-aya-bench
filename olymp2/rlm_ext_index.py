"""rlm-tools-bsl: the index of the extension's own folder, as rlm_start on it asks for. Its time and size are part of the cost of rlm.

    python olymp2/rlm_ext_index.py [name of the extension]      after build_index.py --variant ext; without the name - the extension of machine.yaml"""
import json, os, subprocess, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
if len(sys.argv) > 2 or sys.argv[1:] and sys.argv[1].startswith("-"):
    raise SystemExit(__doc__)
import build_index
build_index.overlay()
s = build_index.env.Server("rlm", build_index.VER_OF["ext"]["rlm"], build_index.CFG["ext"])
d = s.ws / "cfe" / (sys.argv[1] if sys.argv[1:] else build_index.read_extension(build_index.dump_dir("ext"))["name"])
assert d.is_dir() and (s.home / "index.done").exists(), d
size = lambda: sum(f.stat().st_size for f in s.home.rglob("*") if f.is_file())
e = s.client_entry(); exe = Path(s.fmt("{index_exe}")); before = size(); t = time.monotonic()
r = subprocess.run([str(exe), "index", "build", str(d)], env={**os.environ, **(e.get("env") or {})}, capture_output=True, text=True, encoding="utf-8", errors="replace")
info = {"seconds": round(time.monotonic() - t, 1), "bytes": size() - before, "rc": r.returncode}
print(r.stdout[-1500:], r.stderr[-1500:]); print(json.dumps(info))
(s.home / "index-ext.json").write_text(json.dumps(info), encoding="utf-8")
sys.exit(r.returncode)
