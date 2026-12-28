"""code-index-mcp adapters for the second olympiad (measured with 1.28.0). In the comments ci is
code-index-mcp.

Every reply is JSON in the text: {"result": ...}, sometimes with "hint"/"warnings" beside it. Paths are relative to the
indexed dump already; rel_path() only normalises them. Mode "0" is a call without the narrowing
parameters, "F" with them. Where ci has no structured answer (BasedOn, HTTP/web services, XDTO
namespace, common module flags), the variant reads the object's XML through read_file and parses it on the client;
the note says so.

Workspace: the dump is its root, or <ws>/base with extensions beside it in <ws>/extensions/<Name>. One index covers both, and
paths come with that folder. With ctx["ext_name"] a folder scope covers both parts ({a,b} of path_glob, one call); a file read
by its path is one part, so a named object is read in both. The object tables do not name the owner of an object reliably
(sub_config is '' for an own object of the extension without <ObjectBelonging>Native), so a name taken from them has no origin.
"""
import json, re
import xml.etree.ElementTree as ET
import scoring as w
import layout as lay

BIG = 100000                      # "everything": the tools clamp it to their own ceilings
DATA_KINDS = ("Catalog", "Document", "InformationRegister", "AccumulationRegister", "AccountingRegister",
              "ChartOfCharacteristicTypes", "ChartOfAccounts", "ExchangePlan", "BusinessProcess", "Task")
REF_IN_KINDS = {"attr", "tabular_attr", "register_dim", "defined_type_content", "addressing_attr",
                "value_type"}                    # type references (data-refs-in); value_type: 1.22.0, Type of a characteristic plan
REF_OUT_KINDS = {"attr", "tabular_attr", "register_dim"}


# ---------------------------------------------------------------- helpers

def J(t):
    d = w.jparse(t)
    return d if isinstance(d, dict) else {}


def R(t):
    d = J(t)
    r = d.get("result", d)
    return r if r is not None else {}


NAME_FLAGS = ("object_found", "role_found", "from_found", "to_found")   # 1.22.0: explicit "no such name" flags


def flag_missing(r):
    """1.22.0 get_role_rights / find_path / find_path_bsl / find_data_path: <name>_found == false means the name does not
    exist (not "no path / no rights"). Not obj_missing(): there 'found: false' of a path search is an ordinary answer."""
    return isinstance(r, dict) and any(r.get(k) is False for k in NAME_FLAGS)


def obj_missing(t):
    """ci says the object/file/form does not exist: error 'not found', found:false, source_not_found warning,
    object_found/role_found == false"""
    d = J(t); r = d.get("result", d) if isinstance(d.get("result", d), dict) else {}
    err = str(r.get("error") or d.get("error") or "")
    if re.search(r"not found|не найден|нет в индексе", err, re.I):          # 1.26.0: "Расширение '.x' не индексируется, поэтому файла ... нет в индексе"
        return True
    if r.get("found") is False or flag_missing(r):
        return True
    return any(str(x).startswith("source_not_found") for x in (r.get("warnings") or []))


def strip_type(t):
    return re.sub(r"^(?:cfg|xs|v8):", "", str(t).strip())


XS_RU = {"строка": "string", "число": "decimal", "булево": "boolean", "дата": "dateTime"}


def type_en(t):
    """a type in the Russian spelling, as ci gives it where it has no type_xml: СправочникСсылка.X -> CatalogRef.X"""
    k, dot, n = str(t).strip().partition(".")
    if not dot:
        return XS_RU.get(k.casefold(), k)
    en = w.ru_kind(k)
    return strip_type(t) if not en else f"{en}{'Ref' if k.casefold().endswith('ссылка') else ''}.{n}"


def types_en(s):
    """'А.X | Б.Y' -> the types in the spelling of the XML"""
    return sorted(type_en(x) for x in str(s).split(" | ")) if s else [s]


def main_part(ctx):
    return lay.main_dir(ctx, "base")


def ext_part(ctx):
    return f"extensions/{lay.ext_name(ctx)}/"


def parts(v, ctx):
    """[(folder above the dump, origin)] the question covers: main, and the extension when it is on"""
    if not lay.ext_name(ctx):
        return [(main_part(ctx), "main")]
    e = (ext_part(ctx), "ext")
    return [e] if lay.is_ext(v) else [(main_part(ctx), "main"), e]


def here(path, v, ctx):
    """a file of the question -> its path in the index"""
    return (ext_part(ctx) if lay.ext_name(ctx) and lay.is_ext(v) else main_part(ctx)) + path


def both(glob, v, ctx):
    """a file or a folder of the question over the parts it covers"""
    ps = [ext_part(ctx) if o == "ext" else main_part(ctx) for o in lay.scope_origins(v, ctx)]
    return ps[0] + glob if len(ps) == 1 else "{%s}" % ",".join(p + glob for p in ps)


def each_part(call, v, ctx, fn, first=False):
    """fn(folder above the dump) over the parts, one answer. first: one value, the extension is asked when main has none"""
    got = []
    for p, o in parts(v, ctx):
        a = fn(p)
        got.append((a, o))
        if first and a and not (isinstance(a, dict) and a.get("not_found")):
            break
    return lay.merge(got, ctx) if lay.ext_name(ctx) else got[0][0]


def under(ctx, folder):
    """SQL condition: files.path is under this folder of the dump, in any part"""
    ps = [p for p, _ in parts({}, ctx)]
    return "(" + " OR ".join(f"path LIKE '{p}{folder}/%.xml'" for p in ps) + ")" if len(ps) > 1 else f"path LIKE '{ps[0]}{folder}/%.xml'"


def module_path(m):
    return f"CommonModules/{m}/Ext/Module.bsl"


def obj_xml(full):
    k, n = full.split(".", 1)
    return f"{w.KIND_DIR[k]}/{n}.xml"


def grep_hits(t, ext=None):
    """grep_code / grep_text reply -> [[file, line]], the path as given"""
    out = []
    for f, lines in (R(t).get("files") or {}).items():
        if ext and not f.lower().endswith(ext):
            continue
        for s in lines:
            m = re.match(r"\s*(\d+):", str(s))
            if m:
                out.append([f, int(m.group(1))])
    return out


def sql_rows(call, sql, params=None, limit=5000, max_pages=200):
    """every row of a SELECT (it must have ORDER BY); -> (rows | None, first reply text). The reply budget is in bytes and
    a Cyrillic name takes twice the bytes of an English one: a list that fits in English comes cut in Russian
    (rows_truncated + rows_total, the rows are the head of the list). The first call is the plain query, the rest is
    asked by OFFSET."""
    a = {"sql": sql, **({"params": list(params)} if params else {})}
    ok, t, _ = call("bsl_sql", {**a, "limit": limit})
    r = R(t); page = r.get("rows")
    if page is None:
        return None, t
    rows = list(page)
    for _ in range(max_pages):
        if not page or not (r.get("rows_truncated") or r.get("truncated")):
            break
        ok, t2, _ = call("bsl_sql", {**a, "sql": f"{sql} LIMIT {limit} OFFSET {len(rows)}", "limit": limit})
        r = R(t2); page = r.get("rows") or []
        rows += page
        if not page or (r.get("rows_total") or len(page)) < limit and not r.get("rows_truncated"):
            break
    return rows, t


def sql_variant(mode, args, pick, note=None):
    """a bsl_sql variant whose whole list is read (sql_rows); args(v) -> (sql, params)"""
    def run(call, v, ctx):
        rows, t = sql_rows(call, *args(v))
        return None if rows is None else pick(rows, v)
    return {"mode": mode, "tool": "bsl_sql", "run": run, **({"note": note} if note else {})}


def gos_section(call, args, t, sec):
    """one list of a get_object_structure reply. A structure over the byte budget comes without its heavy sections
    ("<sec>_omitted": true) or with a cut one: the section is asked alone, page by page. args: arguments of the call."""
    r = R(t); a = r.get("attributes")
    a = a if isinstance(a, dict) else {}
    out = list(a.get(sec) or [])
    more = r.get("attributes_omitted") is True or a.get(f"{sec}_omitted") is True or a.get(f"{sec}_truncated") or r.get(f"{sec}_has_more")
    while more and len(out) < 20000:
        ok, t2, _ = call(GOS, {**args, "sections": [sec], **({"offset": len(out)} if out else {})})
        r = R(t2); a = r.get("attributes")
        page = (a if isinstance(a, dict) else {}).get(sec) or []
        out += page
        more = page and r.get(f"{sec}_has_more")
    return out


def gos_dict(call, args, t, sec):
    """the same for a section that is an object (properties, posting)"""
    r = R(t); a = r.get("attributes")
    a = a if isinstance(a, dict) else {}
    if r.get("attributes_omitted") is True or a.get(f"{sec}_omitted") is True:
        ok, t2, _ = call(GOS, {**args, "sections": [sec]})
        a = R(t2).get("attributes")
        a = a if isinstance(a, dict) else {}
    return a.get(sec) or {}


