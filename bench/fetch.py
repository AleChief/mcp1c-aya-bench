"""Download pinned server releases into bin_cache and verify them.

A release is described in servers/<id>/server.yaml by `url` + `sha256` (the downloaded file) and `exe` (the program
inside it); an archive is unpacked into the release directory, and a mark written after the last file says it is
complete. PyPI releases (`pypi: name==version`) go into their own virtual environment from `requirements`, a file next
to the manifest that pins every package by version and sha256; the check there is the installed versions.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import urllib.request
import zipfile
from pathlib import Path

from . import env


class IntegrityError(RuntimeError):
    pass


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def release_dir(server_id: str, version: str) -> Path:
    return Path(env.machine()["bin_cache"]) / f"{server_id}-v{version}"


UNPACKED = ".unpacked"   # written after the last file of the archive: holds the archive's sha256


def _unpacks(v: dict) -> bool:
    return bool(v.get("exe")) and not v["url"].endswith(".exe")


def pins(server_id: str, v: dict) -> dict[str, str]:
    """Package -> version a PyPI release installs: every line of its requirements file, or the release itself."""
    if v.get("requirements"):
        text = (env.ROOT / "servers" / server_id / v["requirements"]).read_text(encoding="utf-8")
        return dict(re.findall(r"^([A-Za-z0-9][A-Za-z0-9_.-]*)==(\S+)", text, re.M))
    name, want = v["pypi"].split("==")
    return {name: want}


def _pins_wrong(server_id: str, v: dict, d: Path) -> list[str]:
    py = d / ".venv" / "Scripts" / "python.exe"
    if not py.exists():
        return ["no virtual environment"]
    want = pins(server_id, v)
    code = ("import importlib.metadata as m, json, sys\nout = {}\nfor n in json.load(sys.stdin):\n"
            "    try:\n        out[n] = m.version(n)\n    except m.PackageNotFoundError:\n        out[n] = None\n"
            "print(json.dumps(out))")
    r = subprocess.run([str(py), "-c", code], input=json.dumps(list(want)), capture_output=True, text=True)
    got = json.loads(r.stdout or "{}")
    return [f"{n} {got.get(n) or 'missing'} != {w}" for n, w in want.items() if got.get(n) != w]


def verify(server_id: str, version: str) -> None:
    """Raise IntegrityError unless the cached release matches the manifest."""
    version = env.build_version(server_id, version)
    v = env.manifest("servers", server_id)["versions"][version]
    d = release_dir(server_id, version)
    if v.get("url"):
        f = d / v["url"].rsplit("/", 1)[1]
        if not f.exists():
            raise IntegrityError(f"{server_id} {version}: {f.name} not downloaded (python -m bench fetch)")
        got = sha256(f)
        if got != v["sha256"]:
            raise IntegrityError(f"{server_id} {version}: sha256 {got} != {v['sha256']}")
        mark = d / UNPACKED
        if _unpacks(v) and not (mark.exists() and mark.read_text(encoding="utf-8").strip() == v["sha256"]):
            raise IntegrityError(f"{server_id} {version}: {f.name} not unpacked completely (python -m bench fetch)")
    elif v.get("git"):
        exe = d / v["exe"]
        if not exe.exists():
            raise IntegrityError(f"{server_id} {version}: not built (python -m bench fetch)")
        head = subprocess.run(["git", "-C", str(d / "src"), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
        if head != v["git"]["commit"]:
            raise IntegrityError(f"{server_id} {version}: source at {head or 'nothing'}, manifest {v['git']['commit']}")
        if v.get("sha256") and sha256(exe) != v["sha256"]:
            raise IntegrityError(f"{server_id} {version}: built file sha256 {sha256(exe)} != {v['sha256']}")
    elif v.get("pypi"):
        exe = d / v["exe"]
        if not exe.exists():
            raise IntegrityError(f"{server_id} {version}: not installed (python -m bench fetch)")
        wrong = _pins_wrong(server_id, v, d)
        if wrong:
            raise IntegrityError(f"{server_id} {version}: installed {', '.join(wrong[:5])} (python -m bench fetch)")


def _extract(archive: Path, dest: Path) -> None:
    if archive.suffix == ".zip":
        with zipfile.ZipFile(archive) as z:
            z.extractall(dest)
    elif archive.name.endswith((".tar.gz", ".tgz")):
        with tarfile.open(archive) as t:
            t.extractall(dest, filter="data")


def fetch(server_id: str, version: str) -> str:
    version = env.build_version(server_id, version)
    v = env.manifest("servers", server_id)["versions"][version]
    d = release_dir(server_id, version)
    d.mkdir(parents=True, exist_ok=True)
    if v.get("url"):
        f = d / v["url"].rsplit("/", 1)[1]
        if not f.exists():
            tmp = f.with_suffix(f.suffix + ".part")
            urllib.request.urlretrieve(v["url"], tmp)
            if sha256(tmp) != v["sha256"]:
                tmp.unlink()
                raise IntegrityError(f"{server_id} {version}: downloaded file does not match sha256")
            tmp.rename(f)
        if sha256(f) != v["sha256"]:
            raise IntegrityError(f"{server_id} {version}: {f.name} does not match sha256")
        mark = d / UNPACKED
        if _unpacks(v) and not (mark.exists() and mark.read_text(encoding="utf-8").strip() == v["sha256"]):
            mark.unlink(missing_ok=True)
            _extract(f, d)   # again in full after an interrupted unpacking
            mark.write_text(v["sha256"], encoding="utf-8")
        verify(server_id, version)
        return "ok"
    if v.get("git"):
        # an unreleased build of the default branch: exact commit, the project's own build command
        g, src = v["git"], d / "src"
        # files are checked out as stored: under core.autocrlf=true (Git for Windows) the checkout gets CRLF, and the
        # files a build embeds (feenlace: its 1C extension) then change the binary and its sha256
        if (src / ".git").exists() and subprocess.run(["git", "-C", str(src), "config", "--local", "core.autocrlf"],
                                                      capture_output=True, text=True).stdout.strip() != "false":
            env._rmtree(src)   # checked out by an older bench with the user's line endings
        if not (src / ".git").exists():
            subprocess.run(["git", "init", "-q", str(src)], check=True)
            subprocess.run(["git", "-C", str(src), "config", "core.autocrlf", "false"], check=True)
            subprocess.run(["git", "-C", str(src), "fetch", "-q", "--depth", "1", g["repo"], g["commit"]], check=True)
            subprocess.run(["git", "-C", str(src), "-c", "advice.detachedHead=false", "-c", "core.longpaths=true", "checkout", "-q", "FETCH_HEAD"], check=True)
        exe = d / v["exe"]
        # a build left from an earlier pin (other flags, same commit) is rebuilt, not reported as tampered
        if not exe.exists() or (v.get("sha256") and sha256(exe) != v["sha256"]):
            subprocess.run(g["build"], cwd=src, check=True, env={**os.environ, **(g.get("env") or {})})
        verify(server_id, version)
        return f"built {g['commit'][:8]}, sha256 {sha256(d / v['exe'])}"
    if v.get("pypi"):
        py = d / ".venv" / "Scripts" / "python.exe"
        if not (d / v["exe"]).exists() or _pins_wrong(server_id, v, d):   # also an interrupted install
            if not py.exists():
                subprocess.run([sys.executable, "-m", "venv", str(d / ".venv")], check=True)
            if v.get("requirements"):
                req = env.ROOT / "servers" / server_id / v["requirements"]
                subprocess.run([str(py), "-m", "pip", "install", "-q", "--require-hashes", "--no-deps", "-r", str(req)],
                               check=True)
            else:
                subprocess.run([str(py), "-m", "pip", "install", "-q", v["pypi"]], check=True)
        verify(server_id, version)
        return "ok"
    return "nothing to fetch"


def agent_dir(server_id: str, version: str) -> Path:
    return Path(env.machine()["bin_cache"]) / f"{server_id}-v{version}-agent"


def fetch_agent(server_id: str, version: str) -> Path | None:
    """Files a server's README asks to add to the agent (`agent.files` of a version): a file pinned by sha256, unpacked
    if `extract` names a directory, or a git repository at an exact commit. Idempotent; a mismatch raises."""
    spec = env.manifest("servers", server_id)["versions"][version].get("agent")
    if not spec:
        return None
    d = agent_dir(server_id, version)
    d.mkdir(parents=True, exist_ok=True)
    for f in spec.get("files", []):
        if f.get("git"):
            dest = d / f["dest"]
            if not (dest / ".git").exists():
                subprocess.run(["git", "init", "-q", str(dest)], check=True)
                subprocess.run(["git", "-C", str(dest), "fetch", "-q", "--depth", "1", f["git"], f["commit"]], check=True)
                subprocess.run(["git", "-C", str(dest), "-c", "advice.detachedHead=false", "-c", "core.longpaths=true", "checkout", "-q", "FETCH_HEAD"], check=True)
            head = subprocess.run(["git", "-C", str(dest), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
            if head != f["commit"]:
                raise IntegrityError(f"{server_id} {version}: {f['dest']} at {head or 'nothing'}, manifest {f['commit']}")
            continue
        p = d / (f.get("name") or f["url"].rsplit("/", 1)[1])
        if not p.exists():
            tmp = p.with_suffix(p.suffix + ".part")
            urllib.request.urlretrieve(f["url"], tmp)
            if sha256(tmp) != f["sha256"]:   # checked before the name is taken: a bad download is not kept
                tmp.unlink()
                raise IntegrityError(f"{server_id} {version}: downloaded {p.name} does not match sha256")
            tmp.rename(p)
        if sha256(p) != f["sha256"]:
            raise IntegrityError(f"{server_id} {version}: {p.name} does not match sha256")
        if f.get("extract") and not (d / f["extract"]).exists():
            _extract(p, d / f["extract"])
    return d


def fetch_all() -> None:
    for p in sorted((env.ROOT / "servers").glob("*/server.yaml")):
        sid = p.parent.name
        for version in env.manifest("servers", sid)["versions"]:
            try:
                print(f"{sid} {version}: {fetch(sid, version)}")
                if fetch_agent(sid, version):
                    print(f"{sid} {version}: agent files ok")
            except Exception as e:  # noqa: BLE001 - report every server, then fail
                print(f"{sid} {version}: FAILED {e}")


# --- skill sets --------------------------------------------------------------------------------

def skillset_dir(skillset_id: str) -> Path:
    return Path(env.machine()["bin_cache"]) / f"skills-{skillset_id}"


def fetch_skillset(skillset_id: str) -> Path:
    """Download the upstream files of a skill set at their pinned commits; every file is checked by sha256."""
    m = env.manifest("skillsets", skillset_id)
    d = skillset_dir(skillset_id)
    for up in m.get("upstream", []):
        for rel, digest in up["files"].items():
            f = d / rel
            if f.exists() and sha256(f) == digest:
                continue
            f.parent.mkdir(parents=True, exist_ok=True)
            url = f"https://raw.githubusercontent.com/{up['repo']}/{up['commit']}/{up['root']}/{rel}"
            tmp = f.with_suffix(f.suffix + ".part")
            urllib.request.urlretrieve(url, tmp)
            if sha256(tmp) != digest:
                tmp.unlink()
                raise IntegrityError(f"skillset {skillset_id}: {rel} does not match sha256")
            tmp.replace(f)
    return d


def install_skillset(skillset_id: str, ws: Path) -> list[str]:
    """Put the skill set into <ws>/.claude/skills (replacing what was there); return the skill names."""
    m = env.manifest("skillsets", skillset_id)
    src = fetch_skillset(skillset_id)
    dest = ws / ".claude" / "skills"
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    for up in m.get("upstream", []):
        for rel in up["files"]:
            (dest / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src / rel, dest / rel)
    for name in m.get("local", []):
        shutil.copytree(env.ROOT / "skills" / name, dest / name)
    return sorted(p.name for p in dest.iterdir())

