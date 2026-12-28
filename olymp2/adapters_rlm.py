"""rlm-tools-bsl adapters for the second olympiad.

Every variant is one or more rlm_execute calls in the question's session. The Python sent to the sandbox computes the
answer with rlm's helpers and prints it as one compact JSON value; a reply longer than CHUNK characters is fetched in
further rlm_execute calls of the same session (rlm cuts stdout at ~15 000 characters), so no answer is lost to the cut.
Filtering in the sandbox (exact name among substring hits, the asked form among all forms, .bsl among grep hits) is
what rlm's own help prescribes ("отбирай поля вывода в Python"); notes name every such step.

Workarounds:
  * where the truth for a misspelt name is [] (a prefix, an attribute, a method, a text: not an object),
    rlm's explicit "no such ..." is answered as [] (empty_nf).

Extension (ctx["ext_name"]). A session on the main configuration sees the modules of the extension next to it (paths
../cfe/<Name>/...) in the searches of methods, objects, regions, text and callers, but its object helpers, read_file, grep and
glob_files stay in the main root (docs/HELPERS.md, the coverage map). For those the same code is run once more in a session on
the extension's folder: ctx["rlm_session_ext"] when the launcher has opened one, else opened and closed here (2 calls more).

Completeness. What rlm says about its own answer (truncated, partial, has_more, ...) stays in the value a body returns, gap_of()
reads it, and V() puts it beside the answer as "partial": "reason" (the contract at the top of scoring.py).
"""
import json, re, textwrap
from pathlib import Path
import scoring as w
import layout as lay

CHUNK = 12000
BIG = 100000
NF_RX = re.compile(r"не найден|нет —|нет -|не существует|not found|does not exist|no such|объекта .{1,200} нет|"
                   r"с именем .{1,200} нет|нет ни в", re.I | re.S)

WRAP = """import json, re
{pre}def _q():
{body}
try:
    _r = _q()
    if isinstance(_r, dict) and _r.get('error') and not _r.get('_keep_error'):
        _s = json.dumps({{'err': str(_r.get('error')), 'hint': str(_r.get('hint') or '')[:300]}}, ensure_ascii=False)
    else:
        _s = json.dumps({{'r': _r}}, ensure_ascii=False, default=str, separators=(',', ':'))
except Exception as _e:
    _s = json.dumps({{'err': type(_e).__name__ + ': ' + str(_e)}}, ensure_ascii=False)
print('@@LEN', len(_s))
print(_s[:{chunk}])
"""


# O7.1, O7.3: rows that rlm gives with edge_exact: false ("matched by the name only, compare the receiver") -
#   all    they are a part of the answer, no mark; O7.1 reads the line of each and keeps those written Module.Method, see WRITTEN
#   exact  they are left out, and the answer is marked as incomplete when there were any
CALLER_ROWS = "all"


class RlmError(RuntimeError):
    pass


def _stdout(text):
    d = w.jparse(text)
    if isinstance(d, dict) and "stdout" in d:
        if d.get("error") and "@@LEN" not in (d.get("stdout") or ""):
            raise RlmError(str(d["error"])[-600:])
        return d.get("stdout") or ""
    return text or ""


def rx(call, ctx, body, pre="", told=None):
    """run body (python returning a JSON-able value) in the session; -> ('r', value) or ('err', message)
    pre: code before it; what it prints as '@@MAIN 0|1' goes to told["main"]"""
    code = WRAP.format(body=textwrap.indent(textwrap.dedent(body).strip("\n"), "    "), chunk=CHUNK, pre=pre)
    ok, text, _ = call("rlm_execute", {"session_id": ctx["rlm_session"], "code": code})
    out = _stdout(text)
    m = re.search(r"@@LEN (\d+)\r?\n", out)
    if not m:
        raise RlmError("no answer marker: " + out[-600:])
    if told is not None:
        told["main"] = "@@MAIN 1" in out[: m.start()]
    n = int(m.group(1)); s = out[m.end():].rstrip("\r\n")[:n]
    while len(s) < n:   # the rest of a long answer, CHUNK characters per call
        ok, text, _ = call("rlm_execute", {"session_id": ctx["rlm_session"], "code": f"print(_s[{len(s)}:{len(s) + CHUNK}])"})
        part = _stdout(text).rstrip("\r\n")
        if not part:
            raise RlmError(f"answer cut at {len(s)} of {n}")
        s += part
    d = json.loads(s)
    return ("err", d["err"]) if "err" in d else ("r", d["r"])


def is_nf(msg):
    return bool(NF_RX.search(msg or ""))


def gap_of(r):
    """why the value of a body is incomplete by the word of rlm, else None. A found path is an answer whatever was not looked at"""
    if not isinstance(r, dict) or r.get("found"):
        return None
    if r.get("partial"):
        return "partial: true" + (f": {r['hint']}" if r.get("hint") else "")
    if r.get("truncated"):
        return "truncated: true" + (f", просмотрены первые {r['scan_cap']} файлов" if r.get("scan_cap") else
                                    f", всего {r['total']}" if r.get("total") else "")
    if r.get("has_more"):
        return "has_more: true"
    if (r.get("scanned") or 0) < (r.get("cand") or 0):
        return f"просмотрено файлов {r.get('scanned') or 0} из {r['cand']}"
    if (r.get("meta") or {}).get("budget_exceeded"):
        return "budget_exceeded: true" + (f": {r['hint']}" if r.get("hint") else "")
    if r.get("layer") in ("partial", "not_applied"):
        return f"extension_layer: {r['layer']}"
    by_name = sum(x[2] is False for x in r.get("callers") or [])
    if by_name and CALLER_ROWS == "exact":
        return f"edge_exact: false, совпало только имя, строк: {by_name}"
    return None


def ext_dir(ctx):
    """the folder of the extension: next to the main dump (cf + cfe/<Name>)"""
    ws, n = Path(ctx.get("ws") or "."), lay.ext_name(ctx)
    ds = [ws / "cfe" / n, ws.parent / "cfe" / n, ws / "src" / "cfe" / n, ws / "extensions" / n]
    return next((d for d in ds if d.is_dir()), ds[0])


def in_ext(call, ctx, fn):
    """fn(ctx of a session on the extension's folder)"""
    if ctx.get("rlm_session_ext"):
        return fn({**ctx, "rlm_session": ctx["rlm_session_ext"]})
    ok, text, _ = call("rlm_start", {"path": str(ext_dir(ctx)), "query": f"расширение {lay.ext_name(ctx)}",
                                       "execution_timeout_seconds": 300})   # the schema allows 1..300, 45 by default
    sid = (w.jparse(text) or {}).get("session_id") if isinstance(w.jparse(text), dict) else None
    if not sid:
        raise RlmError("no session on the extension: " + (text or "")[-400:])
    try:
        return fn({**ctx, "rlm_session": sid})
    finally:
        call("rlm_end", {"session_id": sid})


def owned(pairs, ctx):
    """[[name, 'main' | 'extension:<Name>' | path of the row], ...] -> names; an adopted object is one item of main"""
    def o(x):
        return "ext" if str(x).startswith("extension:") else "main" if x == "main" else lay.origin(x, ctx)
    got = {}
    for x, y in sorted(((x, o(y)) for x, y in pairs), key=lambda z: z[1] != "main"):
        got.setdefault(str(x).casefold(), (x, y))
    return lay.pack([x for x, _ in got.values()], [y for _, y in got.values()], ctx)