def file_functions(call, path, t):
    """function names of a module when get_file_summary cut its list by bytes: from the index table; None = not cut"""
    r = R(t)
    if not r.get("functions_truncated"):
        return None
    rows, _ = sql_rows(call, "SELECT f.name FROM functions f JOIN files fl ON fl.id = f.file_id WHERE fl.path = ?1 "
                             "ORDER BY f.line_start, f.name", [path])
    return None if rows is None else [x[0] for x in rows]


def glob_ci(name):
    """SQLite lower() and NOCASE fold ASCII only: a case-blind GLOB pattern for a Cyrillic name"""
    return "".join(f"[{c.lower()}{c.upper()}]" if c.lower() != c.upper() else f"[{c}]" if c in "*?[" else c for c in name)


def paged(call, tool, args, key, has_more, offset_key="offset", max_pages=120):
    """call a ci tool that pages by offset; -> (items, first reply text). find_references groups its raw rows: there the
    next offset is not "items seen" but the number the hint names"""
    items, off, first = [], 0, None
    for _ in range(max_pages):
        ok, t, _ = call(tool, {**args, **({offset_key: off} if off else {})})
        first = first if first is not None else t
        r = R(t)
        page = r.get(key) or []
        items += page
        if not r.get(has_more) or not page:
            break
        m = re.search(r"\boffset\s*=\s*(\d+)", str(r.get("hint") or J(t).get("hint") or "")) if tool == "find_references" else None
        off = max(off + len(page), int(m.group(1)) if m else 0)
    return items, first


def xml_root(t):
    """read_file reply with an XML file -> the first element under MetaDataObject, None when unreadable"""
    r = R(t)
    c = r.get("content")
    if not c:
        return None
    root = ET.fromstring(c.encode("utf-8"))
    return next(iter(root), None)


def L(e):
    return e.tag.rsplit("}", 1)[-1]


def ch(e, name):
    for c in (e if e is not None else []):
        if L(c) == name:
            return c
    return None


def txt(e):
    return (e.text or "").strip() if e is not None else ""


def children(o, tag):
    co = ch(o, "ChildObjects")
    return [c for c in (co if co is not None else []) if L(c) == tag]


def read_whole(call, path, chunk=4000):
    """read_file without a range stops at 32 KiB: read by line ranges up to lines_total; -> (content, first text)"""
    parts, start, first, total = [], 1, None, None
    for _ in range(100):
        ok, t, _ = call("read_file", {"path": path, "line_start": start, "line_end": start + chunk - 1})
        first = first if first is not None else t
        if obj_missing(t):
            return None, t
        r = R(t)
        total = r.get("lines_total") or 0
        n = r.get("lines_returned") or 0
        if r.get("content"):
            parts.append(r["content"].replace("\r\n", "\n").rstrip("\n"))
        if not n:
            break
        start += n
        if start > total:
            break
    return "\n".join(parts), first


def read_xml_variant(path_fn, parse, note, first=False):
    def run(call, v, ctx):
        def one(top):
            c, t = read_whole(call, top + path_fn(v))
            if c is None:
                return {"not_found": True}
            if not c:
                return None
            o = next(iter(ET.fromstring(c.encode("utf-8"))), None)
            return None if o is None else parse(o, v)
        return each_part(call, v, ctx, one, first)
    return {"mode": "0", "tool": "read_file", "run": run, "note": note}


# ---------------------------------------------------------------- r1 overview

def o11_run(call, v, ctx):
    k = v["kind"]
    if k == "Subsystem":     # metadata_objects keeps nested subsystems too: top level = Subsystems/*.xml
        tops = [p for p, _ in parts({}, ctx)]
        if len(tops) == 1:
            sql = f"SELECT count(*) FROM files WHERE path LIKE '{tops[0]}Subsystems/%.xml' AND path NOT LIKE '{tops[0]}Subsystems/%/%'"
        else:                # an adopted subsystem has a file in both parts and is one object
            sql = ("SELECT count(DISTINCT substr(path, instr(path, 'Subsystems/'))) FROM files WHERE " + " OR ".join(
                f"(path LIKE '{p}Subsystems/%.xml' AND path NOT LIKE '{p}Subsystems/%/%')" for p in tops))
        ok, t, _ = call("bsl_sql", {"sql": sql})
    else:
        ok, t, _ = call("bsl_sql", {"sql": "SELECT count(*) FROM metadata_objects WHERE meta_type = ?1", "params": [k]})
    rows = R(t).get("rows")
    return int(rows[0][0]) if rows else None


def o12_sql(call, v, ctx):
    # one page of 1838 common module names overflows max_response_bytes (rows_truncated): pages of 500 by SQL OFFSET
    names, off = [], 0
    for _ in range(200):
        ok, t, _ = call("bsl_sql", {"sql": "SELECT name FROM metadata_objects WHERE meta_type = ?1 ORDER BY name LIMIT 500 OFFSET ?2",
                                    "params": [v["kind"], off], "limit": 500})
        rows = R(t).get("rows") or []
        names += [r[0] for r in rows]
        if len(rows) < 500 and not (rows and R(t).get("rows_truncated")):      # long names: a page may be cut by bytes
            break
        off += len(rows)
    p = v["prefix"].lower()
    return [n for n in names if str(n).lower().startswith(p)]


def o12_files(t, st, v, ctx):
    d = w.KIND_DIR[v["kind"]]
    out = {}
    for p in listed(t):
        m = re.fullmatch(rf"{d}/([^/]+)\.xml", lay.rel(p, ctx))
        if m:
            out.setdefault(m.group(1), set()).add(lay.origin(p, ctx))
    return named(out, ctx)


def listed(t):
    """list_files reply -> paths. A list over the limit comes as an object"""
    r = R(t)
    r = r if isinstance(r, list) else (r.get("files") or []) if isinstance(r, dict) else []
    return [str(s).split(" | ")[0] for s in r]


def named(got, ctx):
    """{name: origins of its files}: an object with a file in main is an object of main"""
    names = sorted(got)
    return lay.pack(names, ["main" if "main" in got[n] else "ext" if "ext" in got[n] else None for n in names], ctx)


def o13_run(call, v, ctx):
    parts = v["subsystem"].split("/")
    # 1.21.2 (#120): a nested subsystem is Subsystem.A.Subsystem.B; up to 1.21.1 only the leaf, Subsystem.B
    names = ["Subsystem." + ".Subsystem.".join(parts)] + ([f"Subsystem.{parts[-1]}"] if len(parts) > 1 else [])
    for name in names:
        rows, t = sql_rows(call, "SELECT dl.to_object FROM metadata_objects o LEFT JOIN data_links dl "
                                 "ON dl.from_object = o.full_name AND dl.link_kind = 'subsystem_content' "
                                 "WHERE o.full_name = ?1 ORDER BY dl.to_object", [name])
        if rows:
            break
    if rows is None:
        return None
    if not rows:
        return {"not_found": True}
    return sorted({r[0] for r in rows if r[0]})


def o13_xml(o, v):
    c = ch(ch(o, "Properties"), "Content")
    return sorted({txt(x) for x in (c if c is not None else []) if txt(x) and not txt(x).startswith("Subsystem.")})


def subsystem_xml_path(v):
    return "Subsystems/" + "/Subsystems/".join(v["subsystem"].split("/")) + ".xml"


def o14_run(call, v, ctx):
    items, t = paged(call, "find_references", {"object": v["object"], "section": "data_refs", "limit": 200},
                     "items", "items_has_more")
    if obj_missing(t):
        return {"not_found": True}
    names = {i["from_object"] for i in items if i.get("link_kind") == "subsystem_content"}
    if not names:
        return []
    # 1.21.2 (#120) names a nested subsystem by its chain: Subsystem.A.Subsystem.B = path A/B
    exact = {n[len("Subsystem."):].replace(".Subsystem.", "/") for n in names if ".Subsystem." in n}
    # so a bare name is a subsystem of the top level, even when a nested one has the same name
    return sorted(exact | {n.split(".", 1)[1] for n in names if ".Subsystem." not in n})


# ---------------------------------------------------------------- r2 object composition

def structure_run(narrow):
    def run(call, v, ctx):
        args = {"full_name": f"{v['kind']}.{v['name']}"}
        secs = ("attributes", "tabular_sections", "dimensions", "resources")
        ok, t, _ = call(GOS, {**args, **({"sections": list(secs)} if narrow else {})})
        if obj_missing(t):
            return {"not_found": True}
        return [x.get("name") if isinstance(x, dict) else x for sec in secs for x in gos_section(call, args, t, sec)]
    return run


def o22_run(call, v, ctx):
    args = {"full_name": v["object"], "include_xml": True}
    ok, t, _ = call(GOS, args)
    if obj_missing(t):
        return {"not_found": True}
    for sec in ("attributes", "dimensions", "resources"):
        for x in gos_section(call, args, t, sec):
            if str(x.get("name", "")).lower() == v["attribute"].lower():
                tx = x.get("type_xml")
                if tx is None:                          # an attribute of the extension: the type comes in Russian only
                    return types_en(x.get("type"))
                return sorted(strip_type(y) for y in (tx if isinstance(tx, list) else [tx]))
    return {"not_found": True}      # the structure lists every attribute: absence is explicit


