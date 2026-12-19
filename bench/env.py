"""Benchmark environment: machine settings, manifests, workspaces and server processes."""

from __future__ import annotations

import ctypes
import json
import os
import shutil
import stat
import subprocess
import sys
import time
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
BELOW_NORMAL = 0x00004000


def load_yaml(path: Path) -> dict:
    return yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}


def machine() -> dict:
    p = ROOT / "machine.yaml"
    if not p.exists():
        raise SystemExit("machine.yaml not found: copy machine.example.yaml and edit paths")
    return load_yaml(p)


def manifest(kind: str, ident: str) -> dict:
    """kind: models | clients | toolsets | configs | servers | skillsets."""
    p = ROOT / kind / ident / "server.yaml" if kind == "servers" else ROOT / kind / f"{ident}.yaml"
    return load_yaml(p)


def config_paths(config_id: str) -> dict:
    return machine()["configs"][config_id]


# --- CPU placement ---------------------------------------------------------------------------

def leftover_servers() -> list[str]:
    """Processes still running from the downloaded server releases (bin_cache): a stopped series should leave none.
    A leftover daemon holds its index and its CPU mask, and the next slot measures next to it."""
    root = str(Path(machine()["bin_cache"])).rstrip("\\") + "\\"
    ps = ("Get-CimInstance Win32_Process | Where-Object { $_.ExecutablePath -and $_.ExecutablePath.StartsWith('" +
          root.replace("'", "''") + "', [StringComparison]::OrdinalIgnoreCase) } | "
          "ForEach-Object { \"$($_.ProcessId) $($_.ExecutablePath)\" }")
    out = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True).stdout
    return [line.strip() for line in out.splitlines() if line.strip()]


def _alive(pid: int) -> bool:
    SYNCHRONIZE = 0x00100000
    h = ctypes.windll.kernel32.OpenProcess(SYNCHRONIZE, False, pid)
    if not h:
        return False
    try:
        return ctypes.windll.kernel32.WaitForSingleObject(h, 0) == 0x102  # WAIT_TIMEOUT: still running
    finally:
        ctypes.windll.kernel32.CloseHandle(h)


def set_affinity(pid: int, mask_hex: str) -> None:
    PROCESS_SET_INFORMATION, PROCESS_QUERY_INFORMATION = 0x0200, 0x0400
    k32 = ctypes.windll.kernel32
    h = k32.OpenProcess(PROCESS_SET_INFORMATION | PROCESS_QUERY_INFORMATION, False, pid)
    if not h:
        return
    mask = int(mask_hex, 16)
    # <work>/avoid-cpus.hex: logical CPUs another measurement on this machine has pinned; ours move off them
    avoid = Path(machine()["work"]) / "avoid-cpus.hex"
    if avoid.exists():
        free = mask & ~int(avoid.read_text().strip() or "0", 16)
        mask = free or int(machine()["affinity"]["heavy"], 16)
    try:
        k32.SetProcessAffinityMask(h, ctypes.c_size_t(mask))
    finally:
        k32.CloseHandle(h)


def run_placed(cmd: list[str], mask: str, log: Path, env: dict | None = None, cwd: str | None = None) -> float:
    """Run to completion at below-normal priority on the given cores; return wall seconds."""
    t0 = time.perf_counter()
    with open(log, "ab") as fh:
        p = subprocess.Popen(cmd, stdout=fh, stderr=subprocess.STDOUT, env={**os.environ, **(env or {})}, cwd=cwd,
                             creationflags=BELOW_NORMAL)
        set_affinity(p.pid, mask)
        rc = p.wait()
    if rc != 0:
        raise RuntimeError(f"{cmd[0]} exited with {rc}, see {log}")
    return time.perf_counter() - t0


# --- workspaces ------------------------------------------------------------------------------

def _git(ws: Path, *args: str, check: bool = True) -> str:
    cmd = ["git", "-C", str(ws), "-c", "core.autocrlf=false", "-c", "core.quotepath=false", "-c", "core.longpaths=true",
           "-c", "user.name=bench", "-c", "user.email=bench@localhost", *args]
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", check=check).stdout


