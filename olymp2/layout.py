"""Where the main configuration and the extension lie in the workspace of each MCP, and which of them an answer names.

A question gives paths from the root of the main configuration (CommonModules/X/Ext/Module.bsl); vars.origin == "ext" says
that the file is the extension's. The extension is on only when ctx["ext_name"] is set: without it every function here is
an identity and the answers keep their old plain shape.
"""
import re
from pathlib import Path
import scoring as w

# folders above the dump itself: base/, cf/, src/cf/, extensions/<Name>/, cfe/<Name>/, ../cfe/<Name>/ ...
_TOP = re.compile(r"^(?:\.\./|\./)*(?:src/)?(?:(?P<main>base|cf)|(?P<ext>extensions|cfe)/[^/]+)/(?=\S)", re.I)


def ext_name(ctx):
    return (ctx or {}).get("ext_name") or None


def is_ext(v):
    """the question asks about a file of the extension"""
    return (v or {}).get("origin") == "ext"


def both_parts(v):
    """the question asks about the file of this path in both parts together"""
    return (v or {}).get("part") == "both"


def scope_origins(v, ctx):
    """the parts a search scope covers. A scope (a folder or a file) is a path of the dump, and the same path may lie in both
    parts, so both are searched unless the question names one"""
    if not ext_name(ctx) or (v or {}).get("part") == "main":
        return ["main"]
    return ["ext"] if is_ext(v) else ["main", "ext"]


def in_both(v, ctx):
    """the question is about the module as both parts make it (vars.part == "both"), not about one file"""
    return (v or {}).get("part") == "both" and bool(ext_name(ctx))


def main_dir(ctx, *names):
    """'base/' when the workspace keeps the main dump in that folder, '' when the dump is the workspace itself"""
    ws = (ctx or {}).get("ws")
    if ws and not (Path(ws) / "Configuration.xml").is_file():
        for n in names:
            if (Path(ws) / n).is_dir():
                return n + "/"
    return ""


def rel(raw, ctx):
    """path as the MCP gives it -> dump-relative path"""
    p = str(raw).replace("\\", "/")
    ws = (ctx or {}).get("ws")
    if ws:
        b = str(ws).replace("\\", "/").rstrip("/") + "/"
        if p.lower().startswith(b.lower()):
            p = p[len(b):]
    m = _TOP.match(p)
    return w.rel_path(p[m.end():] if m else p, ws)


def origin(raw, ctx):
    """'ext' | 'main' by the folder the path leads through; None when the extension is off or the path is not of the dump"""
    if not ext_name(ctx) or not raw:
        return None
    p = str(raw).replace("\\", "/")
    ws = (ctx or {}).get("ws")
    if ws:
        b = str(ws).replace("\\", "/").rstrip("/") + "/"
        if p.lower().startswith(b.lower()):
            p = p[len(b):]
    m = _TOP.match(p)
    if (m and m.group("ext")) or w.path_origin(p) == "ext":
        return "ext"
    q = p[m.end():] if m else p
    return "main" if re.match(r"(?:%s|Ext)/|Configuration\.xml$" % "|".join(w.DIR_KIND), q) else None


def same_file(raw, path, v, ctx):
    """is it the file the question names: the same relative path and, with an extension, the same part"""
    return rel(raw, ctx) == path and (not ext_name(ctx) or (origin(raw, ctx) == "ext") == is_ext(v))


def files(items, ctx):
    """answer items with a RAW path (the item itself or its first field) -> the canonical answer: relative paths, repeats
    dropped, and with an extension {"items", "origins"}. The same path in both parts stays as two items."""
    out, seen = [], set()
    for x in items:
        raw = x[0] if isinstance(x, (list, tuple)) else x
        r, o = rel(raw, ctx), origin(raw, ctx)
        y = [r, *x[1:]] if isinstance(x, (list, tuple)) else r
        k = (json_key(y), o)
        if k not in seen:
            seen.add(k)
            out.append((y, o))
    return pack([y for y, _ in out], [o for _, o in out], ctx)


def json_key(y):
    return tuple(y) if isinstance(y, list) else y


def pack(items, origins, ctx):
    """origins: one per item, or one value for all"""
    if not ext_name(ctx) or (isinstance(items, dict) and items.get("not_found")) or items is None:
        return items
    if isinstance(items, list) and not isinstance(origins, list):
        origins = [origins] * len(items)
    return {"items": items, "origins": origins}


def told(ans, o, ctx):
    """the whole answer comes from one part, and the MCP said which (o may be None: not said)"""
    return ans if isinstance(ans, dict) and "origins" in ans else pack(ans, o, ctx)


def merge(parts, ctx, paths=False):
    """[(answer of a part, origin), ...] in the order asked (main first) -> one answer. A name found in both parts is one
    item of the first part: an adopted object is one object. Not found only when no part has it. paths: the items are
    files, so the same path in both parts is two items"""
    got = [(a, o) for a, o in parts if a is not None and not (isinstance(a, dict) and a.get("not_found"))]
    if not got:
        return {"not_found": True} if any(a is not None for a, _ in parts) else None
    if not all(isinstance(w.unwrap(a)[0], list) for a, _ in got):
        return told(got[0][0], got[0][1], ctx)
    items, origins, seen = [], [], set()
    for a, o in got:
        xs, os_ = w.unwrap(a)
        os_ = os_ if isinstance(os_, list) else [os_ or o] * len(xs)
        for x, xo in zip(xs, os_):
            # a file item is two items when both parts have it, a name is one
            k = (json_key(x), xo) if paths or isinstance(x, list) else str(x).casefold()
            if k not in seen:
                seen.add(k); items.append(x); origins.append(xo)
    return pack(items, origins, ctx)


_RU = {}


def russian(ctx, *names):
    """is the code of this configuration Russian: ScriptVariant of the main Configuration.xml, which a user knows. English
    dumps keep the calls they always had. None when the file is not there: the caller decides by the name asked"""
    ws = (ctx or {}).get("ws")
    if not ws:
        return None
    if ws not in _RU:
        f = Path(ws) / main_dir(ctx, "base", "cf", "src/cf") / "Configuration.xml"
        m = re.search(r"<ScriptVariant>(\w+)<", f.read_text(encoding="utf-8-sig", errors="replace")) if f.is_file() else None
        _RU[ws] = m.group(1) == "Russian" if m else None
    return _RU[ws]