O23_SQL = ("SELECT DISTINCT o.full_name FROM metadata_objects o, json_each(o.attributes_json, '$.' || s.sec) a, "
           "(SELECT 'attributes' sec UNION SELECT 'dimensions' UNION SELECT 'resources') s "
           "WHERE {eq}{flt} ORDER BY o.full_name")


def o23_args(flt=""):
    def args(v):
        n = v["attribute"]
        if n.isascii():
            return O23_SQL.format(eq="lower(json_extract(a.value, '$.name')) = lower(?1)", flt=flt), [n]
        return O23_SQL.format(eq="json_extract(a.value, '$.name') GLOB ?1", flt=flt), [glob_ci(n)]   # lower() is ASCII only
    return args


def o23_pick(rows, v):
    return sorted(r[0] for r in rows)


def section_run(full_fn, sec, narrow):
    """get_object_structure; the first call with or without sections, the rest of a long list by offset"""
    def run(call, v, ctx):
        args = {"full_name": full_fn(v)}
        ok, t, _ = call("get_object_structure", {**args, **({"sections": [sec]} if narrow else {})})
        if obj_missing(t):
            return {"not_found": True}
        return gos_section(call, args, t, sec)
    return run


def o26_run(call, v, ctx):
    ok, t, _ = call("get_object_profile", {"full_name": v["object"]})
    if obj_missing(t):
        return {"not_found": True}
    r = R(t)
    if r.get("forms_omitted") is True or r.get("forms_truncated"):    # the profile is over the byte budget: the forms alone
        ok, t2, _ = call("get_object_profile", {"full_name": v["object"], "sections": ["forms"]})
        r = R(t2)
        if r.get("forms") is None:
            return None
    return [f.get("form_name") for f in r.get("forms") or []]


def o27_run(call, v, ctx):
    ok, t, _ = call("get_object_structure", {"full_name": v["object"]})
    if obj_missing(t):
        return {"not_found": True}
    for sec in ("properties", "posting"):
        val = gos_dict(call, {"full_name": v["object"]}, t, sec).get(v["property"])
        if val is not None:
            return [val]
    if R(t).get("attributes") is None:      # common modules and services: no properties at all -> the object's XML
        def one(top):
            c, _ = read_whole(call, top + obj_xml(v["object"]))
            o = next(iter(ET.fromstring(c.encode("utf-8"))), None) if c else None
            val = txt(ch(ch(o, "Properties"), v["property"])) if o is not None else ""
            return [val] if val else []
        return each_part(call, v, ctx, one, first=True)
    return []


def o28_run(call, v, ctx):
    args = {"full_name": f"DefinedType.{v['name']}", "include_xml": True}
    ok, t, _ = call(GOS, args)
    if obj_missing(t):
        return {"not_found": True}
    tx = gos_section(call, args, t, "value_types_xml")
    return sorted(strip_type(x) for x in tx) if tx else sorted(type_en(x) for x in gos_section(call, args, t, "value_types"))


def o29_parse(o, v):
    b = ch(ch(o, "Properties"), "BasedOn")
    return sorted(txt(x) for x in (b if b is not None else []))


# ---------------------------------------------------------------- r3 text search

def text_lines(t, st, v, ctx):
    return lay.files(grep_hits(t), ctx)


def body_hits(t, st, v, ctx):
    out = set()
    for f, rows in (R(t).get("files") or {}).items():
        for s in rows:
            m = re.match(r"\s*([\wА-Яа-яЁё]+)\s*\(", str(s))
            if m:
                out.add((f, m.group(1)))
    return lay.files(sorted(out), ctx)


def count_norm(t, st, v, ctx):
    hits = grep_hits(t, ".bsl")
    return {"lines": len(hits), "files": len({f for f, _ in hits})}


def xml_run(narrow):
    def run(call, v, ctx):
        g = {"path_glob": "**/*.xml"} if narrow else {}
        files = set()
        for tool in ("grep_text", "grep_code"):         # Form.xml and templates are "text", object XML is "code"
            ok, t, _ = call(tool, {"pattern": v["pattern"], "limit": BIG, **g})
            files |= {f for f, _ in grep_hits(t, ".xml")}
        return lay.files(sorted(f for f in files if not f.endswith("ConfigDumpInfo.xml")), ctx)
    return run


# ---------------------------------------------------------------- r4 words

def sf_norm(t, st, v, ctx):
    r = R(t)
    # the search is by text, the question is about the words of the name: the same filter as for rlm
    return lay.files([[x["file_path"], x["name"]] for x in (r if isinstance(r, list) else []) if w.has_words(x["name"], v["words"])], ctx)


def st_words(words):
    """слово короче 3 букв search_terms не находит (так сказано в его подсказке), и AND с ним даёт пусто; его проверяет st_norm"""
    return [x for x in words if len(x) > 2] or words


def st_norm(t, st, v, ctx):
    out = []
    for x in R(t).get("results") or []:
        p, _, n = str(x.get("proc_key", "")).rpartition("::")
        if w.has_words(n, v["words"]):
            out.append([p, n])
    return lay.files(out, ctx)


def o42_filter(results, v):
    kinds = set(v.get("kinds") or [])
    out = []
    for x in results:
        if kinds and x.get("meta_type") not in kinds:
            continue
        by = x.get("matched_by") or []
        if v.get("match") == "name" and "name" not in by:
            continue
        if v.get("lang") and by and not {"name", "synonym" if v["lang"] == "ru" else f"synonym:{v['lang']}"} & set(by):
            continue                 # 1.22.0 names the language of the synonym: a match in another language is not asked for
        out.append(x["full_name"])
    return sorted(set(out))


def o42_literal(results, v):
    """name_like is a LIKE pattern: "_" of a Russian name (Отчет_6) and "%" match any character there. The question asks for
    the text itself"""
    q = v.get("query") or ""
    if not re.search(r"[_%]", q):
        return results
    return [x for x in results if not (x.get("name") or x.get("synonym"))
            or q.casefold() in f"{x.get('name') or ''}\n{x.get('synonym') or ''}".casefold()
            or any(str(b).startswith("synonym:") for b in x.get("matched_by") or [])]


def o42_run(call, v, ctx):
    """name_like gives at most 50 objects ("truncated": true): then the whole list is taken from the index by SQL, where LIKE ignores
    the case of Latin letters only, so the text is asked in three spellings"""
    ok, t, _ = call(GOS, {"name_like": v["query"], "names_only": True})
    got = o42_filter(o42_literal(R(t).get("results") or [], v), v)
    return o42_rest(call, v, got) if R(t).get("truncated") else got


def o42_rest(call, v, got):
    q = v["query"]; cols = ["name"] + (["synonym"] if v.get("match") != "name" else []); forms = list(dict.fromkeys((q, q.lower(), q.capitalize(), q.upper())))
    where = " OR ".join(f"instr({c}, ?{i}) > 0" for c in cols for i in range(1, len(forms) + 1))
    rows, _ = sql_rows(call, f"SELECT full_name, meta_type FROM metadata_objects WHERE {where} ORDER BY full_name", forms)
    kinds = set(v.get("kinds") or [])
    return None if rows is None else sorted(set(got) | {n for n, k in rows if not kinds or k in kinds})


def o42_run_kinds(call, v, ctx):
    res = []; cut = False
    for k in v.get("kinds") or []:
        ok, t, _ = call("get_object_structure", {"name_like": v["query"], "names_only": True, "meta_type": k})
        res += R(t).get("results") or []; cut = cut or R(t).get("truncated")
    got = o42_filter(o42_literal(res, v), v)
    return o42_rest(call, v, got) if cut else got


def files_of(t, st, v, ctx):
    return lay.files(sorted({f for f, _ in grep_hits(t)}), ctx)


# ---------------------------------------------------------------- r5 definitions

def o51_norm(t, st, v, ctx):
    return lay.files(sorted({x["file_path"] for x in R(t).get("functions") or []
                             if x.get("name", "").lower() == v["name"].lower()}), ctx)


def o52_run(call, v, ctx):
    return each_part(call, v, ctx, lambda top: exports(call, top + module_path(v["module"])))


def exports(call, path):
    ok, t, _ = call("get_file_summary", {"path": path})
    if obj_missing(t):
        return {"not_found": True}
    fs = R(t).get("functions") or []
    if fs and (R(t).get("functions_truncated") or all("args" not in x and "docstring" not in x for x in fs)):
        # a large module comes as a compact map (names and lines only) or cut by bytes: exports from the index table
        rows, _ = sql_rows(call, "SELECT name FROM exported_procs WHERE path = ?1 ORDER BY name", [path])
        return sorted(r[0] for r in rows or [])
    return sorted(x["name"] for x in fs
                  if re.search(r"\b(?:export|экспорт)\b", f"{x.get('args', '')} {x.get('docstring', '')}", re.I))


FLAGS = ("Global", "ClientManagedApplication", "Server", "ExternalConnection", "ClientOrdinaryApplication", "ServerCall",
         "Privileged")