def V(body_fn, norm, empty_nf=False, how="obj", desc=None, first=False, paths=False):
    """variant runner: body_fn(v) -> python body; norm(value, v) -> canonical answer
    how    what a session on the main configuration covers, matters only with an extension (body_fn then gets v["_ext"]):
           files  both parts, the answer carries paths;  owned  both parts, the answer is [[name, owner or path], ...]
           plain  both parts, a number or a yes/no: nothing to tell the source of
           main   the main configuration only, and rlm offers no other way
           path   the question names a module: read_procedure, get_module_outline, extract_* open it in either part by the path
                  find_module gives (../cfe/<Name>/...)
           file   the question names a file and read_file does not leave the main root: one part, by v["origin"]
           obj    the main configuration only: the extension is asked in a session of its own
    desc   (obj) v -> the object's descriptor: helpers of the main session that also open an object of the extension only
    first  (obj) one value of one object: the extension is asked only when the main configuration has no answer
    paths  (obj) the items are file paths
    What rlm says about the completeness of any reply of the question marks the whole answer."""
    def run(call, v, ctx):
        gaps = []
        a = answer(lambda *args: one(gaps, *args), call, v, ctx)
        return w.with_partial(a, gaps[0] if gaps else None)

    def one(gaps, call, v, ctx, pre="", told=None):
        kind, val = rx(call, ctx, body_fn(v), pre, told)
        if kind == "err":
            if is_nf(val):
                return [] if empty_nf else {"not_found": True}
            raise RlmError(val)
        if isinstance(val, dict) and val.get("_nf"):
            return [] if empty_nf else {"not_found": True}
        gaps += filter(None, [gap_of(val)])
        return norm(val, v)

    def answer(one, call, v, ctx):
        e = lay.ext_name(ctx)
        if not e:
            return one(call, v, ctx)
        v = {**v, "_ext": e}
        if how in ("files", "owned", "plain", "main"):
            a = one(call, v, ctx)
            if not isinstance(a, list):
                return a
            return lay.files(a, ctx) if how == "files" else owned(a, ctx) if how == "owned" else lay.pack(a, "main", ctx)
        if how == "path":
            at = lambda o: one(call, {**v, "path": f"../cfe/{e}/{v['path']}"} if o == "ext" else v, ctx)
            if lay.both_parts(v):
                return lay.merge([(at("main"), "main"), (at("ext"), "ext")], ctx)
            o = "ext" if lay.is_ext(v) else "main"
            return lay.told(at(o), o, ctx)
        if how == "file" or lay.is_ext(v):
            if not lay.is_ext(v):
                return lay.told(one(call, v, ctx), "main", ctx)
            return lay.told(in_ext(call, ctx, lambda c: one(call, v, c)), "ext", ctx)
        told = {"main": True}
        pre = f"print('@@MAIN', int(any(f.endswith('.xml') and not f.startswith('[') for f in glob_files({desc(v)!r}))))\n" if desc else ""
        a = one(call, v, ctx, pre, told if desc else None)
        o = "main" if told["main"] else "ext"
        if v.get("scope_glob") and lay.scope_origins(v, ctx) == ["main"]:
            return lay.told(a, o, ctx)
        if first and a and not (isinstance(a, dict) and a.get("not_found")):
            return lay.told(a, o, ctx)
        return lay.merge([(a, o), (in_ext(call, ctx, lambda c: one(call, v, c)), "ext")], ctx, paths)
    return run


def descriptor(v):
    """'Catalog.X' of the question -> Catalogs/X.xml"""
    k, n = (v["kind"], v["name"]) if "kind" in v and "name" in v else split_ref(v["object"])
    return f"{DIR.get(k, k)}/{n}.xml"


# the path of a row without the folder above the dump, for filters inside the sandbox
REL = r"re.sub(r'^(?:\.\./)*(?:cfe/[^/]+/|cf/)', '', x['file'])"


def var(mode, run, note=None):
    d = {"mode": mode, "tool": "rlm_execute", "run": run}
    if note:
        d["note"] = note
    return d


ident = lambda r, v: r
n_items = lambda r, v: r["items"]
DIR = w.KIND_DIR


def split_ref(ref):
    k, _, n = ref.partition(".")
    return k, n


def kind_of_category(cat):
    return w.DIR_KIND.get(cat, cat)


# primitive type names: rlm speaks platform names, the truth XML names (xs:decimal etc.)
TYPE_MAP = {"number": "decimal", "string": "string", "boolean": "boolean", "datetime": "dateTime", "date": "dateTime",
            "uuid": "UUID", "valuestorage": "ValueStorage"}


def canon_type(t):
    t = re.sub(r"^(?:cfg|xs|v8):", "", str(t))
    return TYPE_MAP.get(t.casefold(), t)


# ---------------------------------------------------------------- r1
def b_kind_count(v):
    d = DIR.get(v["kind"], v["kind"] + "s")
    return f"""
    fs = [f for f in glob_files({d + '/*.xml'!r}) if not str(f).startswith('[hint')]
    return len([f for f in fs if f.endswith('.xml') and not f.startswith('[')])
    """


def run_kind_count(call, v, ctx):
    """glob_files sees the main configuration only; the extension's folder also holds adopted objects, already counted in main"""
    if not lay.ext_name(ctx):
        return V(b_kind_count, ident)(call, v, ctx)
    d = DIR.get(v["kind"], v["kind"] + "s")
    names = lambda c: rx(call, c, f"return [f for f in glob_files({d + '/*.xml'!r}) if f.endswith('.xml') and not f.startswith('[')]")[1]
    own = in_ext(call, ctx, names)
    kind, val = rx(call, ctx, f"""
    fs = {{f.casefold() for f in glob_files({d + '/*.xml'!r}) if f.endswith('.xml') and not f.startswith('[')}}
    return len(fs | {{f.casefold() for f in {own!r}}})
    """)
    if kind == "err":
        raise RlmError(val)
    return val


def b_prefix_glob(v):
    d = DIR.get(v["kind"], v["kind"] + "s")
    return f"""
    fs = [f for f in glob_files({d + '/' + v['prefix'] + '*.xml'!r}) if not str(f).startswith('[hint')]
    return [f.rsplit('/', 1)[-1][:-4] for f in fs if f.endswith('.xml') and not f.startswith('[')]
    """


def b_prefix_module(v):
    d = DIR.get(v["kind"], v["kind"] + "s")
    return f"""
    ms = find_module({v['prefix']!r}, category={d!r}, limit={BIG})
    return sorted({{{"(m['object_name'], m['path'])" if v.get("_ext") else "m['object_name']"} for m in ms if (m.get('object_name') or '').startswith({v['prefix']!r})}})
    """


def b_subsystem_content(v):
    parts = v["subsystem"].split("/")
    f = "Subsystems/" + "/Subsystems/".join(parts) + ".xml"
    return f"""
    r = analyze_subsystem({parts[-1]!r}, limit=1000)
    if r.get('error'):
        return r
    rows = [s for s in r.get('subsystems') or [] if s.get('file') == {f!r}]
    if not rows:
        return {{'_nf': True}} if not r.get('subsystems_found') else {{'rows': [s.get('file') for s in r['subsystems']]}}
    s = rows[0]
    out = {{'content': s.get('raw_content') or [], 'truncated': bool(s.get('content_truncated'))}}
    if s.get('content_truncated'):   # rlm's hint: the full content of a truncated row is read from the XML by file
        t = read_file(s['file'])
        m = re.search(r'<Content>(.*?)</Content>', t, re.S)
        out = {{'content': re.findall(r'<xr:Item[^>]*>([^<]+)</xr:Item>', m.group(1)) if m else [], 'truncated': not m}}
    return out
    """


def n_subsystem_content(r, v):
    if "content" not in r:
        return None
    return [x for x in r["content"] if not str(x).startswith("Subsystem.")]


def b_object_subsystems(v):
    return f"""
    r = analyze_subsystem({v['object']!r}, limit=1000)
    if r.get('error'):   # said also of an object that is in no subsystem: its descriptor tells the two apart
        return {{'items': []}} if 'не найден' in r['error'] and [f for f in glob_files({descriptor(v)!r}) if f.endswith('.xml') and not f.startswith('[')] else r
    out = []
    for s in r.get('subsystems') or []:
        if s.get('match') == 'content' and {v['object']!r} in (s.get('matched_refs') or []):
            out.append(s['file'])
    # matched_refs shows only the visible part of a cut content
    cut = [s for s in r.get('subsystems') or [] if s.get('match') == 'content' and s.get('content_truncated') and s['file'] not in out]
    return {{'items': out, 'truncated': bool(cut) or (r.get('subsystems_found') or 0) > len(r.get('subsystems') or []), 'total': r.get('subsystems_found')}}
    """


def n_object_subsystems(r, v):
    out = []
    for f in r["items"]:
        p = f[len("Subsystems/"):] if f.startswith("Subsystems/") else f
        out.append(p[:-4].replace("/Subsystems/", "/") if p.endswith(".xml") else p)
    return out


# ---------------------------------------------------------------- r2
def b_members(v):
    return f"""
    r = get_object_full_structure({v['kind'] + '.' + v['name']!r})
    if r.get('error'):
        return r
    return [a['name'] for sec in ('attributes', 'tabular_sections', 'dimensions', 'resources') for a in r.get(sec) or []]
    """


def b_members_profile(v):
    return f"""
    r = get_object_profile({v['kind'] + '.' + v['name']!r}, sections=['structure'], limit=1000)
    if r.get('error'):
        return r
    s = r['sections']['structure']
    return {{'items': [i.get('name') for i in s.get('items') or []], 'has_more': s.get('has_more'), 'summary': s.get('summary')}}
    """