def _force_remove(func, path, _exc) -> None:
    os.chmod(path, stat.S_IWRITE)  # git keeps object files read-only
    func(path)


def _rmtree(path: Path) -> None:
    # onexc appeared in 3.12 and onerror is deprecated there; the bench runs on 3.11 too
    if sys.version_info >= (3, 12):
        shutil.rmtree(path, onexc=_force_remove)
    else:
        shutil.rmtree(path, onerror=_force_remove)


def workspace(config_id: str, slot: str, source: str = "xml", ignore: list[str] = (), subdir: str = "",
              files: dict[str, str] | None = None) -> Path:
    """A private copy of the configuration sources for one server version (slot), kept as a git repo
    so that agent edits are reset in seconds and the agent's diff is exact. ``subdir`` puts the sources below the
    repository root and ``files`` adds project files there, for servers that want a project layout (unica 0.18)."""
    ws = Path(machine()["workspaces"]) / config_id / slot
    if (ws / ".git").exists():
        if _git(ws, "rev-parse", "-q", "--verify", "HEAD", check=False).strip():
            return ws
        _rmtree(ws / ".git")  # an earlier attempt died before the first commit: redo it
    src = Path(config_paths(config_id)[source])
    ws.mkdir(parents=True, exist_ok=True)
    rc = subprocess.run(["robocopy", str(src), str(ws / subdir), "/MIR", "/XD", ".git", ".code-index", ".claude",
                         "/XF", "CLAUDE.md", "/NFL", "/NDL", "/NJH", "/NJS", "/NP", "/MT:4"], capture_output=True).returncode
    if rc >= 8:   # robocopy: below 8 everything was copied; 8 and up some files or directories were not
        _rmtree(ws)
        raise RuntimeError(f"robocopy {src} -> {ws} failed with code {rc}; the incomplete copy was removed")
    (ws / ".gitignore").write_text("\n".join(list(ignore) + [".bench/"]) + "\n", encoding="utf-8")
    for rel, text in (files or {}).items():
        (ws / rel).write_text(text, encoding="utf-8")
    _git(ws, "init", "-q")
    _git(ws, "add", "-A")
    _git(ws, "commit", "-q", "-m", "sources")
    return ws


def drop_from_workspace(ws: Path, rel_paths: list[str]) -> int:
    """Remove files from the workspace baseline in a commit of their own, so resets between sessions keep them out."""
    present = [r for r in rel_paths if (ws / r).exists()]
    if present:
        _git(ws, "rm", "-q", "--", *present)
        _git(ws, "commit", "-q", "-m", "bench: drop " + ", ".join(present))
    return len(present)


def edit_workspace(ws: Path, edits: list[dict]) -> int:
    """Delete lines matching ``delete_lines`` (a regex) from files of the workspace baseline, in a commit of their own,
    so resets between sessions keep the edit. Bytes, BOM and line ends of the remaining lines stay as they were."""
    import re
    changed = []
    for e in edits:
        f = ws / e["path"]
        if not f.exists():
            continue
        data = f.read_bytes()
        rx = re.compile(e["delete_lines"].encode("utf-8"))
        lines = data.splitlines(keepends=True)
        kept = [x for x in lines if not rx.search(x)]
        if len(kept) != len(lines):
            f.write_bytes(b"".join(kept))
            changed.append(e["path"])
    if changed:
        _git(ws, "add", "--", *changed)
        _git(ws, "commit", "-q", "-m", "bench: edit " + ", ".join(changed))
    return len(changed)