def o53_parse(o, v):
    p = ch(o, "Properties")
    out = [f for f in FLAGS if txt(ch(p, f)) == "true"]
    r = txt(ch(p, "ReturnValuesReuse"))
    if r and r != "DontUse":
        out.append(f"ReturnValuesReuse={r}")
    return sorted(out)


# ---------------------------------------------------------------- r6 read

def o61_norm(t, st, v, ctx):
    r = R(t)
    for x in r if isinstance(r, list) else []:
        p = x.get("path") or x.get("file_path") or ""
        if lay.same_file(p, v["path"], v, ctx) and x.get("name", "").lower() == v["method"].lower():
            ans = {"start": x["line_start"], "end": x["line_end"]}
            if x.get("body"):
                ans["text"] = x["body"]
            return lay.told(ans, lay.origin(p, ctx), ctx)
    if isinstance(r, list) and not r and J(t).get("hint"):
        return {"not_found": True}    # "0 символов с таким ТОЧНЫМ именем"
    if isinstance(r, list):
        return {"start": None, "end": None}   # the file is not among the locations (the list is capped): no answer
    return None


def o62_run(call, v, ctx):
    def one(top):
        path = top + v["path"]
        ok, t, _ = call("get_file_summary", {"path": path})
        if obj_missing(t):
            return {"not_found": True}
        cut = file_functions(call, path, t)
        return sorted(set(cut)) if cut is not None else sorted({x["name"] for x in R(t).get("functions") or []})
    return each_part(call, v, ctx, one) if lay.both_parts(v) else of_file(one(here("", v, ctx)), v, ctx)


def of_file(ans, v, ctx):
    """the answer of a call that named one file"""
    return lay.told(ans, "ext" if lay.is_ext(v) else "main", ctx)


def o63_norm(t, st, v, ctx, sliced):
    if obj_missing(t):
        return {"not_found": True}
    r = R(t)
    c = r.get("content")
    if c is None:
        return None
    lines = c.replace("\r\n", "\n").split("\n")
    if not sliced:
        lines = lines[v["from"] - 1:v["to"]]
    if not lines or lines == [""]:
        total = r.get("lines_total")
        if isinstance(total, int) and total < v["from"]:
            return {"out_of_range": True}      # the range starts after the last line of the file (lines_total)
        return None
    return of_file({"text": "\n".join(lines)}, v, ctx)


def o64_norm(t, st, v, ctx):
    if obj_missing(t):
        return {"not_found": True}
    p = J(t).get("procedure")
    return of_file([p.get("name", "") if isinstance(p, dict) else ""], v, ctx)


# ---------------------------------------------------------------- r7 calls

def callers_norm(t, st, v, ctx):
    r = R(t)
    return lay.files(sorted({(x["path"], override(x) or x.get("caller") or "") for x in (r if isinstance(r, list) else [])
                             if x.get("path") and (override(x) or not x.get("kind"))}), ctx)


def callers_glob(call, v, ctx):
    """the method lies in one module; an adopted module has a file in both parts, each is a glob of its own"""
    got = []
    for top, o in parts(v, ctx):
        ok, t, _ = call("get_callers", {"function_name": v["method"], "callee_path_glob": top + module_path(v["module"]), "limit": 5000})
        got.append((callers_norm(t, None, v, ctx), o))
    return lay.merge(got, ctx) if lay.ext_name(ctx) else got[0][0]


def override(x):
    """a row of a method that intercepts the asked one in the extension: get_callers names it in extension_proc, get_call_tree
    only in the text of the caller -> its name, else None"""
    if x.get("kind") == "extension_override_target" and x.get("extension_proc"):
        return x["extension_proc"]
    m = re.match(r"Процедура перехвачена расширением: «([^»]+)»", str(x.get("caller") or ""))
    return m.group(1) if m else None


def callers_by_name(t, st, v, ctx):
    """without callee_path_glob the list covers every method of that name: keep calls written M.Method to our module
    and bare calls inside the module itself (the edge carries the callee as written). An intercepting method lies in the
    module of the same path"""
    r = R(t)
    q, own = f"{v['module']}.{v['method']}".lower(), module_path(v["module"])
    out = set()
    for x in r if isinstance(r, list) else []:
        if x.get("path") and override(x) and lay.rel(x["path"], ctx) == own:
            out.add((x["path"], override(x)))
        if x.get("kind") or not x.get("path"):
            continue
        p, c = x["path"], str(x.get("callee", "")).lower()
        if c in (q, f"module{q}", f"модуль{q}") or (c == v["method"].lower() and lay.rel(p, ctx) == own):
            # ModuleX = Common.CommonModule("X"); МодульX = ОбщегоНазначения.ОбщийМодуль("X")
            out.add((p, x.get("caller") or ""))
    return lay.files(sorted(out), ctx)


def o72_norm(t, st, v, ctx):
    d = J(t)
    if d.get("found") is False:
        return {"not_found": True}
    r = d.get("result")
    out = set()
    for x in r if isinstance(r, list) else []:
        if not lay.same_file(x.get("path", ""), v["path"], v, ctx) or x.get("caller", "").lower() != v["method"].lower():
            continue
        cp = x.get("callee_path")
        if not cp:
            continue                                     # unresolved / platform: not compared
        cp = lay.rel(cp, ctx)
        written = str(x.get("override_target") or x["callee"]).split(".")     # 1.26.0 names the original of ПродолжитьВызов() in override_target
        name = written[-1]
        m = re.fullmatch(r"CommonModules/([^/]+)/Ext/Module\.bsl", cp)
        mm = re.fullmatch(r"([A-Za-z]+)/([^/]+)/Ext/ManagerModule\.bsl", cp)
        if cp == v["path"] and len(written) == 1:
            out.add(name)                                # local call
        elif m and len(written) == 2 and written[0].lower() == m.group(1).lower():
            out.add(f"{m.group(1)}.{name}")              # M.Method as written; calls through a module variable are not compared
        elif (mm and mm.group(1) in w.DIR_KIND and len(written) == 3 and written[1].lower() == mm.group(2).lower()
              and (written[0].lower() == mm.group(1).lower() or w.ru_manager(written[0]) == w.DIR_KIND[mm.group(1)])):
            out.add(f"{w.DIR_KIND[mm.group(1)]}.{mm.group(2)}.{name}")   # Catalogs.X.Method -> Catalog.X.Method (singular kind)
    return of_file(sorted(out), v, ctx)


def o73_norm(t, st, v, ctx):
    # "Платформа вызывает по соглашению: ...", "Подписка на событие ..." stand for the platform, not for a calling procedure
    return lay.files([[e["path"], override(e) or e.get("caller", "")] for e in R(t).get("edges") or []
                      if e.get("path") and (override(e) or re.fullmatch(r"\w*", str(e.get("caller") or "")))], ctx)


def tree_glob(call, v, ctx):
    """the tree starts from a name alone, so namesakes of the root come in too ("ambiguous_name", its hint: get_callers with
    callee_path_glob). Here every level asks the callers of the very methods found one level below, each by its file"""
    rows, todo, seen = [], [(top + module_path(v["module"]), v["method"]) for top, _ in parts(v, ctx)], set()
    for _ in range(v.get("depth", 2)):
        found = []
        for path, method in todo:
            if (path, method.casefold()) in seen:
                continue
            seen.add((path, method.casefold()))
            r = R(call("get_callers", {"function_name": method, "callee_path_glob": path, "limit": 5000})[1])
            found += [(x["path"], override(x) or x.get("caller") or "") for x in (r if isinstance(r, list) else [])
                      if x.get("path") and (override(x) or not x.get("kind"))]
        rows += found
        todo = [x for x in dict.fromkeys(found) if x[1]]
    return lay.files(sorted(set(rows)), ctx)


def o74_norm(t, st, v, ctx):
    r = R(t)
    if flag_missing(r):                       # from_found / to_found == false: no such function, not "no path"
        return {"not_found": True}
    if "found" not in r:
        return None
    return {"reachable": bool(r["found"]), "len": len(r.get("path") or []) if r["found"] else None}


def path_bsl(call, v, ctx):
    """a key is <path in the index>::<method>: the called module is looked for in main, then in the extension"""
    a = None
    for top, _ in parts({}, ctx):
        ok, t, st = call("find_path_bsl", {"from": f"{here(v['from_path'], v, ctx)}::{v['from']}",
                                           "to": f"{top}{module_path(v['to_module'])}::{v['to']}", "max_depth": 5})
        b = o74_norm(t, st, v, ctx)
        a = b if a is None or not (isinstance(b, dict) and b.get("not_found")) else a
        if isinstance(a, dict) and a.get("reachable"):
            break
    return a


def or_no_module(run):
    """no calls found: only then one more call tells a missing module from a method nobody calls"""
    def fn(call, v, ctx):
        ans = run(call, v, ctx)
        return {"not_found": True} if w.unwrap(ans)[0] == [] and no_module(call, v["module"]) else ans
    return fn


def callers_plain(call, v, ctx):
    ok, t, st = call("get_callers", {"function_name": v["method"], "limit": 5000})
    return callers_by_name(t, st, v, ctx)