def b_attr_type(v):
    k, n = split_ref(v["object"])
    return f"""
    rows = find_attributes(name={v['attribute']!r}, object_name={n!r}, category={DIR.get(k, k)!r})
    # the search is by a part of the name or of the synonym
    rows = [r for r in rows if (r.get('attr_name') or '').casefold() == {v['attribute'].casefold()!r}]
    if not rows:
        return {{'_nf': True}}     # a missing object raises, so an empty list means: the object has no such attribute
    return [t for r in rows if not r.get('ts_name') for t in (r.get('attr_type') or [])]
    """


def b_attr_where(v, kind=""):
    return f"""
    rows = find_attributes(name={v['attribute']!r}, kind={kind!r}, limit={BIG})
    return sorted({{{"(r['category'] + '.' + r['object_name'], r['owner'])" if v.get("_ext") else "r['category'] + '.' + r['object_name']"} for r in rows if r.get('attr_kind') != 'ts_attribute' and not r.get('ts_name') and (r.get('attr_name') or '').casefold() == {v['attribute'].casefold()!r}}})
    """


def run_attr_where(call, v, ctx):
    """the main session knows the attributes of the extension's own objects, but not those it adds to an adopted object: with an
    extension its own session is asked too, as in O2.2"""
    if not lay.ext_name(ctx):
        return V(b_attr_where, n_cat_names, True)(call, v, ctx)

    def rows(c):
        kind, val = rx(call, c, b_attr_where({**v, "_ext": lay.ext_name(ctx)}))
        if kind == "err" and not is_nf(val):
            raise RlmError(val)
        return [] if kind == "err" else n_cat_names(val, v)
    return owned(rows(ctx) + in_ext(call, ctx, rows), ctx)


def n_cat_names(r, v):
    out = []
    for x in r:
        x, *owner = x if isinstance(x, (list, tuple)) else (x,)
        c, _, n = x.partition(".")
        out.append([f"{kind_of_category(c)}.{n}", *owner] if owner else f"{kind_of_category(c)}.{n}")
    return out


def b_enum_values(v):
    return f"""
    r = find_enum_values({v['name']!r})
    if r.get('error'):
        return r
    return [x['name'] for x in r.get('values') or []]
    """


def b_predefined(v):
    k, n = split_ref(v["object"])
    return f"""
    rows = find_predefined(object_name={n!r}, limit={BIG})
    return [r['item_name'] for r in rows if r.get('category') == {DIR.get(k, k)!r}]
    """


def b_predefined_xml(v):
    k, n = split_ref(v["object"])
    path = f"{DIR.get(k, k)}/{n}/Ext/Predefined.xml"
    return f"""
    if not [f for f in glob_files({path!r}) if not str(f).startswith('[')]:     # no such file: no predefined items, or no such object
        return {{'items': []}} if [f for f in glob_files({descriptor(v)!r}) if not str(f).startswith('[')] else {{'_nf': True}}
    t = read_file({path!r})
    return {{'items': re.findall(r'<Name>([^<]+)</Name>', t), 'truncated': '</PredefinedData>' not in t}}
    """


def b_object_forms(v):
    return f"""
    r = get_object_full_structure({v['object']!r})
    if r.get('error'):
        return r
    return [f if isinstance(f, str) else f.get('name') for f in r.get('forms') or []]
    """


def b_object_property_xml(v):
    k, n = split_ref(v["object"])
    key = re.sub(r"(?<!^)(?=[A-Z])", "_", v["property"]).lower()
    return f"""
    r = parse_object_xml({DIR.get(k, k) + '/' + n!r})
    val = r.get({v['property']!r}, r.get({key!r}))
    return [] if val is None else [val]
    """


def b_object_property_grep(v):
    k, n = split_ref(v["object"])
    p = v["property"]
    return f"""
    path = {DIR.get(k, k) + '/' + n + '.xml'!r}
    rows = grep({'<' + p + '>'!r}, path)
    if not rows and not [f for f in glob_files(path) if not str(f).startswith('[hint')]:
        return {{'_nf': True}}
    return [re.sub(r'</?{p}>', '', x['text']).strip() for x in rows[:1]]
    """


def b_defined_type(v):
    return f"""
    r = find_defined_types({v['name']!r})
    if r.get('error'):
        return r
    return {{'items': r.get('types') or [], 'partial': r.get('partial')}}
    """


def b_defined_type_grep(v):
    return f"""
    path = {'DefinedTypes/' + v['name'] + '.xml'!r}
    rows = grep(r'<v8:Type[^>]*>', path)
    if not rows and not [f for f in glob_files(path) if not str(f).startswith('[hint')]:
        return {{'_nf': True}}
    return [re.sub(r'<[^>]+>', '', x['text']).strip() for x in rows]
    """


def b_based_on(v):
    return f"""
    r = find_based_on_documents({v['document']!r})
    if r.get('error'):
        return r
    return [x.get('type') or x.get('ref') or x.get('document') for x in r.get('can_be_created_from') or []]
    """


def b_based_on_xml(v):
    return f"""
    path = {'Documents/' + v['document'] + '.xml'!r}
    if not [f for f in glob_files(path) if not str(f).startswith('[hint')]:
        return {{'_nf': True}}
    m = re.search(r'<BasedOn>(.*?)</BasedOn>', read_file(path), re.S)
    return re.findall(r'<xr:Item[^>]*>([^<]+)<', m.group(1)) if m else []
    """


# ---------------------------------------------------------------- r3
def lit(p):
    """the truth is a case-insensitive literal; safe_grep always compiles a regex"""
    return "(?i)" + re.escape(p)


def b_grep_all(pattern):
    return f"""
    r = safe_grep({pattern!r}, max_files={BIG})
    return {{'hits': [[x['file'], x['line']] for x in r['results']], 'cand': r.get('candidates_total'), 'scanned': r.get('scanned_files')}}
    """


n_hits = lambda r, v: r["hits"]


def scope_filter(v, pref):
    """the rows of the scope, a file or a folder: with an extension its files come as ../cfe/<Name>/..."""
    if not v.get("_ext"):
        return f"x['file'].startswith({pref!r})"
    if lay.is_ext(v):
        return f"x['file'].startswith('../') and {REL}.startswith({pref!r})"
    return f"{REL}.startswith({pref!r})" + (" and not x['file'].startswith('../')" if v.get("part") == "main" else "")


def b_scoped_hint(v):
    k, n = split_ref(v["scope_object"])
    pref = v["scope_glob"].rstrip("*")
    return f"""
    r = safe_grep({lit(v['pattern'])!r}, {n!r}, max_files={BIG})
    return {{'hits': [[x['file'], x['line']] for x in r['results'] if {scope_filter(v, pref)}], 'cand': r.get('candidates_total'), 'scanned': r.get('scanned_files')}}
    """


def b_scoped_grep(v):
    path = v["scope_glob"].rstrip("*").rstrip("/")
    return f"""
    rows = grep({lit(v['pattern'])!r}, {path!r})
    return [[x['file'], x['line']] for x in rows if x['file'].endswith('.bsl')]
    """


def b_text_count(v):
    return f"""
    r = count_matches({v['pattern']!r}, file_types='bsl')
    return {{'files': r.get('files_matched'), 'occurrences': r.get('occurrences'), 'truncated': r.get('truncated'), 'scan_cap': (r.get('_meta') or {{}}).get('scan_cap')}}
    """


def b_xml_text(v):
    return f"""
    r = count_matches({v['pattern']!r}, file_types='xml', group_by='file', top={BIG})
    return {{'files': [x['file'] for x in r.get('top') or []], 'n': r.get('files_matched'), 'truncated': r.get('truncated'), 'scan_cap': (r.get('_meta') or {{}}).get('scan_cap')}}
    """


def n_xml_text(r, v):
    return [f for f in r["files"] if not f.endswith("ConfigDumpInfo.xml")]


# ---------------------------------------------------------------- r4
CAMEL_RX = r"[A-Z]+(?=[A-Z][a-z]|\d|\b)|[A-Z]?[a-z]+|\d+|[А-ЯЁ]?[а-яё]+"      # as the ground truth
CAMEL_RU = r"[A-Z]+(?=[А-ЯЁа-яё])|[А-ЯЁ]+(?=[А-ЯЁ][а-яё]|[A-Za-z\d_]|\b)"     # as scoring.camel_ru: СуммаНДС, XMLСтроку
# the filter by handler module is ours, so an empty result needs a check that the module exists at all
MODULE_CHECK = """if not rows and not [m for m in find_module({m!r}, category='CommonModules', limit=20) if m.get('object_name') == {m!r}]:
        return {{'_nf': True}}"""