def reset(ws: Path, keep: list[str] = (), source: Path | None = None, code: Path | None = None) -> list[str]:
    """``code`` is the sources root inside the workspace when it is not the workspace itself (``ws_subdir``).
    Returns the files the reset restored, relative to ``code``."""
    code = code or ws
    touched = [x for x in _git(code, "diff", "--name-only", "--relative", "-z").split("\0") if x]
    for attempt in range(5):  # an IDE behind the server (EDT) may still hold a file it has just saved
        try:
            _git(ws, "reset", "-q", "--hard")  # also drops intent-to-add entries left by diff()
            break
        except subprocess.CalledProcessError as e:
            if attempt == 4:
                raise RuntimeError(f"git reset in {ws} failed: {e.stderr.strip()[-500:]}") from e
            time.sleep(3)
    _git(ws, "clean", "-q", "-fd", *[x for k in keep for x in ("-e", k)])
    if source:
        restore_mtimes(code, source, touched)
    return touched


def restore_mtimes(ws: Path, source: Path, rel_paths: list[str] | None = None) -> int:
    """Give restored files the modification time of the source dump. Servers that fingerprint the dump by mtime
    (feenlace) otherwise see a changed configuration after every reset and rebuild the index during the session."""
    if rel_paths is None:
        rel_paths = [x for x in _git(ws, "ls-files", "-z").split("\0") if x]
    fixed = 0
    for rel in rel_paths:
        f, src = ws / rel, source / rel
        try:
            st = src.stat()
            if f.stat().st_mtime_ns != st.st_mtime_ns:
                os.utime(f, ns=(st.st_atime_ns, st.st_mtime_ns))
                fixed += 1
        except FileNotFoundError:
            pass
    return fixed


def diff(ws: Path) -> str:
    """The agent's changes below ``ws``, paths relative to it (``ws`` may be the sources root inside a workspace)."""
    _git(ws, "add", "-A", "-N")
    return _git(ws, "diff", "--relative")


# --- servers ---------------------------------------------------------------------------------

def build_version(server_id: str, version: str) -> str:
    """The version whose release files a version uses: a variant of the same build names it in `same_build_as`."""
    return manifest("servers", server_id)["versions"][version].get("same_build_as", version)