def o75_run(call, v, ctx):
    """callee='M.Method' finds only calls written that way, a bare name only bare calls: both, bare ones from the module itself"""
    place = {"in_loop": True} if v["place"] == "loop" else {"in_exception": True}
    own, out = module_path(v["module"]), set()
    for callee in (f"{v['module']}.{v['method']}", v["method"]):
        ok, t, _ = call("query_call_sites", {"callee": callee, "limit": 500, **place})
        calls = J(t).get("calls") or []
        if J(t).get("candidates_truncated"):
            # more than 50 candidate modules: the hint says narrow by path -> caller files from get_callers, one call each
            files = set()
            for top, _ in parts(v, ctx):
                ok, t2, _ = call("get_callers", {"function_name": v["method"], "callee_path_glob": top + own, "limit": 5000})
                r2 = R(t2)
                files |= {x["path"] for x in (r2 if isinstance(r2, list) else []) if x.get("path") and not x.get("kind")}
            calls = []
            for f in sorted(files):
                ok, t3, _ = call("query_call_sites", {"callee": callee, "path": f, "limit": 500, **place})
                calls += J(t3).get("calls") or []
        for x in calls:
            p = x["path"]
            if callee == v["method"] and lay.rel(p, ctx) != own:
                continue
            out.add((p, x.get("caller", ""), x["line"]))
    return lay.files(sorted(out), ctx)


# ---------------------------------------------------------------- r8 object usage

def ref_obj(v):
    return v.get("object_ru") if v.get("spelling") == "ru" and v.get("object_ru") else v["object"]


def o81_run(section):
    def run(call, v, ctx):
        if section:
            items, t = paged(call, "find_references", {"object": ref_obj(v), "section": "code_usages", "limit": 200},
                             "items", "items_has_more")
        else:
            ok, t, _ = call("find_references", {"object": ref_obj(v), "limit": 200})
            items = (R(t).get("code_usages") or {}).get("sample") or []
        if obj_missing(t):
            return {"not_found": True}
        return lay.files(sorted({i["file_path"] for i in items if section != "query" or i.get("usage_kind") == "query"}), ctx)
    return run


RU_OF = {k: ru for ru, k in reversed(w.KIND_RU.items())}
# a line of a query text: a '|' continuation line, or a quoted line with a query word; the same rule as for mcp-1c and EDT-MCP.
# ИЗ, ГДЕ, ССЫЛКА count in capitals only: in lower case they are plain words of a message
QWORD_RX = re.compile(r"(?<!\w)(?:(?i:SELECT|ВЫБРАТЬ|FROM|JOIN|СОЕДИНЕНИЕ|WHERE|REFS)|ИЗ|ГДЕ|ССЫЛКА)(?!\w)")


def query_line(s):
    return bool(re.match(r"\s*\|", s)) or ('"' in s and bool(QWORD_RX.search(s)))


def query_grep(call, v, ctx):
    """'Kind.Name' in the lines of query texts. Nothing found: one more call tells a missing object from an unused one"""
    kind, _, name = v["object"].partition(".")
    kinds = f"(?:{kind}|{RU_OF.get(kind, kind)})"
    ok, t, _ = call("grep_code", {"regex": rf"(?i)(?:^|[^\w.]){kinds}\s*\.\s*{re.escape(name)}(?:\W|$)", "path_glob": "**/*.bsl", "limit": BIG})
    r = R(t)
    if not isinstance(r, dict) or "files" not in r:
        return None
    rx = re.compile(rf"(?<![\w.]){kinds}\s*\.\s*{re.escape(name)}(?!\w)", re.I)
    out = []
    for f, lines in (r["files"] or {}).items():
        code = [re.split(r"(?<!:)//", str(s).partition(":")[2])[0] for s in lines]       # '12: text' without its comment
        if any(query_line(s) and rx.search(s) for s in code):
            out.append(f)
    if not out:
        rows, _ = sql_rows(call, "SELECT full_name FROM metadata_objects WHERE full_name_key = ?1", [v["object"].lower()])
        if rows == []:
            return {"not_found": True}
    return w.with_partial(lay.files(sorted(out), ctx), "truncated: true" if r.get("truncated") else None)


def o83_refs(call, v, ctx):
    items, t = paged(call, "find_references", {"object": v["object"], "section": "data_refs", "limit": 200},
                     "items", "items_has_more")
    if obj_missing(t):
        return {"not_found": True}
    return sorted({i["from_object"] for i in items if i.get("link_kind") in REF_IN_KINDS and i["from_object"] != v["object"]})


def field_objects(call, obj):
    """objects the fields of obj refer to, by get_object_structure: the reply of data links collapses a long composite type"""
    args = {"full_name": obj, "include_xml": True}
    ok, t, _ = call(GOS, args)
    fields = [x for sec in ("attributes", "dimensions", "resources") for x in gos_section(call, args, t, sec)]
    for ts in gos_section(call, args, t, "tabular_sections"):
        fields += ts.get("columns") or ts.get("attributes") or []
    out = set()
    for x in fields:
        tx = x.get("type_xml")
        for y in types_en(x.get("type")) if tx is None else tx if isinstance(tx, list) else [tx]:
            y = strip_type(y)
            if "." in y and not y.startswith("Characteristic."):
                out.add(w.kind_name(y))
    return out


def links_run(direction, kinds, field):
    def run(call, v, ctx):
        obj = v.get("object") or v.get("plan") and f"ExchangePlan.{v['plan']}"
        items, t = paged(call, "get_data_links", {"object": obj, "direction": direction, "limit": 1000},
                         direction, f"{direction}_has_more")
        if obj_missing(t):
            return {"not_found": True}
        # '*DefinedType.X' marks a field typed by a defined type, '*Multiple' stands for a field of more than 30 types
        links = [i[field] for i in items if i.get("link_kind") in kinds and i[field] != obj]
        got = {x.lstrip("*") for x in links if x != "*Multiple"}
        if "*Multiple" in links:
            got |= {n for n in field_objects(call, obj) if n != obj}
        return sorted(got)
    return run


def o85_norm(t, st, v, ctx):
    r = R(t)
    if flag_missing(r) or (obj_missing(t) and "path" not in r):
        return {"not_found": True}
    if "found" not in r:
        return None
    path = r.get("path") or []
    if any(e.get("link_kind") not in REF_IN_KINDS for e in path):
        return {"reachable": bool(r["found"]), "len": None}   # goes through register records or the like: a real path, but
    return {"reachable": bool(r["found"]), "len": data_hops(path) if r["found"] else None}   # not of references, so no length


def data_hops(path):
    """edges of a data path that end in a data object. A hop into a defined type ('*DefinedType.X' -> X's content) is
    not a step to another data object: rlm's adapter (n_data_path) drops those hops the same way."""
    return len([e for e in path if not str(e.get("to_object", "")).lstrip("*").startswith("DefinedType.")])


# ---------------------------------------------------------------- r9-r10 subscriptions, posting

EVENT_RU = {"BeforeWrite": "ПередЗаписью", "OnWrite": "ПриЗаписи", "Posting": "ОбработкаПроведения",
            "UndoPosting": "ОбработкаУдаленияПроведения", "BeforeDelete": "ПередУдалением", "OnCopy": "ПриКопировании",
            "Filling": "ОбработкаЗаполнения", "FillCheckProcessing": "ОбработкаПроверкиЗаполнения",
            "OnSetNewNumber": "ПриУстановкеНовогоНомера", "OnSetNewCode": "ПриУстановкеНовогоКода",
            "ChoiceDataGetProcessing": "ОбработкаПолученияДанныхВыбора", "FormGetProcessing": "ОбработкаПолученияФормы",
            "PresentationGetProcessing": "ОбработкаПолученияПредставления",
            "PresentationFieldsGetProcessing": "ОбработкаПолученияПолейПредставления", "OnReadAtServer": "ПриЧтенииНаСервере",
            "AfterWrite": "ПослеЗаписи", "OnSendDataToMaster": "ПриОтправкеДанныхГлавному",
            "OnSendDataToSlave": "ПриОтправкеДанныхПодчиненному", "OnSendNodeDataToSlave": "ПриОтправкеДанныхУзлаПодчиненному",
            "OnReceiveDataFromMaster": "ПриПолученииДанныхОтГлавного",
            "OnReceiveDataFromSlave": "ПриПолученииДанныхОтПодчиненного",
            "BeforeDeleteAtServer": "ПередУдалениемНаСервере", "OnCopyAtServer": "ПриКопированииНаСервере"}


def subs_filter(subs, v, ctx):
    ev = v.get("event")
    # events come in Russian on English code (#89): the filter for mode 0 compares both spellings
    got = {}
    for s in subs:
        if not ev or s.get("event") in (ev, EVENT_RU.get(ev)):       # owner: the folder of the part: '' or 'base', 'extensions/<Name>'
            o = None if s.get("owner") is None else "ext" if s["owner"].startswith("extensions/") else "main"
            got.setdefault(s["name"], set()).add(o)
    return named(got, ctx)