def b_proc_words(v):
    words = [x.lower() for x in v["words"]]
    q = max(v["words"], key=len)
    # whole CamelCase words, as the ground truth: "action" is not a word of InterACTIONs
    return f"""
    rows = search_methods({q!r}, limit={BIG})
    ws = {words!r}
    rx = {CAMEL_RX!r}
    ru = {CAMEL_RU!r}
    return [[r['module_path'], r['name']] for r in rows if set(ws) <= {{x.lower() for x in re.findall(rx, r['name']) + re.findall(ru, r['name'])}}]
    """


def b_object_by_name(v):
    kinds = [DIR.get(k, k) for k in v.get("kinds") or []]
    return f"""
    rows = search_objects({v['query']!r}, limit={BIG})
    ks = {kinds!r}
    return [{"[r['category'] + '.' + r['object_name'], r['owner']]" if v.get("_ext") else "r['category'] + '.' + r['object_name']"} for r in rows if not ks or r.get('category') in ks]
    """


def b_regions(v):
    return f"""
    rows = search_regions({v['region']!r}, limit={BIG})
    return sorted({{r['module_path'] for r in rows if r.get('name') == {v['region']!r}}})
    """


def b_semantic(v):
    return f"""
    rows = search({v['query']!r}, limit=10)
    return [[r.get('path'), r.get('text')] for r in rows]
    """


# ---------------------------------------------------------------- r5
def b_definition(v):
    return f"""
    r = find_definition({v['name']!r}, limit=5000)
    if r.get('error'):
        return r
    return {{'items': [d['file'] for d in r.get('definitions') or []], 'truncated': r.get('truncated'), 'partial': r.get('partial'), 'total': r.get('total')}}
    """


def b_exports(v):
    return f"""
    path = {'CommonModules/' + v['module'] + '/Ext/Module.bsl'!r}
    if not [f for f in glob_files(path) if not str(f).startswith('[hint')]:
        return {{'_nf': True}}
    return [e['name'] for e in find_exports(path) if e.get('is_export')]
    """


FLAGS = [("global", "Global"), ("server", "Server"), ("server_call", "ServerCall"), ("privileged", "Privileged"),
         ("external_connection", "ExternalConnection"), ("client_managed", "ClientManagedApplication"),
         ("client_ordinary", "ClientOrdinaryApplication")]


def b_module_flags(v):
    return f"""
    r = find_common_modules({v['module']!r})
    return [m for m in r.get('modules') or [] if m.get('module_name') == {v['module']!r}] or {{'_nf': True}}
    """


def n_module_flags(r, v):
    if not r:
        return []
    m = r[0]
    out = [name for key, name in FLAGS if m.get(key)]
    if m.get("return_values_reuse") and m["return_values_reuse"] != "DontUse":
        out.append(f"ReturnValuesReuse={m['return_values_reuse']}")
    return out


# ---------------------------------------------------------------- r6
def there(path):
    """sandbox expression: does the module exist? glob_files stays in the main root, find_module knows the extension's"""
    if path.startswith("../"):
        return f"[m for m in find_module({path.split('/')[4]!r}, limit=50) if m.get('path') == {path!r}]"
    return f"[f for f in glob_files({path!r}) if not str(f).startswith('[hint')]"


def b_method_body(v):
    return f"""
    t = read_procedure({v['path']!r}, {v['method']!r})
    if not t:
        return {{'_nf': True}} if not {there(v['path'])} else None
    return t
    """


def n_method_body(t, v):
    if not t:
        return {"not_found": True}
    nums, lines = [], []
    for ln in str(t).split("\n"):
        m = re.match(r"\s*(\d+) \| ?(.*)$", ln)
        if m:
            nums.append(int(m.group(1))); lines.append(m.group(2))
    if not nums:
        return {"text": t}
    return {"start": nums[0], "end": nums[-1], "text": "\n".join(lines)}


def b_outline(v):
    return f"""
    r = get_module_outline({v['path']!r})
    if r.get('error'):
        return r
    if 'не найден' in ((r.get('_meta') or {{}}).get('fallback_reason') or ''):   # a missing file: totals 0, the reason in _meta
        return {{'_nf': True}}
    out = []
    def walk(nodes):
        for n in nodes or []:
            out.extend(m['name'] for m in n.get('methods') or [])
            walk(n.get('children'))
    walk(r.get('outline'))
    out.extend(m['name'] for m in r.get('orphan_methods') or [])
    return out
    """


def b_extract(v):
    return f"""
    if not {there(v['path'])}:
        return {{'_nf': True}}
    return [p['name'] for p in extract_procedures({v['path']!r})]
    """


def b_read_range(v):
    return f"""
    if not [f for f in glob_files({v['path']!r}) if not str(f).startswith('[hint')]:
        return {{'_nf': True}}
    ls = read_file({v['path']!r}).splitlines()
    return {{'ls': ls[{v['from'] - 1}:{v['to']}], 'total': len(ls)}}
    """


def unnumber(t):
    """the sandbox numbers the lines read_file and read_procedure return: ' 37 | text'"""
    out = []
    for ln in str(t).split("\n"):
        m = re.match(r"\s*\d+ \|(?: (.*))?$", ln)
        out.append((m.group(1) or "") if m else ln)
    return "\n".join(out)


def n_text(r, v):
    """lines as read, each with its terminator, so a blank last line of the range stays a line"""
    ls = [unnumber(l) for l in r["ls"]]
    return {"text": "".join(l + "\n" for l in ls)}


# ---------------------------------------------------------------- r7
def module_hint(v, name, method):
    """(code before the call, the hint). An adopted module has the same name in both parts, and rlm drops the extension's
    callers when a hint is not one module ('not_applied'); docs/HELPERS.md: give the rel_path from find_module then. Of two
    modules it is the one that declares the method (find_definition, as the error of find_path advises)"""
    if not v.get("_ext"):
        return "", repr(name)
    return (f"""_ms = sorted({{m['path'] for m in find_module({name!r}, category='CommonModules', limit=50) if m.get('object_name') == {name!r}}}, key=lambda p: p.startswith('../') != {lay.is_ext(v)})
    if len(_ms) > 1:
        _ds = {{d['file'] for d in find_definition({method!r}, limit=5000).get('definitions') or []}}
        _ms = [p for p in _ms if p in _ds] or _ms
    """, f"(_ms or [{name!r}])[0]")


# the receiver of a row matched by the name only, compared as rlm advises: its line is read in the sandbox (grep in the file of the caller), and the row stays when the
# call is written Module.Method (ModuleX = Common.CommonModule("X") too, as for code-index-mcp) or bare in the module itself.
# rows: [path, caller, edge_exact, line]; a line that could not be read keeps its row
WRITTEN = r"""def written(rows, module, method):
        own = 'CommonModules/' + module + '/Ext/Module.bsl'
        dot = re.compile(r'(?i)(?<![\w.])(?:Module|Модуль)?' + re.escape(module) + r'\s*\.\s*' + re.escape(method) + r'(?!\w)')
        bare = re.compile(r'(?i)(?<![\w.])' + re.escape(method) + r'\s*\(')
        texts = {}
        def line(path, caller, n):      # grep stays in the main root, read_procedure does not
            ext = path.startswith('../')
            key = (path, caller) if ext else path
            if key not in texts:
                try:
                    texts[key] = ({int(m.group(1)): m.group(2) for m in re.finditer(r'(?m)^\s*(\d+) \|(.*)$', read_procedure(path, caller) or '')} if ext else
                                  {x['line']: x['text'] for x in grep('(?i)' + re.escape(method), path)})
                except Exception:
                    texts[key] = {}
            return texts[key].get(n)
        out = []
        for path, caller, e, n in rows:
            if e is False:
                t = line(path, caller, n)
                if t is not None:
                    t = re.sub(r'"(?:[^"]|"")*"|//.*', lambda m: '""' if m.group(0)[0] == '"' else '', t)
                    if not dot.search(t) and not (bare.search(t) and (path == own or re.sub(r'^\.\./cfe/[^/]+/', '', path) == own)):
                        continue
            out.append([path, caller, e])
        return out
    """