class Server:
    """One server version bound to one workspace."""

    def __init__(self, server_id: str, version: str, config_id: str):
        self.m = manifest("servers", server_id)
        self.id, self.version, self.config_id = server_id, version, config_id
        v = self.m["versions"][version]
        mach = machine()
        built = self.m["versions"][build_version(server_id, version)]
        self.bin = Path(mach["bin_cache"]) / f"{server_id}-v{build_version(server_id, version)}"
        self.exe = str(self.bin / built["exe"]) if built.get("exe") else ""
        self.index_exe = str(self.bin / built["index_exe"]) if built.get("index_exe") else self.exe
        self.v = v
        self.ws = workspace(config_id, f"{server_id}-{version}", self.m.get("source", "xml"),
                            self.m.get("ignore_in_ws", []) + v.get("ws_ignore", []), v.get("ws_subdir", ""), v.get("ws_project"))
        self.src = self.ws / v.get("ws_subdir", "")  # where the configuration sources lie inside the workspace
        # the Configurator XML dump the questions are generated from (the workspace itself unless it is an EDT project)
        self.xml_src = self.src if self.m.get("source", "xml") == "xml" else Path(config_paths(config_id)["xml"])
        self.home = Path(mach["work"]) / "homes" / config_id / f"{server_id}-{version}"
        self.home.mkdir(parents=True, exist_ok=True)
        # files a server's README asks to add to the agent (plugin, rules, hook), per version name
        self.agent_dir = Path(mach["bin_cache"]) / f"{server_id}-v{version}-agent"
        self.daemon: subprocess.Popen | None = None
        self.secrets: dict[str, str] = {}   # load_secrets(): for this server's processes only

    def ws_module(self, xml_rel: str) -> Path:
        """A module named by its XML-dump path, as it lies in this server's workspace."""
        if self.m.get("source", "xml") == "xml":
            return self.src / xml_rel
        from .check import xml_to_edt
        return self.ws / xml_to_edt(xml_rel)

    def fmt(self, s: str) -> str:
        return (s.replace("{index_exe}", self.index_exe).replace("{exe}", self.exe).replace("{ws_fwd}", self.ws.as_posix()).replace("{ws}", str(self.ws))
                 .replace("{home_fwd}", self.home.as_posix()).replace("{home}", str(self.home))
                 .replace("{agent_fwd}", self.agent_dir.as_posix()).replace("{agent}", str(self.agent_dir))
                 .replace("{bench_fwd}", ROOT.as_posix()).replace("{bench}", str(ROOT)))

    def index(self, mask: str) -> float | None:
        if not self.m.get("index"):
            return None
        env = {**(self.m.get("env") or {}), **(self.v.get("env") or {}), **(self.m.get("daemon", {}).get("env") or {})}
        return run_placed([self.fmt(x) for x in self.m["index"]], mask, self.home / "index.log",
                          env={**{k: self.fmt(v) for k, v in env.items()}, **self.secrets})

    def start_daemon(self, mask: str, timeout_s: int = 1800) -> None:
        d = self.v.get("daemon", self.m.get("daemon"))   # a version may bring its own (a stand keeper process)
        if not d:
            return
        for name, text in (d.get("files") or {}).items():
            (self.home / name).write_text(self.fmt(text), encoding="utf-8")
        if d.get("clean"):   # state a previous, killed, process left behind and the next one trips on; its helper
            self.stop_spawned()   # processes first (unica's workspace service outlives its daemon by two idle hours)
        for name in d.get("clean") or []:
            shutil.rmtree(self.home / name, ignore_errors=True)
        ready = d.get("ready_log") or {}
        log = self.home / ready.get("file", "daemon.log")
        if log.exists():
            log.unlink()
        self.daemon = subprocess.Popen([self.fmt(x) for x in d["command"]], cwd=self.home,
                                       env={**os.environ, **{k: self.fmt(v) for k, v in (d.get("env") or {}).items()},
                                            **self.secrets},
                                       stdout=open(self.home / "daemon.out", "ab"), stderr=subprocess.STDOUT,
                                       creationflags=BELOW_NORMAL)
        set_affinity(self.daemon.pid, mask)
        placed = set()
        deadline = time.time() + timeout_s
        while ready and time.time() < deadline:
            real = self._detached_pid()
            if real and real not in placed:
                set_affinity(real, mask)  # the launcher may spawn the daemon before its own mask is set
                placed.add(real)
            if log.exists() and ready["text"] in log.read_text(encoding="utf-8", errors="replace"):
                return
            if self.daemon.poll() is not None and not (self.daemon.returncode == 0 and real and _alive(real)):
                raise RuntimeError(f"{self.id} daemon exited, see {self.home}")
            time.sleep(3)
        if ready:
            raise TimeoutError(f"{self.id} daemon not ready in {timeout_s} s")

    def _detached_pid(self) -> int | None:
        """Some daemons (bsl-indexer `daemon run`) start the real process and exit; it records itself here."""
        f = self.home / "daemon.json"
        try:
            return int(json.loads(f.read_text(encoding="utf-8"))["pid"]) if f.exists() else None
        except (ValueError, KeyError):
            return None

    def after_reset(self, touched: list[str], log=print) -> None:
        """An IDE behind the server keeps its own model of the files: after the workspace reset it rereads the objects
        the agent changed (``after_reset: revalidate_objects``, EDT-MCP: refreshes from disk, then revalidates)."""
        if self.m.get("after_reset") != "revalidate_objects" or not touched:
            return
        import re as _re
        from .mcp_client import HttpClient
        project = _re.search(r"<name>(.*?)</name>", (self.src / ".project").read_text(encoding="utf-8")).group(1)
        objects = sorted({".".join(p.split("/")[1:3]) for p in touched if p.startswith("src/") and p.count("/") >= 3})
        if not objects:
            return
        t0 = time.time()
        with HttpClient(self.m["mcp"]["url"]) as c:
            c.initialize()
            r = c.call("revalidate_objects", {"projectName": project, "objects": objects, "waitSeconds": 45}, timeout=120)
            while r.is_error and "retry" in (r.text or "").lower() and time.time() - t0 < 300:   # EDT busy building
                time.sleep(10)
                r = c.call("revalidate_objects", {"projectName": project, "objects": objects, "waitSeconds": 45}, timeout=120)
            job = _re.search(r"jobId\W+([\w-]+)", r.text or "")
            while job and "running" in (r.text or "") and time.time() - t0 < 900:
                time.sleep(10)
                r = c.call("get_job_status", {"jobId": job.group(1)}, timeout=120)
        log(f"{self.id} {self.version}: reread {len(objects)} object(s) after the reset in {time.time() - t0:.0f} s"
            + ("" if r.ok else f", error: {(r.text or r.protocol_error or 'no answer')[:200]}"))

    def stop_daemon(self) -> None:
        if self.daemon is not None:
            d = self.v.get("daemon", self.m.get("daemon"))
            if d.get("stop") == "kill":   # a process with no stop command of its own: end it with what it started
                subprocess.run(["taskkill", "/PID", str(self.daemon.pid), "/T", "/F"], capture_output=True)
                self.stop_spawned()
                return
            subprocess.run([self.exe, "daemon", "stop"], env={**os.environ, **{k: self.fmt(v) for k, v in d["env"].items()}},
                           capture_output=True, timeout=60)
            try:
                self.daemon.wait(60)
            except subprocess.TimeoutExpired:
                self.daemon.kill()
            real = self._detached_pid()
            deadline = time.time() + 60
            while real and _alive(real) and time.time() < deadline:
                time.sleep(1)
            if real and _alive(real):  # `daemon stop` did not reach it: do not leave it holding the index for the next slot
                subprocess.run(["taskkill", "/PID", str(real), "/T", "/F"], capture_output=True)

    def mcp_entry(self) -> dict:
        m = self.v.get("mcp", self.m["mcp"])
        if "url" in m:
            return {"url": m["url"]}
        return {"command": [self.fmt(x) for x in m["command"]], "cwd": self.fmt(m.get("cwd", "")) or None,
                "env": {k: self.fmt(v) for k, v in {**(self.m.get("env") or {}), **(self.v.get("env") or {}),
                                                     **(m.get("env") or {})}.items()}}

    def load_secrets(self) -> list[str]:
        """Secrets the server needs (``env_from``), kept on this object and added only to the environment of this
        server's own processes and of the agent client of its slot, which passes its environment to stdio servers.
        Never put into os.environ (every later slot and every other author's server would inherit them), mcp.json or
        the results."""
        self.secrets = {k: secret(src) for k, src in (self.v.get("env_from") or {}).items()}
        return sorted(self.secrets)

    def client_entry(self) -> dict:
        """mcp_entry() with the secrets, for a client the bench itself starts (warm-up, probes); not for mcp.json."""
        e = self.mcp_entry()
        return {**e, "env": {**e["env"], **self.secrets}} if "command" in e else e

    def warmup_spec(self) -> dict | None:
        return self.v.get("warmup", self.m.get("warmup"))

    def stop_spawned(self) -> int:
        """Stop background processes the server spawned for itself (unica keeps a daemon per state directory):
        only those whose command line names this server's own home, i.e. started by the bench for this slot."""
        mark = self.v.get("spawned_cmdline") or self.m.get("spawned_cmdline")
        if not mark:
            return 0
        # as a directory: "...+src" must not match the processes of the slot "...+src+owner"
        needle = (self.fmt(mark).rstrip("\\") + "\\").replace("'", "''")
        ps = ("$n=0; Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -and $_.CommandLine.Contains('" + needle +
              "') } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue; $n++ }; $n")
        out = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True).stdout.strip()
        return int(out or 0)


def secret(name: str) -> str:
    """A secret from the environment or, on Windows, the user's registry environment. Never written to files."""
    val = os.environ.get(name)
    if not val and os.name == "nt":
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as h:
                val = winreg.QueryValueEx(h, name)[0]
        except OSError:
            val = None
    if not val:
        raise RuntimeError(f"secret {name} is not set")
    return val


def which_ok(name: str) -> bool:
    return shutil.which(name) is not None