def no_module(call, name):
    """is there no common module of this name? For a filter by module: its empty reply is the same for a missing one"""
    rows, _ = sql_rows(call, "SELECT full_name FROM metadata_objects WHERE full_name = ?1", [f"CommonModule.{name}"])
    return rows == []


def subs_run(args_fn):
    """all pages: the page is measured in bytes, a Russian list is cut about twice as early"""
    def run(call, v, ctx):
        subs, t = paged(call, "get_event_subscriptions", args_fn(v), "subscriptions", "subscriptions_has_more")
        if obj_missing(t) or not subs and v.get("handler_module") and no_module(call, v["handler_module"]):
            return {"not_found": True}
        return subs_filter(subs, v, ctx)
    return run


def o101_norm(t, st, v, ctx):
    if obj_missing(t):
        return {"not_found": True}
    return list(R(t).get("writes_to") or [])


def o102_norm(t, st, v, ctx):
    if obj_missing(t):
        return {"not_found": True}
    return list(R(t).get("writers") or [])


def o103_run(call, v, ctx):
    args = {"object": f"Document.{v['document']}"}
    ok, t, _ = call("posting_map", args)
    if obj_missing(t):
        return {"not_found": True}
    wr = R(t).get("writes") or {}
    rows, n = list(wr.get("rows") or []), 0
    while (wr.get("rows_truncated") or wr.get("has_more")) and len(rows) < (wr.get("total") or 0) and n < 50:      # pages since 1.26.0
        ok, t, _ = call("posting_map", {**args, "writes_offset": len(rows)})        # by the rows received: the byte cut comes after next_offset
        wr, n = R(t).get("writes") or {}, n + 1
        if not wr.get("rows"):
            raise RuntimeError(f"posting_map: no rows from offset {len(rows)}: {t[:200]}")
        rows += wr["rows"]
    regs = {}
    for x in rows:
        if x.get("register"):
            regs.setdefault(str(x["register"]).split(".")[-1], set()).add(lay.origin(x.get("file"), ctx))
    return named(regs, ctx)


# ---------------------------------------------------------------- r11-r13 forms, templates, roles

def one_form(call, args, r):
    """handlers of one form; over the byte budget ci gives counters by element instead: then one call per element"""
    if r.get("handlers_included") is not False or r.get("handlers"):
        return r.get("handlers") or []
    out = []
    for el in r.get("handlers_by_element") or {}:
        ok, t, _ = call("get_form_handlers", {**args, "element": el})
        out += R(t).get("handlers") or []
    return out


def form_run(args_fn):
    def run(call, v, ctx):
        args = args_fn(v)
        ok, t, _ = call("get_form_handlers", args)
        return form_handlers(t, v, call, args)
    return run


def form_handlers(t, v, call, args):
    r = R(t)
    if obj_missing(t):
        return {"not_found": True}
    forms = r.get("forms")
    if forms is None:                               # one form asked
        hs = one_form(call, args, r)
    else:
        want = v.get("form") or (forms[0]["form_name"] if len(forms) == 1 else None)
        f = [x for x in forms if x.get("form_name") == want]
        if not f:
            return {"not_found": True} if forms else None
        if r.get("handlers_included") is False:     # the forms came as a list of names and counters
            args = {**args, "form_name": want}
            ok, t, _ = call("get_form_handlers", args)
            hs = one_form(call, args, R(t))
        else:
            hs = f[0].get("handlers") or []
    return sorted({h["handler"] for h in hs if h.get("kind") != "command"})


def o121_norm(t, st, v, ctx):
    k, n = v["owner"].split(".", 1)
    pre = f"{w.KIND_DIR[k]}/{n}/Templates/"
    out = {}
    for raw in listed(t):
        p = lay.rel(raw, ctx)
        if p.startswith(pre) and p.endswith(".xml") and "/" not in p[len(pre):]:
            out.setdefault(p[len(pre):-4], set()).add(lay.origin(raw, ctx))
    return named(out, ctx)


def o121_run(call, v, ctx):
    k, n = v["owner"].split(".", 1)
    ok, t, _ = call("list_files", {"pattern": both(f"{w.KIND_DIR[k]}/{n}/Templates/*.xml", v, ctx), "limit": 5000})
    out = o121_norm(t, None, v, ctx)
    if not w.unwrap(out)[0]:          # nothing under Templates: does the owner exist at all?
        for top, _ in parts(v, ctx):
            ok2, t2, _ = call("stat_file", {"path": f"{top}{w.KIND_DIR[k]}/{n}.xml"})
            r2 = R(t2)
            if not (r2.get("exists") is False or obj_missing(t2)):
                return out
        return {"not_found": True}
    return out


def dcs_full(v):
    return f"{v['owner']}.Template.{v['template']}"


def dcs_schema(t):
    if obj_missing(t) or J(t).get("error"):
        return None
    s = R(t).get("schemas") or []
    return s[0] if s else None


def o122_run(narrow):
    def run(call, v, ctx):
        full, only = {"full_name": dcs_full(v)}, {"sections": ["parameters"], "include_query": False}
        ok, t, _ = call("get_dcs_schema", {**full, **(only if narrow else {})})
        s = dcs_schema(t)
        if s is None:
            return {"not_found": True} if obj_missing(t) or R(t).get("error") else None
        if s.get("parameters_omitted") is True and not narrow:       # a schema over the byte budget comes without the section
            ok, t, _ = call("get_dcs_schema", {**full, **only})
            s = dcs_schema(t) or {}
        if s.get("parameters_omitted") is True:
            return None
        return lay.told(sorted({p["name"] for p in s.get("parameters") or []}), lay.origin(s.get("content_file"), ctx), ctx)
    return run


def o123_norm(t, st, v, ctx):
    s = dcs_schema(t)
    if s is None:
        return {"not_found": True} if obj_missing(t) or R(t).get("error") else None
    return lay.told(sorted(set(s.get("reads") or [])), lay.origin(s.get("content_file"), ctx), ctx)


def o131_norm(t, st, v, ctx):
    r = R(t)
    if obj_missing(t):
        return {"not_found": True}
    right = v["right"]
    out = {x["role"] for x in r.get("roles") or [] if right in (x.get("rights") or [])}
    denied = {x["role"] for x in r.get("explicit_denials") or [] if right in (x.get("rights") or [])}
    out |= {x for x in r.get("roles_with_new_object_defaults") or [] if x not in denied}
    return sorted(out)


def o131_run(call, v, ctx):
    args = {"object": v["object"]}
    ok, t, _ = call("get_role_rights", args)
    ans = o131_norm(t, None, v, ctx)
    if not isinstance(ans, list) or not R(t).get("roles_truncated"):
        return ans
    # the role list is cut by bytes: the explicit rights of the same index by SQL
    rows, _ = sql_rows(call, "SELECT DISTINCT role_name FROM role_rights WHERE object_name = ?1 AND right_name = ?2 ORDER BY role_name",
                       [R(t).get("object") or v["object"], v["right"]])
    return sorted(set(ans) | {r[0] for r in rows or []})


def o132_run(call, v, ctx):
    out, off = set(), 0
    for _ in range(300):
        ok, t, _ = call("get_role_rights", {"role": v["role"], "limit": 100, **({"offset": off} if off else {})})
        r = R(t)
        if obj_missing(t) or (not off and not r.get("objects") and re.search(r"not found|не найден", t, re.I)):
            return {"not_found": True}
        objs = r.get("objects") or []
        for o in objs:
            name = o.get("object") if isinstance(o, dict) else o
            rights = o.get("rights") if isinstance(o, dict) else None
            if rights is None or rights:
                out.add(".".join(str(name).split(".")[:2]))
        nxt = r.get("objects_next_offset")
        if not nxt or not objs:
            break
        off = nxt
    return sorted(w.kind_name(x) for x in out)


# ---------------------------------------------------------------- r14 queries

QKINDS = ("ChartOfCharacteristicTypes|InformationRegister|AccumulationRegister|AccountingRegister|DocumentJournal|"
          "ChartOfCalculationTypes|CalculationRegister|FilterCriterion|Sequence|"
          "ChartOfAccounts|BusinessProcess|ExchangePlan|Catalog|Document|Constant|Enum|Task|"
          "ПланВидовХарактеристик|РегистрСведений|РегистрНакопления|РегистрБухгалтерии|ЖурналДокументов|ПланСчетов|"
          "ПланВидовРасчета|РегистрРасчета|Последовательность|КритерийОтбора|БизнесПроцесс|ПланОбмена|Справочник|Документ|Константа|Перечисление|Задача")
Q_RX = re.compile(rf"(?<![\wА-Яа-яЁё.])({QKINDS})\.([\wА-Яа-яЁё]+)", re.I)