def b_callers(v, hint):
    pre, m = module_hint(v, v["module"], v["method"]) if hint else ("", "")
    h = f", module_hint={m}" if hint else ""
    return f"""
    {WRITTEN}{pre}r = find_callers_context({v['method']!r}{h}, limit={BIG})
    if r.get('error'):
        return r
    m = r.get('_meta') or {{}}
    return {{'callers': written([[c['file'], c['caller_name'], c.get('edge_exact'), c.get('line')] for c in r.get('callers') or []], {v['module']!r}, {v['method']!r}), 'has_more': m.get('has_more'), 'layer': m.get('extension_layer'), 'total': m.get('total_callers')}}
    """


def n_callers(r, v):
    """[file, caller, edge_exact] -> [file, caller]; a row without the flag (no index) stays"""
    return [x[:2] for x in r["callers"] if CALLER_ROWS == "all" or x[2] is not False]


def tree_edges(sure=False):
    """(sandbox code) edges(node) -> edge_exact of every row of a tree node. The tree gives only the counters of the node, so the
    rows of a mixed node are known (None else) after the call the tree itself makes for the node; it is made only for "exact" and
    when the caller needs to be sure of each row"""
    ask = f"""cs = {{(c['file'], c['caller_name'], c.get('line')): c.get('edge_exact') for c in find_callers_context(node['name'], module_hint=node.get('target_hint') or '', limit={BIG}).get('callers') or []}}
        return [cs.get((c['module_path'], c['caller_name'], c.get('line'))) for c in node.get('callers') or []]"""
    return f"""def edges(node):
        n = len(node.get('callers') or [])
        m = node.get('meta') or {{}}
        if 'fallback_rows' not in m:
            return [None] * n
        if not m['fallback_rows'] or not m.get('exact_rows'):
            return [not m['fallback_rows']] * n
        {ask if sure or CALLER_ROWS == "exact" else "return [None] * n"}
    """


TREE_GAPS = """'truncated': bool(r.get('truncated_targets') or (r.get('_meta') or {}).get('node_budget_exceeded')), 'layer': (r.get('_meta') or {}).get('extension_layer')"""


# (sandbox code, inside the loop over the nodes) the methods of an extension that stand in for the one of the node and call it through
# ПродолжитьВызов(). `file` of such a row counts from the root of its extension
OVER = """out += [['../cfe/' + t['source_name'] + '/' + t['file'], t['caller_name'], True] for t in node.get('triggers') or []
                if t.get('edge_type') == 'cfe_override' and t.get('detail') in ('Вместо', 'Around')]"""


def b_callers_over(v):
    """the callers with the methods that intercept the asked one through &Вместо: find_callers_context does not name them, the
    tree with include_triggers does. `file` of such a row counts from the root of its extension"""
    pre, m = module_hint(v, v["module"], v["method"])
    return f"""
    {WRITTEN}{pre}{tree_edges(True)}r = find_call_hierarchy({v['method']!r}, depth=1, module_hint={m}, include_triggers=True)
    if r.get('error'):
        return r
    out = []
    for node in r.get('tree') or []:
        out += written([[c['module_path'], c['caller_name'], e, c.get('line')] for c, e in zip(node.get('callers') or [], edges(node))], {v['module']!r}, {v['method']!r})
        {OVER}
    return {{'callers': out, {TREE_GAPS}}}
    """


def b_call_tree(v, hint):
    pre, m = module_hint(v, v["module"], v["method"]) if hint else ("", "")
    h = f", module_hint={m}" if hint else ""
    # below a caller matched by the name only the whole branch is matched by the name only
    return f"""
    {pre}{tree_edges()}r = find_call_hierarchy({v['method']!r}, depth={v.get('depth', 2)}{h}, include_triggers=True)
    if r.get('error'):
        return r
    out, sure = [], None
    for node in r.get('tree') or []:
        good = sure is None or (node['name'].casefold(), node.get('target_hint')) in sure
        sure = sure or set()
        for c, e in zip(node.get('callers') or [], edges(node)):
            e = e if good else False
            out.append([c['module_path'], c['caller_name'], e])
            if e is not False:
                sure.add((c['caller_name'].casefold(), c['module_path']))
        {OVER}
    return {{'callers': out, {TREE_GAPS}}}
    """


def b_call_path(v, hint):
    # origin says where the first method lies; the called module may be of either part
    pre, m = module_hint({**v, "origin": None}, v["to_module"], v["to"]) if hint else ("", "")
    fp = f"../cfe/{v['_ext']}/{v['from_path']}" if hint and v.get("_ext") and lay.is_ext(v) else v.get("from_path")
    h = f", from_hint={fp!r}, to_hint={m}" if hint else ""
    return f"""
    {pre}r = find_path({v['from']!r}, {v['to']!r}{h})
    return {{'found': r.get('found'), 'depth': r.get('depth'), 'path': len(r.get('path') or []), 'error': r.get('error'), 'hint': r.get('hint'), '_keep_error': True, 'meta': {{k: (r.get('_meta') or {{}}).get(k) for k in ('ambiguous', 'budget_exceeded', 'max_depth')}}}}
    """


def n_call_path(r, v):
    if r.get("error"):
        if is_nf(r["error"]):
            return {"not_found": True}
        raise RlmError("refused, the name is ambiguous: " + str(r["error"])[:300])
    if not r.get("found") and re.search(r"нет ни объявления, ни вызывающих", r.get("hint") or ""):
        return {"not_found": True}
    return {"reachable": bool(r.get("found")), "len": (r.get("depth") or r.get("path")) if r.get("found") else None}


# ---------------------------------------------------------------- r8
def obj_arg(v):
    return v["object_ru"] if v.get("spelling") == "ru" and v.get("object_ru") else v["object"]


def b_code_usages(v, kind=None):
    k = f", kind={kind!r}" if kind else ""
    return f"""
    r = find_code_usages({obj_arg(v)!r}{k}, limit={BIG})
    if r.get('error'):
        return r
    return {{'files': sorted({{u['path'] for u in r.get('usages') or []}}), 'total': r.get('total'), 'truncated': r.get('truncated'), 'partial': r.get('partial'), 'hint': r.get('hint')}}
    """


n_files = lambda r, v: r["files"]

RU_OF = {k: ru for ru, k in reversed(w.KIND_RU.items())}
# a line of a query text: a '|' continuation line, or a quoted line with a query word; the same rule as for mcp-1c and EDT-MCP.
# ИЗ, ГДЕ, ССЫЛКА count in capitals only: in lower case they are plain words of a message
QUERY_LINE = r"""qword = re.compile(r'(?<!\w)(?:(?i:SELECT|ВЫБРАТЬ|FROM|JOIN|СОЕДИНЕНИЕ|WHERE|REFS)|ИЗ|ГДЕ|ССЫЛКА)(?!\w)')
    def query(t):     # the text without its comment, '' when it is not a line of a query
        t = re.split(r'(?<!:)//', t)[0]
        return t if t.lstrip().startswith('|') or '"' in t and qword.search(t) else ''
    """


def b_query_grep(v):
    k, n = split_ref(v["object"])
    p = rf"(?i)(?<![\w.])(?:{k}|{RU_OF.get(k, k)})\s*\.\s*{re.escape(n)}(?!\w)"
    return f"""
    {QUERY_LINE}rx = re.compile({p!r})
    r = safe_grep({p!r}, max_files={BIG})
    files = sorted({{x['file'] for x in r['results'] if x['file'].endswith('.bsl') and rx.search(query(x['text']))}})
    if not files and not [o for o in search_objects({n!r}, limit={BIG}) if o.get('category') == {DIR.get(k, k)!r} and o['object_name'].casefold() == {n.casefold()!r}]:
        return {{'_nf': True}}
    return {{'files': files, 'cand': r.get('candidates_total'), 'scanned': r.get('scanned_files')}}
    """


REFS_IN_KINDS = ["attribute_type", "defined_type_content", "characteristic_type", "command_parameter_type"]


def b_refs_in(v, kinds=None):
    k = f", kinds={kinds!r}" if kinds else ""     # without it every row still names its kind: filtered here
    return f"""
    r = find_references_to_object({v['object']!r}{k}, limit={BIG})
    if r.get('error'):
        return r
    out = sorted({{'.'.join(x['used_in'].split('.')[:2]) for x in r.get('references') or [] if x.get('kind') in {REFS_IN_KINDS!r}}} - {{{v['object']!r}}})
    return {{'items': out, 'total': r.get('total'), 'truncated': r.get('truncated'), 'partial': r.get('partial'), 'hint': r.get('hint')}}
    """


def b_refs_out(v):
    return f"""
    r = get_object_full_structure({v['object']!r})
    if r.get('error'):
        return r
    ts = []
    for sec in ('attributes', 'dimensions', 'resources'):
        for a in r.get(sec) or []:
            ts += a.get('type') or []
    for t in r.get('tabular_sections') or []:
        for a in t.get('columns') or t.get('attributes') or []:
            ts += a.get('type') or []
    return sorted(set(ts))
    """


