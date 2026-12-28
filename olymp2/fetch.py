"""Download the releases of the second olympiad into bin_cache of machine.yaml; every file is checked by SHA-256.

    python olymp2/fetch.py --variant ext            code-index-mcp, rlm-tools-bsl, mcp-1c, unica
    python olymp2/fetch.py --variant ext --list     only show the versions, no network

`python -m bench fetch` knows only servers/<id>/server.yaml; the versions here are in configs/server-versions.yaml.
bsl-analyzer and EDT-MCP are installed by hand, see README.md.
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_index as bi  # noqa: E402  (puts the root of the repository on the path)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--variant", choices=sorted(bi.VER_OF), required=True)
    ap.add_argument("--only", nargs="*", choices=sorted(bi.VER), default=None)
    ap.add_argument("--list", action="store_true")
    a = ap.parse_args()
    bi.overlay()
    from bench import env, fetch
    failed = False
    for sid, ver in bi.VER_OF[a.variant].items():
        if a.only and sid not in a.only:
            continue
        build = env.build_version(sid, ver)
        v = env.manifest("servers", sid)["versions"][build]
        if a.list:
            print(sid, ver, v.get("url") or v.get("git", {}).get("repo") or v.get("pypi") or "")
            continue
        try:
            print(sid, ver, fetch.fetch(sid, ver), "agent files ok" if fetch.fetch_agent(sid, ver) else "", flush=True)
        except Exception as e:  # noqa: BLE001 - try every server, then fail
            failed = True
            print(sid, ver, "FAILED", e, flush=True)
    sys.exit(failed)


if __name__ == "__main__":
    main()