def o141_run(call, v, ctx):
    # lines of query texts: continuation lines (|...) and the opening line of a query or of a part of it ("SELECT, "{LEFT JOIN)
    rx = (r'(?i)^\s*\|.*|"\s*\{?\s*(SELECT|FROM|LEFT|RIGHT|INNER|FULL|JOIN|UNION|WHERE|'
          r'ВЫБРАТЬ|ИЗ|ЛЕВОЕ|ПРАВОЕ|ВНУТРЕННЕЕ|ПОЛНОЕ|СОЕДИНЕНИЕ|ОБЪЕДИНИТЬ|ГДЕ)\b.*')
    path = here(v["path"], v, ctx)
    ok, t, _ = call("grep_code", {"regex": rx, "path_glob": path, "limit": BIG})
    r = R(t)
    if not (r.get("files") or {}) and r.get("search_usage", {}).get("files", 1) == 0:
        ok2, t2, _ = call("stat_file", {"path": path})
        if R(t2).get("exists") is False or obj_missing(t2):
            return {"not_found": True}
    names = set()
    for f, lines in (r.get("files") or {}).items():
        for s in lines:
            code = str(s).split(":", 1)[1] if ":" in str(s) else str(s)
            code = code.split("//")[0]
            for m in Q_RX.finditer(code):
                names.add(w.kind_name(f"{m.group(1)}.{m.group(2)}"))
    if not names:
        return of_file([], v, ctx)
    # keep the names the index knows as objects (the truth also takes only existing objects)
    ph = ",".join(f"?{i + 1}" for i in range(len(names)))
    rows, t = sql_rows(call, f"SELECT full_name FROM metadata_objects WHERE full_name_key IN ({ph}) ORDER BY full_name",
                       sorted({n.lower() for n in names}))
    return of_file(sorted(r[0] for r in rows or []), v, ctx)


# ---------------------------------------------------------------- r19 integrations

def o191_parse(o, v):
    out = []
    for tp in children(o, "URLTemplate"):
        tpl = txt(ch(ch(tp, "Properties"), "Template"))
        for m in children(tp, "Method"):
            p = ch(m, "Properties")
            out.append(f"{tpl} {txt(ch(p, 'HTTPMethod'))} {txt(ch(p, 'Handler'))}")
    return sorted(out)


def o192_parse(o, v):
    return sorted(f"{txt(ch(ch(op, 'Properties'), 'Name'))}:{txt(ch(ch(op, 'Properties'), 'ProcedureName'))}"
                  for op in children(o, "Operation"))


def o193_norm(t, st, v, ctx):
    if obj_missing(t):
        return {"not_found": True}
    m = ((R(t).get("attributes") or {}).get("properties") or {}).get("MethodName")
    return [re.sub(r"^CommonModule\.", "", m)] if m else []


def o194_args(v):
    # LIKE takes "_" of a module name for any character: the prefix is compared literally for such names
    m = "json_extract(attributes_json, '$.properties.MethodName')"
    cond = (f"{m} LIKE 'CommonModule.' || ?1 || '.%'" if v["module"].isascii() else
            f"substr({m}, 1, length(?1) + 14) = 'CommonModule.' || ?1 || '.'")
    return f"SELECT full_name FROM metadata_objects WHERE meta_type = 'ScheduledJob' AND {cond} ORDER BY full_name", [v["module"]]


def o194_run(call, v, ctx):
    rows, t = sql_rows(call, *o194_args(v))
    if rows == [] and no_module(call, v["module"]):
        return {"not_found": True}
    return None if rows is None else sorted(r[0].split(".", 1)[1] for r in rows)


def o196_run(call, v, ctx):
    items, t = paged(call, "find_references", {"object": v["object"], "section": "data_refs", "limit": 200},
                     "items", "items_has_more")
    if obj_missing(t):
        return {"not_found": True}
    return sorted({i["from_object"].split(".", 1)[1] for i in items if i.get("link_kind") == "functional_option_content"})


def o196_args(v):
    sub = "to_object LIKE ?1 || '.%'" if v["object"].isascii() else "substr(to_object, 1, length(?1) + 1) = ?1 || '.'"
    return ("SELECT DISTINCT from_object FROM data_links WHERE link_kind = 'functional_option_content' "
            f"AND (to_object = ?1 OR {sub}) ORDER BY from_object"), [v["object"]]


def o196_pick(rows, v):
    return sorted({r[0].split(".", 1)[1] for r in rows})


def o197_parse(o, v):
    return [txt(ch(ch(o, "Properties"), "Namespace"))]


# ---------------------------------------------------------------- the table

S = lambda **kw: kw
GOS = "get_object_structure"