def n_refs_out(r, v):
    out = set()
    for t in r:
        t = re.sub(r"^(?:cfg|xs|v8):", "", str(t))
        if "." not in t:
            continue
        if t.startswith("Characteristic."):   # a type set (the value types of chart X), not a reference: the truth skips it
            continue
        kn = w.kind_name(t)
        if kn != v["object"]:
            out.add(kn)
    return sorted(out)


def b_refs_out_xml(v):
    k, n = split_ref(v["object"])
    return f"""
    r = parse_object_xml({DIR.get(k, k) + '/' + n!r})
    return sorted({{x['ref_object'] for x in r.get('references') or [] if x.get('ref_kind') == 'attribute_type'}} - {{{v['object']!r}}})
    """


def b_data_path(v):
    return f"""
    r = find_data_path({v['from']!r}, {v['to']!r}, max_depth={v.get('max_depth', 4)})
    return {{'found': r.get('found'), 'depth': r.get('depth'), 'error': r.get('error'), '_keep_error': True, 'partial': r.get('partial'), 'hint': r.get('hint'), 'hops': [e.get('to') for e in r.get('path') or []], 'kinds': [e.get('kind') for e in r.get('path') or []]}}
    """


TYPE_REFS = {"attribute_type", "defined_type_content", "characteristic_type"}


def n_data_path(r, v):
    if r.get("error"):
        return {"not_found": True} if is_nf(r["error"]) else None
    if not r.get("found"):
        return {"reachable": False, "len": None}                # "partial": true of the reply becomes the mark, see gap_of
    if any(k not in TYPE_REFS for k in r.get("kinds") or []):   # goes through BasedOn or the like: a real path, but not of the types
        return {"reachable": True, "len": None}                 # of the fields, so no length, as for code-index-mcp
    # the truth's graph passes through a defined type without a hop (DefinedType.X is no data object)
    hops = [h for h in r.get("hops") or [] if not str(h).startswith("DefinedType.")]
    return {"reachable": True, "len": len(hops) if r.get("hops") else r.get("depth")}


# ---------------------------------------------------------------- r9
def b_subscriptions(v, narrow):
    ev = v.get("event")
    f = f", event_filter=[{ev!r}]" if (narrow and ev) else ""
    flt = f" if s.get('event') == {ev!r}" if ev else ""
    return f"""
    rows = find_event_subscriptions({v['object']!r}{f})
    return [s['name'] for s in rows{flt}]
    """


def b_subscriptions_by(v):
    if v.get("event"):
        return f"""
    rows = find_event_subscriptions(event_filter=[{v['event']!r}])
    return [s['name'] for s in rows if s.get('event') == {v['event']!r}]
    """
    return f"""
    rows = find_event_subscriptions()
    rows = [s['name'] for s in rows if s.get('handler_module') == {v['handler_module']!r}]
    {MODULE_CHECK.format(m=v['handler_module'])}
    return rows
    """


# ---------------------------------------------------------------- r10
def b_posting(v):
    return f"""
    r = find_register_movements({v['document']!r})
    if r.get('error'):
        return r
    return {{'declared': r.get('declared_registers') or [], 'truncated': r.get('declared_truncated'), 'total': r.get('declared_total'), 'route': (r.get('_meta') or {{}}).get('declared_route')}}
    """


n_declared = lambda r, v: r["declared"]


def b_posting_code(v):
    return f"""
    r = find_register_movements({v['document']!r})
    if r.get('error'):
        return r
    m = r.get('_meta') or {{}}
    return {{'items': [{"[c.get('register_name') or c.get('register') or c.get('name'), c.get('file') or '']" if v.get("_ext") else "c.get('register_name') or c.get('register') or c.get('name')"} for c in r.get('code_registers') or []], 'partial': r.get('partial'),
            'delegates': m.get('delegates') or [], 'delegates_truncated': m.get('delegates_truncated'), 'modules': r.get('modules_scanned') or []}}
    """


def n_posting_code(r, v):
    return [[str(x[0]).split(".")[-1], x[1]] if isinstance(x, list) else str(x).split(".")[-1]
            for x in r["items"] if (x[0] if isinstance(x, list) else x)]


def b_delegates(v, todo, cut, handler):
    """the registers in the methods of the manager module that the posting handler calls, and in the methods of the same module
    those call. todo: [[module path, receiver, [method, ...]], ...]. cut: the list of delegates came cut, then the other methods of the same receiver are taken from the handler (the object module), whose body is step (1) of rlm's hint"""
    return rf"""
    def code(path, name):     # the text without line numbers, strings and comments
        t = re.sub(r'(?m)^\s*\d+ \|', '', read_procedure(path, name) or '')
        return re.sub(r'"(?:[^"]|"")*"|//[^\n]*', lambda m: '""' if m.group(0)[0] == '"' else '', t)
    out, missed = [], {cut and not handler!r}
    for path, receiver, names in {todo!r}:
        if {cut and handler!r}:
            t = code({handler!r}, 'ОбработкаПроведения') or code({handler!r}, 'Posting')
            missed = missed or not t
            names = names + re.findall(r'(?i)(?<![\w.])' + re.escape(receiver) + r'\s*\.\s*(\w+)\s*\(', t)
        have = {{p['name'].casefold(): p['name'] for p in extract_procedures(path)}}
        seen = set()
        while names:
            n = names.pop(0).casefold()
            if n in seen or n not in have:
                continue
            seen.add(n)
            t = code(path, have[n])
            out += [[x, path] for x in re.findall(r'(?i)(?<![\w.])(?:Движения|RegisterRecords)\s*\.\s*(\w+)(?!\w|\s*\()', t)]
            names += re.findall(r'(?<![\w.])(\w+)\s*\(', t)
    regs = {{}}
    for x, path in out:
        regs.setdefault(x.casefold(), [x, path])
    return {{'items': [{"x" if v.get("_ext") else "x[0]"} for x in regs.values()], 'truncated': missed}}
    """


def b_posting_grep(v):
    d = f"Documents/{v['document']}"
    return rf"""
    rows = grep(r'(?i)(?:RegisterRecords|Движения)\s*\.\s*\w', {d + '/'!r})
    if not rows and not [f for f in glob_files({d + '.xml'!r}) if not str(f).startswith('[')]:
        return {{'_nf': True}}
    regs = {{}}
    for x in rows:
        if x['file'].endswith('.bsl') and not x['text'].lstrip().startswith('|'):
            t = re.sub(r'"(?:[^"]|"")*"|//.*', lambda m: '""' if m.group(0)[0] == '"' else '', x['text'])
            for n in re.findall(r'(?i)(?<!\w)(?:RegisterRecords|Движения)\s*\.\s*(\w+)(?!\w|\s*\()', t):
                regs.setdefault(n.casefold(), n)
    return sorted(regs.values())
    """


def run_posting_delegates(call, v, ctx):
    """what a user does after rlm's hint: no register in the object module, but the handler calls the manager module, whose address
    is in _meta.delegates - then that module is read by a second call"""
    second = []

    def body(v):
        return second[0] if second else b_posting_code(v)

    def norm(r, v):
        todo = {}
        for d in [] if r["items"] else r.get("delegates") or []:
            if d.get("kind") == "manager_module" and d.get("module_path"):
                todo.setdefault((d["module_path"], d["receiver"]), []).append(d["method"])
        if todo:
            second.append(b_delegates(v, [[*k, ms] for k, ms in todo.items()], bool(r["delegates_truncated"]), (r["modules"] or [None])[0]))
        return n_posting_code(r, v)

    ask = V(body, norm, how="owned")
    a = ask(call, v, ctx)
    return w.with_partial(ask(call, v, ctx), a.get("partial") if isinstance(a, dict) else None) if second else a


def b_register_writers(v):
    return f"""
    r = find_register_writers({v['register']!r})
    if r.get('error'):
        return r
    return {{'items': sorted(set(r.get('declared_documents') or [])), 'partial': bool((r.get('_meta') or {{}}).get('declared_unreadable'))}}
    """


n_doc_names = lambda r, v: [x if "." in x else f"Document.{x}" for x in r["items"]]


# ---------------------------------------------------------------- r11
def b_forms(v, narrow, what):
    k, n = split_ref(v["object"])
    arg = v["object"] if k == "CommonForm" else n
    form = v.get("form")
    fa = f", form_name={form!r}" if (narrow and form) else ""
    pick = f"[f for f in forms if f.get('form_name') == {form!r}]" if form else "forms"
    sel = ("[h['handler'] for f in sel for h in f.get('handlers') or []]" if what == "handlers"
           else "[a['name'] for f in sel for a in f.get('attributes') or []]")
    return f"""
    forms = parse_form({arg!r}{fa})
    sel = {pick}
    if not sel:
        return {{'_nf': True}}
    return {sel}
    """


def run_data_path(call, v, ctx):
    """with an extension both sessions are asked: a path exists when either finds it, the shorter one counts"""
    one = V(b_data_path, n_data_path, how="main")
    plain = {k: x for k, x in ctx.items() if k != "ext_name"}
    got = [one(call, v, plain)] + ([in_ext(call, plain | {"ext_name": ctx["ext_name"]}, lambda c: one(call, v, {k: x for k, x in c.items() if k != "ext_name"}))] if lay.ext_name(ctx) else [])
    yes = [a for a in got if a.get("reachable")]
    if yes:
        return min(yes, key=lambda a: 10 ** 6 if a["len"] is None else a["len"])
    no = [a for a in got if not a.get("not_found")]             # "no path" of two sessions is as complete as the worse of them
    return next((a for a in no if a.get("partial")), no[0] if no else {"not_found": True})


# ---------------------------------------------------------------- r12
def b_templates(v, narrow):
    if narrow:
        return f"""
    r = find_templates(owner={v['owner']!r}, limit={BIG})
    if r.get('partial') and not r.get('templates'):
        return {{'error': 'partial answer: ' + str(r.get('hint'))}}
    return {{'names': [t['name'] for t in r.get('templates') or []], 'total': r.get('total'), 'truncated': r.get('truncated'), 'partial': r.get('partial')}}
    """
    return f"""
    r = find_templates(limit={BIG})
    if r.get('partial') and not r.get('templates'):
        return {{'error': 'partial answer: ' + str(r.get('hint'))}}
    return {{'names': [t['name'] for t in r.get('templates') or [] if t.get('owner_ref') == {v['owner']!r}], 'total': r.get('total'), 'truncated': r.get('truncated'), 'partial': r.get('partial')}}
    """


# ---------------------------------------------------------------- r13
def b_roles(v):
    return f"""
    r = find_roles({v['object']!r}, details_limit=100)
    out, cut = [], False
    for x in r.get('roles') or []:
        if x.get('granted_via') == 'set_for_new_objects':
            if {v['right']!r} not in (x.get('excluded_rights') or []):
                out.append(x['role_name'])
            continue
        rights = [rr for o in x.get('rights_by_object') or [] if o.get('object') == {v['object']!r} for rr in o.get('rights') or []]
        if {v['right']!r} in rights:
            out.append(x['role_name'])
        elif x.get('details_truncated'):     # the right may be in the part that is not shown
            cut = True
    return {{'items': out, 'truncated': cut}}
    """


# ---------------------------------------------------------------- r14
def b_module_queries(v):
    return f"""
    if not {there(v['path'])}:
        return {{'_nf': True}}
    return sorted({{t for q in extract_queries({v['path']!r}) for t in q.get('tables') or []}})
    """


# the kinds a query reads, in both languages
QKINDS = sorted((x for k in ("Catalog", "Document", "InformationRegister", "AccumulationRegister", "AccountingRegister", "CalculationRegister",
                             "ChartOfCharacteristicTypes", "ChartOfAccounts", "ChartOfCalculationTypes", "Enum", "Constant", "DocumentJournal",
                             "ExchangePlan", "BusinessProcess", "Task", "Sequence", "FilterCriterion") for x in (k, RU_OF[k])), key=len, reverse=True)
KIND_CI = {k.casefold(): k for k in DIR}


def b_module_grep(v):
    """safe_grep with the object's name as a hint: it opens the modules of both parts, grep only those of the main root"""
    p = rf"(?i)(?<![\w.&])({'|'.join(QKINDS)})\.(\w+)"
    d = v["path"].split("cfe/", 1)[-1].split("/") if v["path"].startswith("../") else ["", *v["path"].split("/")]
    return f"""
    {QUERY_LINE}r = safe_grep({p!r}, {d[2] if len(d) > 3 else ''!r}, max_files={BIG})
    rows = [x for x in r['results'] if x['file'] == {v['path']!r}]
    if not rows and not {there(v['path'])}:
        return {{'_nf': True}}
    return sorted({{k + '.' + n for x in rows for k, n in re.findall({p!r}, query(x['text']))}})
    """


def n_grep_tables(r, v):
    out = set()
    for t in r:
        k, _, n = t.partition(".")
        out.add(f"{KIND_CI.get(k.casefold()) or w.ru_kind(k)}.{n}")
    return sorted(out)


def n_tables(r, v):
    return sorted({w.kind_name(".".join(str(t).split(".")[:2])) for t in r if "." in str(t)})     # Справочник.X as written


# ---------------------------------------------------------------- r19
def b_http(v):
    return f"""
    rows = [s for s in find_http_services({v['service']!r}) if s.get('name') == {v['service']!r}]
    if not rows:
        return {{'_nf': True}}
    return [t['template'] + ' ' + m['http_method'] + ' ' + m['handler'] for s in rows for t in s.get('templates') or [] for m in t.get('methods') or []]
    """


def b_web(v):
    return f"""
    rows = [s for s in find_web_services({v['service']!r}) if s.get('name') == {v['service']!r}]
    if not rows:
        return {{'_nf': True}}
    return [o['name'] + ':' + o['procedure_name'] for s in rows for o in s.get('operations') or []]
    """


def b_jobs(v):
    return f"""
    return [j['handler_module'] + '.' + j['handler_procedure'] for j in find_scheduled_jobs({v['job']!r}) if j.get('name') == {v['job']!r}] or {{'_nf': True}}
    """


def b_jobs_by_module(v):
    return f"""
    rows = [j['name'] for j in find_scheduled_jobs() if j.get('handler_module') == {v['module']!r}]
    {MODULE_CHECK.format(m=v['module'])}
    return rows
    """


def b_exchange(v):
    return f"""
    r = find_exchange_plan_content({v['plan']!r})
    if isinstance(r, dict):
        return r
    return [x['ref'] for x in r]
    """


def b_fo(v):
    return f"""
    r = find_functional_options({v['object']!r})
    if r.get('error'):
        return r
    return {{'xml': [o['name'] for o in r.get('xml_options') or []], 'code': [o.get('name') for o in r.get('code_options') or []]}}
    """


n_fo = lambda r, v: r["xml"]


def b_xdto(v):
    return f"""
    rows = [p for p in find_xdto_packages({v['package']!r}) if p.get('name') == {v['package']!r}]
    if not rows:
        return {{'_nf': True}}
    return [p['namespace'] for p in rows]
    """