ADAPTERS = {
    # r1
    "O1.1": [S(mode="0", tool="bsl_sql", run=o11_run, note="COUNT по metadata_objects; Subsystem - по files (верхний уровень)")],
    "O1.2": [S(mode="0", tool="bsl_sql", run=o12_sql, note="все имена вида, префикс на клиенте"),
             S(mode="F", tool="list_files", args=lambda v, c: {"pattern": both(f"{w.KIND_DIR[v['kind']]}/{v['prefix']}*.xml", v, c), "limit": 5000},
               norm=o12_files)],
    "O1.3": [S(mode="0", tool="bsl_sql", run=o13_run, note="data_links subsystem_content по полной цепочке (1.21.2), иначе по листу пути: до 1.21.1 одноимённые вложенные подсистемы слиты"),
             read_xml_variant(subsystem_xml_path, o13_xml, "read_file XML подсистемы по пути A/Subsystems/B + Content на клиенте")],
    "O1.4": [S(mode="0", tool="find_references", run=o14_run, note="data_refs subsystem_content")],
    # r2
    "O2.1": [S(mode="0", tool=GOS, run=structure_run(False)), S(mode="F", tool=GOS, run=structure_run(True))],
    "O2.2": [S(mode="0", tool=GOS, run=o22_run,
               note="include_xml: type_xml по-английски; у реквизитов расширения его нет - русская запись типа переведена")],
    "O2.3": [sql_variant("0", o23_args(), o23_pick),
             sql_variant("F", o23_args(" AND o.meta_type IN (%s)" % ",".join(f"'{k}'" for k in DATA_KINDS)), o23_pick)],
    "O2.4": [S(mode="0", tool=GOS, run=section_run(lambda v: f"Enum.{v['name']}", "enum_values", False))],
    "O2.5": [S(mode="0", tool=GOS, run=section_run(lambda v: v["object"], "predefined", False))],
    "O2.6": [S(mode="0", tool="get_object_profile", run=o26_run)],
    "O2.7": [S(mode="0", tool=GOS, run=o27_run, note="properties + posting; у общего модуля свойств нет - read_file XML")],
    "O2.8": [S(mode="0", tool=GOS, run=o28_run,
               note="include_xml: value_types_xml по-английски (value_types по-русски)")],
    "O2.9": [read_xml_variant(lambda v: f"Documents/{v['document']}.xml", o29_parse,
                              "get_object_structure не отдаёт BasedOn: read_file XML + разбор на клиенте")],
    # r3
    "O3.1": [S(mode="0", tool="grep_code", args=lambda v, c: {"pattern": v["pattern"], "limit": BIG}, norm=text_lines),
             S(mode="F", tool="grep_code", args=lambda v, c: {"pattern": v["pattern"], "language": "bsl", "limit": BIG}, norm=text_lines)],
    "O3.2": [S(mode="0", tool="grep_code", args=lambda v, c: {"regex": v["regex"], "limit": BIG}, norm=text_lines)],
    "O3.3": [S(mode="F", tool="grep_code", args=lambda v, c: {"pattern": v["pattern"], "path_glob": both(v["scope_glob"], v, c), "limit": BIG},
               norm=text_lines)],
    "O3.4": [S(mode="0", tool="grep_body", args=lambda v, c: {"pattern": v["pattern"], "limit": BIG}, norm=body_hits),
             S(mode="F", tool="grep_body", args=lambda v, c: {"pattern": v["pattern"], "language": "bsl", "limit": BIG}, norm=body_hits)],
    "O3.6": [S(mode="0", tool="grep_code", args=lambda v, c: {"pattern": v["pattern"], "limit": BIG}, norm=count_norm,
               note="строки и файлы .bsl из выдачи; при обрезке по бюджету ответа - нижняя граница")],
    "O3.7": [S(mode="0", tool="grep_text+grep_code", run=xml_run(False)),
             S(mode="F", tool="grep_text+grep_code", run=xml_run(True), note="path_glob **/*.xml")],
    # r4
    "O4.1": [S(mode="0", tool="search_function", args=lambda v, c: {"query": " ".join(v["words"]), "limit": BIG}, norm=sf_norm,
               note="search_function; все слова в имени - на клиенте"),
             S(mode="0", tool="search_terms", args=lambda v, c: {"query": " AND ".join(st_words(v["words"])), "limit": 200}, norm=st_norm,
               note="search_terms, слова от 3 букв через AND, предел сервера 200; все слова в имени - на клиенте")],
    "O4.2": [S(mode="0", tool=GOS, run=o42_run,
               note="name_like без meta_type; виды и matched_by=name - на клиенте; больше 50 - список из индекса (bsl_sql)"),
             S(mode="F", tool=GOS, run=o42_run_kinds, note="name_like + meta_type: один вызов на каждый вид из kinds")],
    "O4.3": [S(mode="0", tool="grep_code", args=lambda v, c: {"regex": rf"(?i)^\s*#(?:Region|Область)\s+{re.escape(v['region'])}\b", "limit": BIG},
               norm=files_of)],
    "O4.4": [S(mode="0", tool="search_terms", args=lambda v, c: {"query": v["query"], "limit": 10}, norm=st_norm)],
    # r5
    "O5.1": [S(mode="0", tool="find_symbol", args=lambda v, c: {"name": v["name"], "limit": 500}, norm=o51_norm),
             S(mode="F", tool="find_symbol", args=lambda v, c: {"name": v["name"], "language": "bsl", "limit": 500}, norm=o51_norm)],
    "O5.2": [S(mode="0", tool="get_file_summary", run=o52_run,
               note="крупный модуль приходит компактной картой без признака Export - тогда bsl_sql по exported_procs")],
    "O5.3": [read_xml_variant(lambda v: f"CommonModules/{v['module']}.xml", o53_parse,
                              "get_object_structure не отдаёт свойства общего модуля: read_file XML + разбор", first=True)],
    # r6
    "O6.1": [S(mode="0", tool="get_function", args=lambda v, c: {"name": v["method"]}, norm=o61_norm,
               note="тёзки: из локаций выбирается строка нужного файла"),
             S(mode="F", tool="get_function", args=lambda v, c: {"name": v["method"], "path_glob": here(v["path"], v, c)}, norm=o61_norm)],
    "O6.2": [S(mode="0", tool="get_file_summary", run=o62_run)],
    "O6.3": [S(mode="0", tool="read_file", args=lambda v, c: {"path": here(v["path"], v, c)},
               norm=lambda t, st, v, c: o63_norm(t, st, v, c, False),
               note="файл целиком, срез на клиенте; без диапазона read_file отдаёт до 32 КиБ (truncated)"),
             S(mode="F", tool="read_file", args=lambda v, c: {"path": here(v["path"], v, c), "line_start": v["from"], "line_end": v["to"]},
               norm=lambda t, st, v, c: o63_norm(t, st, v, c, True))],
    "O6.4": [S(mode="0", tool="get_line_context", args=lambda v, c: {"path": here(v["path"], v, c), "line": v["line"]}, norm=o64_norm)],
    # r7
    "O7.1": [S(mode="0", tool="get_callers", run=or_no_module(callers_plain),
               note="все тёзки одним списком: на клиенте оставлены вызовы M.Method и локальные; привязки (kind) отброшены"),
             S(mode="F", tool="get_callers", run=or_no_module(callers_glob), note="callee_path_glob; с расширением - по вызову на часть")],
    "O7.2": [S(mode="0", tool="get_callees", args=lambda v, c: {"function_name": v["method"], "limit": 5000}, norm=o72_norm,
               note="строки чужих тёзок отброшены на клиенте по path"),
             S(mode="F", tool="get_callees", args=lambda v, c: {"function_name": v["method"], "path_glob": here(v["path"], v, c), "limit": 5000},
               norm=o72_norm)],
    "O7.3": [S(mode="0", tool="get_call_tree", args=lambda v, c: {"root": v["method"], "direction": "callers", "max_depth": v.get("depth", 2),
                                                                  "max_nodes": 5000}, norm=o73_norm),
             S(mode="F", tool="get_callers", run=or_no_module(tree_glob), note="get_callers с callee_path_glob по уровням: корень и каждый вызывающий заданы файлом")],
    "O7.4": [S(mode="0", tool="find_path", args=lambda v, c: {"from": v["from"], "to": v["to"]}, norm=o74_norm),
             S(mode="F", tool="find_path_bsl", run=path_bsl)],
    "O7.5": [S(mode="F", tool="query_call_sites", run=or_no_module(o75_run),
               note="callee='M.Method' и голое имя (только из самого модуля); при candidates_truncated (>50 модулей) - "
                    "по файлам вызывающих из get_callers")],
    # r8
    "O8.1": [S(mode="0", tool="find_references", run=o81_run(None), note="без section: только образцы (sample, limit 200)"),
             S(mode="F", tool="find_references", run=o81_run("code"), note="section=code_usages, все страницы")],
    "O8.2": [S(mode="F", tool="find_references", run=o81_run("query"), note="code_usages, usage_kind=query на клиенте"),
             S(mode="F", tool="grep_code", run=query_grep, note="regex 'Вид.Имя' (англ./рус.), строки запроса отобраны на клиенте, как у mcp-1c и EDT-MCP")],
    "O8.3": [S(mode="0", tool="find_references", run=o83_refs, note="data_refs: attr, tabular_attr, register_dim, defined_type_content"),
             S(mode="F", tool="get_data_links", run=links_run("in", REF_IN_KINDS, "from_object"), note="direction=in, те же виды связей")],
    "O8.4": [S(mode="0", tool="get_data_links", run=links_run("out", REF_OUT_KINDS, "to_object"))],
    "O8.5": [S(mode="0", tool="find_data_path", args=lambda v, c: {"from": v["from"], "to": v["to"], "max_depth": v.get("max_depth", 4)},
               norm=o85_norm, note="1.22.0 по умолчанию определяемые типы - конец пути (defined_types_skipped)"),
             S(mode="F", tool="find_data_path", args=lambda v, c: {"from": v["from"], "to": v["to"], "max_depth": v.get("max_depth", 4),
                                                                   "through_defined_types": True},
               norm=o85_norm, note="through_defined_types=true: путь через состав определяемых типов")],
    # r9
    "O9.1": [S(mode="0", tool="get_event_subscriptions", run=subs_run(lambda v: {"source": v["object"], "limit": 2000})),
             S(mode="F", tool="get_event_subscriptions",
               run=subs_run(lambda v: {"source": v["object"], "limit": 2000, **({"event": v["event"]} if v.get("event") else {})}),
               note="event, если он есть в вопросе")],
    "O9.2": [S(mode="F", tool="get_event_subscriptions",
               run=subs_run(lambda v: {"limit": 2000, **{k: v[k] for k in ("handler_module", "event") if v.get(k)}}))],
    # r10
    "O10.1": [S(mode="0", tool="get_register_writers", args=lambda v, c: {"object": f"Document.{v['document']}"}, norm=o101_norm)],
    "O10.2": [S(mode="0", tool="get_register_writers", args=lambda v, c: {"object": v["register"]}, norm=o102_norm)],
    "O10.3": [S(mode="0", tool="posting_map", run=o103_run,
                note="слой writes")],
    # r11-r13
    "O11.1": [S(mode="0", tool="get_form_handlers",
                run=form_run(lambda v: {"owner_full_name": v["object"], "max_response_bytes": 4000000}), note="все формы владельца, нужная - на клиенте; команды отброшены"),
              S(mode="F", tool="get_form_handlers",
                run=form_run(lambda v: {"owner_full_name": v["object"], **({"form_name": v["form"]} if v.get("form") else {})}))],
    "O12.1": [S(mode="0", tool="list_files", run=o121_run, note="list_files Templates/*.xml; пусто - stat_file владельца")],
    "O12.2": [S(mode="0", tool="get_dcs_schema", run=o122_run(False)), S(mode="F", tool="get_dcs_schema", run=o122_run(True))],
    "O12.3": [S(mode="F", tool="get_dcs_schema", args=lambda v, c: {"full_name": dcs_full(v), "sections": ["links"], "include_query": False},
                norm=o123_norm)],
    "O13.1": [S(mode="0", tool="get_role_rights", run=o131_run,
                note="явные права + roles_with_new_object_defaults без явного запрета")],
    "O13.2": [S(mode="0", tool="get_role_rights", run=o132_run, note="role, страницы по 100")],
    # r14
    "O14.1": [S(mode="F", tool="grep_code+bsl_sql", run=o141_run,
                note="строки текстов запросов модуля (regex, path_glob) -> Kind.Name; существование - bsl_sql")],
    # r19
    "O19.1": [read_xml_variant(lambda v: f"HTTPServices/{v['service']}.xml", o191_parse,
                               "get_object_structure не отдаёт шаблоны: read_file XML + разбор")],
    "O19.2": [read_xml_variant(lambda v: f"WebServices/{v['service']}.xml", o192_parse,
                               "get_object_structure не отдаёт операции: read_file XML + разбор")],
    "O19.3": [S(mode="0", tool=GOS, args=lambda v, c: {"full_name": f"ScheduledJob.{v['job']}"}, norm=o193_norm)],
    "O19.4": [S(mode="0", tool="bsl_sql", run=o194_run, note="MethodName регламентных заданий")],
    "O19.5": [S(mode="0", tool="get_data_links", run=links_run("out", {"exchange_plan_content"}, "to_object"),
                note="direction=out, exchange_plan_content")],
    "O19.6": [S(mode="0", tool="find_references", run=o196_run, note="data_refs functional_option_content (только сам объект)"),
              sql_variant("0", o196_args, o196_pick, note="bsl_sql по data_links: объект и его реквизиты")],
    "O19.7": [read_xml_variant(lambda v: f"XDTOPackages/{v['package']}.xml", o197_parse,
                               "get_object_structure не отдаёт Namespace: read_file XML + разбор", first=True)],
}