# ---------------------------------------------------------------- table
ADAPTERS = {
    "O1.1": [var("0", run_kind_count, "glob_files('<Dir>/*.xml') + len")],
    "O1.2": [var("0", V(b_prefix_glob, ident, True), "glob_files('<Dir>/<prefix>*.xml')"),
             var("F", V(b_prefix_module, ident, True, "owned"), "find_module(prefix, category): только объекты с модулями; подстрока -> префикс в Python")],
    "O1.3": [var("0", V(b_subsystem_content, n_subsystem_content), "analyze_subsystem(name) -> строка по file; при content_truncated — Content из XML по подсказке rlm")],
    "O1.4": [var("0", V(b_object_subsystems, n_object_subsystems), "analyze_subsystem(Kind.Name) -> строки match=content")],
    "O2.1": [var("0", V(b_members, ident, desc=descriptor), "get_object_full_structure"),
             var("F", V(lambda v: b_members_profile(v), lambda r, v: r["items"], desc=descriptor), "get_object_profile(sections=['structure'])")],
    "O2.2": [var("0", V(b_attr_type, lambda r, v: [canon_type(t) for t in r], desc=descriptor), "find_attributes(name, object_name, category); Number->decimal и т. п.")],
    "O2.3": [var("0", run_attr_where, "find_attributes(name) — подстрока; точное имя, колонки ТЧ отброшены; с расширением - обе сессии")],
    "O2.4": [var("0", V(b_enum_values, ident), "find_enum_values")],
    "O2.5": [var("0", V(b_predefined, ident, desc=descriptor), "find_predefined(object_name) + категория"),
             var("F", V(b_predefined_xml, n_items), "read_file('<Dir>/<Name>/Ext/Predefined.xml'): имена всех элементов")],
    "O2.6": [var("0", V(b_object_forms, ident, desc=descriptor), "get_object_full_structure -> forms")],
    "O2.7": [var("0", V(b_object_property_xml, ident, desc=descriptor, first=True), "parse_object_xml: свойство, если хелпер его отдаёт"),
             var("0", V(b_object_property_grep, ident, first=True), "grep('<Prop>', '<Dir>/<Name>.xml'): обход — parse_object_xml свойств не отдаёт")],
    "O2.8": [var("0", V(b_defined_type, lambda r, v: [canon_type(t) for t in r["items"]]), "find_defined_types (Ref/Object сведены к виду)"),
             var("0", V(b_defined_type_grep, lambda r, v: [canon_type(t) for t in r]), "grep('<v8:Type>', DefinedTypes/X.xml): обход потери Ref/Object")],
    "O2.9": [var("0", V(b_based_on, lambda r, v: [w.kind_name(x) for x in r]), "find_based_on_documents -> can_be_created_from"),
             var("0", V(b_based_on_xml, lambda r, v: [w.kind_name(x) for x in r]), "read_file XML документа, раздел BasedOn")],
    "O3.1": [var("0", V(lambda v: b_grep_all(lit(v["pattern"])), n_hits, True, "files"), "safe_grep('(?i)'+escape, max_files=всё)")],
    "O3.2": [var("0", V(lambda v: b_grep_all(v["regex"]), n_hits, True, "files"), "safe_grep(regex, max_files=всё)")],
    "O3.3": [var("F", V(b_scoped_hint, n_hits, True, "files"), "safe_grep(pattern, name_hint=объект) + отбор по scope_glob"),
             var("F", V(b_scoped_grep, ident, True), "grep(pattern, path=каталог объекта); XML отброшен в адаптере")],
    "O3.6": [var("0", V(b_text_count, lambda r, v: {"files": r["files"]}, how="plain"), "count_matches: occurrences = вхождения, сверка по files")],
    "O3.7": [var("0", V(b_xml_text, n_xml_text, True, paths=True), "count_matches(file_types='xml', group_by='file'); XML расширения основная сессия не читает (extensions_included)")],
    "O4.1": [var("0", V(b_proc_words, ident, True, "files"), "search_methods(самое длинное слово) + все слова в имени")],
    "O4.2": [var("0", V(b_object_by_name, n_cat_names, True, "owned"), "search_objects (имя и синоним) + отбор по kinds в Python")],
    "O4.3": [var("0", V(b_regions, ident, True, "files"), "search_regions + точное имя области")],
    "O4.4": [var("0", V(b_semantic, ident, how="files"), "search(query, limit=10)")],
    "O5.1": [var("0", V(b_definition, n_items, True, "files"), "find_definition")],
    "O5.2": [var("0", V(b_exports, ident), "find_exports(CommonModules/X/Ext/Module.bsl)")],
    "O5.3": [var("0", V(b_module_flags, n_module_flags, first=True), "find_common_modules(name) + точное имя")],
    "O6.1": [var("0", V(b_method_body, n_method_body, how="path"), "read_procedure (нумерованный текст)")],
    "O6.2": [var("0", V(b_outline, ident, how="path"), "get_module_outline"),
             var("0", V(b_extract, ident, how="path"), "extract_procedures")],
    "O6.3": [var("0", V(b_read_range, n_text, how="file"), "read_file + срез в Python")],
    "O7.1": [var("0", V(lambda v: b_callers(v, False), n_callers, how="files"), "find_callers_context без module_hint; строки edge_exact: false сверены по тексту вызова"),
             var("F", V(lambda v: b_callers(v, True), n_callers, how="files"), "find_callers_context(module_hint); строки edge_exact: false сверены по тексту вызова"),
             var("F", V(b_callers_over, n_callers, how="files"), "find_call_hierarchy(depth=1, include_triggers=True): и перехватчики &Вместо")],
    "O7.3": [var("0", V(lambda v: b_call_tree(v, False), n_callers, how="files"), "find_call_hierarchy(include_triggers=True) без module_hint: и перехватчики &Вместо"),
             var("F", V(lambda v: b_call_tree(v, True), n_callers, how="files"), "find_call_hierarchy(module_hint, include_triggers=True): и перехватчики &Вместо")],
    "O7.4": [var("0", V(lambda v: b_call_path(v, False), n_call_path, how="plain"), "find_path без подсказок"),
             var("F", V(lambda v: b_call_path(v, True), n_call_path, how="plain"), "find_path(from_hint, to_hint)")],
    "O8.1": [var("0", V(lambda v: b_code_usages(v), n_files, paths=True), "find_code_usages")],
    "O8.2": [var("F", V(lambda v: b_code_usages(v, "query"), n_files, paths=True), "find_code_usages(kind='query')"),
             var("F", V(b_query_grep, n_files, how="files"), "safe_grep('Вид.Имя') + отбор строк запроса, как у mcp-1c и EDT-MCP; пусто - объект проверен через search_objects")],
    "O8.3": [var("0", V(lambda v: b_refs_in(v), n_items), "find_references_to_object без kinds, вид - отбор в Python"),
             var("F", V(lambda v: b_refs_in(v, REFS_IN_KINDS), n_items), "find_references_to_object(kinds=типы реквизитов, определяемые типы, ПВХ, параметры команд)")],
    "O8.4": [var("0", V(b_refs_out, n_refs_out, desc=descriptor), "get_object_full_structure -> типы"),
             var("0", V(b_refs_out_xml, ident, desc=descriptor), "parse_object_xml -> references(attribute_type)")],
    "O8.5": [var("0", run_data_path, "find_data_path; с расширением - обе сессии")],
    "O9.1": [var("0", V(lambda v: b_subscriptions(v, False), ident), "find_event_subscriptions(object); событие — отбор в Python"),
             var("F", V(lambda v: b_subscriptions(v, True), ident), "find_event_subscriptions(object, event_filter); у вопросов без event вызов совпадает с 0")],
    "O9.2": [var("F", V(b_subscriptions_by, ident), "find_event_subscriptions(event_filter) / все + отбор по handler_module")],
    "O10.1": [var("0", V(b_posting, n_declared), "find_register_movements -> declared_registers")],
    "O10.2": [var("0", V(b_register_writers, n_doc_names), "find_register_writers -> declared_documents (объявленные движения; writers - записи из кода)")],
    "O10.3": [var("0", V(b_posting_code, n_posting_code, how="owned"), "find_register_movements -> code_registers"),
              var("0", run_posting_delegates, "find_register_movements; code_registers пуст -> второй вызов по адресу модуля менеджера из _meta.delegates: Движения.X в его методах"),
              var("F", V(b_posting_grep, ident), "grep('Движения.X', 'Documents/<Имя>/'): все модули документа, без строк и комментариев, как у EDT-MCP")],
    "O11.1": [var("0", V(lambda v: b_forms(v, False, "handlers"), ident), "parse_form(object) + форма в Python"),
              var("F", V(lambda v: b_forms(v, True, "handlers"), ident), "parse_form(object, form_name)")],
    "O11.2": [var("0", V(lambda v: b_forms(v, False, "attributes"), ident), "parse_form(object) -> attributes")],
    "O12.1": [var("0", V(lambda v: b_templates(v, False), lambda r, v: r["names"]), "find_templates() + owner_ref в Python"),
              var("F", V(lambda v: b_templates(v, True), lambda r, v: r["names"]), "find_templates(owner)")],
    "O13.1": [var("0", V(b_roles, n_items), "find_roles + точный объект и право; роли с флагом — по excluded_rights")],
    "O14.1": [var("F", V(b_module_queries, n_tables, how="path"), "extract_queries(path) -> tables"),
              var("F", V(b_module_grep, n_grep_tables, how="path"), "safe_grep('Вид.Имя', name_hint=объект) + строки запроса этого модуля, как у четырёх других")],
    "O19.1": [var("0", V(b_http, ident), "find_http_services")],
    "O19.2": [var("0", V(b_web, ident), "find_web_services")],
    "O19.3": [var("0", V(b_jobs, ident, first=True), "find_scheduled_jobs(name) + точное имя")],
    "O19.4": [var("0", V(b_jobs_by_module, ident), "find_scheduled_jobs() + handler_module")],
    "O19.5": [var("0", V(b_exchange, ident), "find_exchange_plan_content")],
    "O19.6": [var("0", V(b_fo, n_fo), "find_functional_options -> xml_options")],
    "O19.7": [var("0", V(b_xdto, ident, first=True), "find_xdto_packages + точное имя")],
}
