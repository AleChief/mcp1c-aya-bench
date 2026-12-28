"""EDT-MCP 2.33.0 (a 1C:EDT plugin) adapters for the second olympiad.

It works on an EDT project, not on an XML dump: ctx["project"] is the project of the main configuration, ctx["ext_project"]
(when set) the project of the extension. A tool answers for ONE project, so with an extension the same question goes to both
projects, as the project's own skills advise, and the project that answered is the origin of the item.

Replies are markdown (tables, fences, YAML front matter); a client must read them from the embedded resource. Errors are
JSON {"success": false, "error": ...}. A long search_in_code gives a job id, get_job_status returns the result.
A module is addressed by a pair fqn + moduleType, in calls and in replies (2.33.0 refuses modulePath and fileMask). Inside the
adapter the key of a module is still its EDT path (relative to src/, no Ext folder): address() / path_of() convert it at the
border, dump_path() / edt_path() convert it to the paths of the XML dump.
Replies are read strictly: one that has neither the expected table nor the known words for "nothing" raises EdtError.
Metadata names are never translated, the type token may be English or Russian.

NO_DATA lists the operations with no tool behind them and why.
"""
import html, itertools, re

import scoring as w

LIMIT = 500                     # the largest page of search_in_code, find_references, get_method_call_hierarchy
OBJECTS = 1000                  # the largest page of get_metadata_objects
POLLS = 20                      # get_job_status calls of 45 s for one search
BATCH = 20                      # objects in one get_metadata_details call with full=true
STEPS = 5                       # calls followed inside the extension on the way to the main configuration
ID = r"[^\W\d]\w*"

NO_DATA = {
    "O2.3": "no search of attributes by name: get_metadata_objects matches Name/Synonym of top-level objects only "
            "(GetMetadataObjectsTool.matches), search_in_code reads .bsl and Template.txt, find_references takes no attribute",
    "O3.7": "there is no XML dump in an EDT project; forms, rights and .mdo files have no text search at all, only DCS "
            "templates do (search_in_dcs), under other paths",
    "O8.5": "no tool looks for a path between objects by data references; a graph built by the adapter would be its own answer",
}


class NotFound(Exception):
    """EDT says that the object, module or method does not exist"""


class EdtError(Exception):
    """any other refusal: the row keeps its text as an error"""


class ModuleLoad(EdtError):
    """the module has no BSL model: missing or not indexed, the message is the same"""


# ---------------------------------------------------------------- calls

NOT_FOUND_RX = re.compile(r"\bnot found\b|does not exist|^No metadata object '|has no source file\b|"
                          r"^'[^']*' has no (?:\w+; its modules:|BSL modules\b)", re.I)
BROKEN_RX = re.compile(r"^Method '[^']*' in .{0,300}? (?:was found|is declared) in saved source at line")      # it is there, EDT cannot parse it
LOAD_RX = re.compile(r"BSL model is not available for|Could not load EMF model for")
JOB_RX = re.compile(r'jobId="([^"]+)"')
CUT = "[OUTPUT TRUNCATED]"


def error_of(ok, t):
    """the message of a failed call, else None"""
    s = (t or "").strip()
    if s.startswith("{"):
        d = w.jparse(s)
        if isinstance(d, dict) and d.get("success") is False:
            return str(d.get("error") or s)
    if s.startswith("Error:"):
        return s
    return None if ok else s or "empty error reply"


def refuse(msg):
    if LOAD_RX.search(msg):
        raise ModuleLoad(msg)
    if NOT_FOUND_RX.search(msg) and not msg.startswith("Project not found") and not BROKEN_RX.search(msg):
        raise NotFound(msg)
    raise EdtError(msg)


def unknown(tool, t):
    return EdtError(f"{tool}: unknown reply: {(t or '')[:300]!r}")


def ask(call, tool, P, **args):
    ok, t, _ = call(tool, {"projectName": P, **args} if P else args)
    msg = error_of(ok, t)
    if msg is not None:
        refuse(msg)
    return t or ""


def ask_module(call, tool, P, path, **args):
    """a tool over one module; "no BSL model" is told apart from "no such file" by reading its first line"""
    fqn, kind = address(path)
    try:
        return ask(call, tool, P, fqn=fqn, moduleType=kind, **args)
    except ModuleLoad:
        ask(call, "read_module_source", P, fqn=fqn, moduleType=kind, startLine=1, endLine=1)    # raises NotFound for a missing file
        raise
    except EdtError as e:
        if kind not in MODULE_TYPES and str(e).startswith("Unknown moduleType "):     # a question about a file that is no module
            raise NotFound(str(e))
        raise


# ---------------------------------------------------------------- markdown

def cells(line):
    s = line.strip()
    s = s[1:] if s.startswith("|") else s
    s = s[:-1] if s.endswith("|") and not s.endswith("\\|") else s
    return [c.replace("\\|", "|").strip() for c in re.split(r"(?<!\\)\|", s)]


def md(t):
    """-> (heads [(path, level)], tables [{"path", "cols", "rows"}]); path = {level: heading} above the place"""
    heads, tables, path, table, fence = [], [], {}, None, None
    lines = (t or "").split("\n")
    for i, line in enumerate(lines):
        if fence:
            if line.strip() == fence:
                fence = None
            continue
        m = re.match(r"(`{3,})", line)
        if m:
            fence, table = m.group(1), None
            continue
        m = re.match(r"(#{1,6}) (.*)$", line)
        if m:
            n = len(m.group(1))
            path = {**{k: v for k, v in path.items() if k < n}, n: m.group(2).strip()}
            heads.append((path, n))
            table = None
        elif line.startswith("|"):
            if table is not None:
                table["rows"].append(cells(line))
            elif i + 1 < len(lines) and re.match(r"\|[\s:|-]+\|\s*$", lines[i + 1]) and "-" in lines[i + 1]:
                table = {"path": path, "cols": cells(line), "rows": []}
                tables.append(table)
        else:
            table = None
    for x in tables:
        if x["rows"] and all(re.fullmatch(r":?-+:?", c) for c in x["rows"][0]):
            x["rows"].pop(0)                                # the separator line
    return heads, tables


def rows(table):
    return [dict(zip(table["cols"], r)) for r in table["rows"]]


def with_cols(t, *cols):
    """rows of every table that has all these columns"""
    return [r for x in md(t)[1] if set(cols) <= set(x["cols"]) for r in rows(x)]


def rows_or_none(tool, t, cols, *nothing):
    """rows of the tables that have all these columns; [] only when the reply itself says that there is nothing"""
    got = [x for x in md(t)[1] if set(cols) <= set(x["cols"])]
    if not got and not any(x in t for x in nothing):
        raise unknown(tool, t)
    out = []
    for x in got:
        bad = [i for i, r in enumerate(x["rows"]) if len(r) != len(x["cols"])]
        if bad and not (CUT in t and bad == [len(x["rows"]) - 1]):          # the size limit may cut the last row
            raise EdtError(f"{tool}: a row does not fit its table: {x['rows'][bad[0]]}"[:300])
        out += [dict(zip(x["cols"], r)) for i, r in enumerate(x["rows"]) if i not in bad]
    return out


def fence_text(t, lang):
    """the text of the first ```lang block, a list of lines"""
    m = re.search(rf"^(`{{3,}}){lang}\n", t, re.M)
    if not m:
        return None
    out = []
    for line in t[m.end():].split("\n"):
        if line.strip() == m.group(1):
            return out
        out.append(line)
    return out                                              # the reply was cut inside the block


def front(t):
    """the YAML front matter: flat 'key: value' lines"""
    m = re.match(r"---\n(.*?)\n---\n", t, re.S)
    return dict(re.findall(r"^(\w+): ?(.*)$", m.group(1), re.M)) if m else {}


# ---------------------------------------------------------------- paths and names

def edt_path(p):
    """CommonModules/X/Ext/Module.bsl -> CommonModules/X/Module.bsl; .../Forms/F/Ext/Form/Module.bsl -> .../Forms/F/Module.bsl"""
    p = w.rel_path(p)
    if p.startswith("Ext/"):
        return "Configuration/" + p[4:]
    return p.replace("/Ext/Form/", "/").replace("/Ext/", "/")


def dump_path(p):
    """the way back; a leading src/ is dropped"""
    p = str(p).replace("\\", "/").strip("`")
    p = p[4:] if p.startswith("src/") else p
    if p.startswith("Configuration/"):
        return "Ext/" + p[len("Configuration/"):]
    d, _, f = p.rpartition("/")
    parts = d.split("/")
    form = f == "Module.bsl" and (parts[0] == "CommonForms" or (len(parts) > 2 and parts[-2] == "Forms"))
    return f"{d}/Ext/Form/{f}" if form else f"{d}/Ext/{f}" if d else f


# the module kinds of EDT, also the names of their files; the last four belong to the configuration itself
ROOT_MODULES = ("ManagedApplicationModule", "OrdinaryApplicationModule", "SessionModule", "ExternalConnectionModule")
MODULE_TYPES = ("Module", "ObjectModule", "ManagerModule", "RecordSetModule", "ValueManagerModule", "CommandModule") + ROOT_MODULES
MORE_DIRS = {"PaletteColors": "PaletteColor", "CommandGroups": "CommandGroup", "DocumentNumerators": "DocumentNumerator",
             "WebSocketClients": "WebSocketClient", "ExternalDataProcessors": "ExternalDataProcessor", "ExternalReports": "ExternalReport"}
TYPE_OF_DIR = {**w.DIR_KIND, **MORE_DIRS}
DIR_OF_TYPE = {v: k for k, v in TYPE_OF_DIR.items()}
OUTSIDE = "outsideMetadata"     # a file that no pair addresses, e.g. Forms/F/BaseForm/Module.bsl of an extension: named by src/<path>


def owner_fqn(parts):
    """['Catalogs', 'X', 'Forms', 'F'] -> 'Catalog.X.Form.F'"""
    if parts[0] not in TYPE_OF_DIR or len(parts) % 2 or not all(parts) or not all(re.fullmatch(r"[A-Z]\w*s", x) for x in parts[2::2]):
        raise EdtError(f"no metadata address for the path {'/'.join(parts)}")
    kinds = [TYPE_OF_DIR[parts[0]]] + [x[:-1] for x in parts[2::2]]
    return ".".join(f"{k}.{n}" for k, n in zip(kinds, parts[1::2]))


def address(p):
    """EDT path -> (fqn, moduleType): Catalogs/X/Forms/F/Module.bsl -> ('Catalog.X.Form.F', 'Module'). The name of a file that is no
    module goes to the server as it is, to be refused there"""
    d, _, f = p.rpartition("/")
    kind = f.removesuffix(".bsl")
    return ("Configuration" if d == "Configuration" else owner_fqn(d.split("/"))), kind


def path_of(fqn, kind):
    """(fqn, moduleType) of a reply -> EDT path"""
    if kind == OUTSIDE and fqn.startswith("src/"):
        return fqn[4:]
    parts = fqn.split(".")
    if kind in MODULE_TYPES and fqn == "Configuration":
        return f"Configuration/{kind}.bsl"
    if kind not in MODULE_TYPES or parts[0] not in DIR_OF_TYPE or len(parts) % 2 or not all(parts):
        raise EdtError(f"unknown module address in a reply: {fqn!r} {kind!r}")
    dirs = [DIR_OF_TYPE[parts[0]]] + [x + "s" for x in parts[2::2]]
    return "/".join(f"{d}/{n}" for d, n in zip(dirs, parts[1::2])) + f"/{kind}.bsl"


def path_of_label(s):
    """'Catalog.X ManagerModule' or 'src/<path> (outsideMetadata)' -> EDT path"""
    m = re.fullmatch(rf"(src/.+) \(({OUTSIDE})\)|(\S+) (\w+)", s.strip().strip("`"))
    if not m:
        raise EdtError(f"unknown module name in a reply: {s[:200]!r}")
    return path_of(m.group(1) or m.group(3), m.group(2) or m.group(4))


def split_project(p):
    """'<Project>/CommonModules/X/Module.bsl' -> (project, path); a path of the asked project -> (None, path)"""
    head, _, rest = p.partition("/")
    return (head, rest) if rest and head not in w.DIR_KIND and head != "Configuration" else (None, p)


def split_obj(s):
    k, _, n = str(s).partition(".")
    return w.ru_kind(k) or k, n


def squash(s):
    return re.sub(r"\s+", "", str(s)).casefold()


RU_OF = {v: k for k, v in w.KIND_RU.items()}
RU_MANY = {v: k for k, v in w.MANAGER_RU.items()}
RU_SUFFIX = "|".join(w._SUF_RU + ("ТабличнаяЧастьСтрока", "ТабличнаяЧасть", "МенеджерЗначения"))
QUERY_KINDS = ["Catalog", "Document", "InformationRegister", "AccumulationRegister", "AccountingRegister", "CalculationRegister",
               "ChartOfCharacteristicTypes", "ChartOfAccounts", "ChartOfCalculationTypes", "Enum", "Constant", "DocumentJournal",
               "ExchangePlan", "BusinessProcess", "Task", "Sequence", "FilterCriterion", "ExternalDataSource"]
QKINDS = "|".join(sorted(QUERY_KINDS + [RU_OF[k] for k in QUERY_KINDS], key=len, reverse=True))
TABLE_RX = re.compile(rf"(?<![\w.&])({QKINDS})\.({ID})", re.I)
_KIND_CF = {k.casefold(): k for k in QUERY_KINDS}
# ИЗ, ГДЕ, ССЫЛКА count in capitals only: in lower case they are plain words of a message
QWORD_RX = re.compile(r"(?<!\w)(?:(?i:SELECT|ВЫБРАТЬ|FROM|JOIN|СОЕДИНЕНИЕ|WHERE|REFS)|ИЗ|ГДЕ|ССЫЛКА)(?!\w)")
HEADER = r"^\s*(?:(?:Async|Асинх)\s+)?(?:Procedure|Function|Процедура|Функция)\s+"
HEADER_RX = re.compile(HEADER + rf"({ID})\s*\(", re.I)


def tables_in(text):
    """'Kind.Name' of the tables, enums and so on named in a query text"""
    return {f"{_KIND_CF.get(m.group(1).casefold()) or w.ru_kind(m.group(1))}.{m.group(2)}" for m in TABLE_RX.finditer(text)}


def uncomment(line):
    """a line of a module without its // comment; string literals stay"""
    if line.lstrip().startswith("|"):                       # a query comment inside a literal; '://' is an address
        return re.split(r"(?<!:)//", line)[0]
    s = False
    for i, ch in enumerate(line):
        if ch == '"':
            s = not s
        elif not s and line.startswith("//", i):
            return line[:i]
    return line


def code_only(line):
    """a line of a module without comments and string literals, positions kept"""
    s, out = line.lstrip().startswith("|"), []
    for i, ch in enumerate(line):
        if ch == '"':
            s = not s
            out.append(" ")
        elif s:
            out.append(" ")
        elif line.startswith("//", i):
            break
        else:
            out.append(ch)
    return "".join(out)


def query_line(s):
    """a line of a query text: a '|' continuation line, or a quoted line with a query word"""
    return bool(re.match(r"\s*\|", s)) or ('"' in s and bool(QWORD_RX.search(s)))


def words_of(name):
    return {x.lower() for x in re.findall(r"[A-Z]+(?=[A-Z][a-z]|\d|\b)|[A-Z]?[a-z]+|\d+|[А-ЯЁ]?[а-яё]+", name)} | w.camel_ru(name)


TYPES = {"string": "string", "number": "decimal", "boolean": "boolean", "date": "dateTime", "uuid": "UUID",
         "valuestorage": "ValueStorage"}


def types_of(cell):
    """'CatalogRef.X, String(10, Variable)' -> ['CatalogRef.X', 'string']; notes of an adopted attribute are dropped"""
    s = cell.split(" · Base:")[0]
    while re.search(r"\([^()]*\)", s):
        s = re.sub(r"\s*\([^()]*\)", "", s)
    out = [x.strip() for x in s.split(",")]
    return [TYPES.get(x.casefold(), x) for x in out if x and x != "-"]


# ---------------------------------------------------------------- two projects, one answer

def told(items, origins):
    return {"items": items, "origins": origins}


def asked_part(v):
    if v.get("origin") in w.ORIGINS:
        return v["origin"]
    return "ext" if w.path_origin(v.get("path") or v.get("from_path") or "") == "ext" else None


def merge(parts, files):
    """[(answer, part)] -> {"items", "origins"}. A name both projects have is one item of the main configuration (an adopted
    object is one object); a file is two items, one of each project"""
    items, origins, seen = [], [], set()
    for ans, part in parts:
        xs, os_ = w.unwrap(ans)
        for x, o in zip(xs, os_ if isinstance(os_, list) else [os_ or part] * len(xs)):
            k = tuple(x) if isinstance(x, list) else str(x).casefold()
            k = (k, o) if files else k
            if k not in seen:
                seen.add(k); items.append(x); origins.append(o)
    return told(items, origins)


# find_references stopped by its time budget or its limit, or could not search everything: the rows are a lower bound by its own word
EARLY = re.compile(r"^\*\*(?:Search stopped early|Scan incomplete):\*\* ?(.+)$", re.M)


def V(fn, how="union", mode="0", files=False, note=None):
    """fn(call, project, v, part) -> answer or NotFound.
    how: union - both projects are asked; first - the main one, the extension only when the main has no such thing;
    own - fn(call, ctx, v) does it itself
    An answer that rests on a find_references which says it is not complete gets the mark "partial", whoever asked for it"""
    def run(call, v, ctx):
        gaps = []

        def seen(tool, args):
            r = call(tool, args)
            m = EARLY.search(r[1] or "") if tool == "find_references" else None
            if m:
                gaps.append(m.group(1).strip())
            elif tool == "get_subsystem_content" and CUT in (r[1] or ""):     # no paging: the rest cannot be asked for
                gaps.append("[OUTPUT TRUNCATED] the content of a subsystem is cut at the size limit")
            return r
        a = answer(seen, v, ctx)
        return w.with_partial(a, gaps[0] if gaps else None)

    def answer(call, v, ctx):
        try:
            if how == "own":
                return fn(call, ctx, v)
            P, E = ctx["project"], ctx.get("ext_project")
            if not E:
                return fn(call, P, v, "main")
            part = asked_part(v)
            todo = [(P, "main"), (E, "ext")] if part is None else [(E, "ext")] if part == "ext" else [(P, "main")]
            first = how == "first" and v.get("part") != "both"      # "both": the module as the two projects make it together
            got = []
            for p, o in todo:
                try:
                    got.append((fn(call, p, v, o), o))
                except NotFound:
                    continue
                if first:
                    break
            if not got:
                return {"not_found": True}
            if first or not isinstance(w.unwrap(got[0][0])[0], list):
                a, o = got[0]
                return a if isinstance(a, dict) and "origins" in a else told(a, [o] * len(a) if isinstance(a, list) else o)
            return merge(got, files)
        except NotFound:
            return {"not_found": True}
    x = {"mode": mode, "run": run}
    if note:
        x["note"] = note
    return x


# ---------------------------------------------------------------- metadata

def list_objects(call, P, kind="all", **flt):
    """every row of get_metadata_objects, page by page"""
    out, off = [], 0
    while True:
        t = ask(call, "get_metadata_objects", P, metadataType=kind, limit=OBJECTS, **({"offset": off} if off else {}), **flt)
        total_objects(t)
        out += rows_or_none("get_metadata_objects", t, ("Name", "Type"), "No metadata objects found.", "No rows on this page")
        m = re.search(r"next page: offset=(\d+)", t)
        if not m or int(m.group(1)) <= off:
            return out
        off = int(m.group(1))


def of_part(rs, part):
    """an extension lists the objects it adopted next to its own ones: adopted ones are the main configuration's"""
    return [r for r in rs if part == "main" or not r.get("Origin", "").startswith("core")]


def total_objects(t):
    m = re.search(r"\*\*Total:\*\* (\d+) objects", t)
    if not m:
        raise unknown("get_metadata_objects", t)
    return int(m.group(1))


def kind_count(call, ctx, v):
    n = total_objects(ask(call, "get_metadata_objects", ctx["project"], metadataType=v["kind"], limit=1))
    if not ctx.get("ext_project"):
        return n
    own = len(of_part(list_objects(call, ctx["ext_project"], v["kind"]), "ext"))
    return told(n + own, None if own else "main")


def by_prefix(call, P, v, part):
    rs = of_part(list_objects(call, P, v["kind"], nameFilter=v["prefix"]), part)
    return [r["Name"] for r in rs if r["Name"].casefold().startswith(v["prefix"].casefold())]


def by_text(call, P, v, part):
    flt = {"nameFilter": v["query"]} if v["match"] == "name" else {"textFilter": v["query"], "language": v.get("lang", "ru")}
    return [f"{r['Type']}.{r['Name']}" for r in of_part(list_objects(call, P, **flt), part) if r["Type"] in v["kinds"]]


def failures(t):
    """{fqn: reason} of the Errors table"""
    return {r["FQN"]: r["Reason"] for r in with_cols(t, "FQN", "Status", "Reason") if r["Status"] == "ERROR"}


def ask_details(call, P, fqns, **kw):
    t = ask(call, "get_metadata_details", P, objectFqns=fqns, **kw)
    if not re.search(r"^# Metadata Details: .*\n(?:.*\n)*?#{1,2} ", t, re.M):
        raise unknown("get_metadata_details", t)
    return t


def details(call, P, fqn, **kw):
    """get_metadata_details of one object"""
    t = ask_details(call, P, [fqn], **kw)
    for reason in failures(t).values():
        refuse(reason)
    return t


def details_many(call, P, fqns, **kw):
    """replies for many objects; a reply cut at the size limit is asked again by halves"""
    out = []
    for i in range(0, len(fqns), BATCH):
        todo = [fqns[i:i + BATCH]]
        while todo:
            part = todo.pop(0)
            t = ask_details(call, P, part, **kw)
            if CUT in t and len(part) > 1:
                todo = [part[:len(part) // 2], part[len(part) // 2:]] + todo
            else:
                out.append(t)
    return out


def props(t):
    """{(object heading, squashed property): value} of the Property | Value tables at object level"""
    return {(x["path"].get(2, ""), squash(r["Property"])): r["Value"] for x in md(t)[1]
            if x["cols"][:2] == ["Property", "Value"] and 4 not in x["path"] for r in rows(x)}


def prop(t, name):
    return next((v for (_, k), v in props(t).items() if k == squash(name)), None)


def section(t, *names):
    """rows of the tables right under the headings ### name"""
    return [r for x in md(t)[1] if x["path"].get(3) in names and 4 not in x["path"] and x["cols"][0] != "Property" for r in rows(x)]


FIELDS = ("Attributes", "Dimensions", "Resources")


def tab_sections(t):
    return [p[4] for p, n in md(t)[0] if n == 4 and p.get(3) == "Tabular Sections"]


def members(call, P, v, part):
    t = details(call, P, f"{v['kind']}.{v['name']}")
    return [r["Name"] for r in section(t, *FIELDS)] + tab_sections(t)


def tab_fields(t):
    return [r for x in md(t)[1] if x["path"].get(3) == "Tabular Sections" and 4 in x["path"] and "Type" in x["cols"] for r in rows(x)]


def attr_type(call, P, v, part):
    t = details(call, P, v["object"])
    for r in section(t, *FIELDS) + tab_fields(t):
        if r["Name"].casefold() == v["attribute"].casefold():
            return types_of(r["Type"])
    raise NotFound(v["attribute"])                          # the reply lists every attribute of the object


def names_in(fqn, *heads):
    def fn(call, P, v, part):
        return [r["Name"] for r in section(details(call, P, fqn(v)), *heads)]
    return fn


def predefined(call, P, v, part):
    t = details(call, P, v["object"])
    return [r["Name"] for x in md(t)[1] if x["path"].get(3, "").lower().startswith("predefined") for r in rows(x)]


def property_value(call, P, v, part):
    x = prop(details(call, P, v["object"], full=True), v["property"])
    return None if x is None else [{"Yes": "true", "No": "false"}.get(x, x)]


def defined_type(call, P, v, part):
    x = prop(details(call, P, "DefinedType." + v["name"], full=True), "Type")
    return None if x is None else types_of(x)


def object_list(fqn, name):
    """a property whose value is a list of objects: 'Document.A, Catalog.B'"""
    def fn(call, P, v, part):
        x = prop(details(call, P, fqn(v), full=True), name)
        return [] if x is None else [y.strip() for y in x.split(",") if y.strip() not in ("", "-")]
    return fn


FLAGS = {"Global": "Global", "Client (Managed Application)": "ClientManagedApplication", "Server": "Server",
         "External Connection": "ExternalConnection", "Client (Ordinary Application)": "ClientOrdinaryApplication",
         "Server Call": "ServerCall", "Privileged": "Privileged"}


def module_flags(call, P, v, part):
    t = details(call, P, "CommonModule." + v["module"])
    out = [f for label, f in FLAGS.items() if prop(t, label) == "Yes"]
    reuse = prop(t, "Return Values Reuse")
    return out + ([f"ReturnValuesReuse={reuse}"] if reuse and reuse not in ("DontUse", "-") else [])


def data_refs_out(call, P, v, part):
    t = details(call, P, v["object"])
    out = {}
    for r in section(t, *FIELDS) + tab_fields(t):
        for x in types_of(r["Type"]):
            if re.match(r"\w+Ref\.|DefinedType\.", x):
                out[w.kind_name(x)] = None
    return [x for x in out if x.casefold() != v["object"].casefold()]          # a reference to itself is not asked about


def subsystem_content(call, P, v, part):
    t = ask(call, "get_subsystem_content", P, subsystemFqn="Subsystem." + ".Subsystem.".join(v["subsystem"].split("/")),
            recursive=False)
    out = [r["FQN"] for x in md(t)[1] if x["path"].get(2, "").startswith("Content") and "FQN" in x["cols"] for r in rows(x)]
    if not out and "*No objects in this subsystem.*" not in t:
        raise unknown("get_subsystem_content", t)
    return out


def http_service(call, P, v, part):
    t = details(call, P, "HTTPService." + v["service"])
    urls = {r["Name"]: r["Template"] for r in with_cols(t, "Name", "Template")}
    return [f"{urls.get(r['Url Template'], '?')} {r['HTTP Method']} {r['Handler']}"
            for r in with_cols(t, "Url Template", "Method", "HTTP Method", "Handler") if r["Method"] != "(no methods)"]


def web_service(call, P, v, part):
    """the details name the operations only; the procedure is an assignable property of each operation"""
    fqn = "WebService." + v["service"]
    ops = [r["Name"] for r in section(details(call, P, fqn), "Operations")]
    out = {}
    for t in details_many(call, P, [f"{fqn}.Operation.{o}" for o in ops], assignable=True) if ops else []:
        for x in md(t)[1]:
            for r in rows(x) if "Current" in x["cols"] else []:
                if squash(r["Property"]) == "procedurename":
                    out[x["path"].get(2, "").rpartition(".")[2]] = r["Current"].strip("`")
    if len(out) < len(ops):
        raise EdtError(f"no procedureName for {sorted(set(ops) - set(out))[:5]}")
    return [f"{o}:{p}" for o, p in out.items()]


def job_method(call, P, v, part):
    x = prop(details(call, P, "ScheduledJob." + v["job"]), "Method Name")
    return None if not x else [x.removeprefix("CommonModule.")]


def plan_content(call, P, v, part):
    t = details(call, P, "ExchangePlan." + v["plan"])
    return [r["Object"] for x in md(t)[1] if x["path"].get(3) == "Content" for r in rows(x) if not r["Object"].startswith("[")]


def xdto_namespace(call, P, v, part):
    m = re.search(r"\*\*Namespace \(nsUri\):\*\* *`?([^`\n]+)", details(call, P, "XDTOPackage." + v["package"], limit=1))
    return [m.group(1).strip()] if m else None


# ---------------------------------------------------------------- forms, templates, roles

def form_fqn(v):
    return v["object"] if split_obj(v["object"])[0] == "CommonForm" else f"{v['object']}.Form.{v['form']}"


def form_handlers(call, P, v, part):
    return sorted({r["Handler"] for r in with_cols(details(call, P, form_fqn(v), language="en"), "Element", "Event", "Handler")})


def form_attributes(call, P, v, part):
    return [r["Name"] for x in md(details(call, P, form_fqn(v), language="en"))[1] if x["path"].get(2) == "Attributes" for r in rows(x)]


def dcs(call, P, v):
    """the data composition schema of a template; "" when the template is there but is no schema"""
    fqn = v["owner"] if split_obj(v["owner"])[0] == "CommonTemplate" else f"{v['owner']}.Template.{v['template']}"
    try:
        return fqn, details(call, P, fqn)
    except EdtError as e:
        if "addresses a member of" in str(e):
            return fqn, ""
        raise


def dcs_params(call, P, v, part):
    return [r["Name"] for x in md(dcs(call, P, v)[1])[1] if x["path"].get(2) == "Parameters" for r in rows(x)]


def dcs_xml(call, P, fqn):
    """the whole schema: the outline names the parts of a union data set without their queries"""
    out, off = [], 0
    while True:
        d = w.jparse(ask(call, "dcs", P, fqn=fqn, action="get", type="schema", format="xml", **({"offset": off} if off else {})))
        if not isinstance(d, dict) or "xml" not in d:
            raise EdtError("dcs: no xml in the reply")
        out.append(d["xml"])
        if not d.get("hasMore") or d.get("nextOffset", 0) <= off:
            return "".join(out)
        off = d["nextOffset"]


def dcs_reads(call, P, v, part):
    fqn, t = dcs(call, P, v)
    qs = re.findall(r"^```sql\n(.*?)\n```$", t, re.S | re.M)
    if "**Union of:**" in t:
        qs += [html.unescape(x) for x in re.findall(r"<(?:\w+:)?query>(.*?)</(?:\w+:)?query>", dcs_xml(call, P, fqn), re.S)]
    return sorted(set().union(*(tables_in(re.sub(r"(?<!:)//[^\n]*", "", q)) for q in qs)))


def role_pages(call, P, role):
    """the rights rows of a role, page by page"""
    off = 0
    while True:
        t = details(call, P, "Role." + role, language="en", **({"roleObjectOffset": off} if off else {}))
        yield with_cols(t, "Object", "Right", "Value")
        m = re.search(r"pass roleObjectOffset=(\d+)", t)
        if not m or int(m.group(1)) <= off:
            return
        off = int(m.group(1))


def role_objects(call, P, v, part):
    out = {}
    for rs in role_pages(call, P, v["role"]):
        for r in rs:
            o = r["Object"].split(" ")[0]
            if r["Value"] == "allowed" and not o.startswith("Configuration"):
                out[".".join(o.split(".")[:2])] = None
    return list(out)


def roles_of(call, P, v, part):
    out = []
    for top, _ in refs(call, P, v["object"])[0]:
        m = re.fullmatch(rf"Role\.({ID})(?:\.Rights)?", top)
        if not m or m.group(1) in out:
            continue
        for rs in role_pages(call, P, m.group(1)):
            mine = [r for r in rs if r["Object"].split(" ")[0].casefold() == v["object"].casefold()]
            if any(squash(r["Right"]) == squash(v["right"]) and r["Value"] == "allowed" for r in mine):
                out.append(m.group(1))
            if mine:
                break
    return out


def role_cards(call, P):
    """{role: (gives the rights not named, objects shown, objects in all, matrix rows)} of every role: the first page of each matrix"""
    out = {}
    names = [r["Name"] for r in list_objects(call, P, "Role")]
    for t in details_many(call, P, ["Role." + n for n in names], language="en") if names else []:
        for bad in failures(t).values():
            refuse(bad)
        for x in re.split(r"^(?=# Role Rights: )", t, flags=re.M)[1:]:
            name = re.match(r"# Role Rights: Role\.(\S+)", x).group(1)
            more = re.search(r"\(showing objects 1-(\d+) of (\d+)", x)
            out[name] = ("| Set rights for new objects | true |" in x, bool(more), with_cols(x, "Object", "Right", "Value"))
    if set(out) != set(names):
        raise EdtError(f"cards of {len(out)} roles of {len(names)}")
    return out


def roles_read(call, P, v, part):
    """every role is read: its matrix names the rights that differ from the default, the flag of new objects is the default"""
    obj, right, out, named = v["object"].casefold(), squash(v["right"]), [], False
    of = lambda rs: [r for r in rs if r["Object"].split(" ")[0].casefold() == obj]
    for name, (default, more, rs) in role_cards(call, P).items():
        mine = of(rs)
        if not mine and more:
            mine = next((m for m in map(of, role_pages(call, P, name)) if m), [])
        named = named or bool(mine)
        said = next((r["Value"] for r in mine if squash(r["Right"]) == right), None)
        if said == "allowed" or said is None and default:
            out.append(name)
    if not named:                                           # the flag of new objects says nothing about whether there is such an object
        details(call, P, v["object"])
    return out


# ---------------------------------------------------------------- references

def bsl_ref(row):
    """'CommonModule.X Module (project P) [Line 5; Line 9]' -> (project or None, EDT path)"""
    m = re.fullmatch(r"(.+?)(?: \(project (.+?)\))?(?: \[Line [^\]]*\])?", row)
    project, path = split_project(path_of_label(m.group(1)))
    return m.group(2) or project, path


def refs(call, P, fqn):
    """find_references -> ([(source object, [inner path..., feature])], [(project or None, module path)])"""
    t = ask(call, "find_references", P, objectFqn=fqn, limit=LIMIT)
    meta, _, bsl = t.partition("\n### BSL Modules")
    ms = [[x.strip() for x in m.split(" - ")] for m in re.findall(r"^- (.+)$", meta, re.M)]
    code = [bsl_ref(x) for x in re.findall(r"^- (.+)$", bsl, re.M)]
    if (not re.search(r"^\*\*(?:Total references found|References shown):\*\* \d+", t, re.M)
            or not (ms or code or re.search(r"^No references found", t, re.M))):
        raise unknown("find_references", t)
    return [(x[0], x[1:]) for x in ms], code


def ref_owners(kind, object_of, keep=lambda inner: True):
    """names of the objects of a kind that refer to the object"""
    def fn(call, P, v, part):
        return sorted({split_obj(top)[1] for top, inner in refs(call, P, object_of(v))[0]
                       if split_obj(top)[0] == kind and "." not in split_obj(top)[1] and keep(inner)})
    return fn


def owners_read(kind, field, hit):
    """names of the objects of a kind whose property says so: every card with full=true"""
    def fn(call, P, v, part):
        names = [r["Name"] for r in list_objects(call, P, kind)]
        cards = {}
        for t in details_many(call, P, [f"{kind}.{n}" for n in names], full=True) if names else []:
            for (head, k), x in props(t).items():
                cards.setdefault(head.partition(": ")[2], {})[k] = x
        if set(cards) != set(names):
            raise EdtError(f"cards of {len(cards)} objects of {len(names)}")
        out = sorted(n for n, c in cards.items() if hit(v, [y.strip().casefold() for y in c.get(squash(field), "").split(",")]))
        if not out and {"object", "register", "module"} & v.keys():
            details(call, P, v.get("object") or v.get("register") or "CommonModule." + v["module"])       # nothing found: a missing object is told as such
        return out
    return fn


def subsystems_read(call, P, v, part):
    """the content of every subsystem"""
    t = ask(call, "list_subsystems", P, limit=1000)
    rs = rows_or_none("list_subsystems", t, ("FQN", "Content"), "No subsystems")
    if len(rs) != int(re.search(r"\*\*Total:\*\* (\d+)", t).group(1)):
        raise EdtError("list_subsystems: the list is not whole")
    out = []
    for r in rs:
        if r["Content"] not in ("0", ""):
            path = "/".join(r["FQN"].split(".")[1::2])
            if v["object"].casefold() in (x.casefold() for x in subsystem_content(call, P, {"subsystem": path}, part)):
                out.append(path)
    if not out:
        details(call, P, v["object"])                       # nothing found: a missing object is told as such
    return sorted(out)


def subsystems_of(call, P, v, part):
    return sorted({"/".join(top.split(".")[1::2]) for top, _ in refs(call, P, v["object"])[0] if top.startswith("Subsystem.")})


# the places of a type reference that are data of the owner; CommonCommand: the type of its parameter
DATA_PLACE = re.compile(r"(?:Attributes|Tabular sections|Dimensions|Resources|Addressing attributes)\.|(?:Type|Command parameter type)$", re.I)


def data_refs_in(call, P, v, part):
    out = set()
    for top, inner in refs(call, P, v["object"])[0]:
        if (len(inner) > 1 and inner[-1].startswith("Type") and DATA_PLACE.match(inner[0]) and top.count(".") == 1
                and (inner[0] != "Type" or split_obj(top)[0] in ("DefinedType", "ChartOfCharacteristicTypes"))      # not a constant
                and top.casefold() != v["object"].casefold()):
            out.add(w.kind_name(top))
    return sorted(out)


def is_source(inner):
    return bool(inner) and inner[0].split(".")[0] == "Source"


def subs_of(call, P, v, part):
    """subscriptions whose source has the object, directly or through a defined type"""
    names, types = set(), []
    for top, inner in refs(call, P, v["object"])[0]:
        k, n = split_obj(top)
        if k == "EventSubscription" and is_source(inner):
            names.add(n)
        elif k == "DefinedType" and n not in types:
            types.append(n)
    for d in types:
        names |= {split_obj(top)[1] for top, inner in refs(call, P, "DefinedType." + d)[0]
                  if top.startswith("EventSubscription.") and is_source(inner)}
    if not v.get("event"):
        return sorted(names)
    p = {k: x for t in details_many(call, P, ["EventSubscription." + n for n in sorted(names)], full=True) for k, x in props(t).items()}
    return sorted(n for n in names if p.get((f"EventSubscription: {n}", "event"), "").casefold() == v["event"].casefold())


def all_subs(call, P):
    """{name: {source, event, handler}} of every subscription"""
    out = {}
    names = [r["Name"] for r in list_objects(call, P, "EventSubscription")]
    for t in details_many(call, P, ["EventSubscription." + n for n in names], full=True):
        for (head, k), x in props(t).items():
            out.setdefault(head.partition(": ")[2], {})[k] = x
    return out


def subs_read(call, ctx, v):
    """an object of the extension alone is still under the main configuration's subscriptions to its whole kind"""
    E, part, named, got = ctx.get("ext_project"), asked_part(v), False, []
    todo = [(P, o) for P, o in [(ctx["project"], "main"), (E, "ext")] if P and (not E or part in (None, o))]
    for P, o in todo:
        out, by_name = subs_read_in(call, P, v)
        named = named or by_name
        got.append((out, o))
    if not named:                                           # no source names the object itself: is there such an object in any part
        for i, (P, _) in enumerate(todo):
            try:
                details(call, P, v["object"])
                break
            except NotFound:
                if i == len(todo) - 1:                      # a missing object is told as such, not as an empty list
                    raise
    return merge(got, False) if E else got[0][0]


def subs_read_in(call, P, v):
    """(names, does any source name the object itself and not its whole kind)"""
    ds, out, named = {}, [], False
    subs = {n: (s, types_of(s.get("source", ""))) for n, s in all_subs(call, P).items()
            if not v.get("event") or s.get("event", "").casefold() == v["event"].casefold()}
    need = sorted({x for _, ts in subs.values() for x in ts if x.startswith("DefinedType.")})
    for t in details_many(call, P, need, full=True):
        for (head, k), x in props(t).items():
            if k == "type":
                ds["DefinedType." + head.partition(": ")[2]] = types_of(x)
    kind = split_obj(v["object"])[0]
    for n, (_, ts) in subs.items():
        have = {w.kind_name(y) for x in ts for y in ds.get(x, [x])}
        if v["object"] in have or kind in have:             # a source may be a whole kind: CatalogObject
            out.append(n)
            named = named or v["object"] in have
    return sorted(out), named


def subs_by(call, P, v, part):
    if v.get("event"):
        return sorted(n for n, s in all_subs(call, P).items() if s.get("event", "").casefold() == v["event"].casefold())
    return ref_owners("EventSubscription", lambda v: "CommonModule." + v["handler_module"], lambda i: i[:1] == ["Handler"])(call, P, v, part)


def subs_by_read(call, P, v, part):
    m = v["handler_module"].casefold() if v.get("handler_module") else None
    if m is None:
        return subs_by(call, P, v, part)
    out = sorted(n for n, s in all_subs(call, P).items() if s.get("handler", "").casefold().removeprefix("commonmodule.").split(".")[0] == m)
    if not out:
        details(call, P, "CommonModule." + v["handler_module"])     # nothing found: no such module, or it handles no events
    return out


# ---------------------------------------------------------------- modules

def structure(call, P, path):
    """{"lines": N, "methods": [{name, export, start, end}]} of get_module_structure; path is an EDT path"""
    t = ask_module(call, "get_module_structure", P, path)
    total = re.search(r"\*\*Lines:\*\* (\d+)", t)
    if not total or "## Module Structure: " not in t:
        raise unknown("get_module_structure", t)
    ms = []
    for r in rows_or_none("get_module_structure", t, ("Type", "Name", "Export", "Lines"), "No methods found in this module."):
        m = re.fullmatch(r"(\d+)-(\d+|\?)", r["Lines"])
        if not m:
            raise EdtError(f"get_module_structure: unknown lines {r['Lines']!r} of {r['Name']}")
        ms.append({"name": re.sub(r" _\(.*\)_$", "", r["Name"]), "export": r["Export"] == "Yes", "start": int(m.group(1)),
                   "end": int(m.group(2)) if m.group(2) != "?" else None})
    return {"lines": int(total.group(1)), "methods": ms}


def structure_of_hit(call, P, path):
    """structure() of a module that a reply has just named: "no such module" is a fault then, not an answer to the question"""
    try:
        return structure(call, P, path)
    except NotFound as e:
        raise EdtError(f"{path} is in the replies, yet: {e}")


def proc_at(st, line):
    return next((m["name"] for m in st["methods"] if m["start"] <= line <= (m["end"] or m["start"])), "")


def exports(call, P, v, part):
    return [m["name"] for m in structure(call, P, f"CommonModules/{v['module']}/Module.bsl")["methods"] if m["export"]]


def outline(call, P, v, part):
    return [m["name"] for m in structure(call, P, edt_path(v["path"]))["methods"]]


def line_context(call, P, v, part):
    st = structure(call, P, edt_path(v["path"]))
    if v["line"] < 1 or v["line"] > st["lines"]:
        return {"out_of_range": True}
    return [proc_at(st, v["line"])]


def method_source(call, P, path, name):
    """(first line of the header, last line, lines from the header on): the reply starts with the comments and directives"""
    t = ask_module(call, "read_method_source", P, path, methodName=name)
    f, ls = front(t), fence_text(t, "bsl")
    if ls is None or not {"startLine", "endLine"} <= set(f):
        raise unknown("read_method_source", t)
    rx = re.compile(HEADER + re.escape(name) + r"(?!\w)", re.I)
    k = next((i for i, s in enumerate(ls) if rx.match(s)), 0)
    return int(f["startLine"]) + k, int(f["endLine"]), ls[k:]


def method_body(call, P, v, part):
    a, b, ls = method_source(call, P, edt_path(v["path"]), v["method"])
    return {"start": a, "end": b, "text": "\n".join(ls)}


def read_lines(call, P, path, a=1, b=None):
    """lines a..b by pages of read_module_source, None when a is past the end (the tool moves such a start to the last line)"""
    out, at = [], a
    while True:
        t = ask_module(call, "read_module_source", P, path, startLine=at, **({"endLine": b} if b else {}))
        f, ls = front(t), fence_text(t, "bsl")
        if "totalLines" not in f:
            raise unknown("read_module_source", t)
        if at == a and (int(f["totalLines"]) < a or int(f.get("startLine", a)) != a):
            return None
        if ls is None or "startLine" not in f:
            raise unknown("read_module_source", t)
        out += ls
        nxt = int(f.get("nextStartLine") or 0)
        if f.get("truncated") != "true" or nxt <= at:
            return out
        at = nxt


def read_range(call, P, v, part):
    ls = read_lines(call, P, edt_path(v["path"]), v["from"], v["to"])
    return {"out_of_range": True} if ls is None else {"text": "\n".join(ls) + "\n"}


# ---------------------------------------------------------------- text search

# metadataType of search_in_code knows these families only; for the others the whole project is searched and the rest is cut here
FAMILIES = {d: d[0].lower() + d[1:] for d in (
    "Documents", "Catalogs", "CommonModules", "InformationRegisters", "AccumulationRegisters", "Reports", "DataProcessors",
    "ExchangePlans", "BusinessProcesses", "Tasks", "Constants", "CommonCommands", "CommonForms", "CommonTemplates", "WebServices",
    "Enums", "ChartsOfCharacteristicTypes", "ChartsOfAccounts", "ChartsOfCalculationTypes")} | {"HTTPServices": "httpServices"}


def in_mask(p, mask):
    """is the EDT path the module, or in the folder, that the mask names"""
    p, mask = p.casefold(), (mask or "").casefold()
    return p == mask if mask.endswith(".bsl") else p.startswith(mask)


def scope(mask):
    """an EDT path of a module or of a folder -> the filters of search_in_code. They may let more through (objectFqns takes all that
    is nested in the object), so the hits are checked by in_mask()"""
    if not mask:
        return {}
    if mask.endswith(".bsl"):
        fqn, kind = address(mask)
        if kind not in MODULE_TYPES:
            raise EdtError(f"no module address for the path {mask}")
        return {"moduleTypes": [kind], **({"objectFqns": [fqn]} if fqn != "Configuration" else {})}    # those kinds are the root's only
    parts = mask.rpartition("/")[0].split("/")
    if parts == ["Configuration"]:
        return {"moduleTypes": list(ROOT_MODULES)}
    if len(parts) > 1:
        return {"objectFqns": [owner_fqn(parts[: len(parts) // 2 * 2])]}
    if parts[0] not in TYPE_OF_DIR:
        raise EdtError(f"no metadata address for the folder {mask}")
    return {"metadataType": FAMILIES[parts[0]]} if parts[0] in FAMILIES else {}


def search(call, P, query, mode, regex=False, case=False, mask=None, offset=0):
    """search_in_code; a search that goes on in the background is polled"""
    a = {"query": query, "outputMode": mode, "waitSeconds": 20}
    if mode != "count":
        a["limit"] = LIMIT
    if regex:
        a["isRegex"] = True
    if case:
        a["caseSensitive"] = True
    a.update(scope(mask))
    if offset:
        a["offset"] = offset
    t = ask(call, "search_in_code", P, **a)
    m = JOB_RX.search(t) if t.startswith("**Pending:**") else None
    for _ in range(POLLS if m else 0):
        t = ask(call, "get_job_status", None, jobId=m.group(1), waitSeconds=45)
        state = re.match(r"# Background job: (\w+)", t)
        if not state or state.group(1) != "running":
            break
    if m:
        if "\n## Result\n" not in t:
            raise EdtError("search_in_code job: " + t[-300:])
        t = t.split("\n## Result\n", 1)[1].lstrip("\n")
        msg = error_of(True, t)
        if msg:
            refuse(msg)
    if "Search was interrupted" in t:
        raise EdtError("search_in_code: interrupted, results may be incomplete")
    if mask and "objectsNotFound: " in t:
        raise NotFound(mask)
    return t


HIT_RX = re.compile(rf"(src/.+? \({OUTSIDE}\)|\S+ \w+):(\d+): ?(.*)", re.S)


def hits(t):
    """'fqn moduleType:line: text' rows of outputMode=lines -> [(EDT path, line, text)]"""
    n, m = totals(t), re.search(r"^(`{3,})text\n", t, re.M)
    if not m:
        if n[0] or "No matches found." not in t:
            raise unknown("search_in_code", t)
        return []
    out = []
    for line in t[m.end():].split("\n"):
        if line == m.group(1):
            return out
        x = HIT_RX.fullmatch(line)
        if not x:
            if CUT in t:                                    # the size limit: the last row may have lost its end
                return out[:-1]
            raise EdtError(f"search_in_code: unknown row {line[:200]!r}")
        out.append((path_of_label(x.group(1)), int(x.group(2)), x.group(3)))
    raise unknown("search_in_code", t[-300:])               # the block has no end


def totals(t):
    m = re.search(r"\*\*Total(?: matching lines)?:\*\* (\d+)(?: matching lines)? in \**(\d+)\** files", t)
    if not m:
        raise unknown("search_in_code", t)
    return int(m.group(1)), int(m.group(2))


def search_files(call, P, query, mask=None, **kw):
    """{path: number of lines}, all pages"""
    out, off = {}, 0
    while True:
        t = search(call, P, query, "files", offset=off, mask=mask, **kw)
        n = totals(t)[1]
        for r in rows_or_none("search_in_code", t, ("fqn", "moduleType", "Matching lines"), "No matches found."):
            out[path_of(r["fqn"].strip("`"), r["moduleType"])] = int(r["Matching lines"])
        m = re.search(r"next page: offset=(\d+)", t)
        if not m or int(m.group(1)) <= off:
            break
        off = int(m.group(1))
    if len(out) != n:
        raise EdtError(f"search_in_code: {len(out)} files listed of {n}")
    return {p: k for p, k in out.items() if in_mask(p, mask)}


def search_lines(call, P, query, mask=None, **kw):
    """all the matching lines. outputMode=lines has no offset: past 500 rows the files are listed, and those that the first
    reply did not cover are asked one by one"""
    t = search(call, P, query, "lines", mask=mask, **kw)
    got = hits(t)
    hs = [h for h in got if in_mask(h[0], mask)]
    if totals(t)[0] <= len(got) or (mask or "").endswith(".bsl"):
        return hs
    seen = {}
    for h in hs:
        seen.setdefault(h[0], []).append(h)
    out = []
    for p, k in search_files(call, P, query, mask=mask, **kw).items():
        out += seen[p] if len(seen.get(p, [])) >= k else search_lines(call, P, query, mask=p, **kw)
    return out


def text_lines(query, **kw):
    def fn(call, P, v, part):
        return [[dump_path(p), n] for p, n, _ in search_lines(call, P, v[query], **kw)]
    return fn


def scoped(call, P, v, part):
    g = v["scope_glob"]
    return [[dump_path(p), n] for p, n, _ in search_lines(call, P, v["pattern"], mask=g.split("*")[0] if "*" in g else edt_path(g))]


def procs_of(call, P, hs):
    """hits -> {(EDT path, method)}; lines outside methods have none"""
    st, out = {}, {}
    for p, n, _ in hs:
        if p not in st:
            st[p] = structure_of_hit(call, P, p)
        m = proc_at(st[p], n)
        if m:
            out[(p, m)] = None
    return out


def in_procs(call, P, v, part):
    return [[dump_path(p), m] for p, m in procs_of(call, P, search_lines(call, P, v["pattern"]))]


def all_terms(call, P, v, part):
    """methods with every word: files that have them all, then the methods of the hits"""
    files = {x: search_files(call, P, x) for x in v["terms"]}
    common = set.intersection(*(set(f) for f in files.values()))
    if not common:
        return []
    sets, st = [], {}
    for x in v["terms"]:
        got = set()
        # few files: ask each; a word that is nowhere else: one search gives everything
        hs = (search_lines(call, P, x) if len(files[x]) <= max(1, len(common)) else
              [h for p in sorted(common) for h in search_lines(call, P, x, mask=p)])
        for p, n, _ in hs:
            if p in common:
                if p not in st:
                    st[p] = structure_of_hit(call, P, p)
                got.add((p, proc_at(st[p], n)))
        sets.append(got)
    return [[dump_path(p), m] for p, m in sorted(set.intersection(*sets)) if m]


def text_count(call, ctx, v):
    n = [totals(search(call, p, v["pattern"], "count")) for p in (ctx["project"], ctx.get("ext_project")) if p]
    return {"lines": sum(x[0] for x in n), "files": sum(x[1] for x in n)}


def proc_words(call, P, v, part):
    alts = "|".join(r"\w*".join(re.escape(x) for x in p) for p in itertools.permutations(v["words"]))
    out = []
    for p, _, s in search_lines(call, P, HEADER + rf"\w*(?:{alts})\w*\s*\(", regex=True):
        m = HEADER_RX.match(s)
        if m and {x.lower() for x in v["words"]} <= words_of(m.group(1)):       # the regex matches parts of words
            out.append([dump_path(p), m.group(1)])
    return out


def definition(call, P, v, part):
    return sorted(dump_path(p) for p in search_files(call, P, HEADER + re.escape(v["name"]) + r"\s*\(", regex=True))


def regions(call, P, v, part):
    return sorted(dump_path(p) for p in search_files(call, P, r"^\s*#(?:Region|Область)\s+" + re.escape(v["region"]) + r"(?!\w)", regex=True))


def semantic(call, ctx, v):
    ps = [p for p in (ctx["project"], ctx.get("ext_project")) if p]
    t = ask(call, "semantic_search", None, projects=ps, query=v["query"], sources=["methods"], visibility="all", top=10, limit=10)
    if "**Found:** " not in t:
        raise unknown("semantic_search", t)
    items, origins = [], []
    for r in rows_or_none("semantic_search", t, ("Project", "Location", "Title / locator")):
        m = re.search(r"methodName=([^;\s]+)", r["Title / locator"])
        items.append([dump_path(path_of_label(r["Location"])), m.group(1) if m else ""])
        origins.append("ext" if r["Project"] == ctx.get("ext_project") else "main")
    return told(items, origins) if ctx.get("ext_project") else items


# ---------------------------------------------------------------- objects in code

def object_rx(kind, name):
    """the object as code writes it: Catalogs.X, CatalogRef.X, Справочники.X, СправочникСсылка.X, Справочник.X, Справочники["X"]"""
    ks = [rf"{kind}\w*", w.KIND_DIR.get(kind, kind), rf"{RU_OF[kind]}(?:{RU_SUFFIX})?" if kind in RU_OF else None, RU_MANY.get(kind)]
    return rf"(?<!\w)(?:{'|'.join(k for k in ks if k)})\s*(?:\.\s*{re.escape(name)}(?!\w)|\[\s*\"{re.escape(name)}\"\s*\])"


def files_with(rx, line_ok=lambda s: True):
    def fn(call, P, v, part):
        r = rx(*split_obj(v["object"]))
        c = re.compile(r, re.I)
        out = sorted({dump_path(p) for p, _, s in search_lines(call, P, r, regex=True) if line_ok(s) and c.search(uncomment(s))})
        if not out:
            details(call, P, v["object"])                   # nothing found: no such object, or nobody uses it
        return out
    return fn


def query_rx(kind, name):
    return rf"(?<![\w.])(?:{kind}|{RU_OF.get(kind, kind)})\s*\.\s*{re.escape(name)}(?!\w)"


def ref_files(call, ctx, v):
    """BSL modules of find_references; a module of another project carries its name, so the origin is told"""
    fqn, P, E = v.get("object_ru") if v.get("spelling") == "ru" else v["object"], ctx["project"], ctx.get("ext_project")
    got, gone = [], 0
    for p in [P] + ([E] if E else []):
        try:
            got += [(dump_path(f), {P: "main", E: "ext"}.get(o or p)) for o, f in refs(call, p, fqn)[1]]
        except NotFound:
            gone += 1
    if gone == (2 if E else 1):
        raise NotFound(fqn)
    got = [x for x in dict.fromkeys(got) if x[1]]           # modules of other projects of the workspace are not asked about
    return told([f for f, _ in got], [o for _, o in got]) if E else [f for f, _ in got]


def posting_code(call, P, v, part):
    rx = re.compile(rf"(?<!\w)(?:RegisterRecords|Движения)\s*\.\s*({ID})(?!\w)(?!\s*\()", re.I)
    hs = search_lines(call, P, r"\b(?:RegisterRecords|Движения)\s*\.\s*\w+", regex=True, mask=f"Documents/{v['document']}/")
    return sorted({m.group(1) for _, _, s in hs for m in rx.finditer(code_only(s))})


def module_queries(call, P, v, part):
    path = edt_path(v["path"])
    if address(path)[1] not in MODULE_TYPES:                # not a scope for a search; the reading tool says there is no such module
        read_lines(call, P, path, 1, 1)
        raise EdtError(f"a module of an unknown kind was read: {path}")
    t = search(call, P, rf"(?:^\s*\||\").*(?<![\w.])(?:{QKINDS})\.\w+", "lines", regex=True, mask=path)
    hs, n = hits(t), totals(t)
    if not hs or n[0] > len(hs):                            # nothing: is there such a module? cut at 500 rows: read it
        hs = [(path, i, s) for i, s in enumerate(read_lines(call, P, path) or [], 1)]
    return sorted(set().union(*(tables_in(uncomment(s)) for p, _, s in hs if p == path and query_line(uncomment(s)))))


# ---------------------------------------------------------------- calls

def hierarchy(call, P, path, method, direction="callers", **kw):
    return ask_module(call, "get_method_call_hierarchy", P, path, methodName=method, direction=direction, limit=LIMIT, **kw)


SAME_NAME = r"\d+ same-name call\(s\) could not be resolved; static callers may be missing"


def caller_rows(t, gaps=None):
    """[(EDT path, method or "", line, level)]. An empty answer of a search that was cut short proves nothing: an error, or the
    reason in gaps (a list) when the caller hands the answer on as an incomplete one"""
    tool = "get_method_call_hierarchy"
    if not re.search(r"^\*\*(?:Total references found|Unique callers):\*\* (?:at least )?\d+", t, re.M):
        raise unknown(tool, t)
    rs = rows_or_none(tool, t, ("fqn", "moduleType", "Method", "Line"), "No static callers found", "No callers were found, but the search")
    why = re.search(r"^\*\*Complete[^*\n]*:\*\* no - (.*)$", t, re.M)
    if gaps is not None and why and not re.fullmatch(SAME_NAME, why.group(1).strip()):
        gaps.append(why.group(1).strip()[:200])
    elif not rs and "No callers were found, but the search" in t and not (why and re.fullmatch(SAME_NAME, why.group(1).strip())):
        raise EdtError(f"{tool}: no callers, but the search is incomplete: {why.group(1)[:200] if why else ''}")
    return [(path_of(r["fqn"], r["moduleType"]), "" if r["Method"] in ("-", "(module level)") else r["Method"],
             int(r["Line"]) if r["Line"].isdigit() else 0, int(r.get("Level") or 1)) for r in rs]


def module_path(name):
    return f"CommonModules/{name}/Module.bsl"


def ext_callers(call, E, targets, st):
    """[(EDT path, method, line)]: code of the extension that runs these methods of the main configuration {(EDT path, method)}:
    calls Module.Method() of common modules and interceptors &Around that call ProceedWithCall()"""
    out, todo = [], sorted(targets)
    for i in range(0, len(todo), 40):
        part = todo[i:i + 40]
        mods = [(x.group(1), m) for f, m in part for x in [re.fullmatch(r"CommonModules/([^/]+)/Module\.bsl", f)] if x]
        if mods:
            rx = r"(?<![\w.])(?:" + "|".join(rf"{re.escape(a)}\s*\.\s*{re.escape(b)}" for a, b in mods) + r")\s*\("
            c = re.compile(rx, re.I)
            for f, n, s in search_lines(call, E, rx, regex=True):
                if c.search(code_only(s)):
                    st[f] = st.get(f) or structure_of_hit(call, E, f)
                    out.append((f, proc_at(st[f], n), n))
        rx = r'&(?:Around|Вместо)\s*\(\s*"(' + "|".join(sorted({re.escape(m) for _, m in part})) + r')"\s*\)'
        c, want = re.compile(rx, re.I), {(f.casefold(), m.casefold()) for f, m in part}
        for f, n, s in search_lines(call, E, rx, regex=True):
            x = c.match(s.lstrip("\ufeff \t"))              # not a comment; the first line may keep its BOM
            if not x or (f.casefold(), x.group(1).casefold()) not in want:
                continue                                    # a method of the same name in another module
            st[f] = st.get(f) or structure_of_hit(call, E, f)
            name = next((m["name"] for m in st[f]["methods"] if (m["end"] or m["start"]) > n), None)
            if name:
                a, _, ls = method_source(call, E, f, name)
                out += [(f, name, a + k) for k, line in enumerate(ls)
                        if re.search(r"(?<![\w.])(?:ProceedWithCall|ПродолжитьВызов)\s*\(", code_only(line), re.I)][:1]
    return out


def callers(call, ctx, v, depth=1, gaps=None):
    """[(EDT path, method, line, project)]. The hierarchy covers one project: calls of the main configuration's method from the
    extension are found by text, as the code-research skill of EDT-MCP says; so are the next levels across the project border"""
    P, E, kw = ctx["project"], ctx.get("ext_project"), {"depth": depth} if depth > 1 else {}
    out, gone, got = [], 0, {}
    for p in [P] + ([E] if E else []):
        try:
            got[p] = caller_rows(hierarchy(call, p, module_path(v["module"]), v["method"], **kw), gaps)
            out += [(*r[:3], p) for r in got[p]]
        except NotFound:
            gone += 1
    if gone == (2 if E else 1):
        raise NotFound(v["method"])
    if E:
        st, own, seen = {}, set(), set()
        for k in range(depth):                              # k: the level of the methods whose callers are looked for
            of_main = {(r[0], r[1]) for r in got.get(P, []) if r[3] == k and r[1]} if k else {(module_path(v["module"]), v["method"])}
            found = ext_callers(call, E, of_main, st)
            for f, m in sorted(own):                        # methods of the extension found one level below
                found += [r[:3] for r in caller_rows(hierarchy(call, E, f, m), gaps)]
            out += [(*r, E) for r in found]
            own = set() if E in got else {(f, m) for f, m, _ in found if m} - seen      # E in got: its hierarchy has all levels
            seen |= own
    return list(dict.fromkeys(out))


def with_origins(items, projects, ctx):
    """drops repeats of (item, project)"""
    got = {(tuple(x), p): x for x, p in zip(items, projects)}
    return (told(list(got.values()), ["ext" if p == ctx["ext_project"] else "main" for _, p in got]) if ctx.get("ext_project")
            else list(got.values()))


def callers_of(depth):
    def fn(call, ctx, v):
        gaps = []
        rs = callers(call, ctx, v, depth, gaps)
        a = with_origins([[dump_path(r[0]), r[1]] for r in rs], [r[3] for r in rs], ctx)
        return {**(a if isinstance(a, dict) else {"items": a}), "partial": gaps[0]} if gaps else a
    return fn


NOT_COMPLETE = re.compile(r"^\*\*Complete[^*\n]*:\*\* no - ", re.M)


def callers_and_text(call, ctx, v):
    """callers_of(1); when the hierarchy says that it is not complete, the calls written Module.Method are also looked up by
    search_in_code, as for unica (ModuleX = Common.CommonModule("X") too). Its note about completeness stays"""
    gaps, cut = [], []

    def seen(tool, args):
        r = call(tool, args)
        cut.extend([1] if tool == "get_method_call_hierarchy" and NOT_COMPLETE.search(r[1] or "") else [])
        return r
    rs = [(f, m, p) for f, m, _, p in callers(seen, ctx, v, 1, gaps)]
    if cut:
        rx = rf"(?<![\w.])(?:Module|Модуль)?{re.escape(v['module'])}\s*\.\s*{re.escape(v['method'])}\s*\("
        c = re.compile(rx, re.I)
        for p in [ctx["project"]] + ([ctx["ext_project"]] if ctx.get("ext_project") else []):
            st = {}
            for f, n, s in search_lines(call, p, rx, regex=True):
                if c.search(code_only(s)):
                    st[f] = st.get(f) or structure_of_hit(call, p, f)
                    rs.append((f, proc_at(st[f], n) or "", p))
    rs = list(dict.fromkeys(rs))
    a = with_origins([[dump_path(f), m] for f, m, _ in rs], [p for _, _, p in rs], ctx)
    return {**(a if isinstance(a, dict) else {"items": a}), "partial": gaps[0]} if gaps else a


BLOCK_RX = re.compile(r"(?<![\w.])(?:(Do|Цикл)|(EndDo|КонецЦикла)|(Try|Попытка)|(EndTry|КонецПопытки))(?!\w)", re.I)


def blocks_at(lines, i, rx):
    """(loops, tries) open at the call in line i of a method; Try..EndTry counts whole, with its Except part"""
    loops = tries = 0
    for k, s in enumerate(lines[: i + 1]):
        s = code_only(s)
        if k == i:
            m = rx.search(s)
            s = s[: m.start()] if m else ""
        for m in BLOCK_RX.finditer(s):
            loops += bool(m.group(1)) - bool(m.group(2))
            tries += bool(m.group(3)) - bool(m.group(4))
    return loops, tries


def call_place(call, ctx, v):
    rx = re.compile(rf"(?<!\w){re.escape(v['method'])}\s*\(", re.I)
    src, items, ps = {}, [], []
    for f, m, n, p in callers(call, ctx, v):
        if not m:
            continue
        if (f, m, p) not in src:
            src[(f, m, p)] = method_source(call, p, f, m)
        a, _, ls = src[(f, m, p)]
        if 0 <= n - a < len(ls) and blocks_at(ls, n - a, rx)[v["place"] == "try"] > 0:
            items.append([dump_path(f), m, n]); ps.append(p)
    return with_origins(items, ps, ctx)


def outgoing(call, P, path, method):
    t = hierarchy(call, P, path, method, "outgoing")
    return [(r["Qualifier"], r["Method"]) for r in rows_or_none("get_method_call_hierarchy", t, ("Qualifier", "Method", "Count"),
                                                                "No outgoing calls found.")]


def callees(call, ctx, v):
    """outgoing calls name the target as it is written; which of them are methods of the configuration is looked up: common modules
    by their details, manager modules and the own module by their structure"""
    path, E = edt_path(v["path"]), ctx.get("ext_project")
    P = E if E and asked_part(v) == "ext" else ctx["project"]
    near = [P] + ([ctx["project"]] if P == E else [])       # the extension's code also calls the main configuration
    side = {ctx["project"]: "main", E: "ext"}
    out = {}
    calls = outgoing(call, P, path, v["method"])

    def methods(f):
        """{lower name: (name, export, origin)}: the first project that has it"""
        got = {}
        for p in near:
            try:
                for m in structure(call, p, f)["methods"]:
                    got.setdefault(m["name"].casefold(), (m["name"], m["export"], side[p]))
            except NotFound:
                pass
        return got

    if any(q == "(local)" for q, _ in calls):               # global platform functions are "(local)" too
        own = methods(path)
        out.update({own[m.casefold()][0]: own[m.casefold()][2] for q, m in calls if q == "(local)" and m.casefold() in own})
    if any(q == "(local)" and re.fullmatch("ProceedWithCall|ПродолжитьВызов", m, re.I) for q, m in calls):     # its target is named by the directive
        m = re.search(r'^\s*&(?:Around|Вместо)\s*\(\s*"([^"]+)"', "\n".join(fence_text(ask_module(call, "read_method_source", P, path, methodName=v["method"]), "bsl") or []), re.I | re.M)
        if m:
            out[m.group(1)] = side[ctx["project"]]
    qs = sorted({q for q, _ in calls if not q.startswith("(")})
    mods = {}
    for p in reversed(near):                                # the main configuration has the say: an adopted module is its own
        for t in details_many(call, p, ["CommonModule." + q for q in qs]):
            for h, n in md(t)[0]:
                if n == 2 and h[2].startswith("CommonModule: "):
                    mods.setdefault(h[2][14:].casefold(), (h[2][14:], side[p]))
    out.update({f"{mods[q.casefold()][0]}.{m}": mods[q.casefold()][1] for q, m in calls if q.casefold() in mods})
    if any(q == "(expr)" for q, _ in calls):
        t, seen = hierarchy(call, P, path, v["method"], "callees"), {}
        for r in rows_or_none("get_method_call_hierarchy", t, ("Called Method", "Call Code"), "No calls found in this method."):
            m = re.match(rf"`?\s*({ID})\s*\.\s*({ID})\s*\.\s*({ID})\s*\(", r["Call Code"])
            if not m or m.group(3) != r["Called Method"]:
                continue
            kind = w.ru_manager(m.group(1)) or next((k for d, k in w.DIR_KIND.items() if d.casefold() == m.group(1).casefold()), None)
            if not kind:
                continue
            f = f"{w.KIND_DIR[kind]}/{m.group(2)}/ManagerModule.bsl"
            seen[f] = seen[f] if f in seen else methods(f)
            x = seen[f].get(m.group(3).casefold())          # FindByCode() and the like are the platform's
            if x and x[1]:
                out[f"{kind}.{m.group(2)}.{x[0]}"] = x[2]
    return told(list(out), list(out.values())) if E else list(out)


def ext_steps(call, E, path, method):
    """the ways out of a method of the extension through its own methods, level by level: [{(module path, method)}] in lower case, the
    k-th set is called after k + 1 steps. Calls (expr) are not followed"""
    st, seen, level = {}, {(path.casefold(), method.casefold())}, [(path, method)]
    while level:
        out, own = set(), []
        for f, m in level:
            for q, name in outgoing(call, E, f, m):
                if q != "(local)" and not re.fullmatch(ID, q):
                    continue
                g = f if q == "(local)" else module_path(q)
                x = (g.casefold(), name.casefold())
                out.add(x)
                if x in seen:
                    continue
                seen.add(x)
                if x[0] not in st:
                    try:
                        st[x[0]] = {y["name"].casefold(): y["name"] for y in structure(call, E, g)["methods"]}
                    except NotFound:                        # a module of the main configuration, a variable, a platform object
                        st[x[0]] = {}
                if x[1] in st[x[0]]:
                    own.append((g, st[x[0]][x[1]]))
        yield out
        level = own


def call_path(call, ctx, v):
    """from -> to through the callers of `to`: one level first, five after it. The hierarchy stops at the project border, so a way that
    starts in the extension is followed there step by step until it meets a caller of `to` in the main configuration"""
    path, to, E = edt_path(v["from_path"]), module_path(v["to_module"]), ctx.get("ext_project")
    me = lambda f, m: f.casefold() == path.casefold() and m.casefold() == v["from"].casefold()
    P, origin, near, steps, levels = ctx["project"], "main", None, None, []
    if E and asked_part(v) == "ext":
        steps = ext_steps(call, E, path, v["from"])
        levels = [next(steps)]
        if (to.casefold(), v["to"].casefold()) in levels[0]:
            return told({"reachable": True, "len": 1}, "ext")
        try:                                                # a method of the extension is asked in its own project
            near = hierarchy(call, E, to, v["to"])
            P, origin, steps = E, "ext", None
        except NotFound:
            pass
    up = {(to.casefold(), v["to"].casefold()): 0}           # {method: calls from it to `to`}
    for depth in (1, 5):
        t = near if near and depth == 1 else hierarchy(call, P, to, v["to"], **({"depth": depth} if depth > 1 else {}))
        for f, m, _, level in caller_rows(t, []):           # what is missing is told below
            if steps is None and me(f, m):
                ans = {"reachable": True, "len": level}
                return told(ans, origin) if E else ans
            up.setdefault((f.casefold(), m.casefold()), level)
        if steps is None:
            continue
        best = None
        for k in range(STEPS):
            if best and best <= k + 1:
                break
            if k == len(levels):
                levels.append(next(steps, set()))
            if not levels[k]:
                break
            best = min([k + 1 + up[x] for x in levels[k] if x in up] + ([best] if best else []), default=None)
        if best and (depth > 1 or best <= 3):               # a way unseen at depth 1 has two calls in the main part: 3 or more
            return told({"reachable": True, "len": best}, "ext")
    if not re.search(r"\*\*Complete through depth \d+:\*\* yes", t):
        return {"reachable": False, "len": None, "partial": (re.search(r"\*\*Complete[^\n]*", t) or ["not said"])[0][:200]}
    if steps is not None and len(levels) == STEPS and next(steps, None):
        raise EdtError(f"the way inside the extension is longer than {STEPS} calls")
    return {"reachable": False, "len": None}


def platform_help(call, ctx, v):
    return ask(call, "get_platform_documentation", None, typeName=v["query"], category="builtin")


# ---------------------------------------------------------------- the table

SRC = lambda field: (lambda v: v[field])
DOC = lambda v: "Document." + v["document"]

ADAPTERS = {
    "O1.1": [V(kind_count, "own", note="get_metadata_objects: the Total line; with an extension plus its own objects")],
    "O1.2": [V(by_prefix, note="nameFilter is a substring, the start is checked here")],
    "O1.3": [V(subsystem_content)],
    "O1.4": [V(subsystems_of, note="find_references: rows Subsystem.A.Subsystem.B - Content"),
             V(subsystems_read, mode="F", note="list_subsystems, then the content of each one")],
    "O2.1": [V(members)],
    "O2.2": [V(attr_type, "first")],
    "O2.4": [V(names_in(lambda v: "Enum." + v["name"], "Enum Values"))],
    "O2.5": [V(predefined)],
    "O2.6": [V(names_in(SRC("object"), "Forms"))],
    "O2.7": [V(property_value, "first", note="full=true, All Properties: the label is the property name split into words")],
    "O2.8": [V(defined_type)],
    "O2.9": [V(object_list(DOC, "Based On"))],
    "O3.1": [V(text_lines("pattern"), files=True)],
    "O3.2": [V(text_lines("regex", regex=True, case=True), files=True)],
    "O3.3": [V(scoped, files=True)],
    "O3.4": [V(in_procs, files=True, note="search_in_code names no method: get_module_structure of every file with a hit")],
    "O3.5": [V(all_terms, files=True, note="files of every word, then get_module_structure")],
    "O3.6": [V(text_count, "own", note="outputMode=count")],
    "O4.1": [V(proc_words, files=True, note="a regex over method headers; whole words are checked here")],
    "O4.2": [V(by_text, note="nameFilter / textFilter + language; the kinds are filtered here")],
    "O4.3": [V(regions, files=True)],
    "O4.4": [V(semantic, "own", note="needs EDT 2026.2+ and a built semantic index")],
    "O5.1": [V(definition, files=True, note="go_to_definition needs the module, so a regex over method headers")],
    "O5.2": [V(exports)],
    "O5.3": [V(module_flags, "first")],
    "O6.1": [V(method_body, "first", note="the reply starts with the comment and directives: start is moved to the header line")],
    "O6.2": [V(outline, "first")],
    "O6.3": [V(read_range, "first")],
    "O6.4": [V(line_context, "first")],
    "O7.1": [V(callers_of(1), "own"),
             V(callers_and_text, "own", mode="F", note="and search_in_code for Module.Method when the hierarchy says \"Complete: no\"")],
    "O7.2": [V(callees, "own", note="direction=outgoing + callees; platform calls are dropped by looking the target up")],
    "O7.3": [V(callers_of(2), "own")],
    "O7.4": [V(call_path, "own")],
    "O7.5": [V(call_place, "own", mode="F", note="derived: the reply has no loop/try mark, the caller's text is scanned here")],
    "O8.1": [V(ref_files, "own", note="find_references: 500 references at most, metadata first"),
             V(files_with(object_rx), files=True, mode="F", note="search_in_code by the ways code writes the object")],
    "O8.2": [V(files_with(query_rx, query_line), files=True, note="search_in_code; lines of query texts are picked here")],
    "O8.3": [V(data_refs_in, note="find_references: rows of attributes, dimensions, resources and defined types")],
    "O8.4": [V(data_refs_out)],
    "O9.1": [V(subs_of, note="find_references, one more call for every defined type"),
             V(subs_read, "own", mode="F", note="all the subscriptions with full=true")],
    "O9.2": [V(subs_by), V(subs_by_read, mode="F", note="all the subscriptions with full=true")],
    "O10.1": [V(object_list(DOC, "Register Records"))],
    "O10.2": [V(lambda c, P, v, part: ["Document." + n for n in ref_owners("Document", SRC("register"), lambda i: i[:1] == ["Register records"])(c, P, v, part)]),
              V(lambda c, P, v, part: ["Document." + n for n in owners_read("Document", "Register Records", lambda v, xs: v["register"].casefold() in xs)(c, P, v, part)],
                mode="F", note="all the documents with full=true")],
    "O10.3": [V(posting_code, note="search_in_code in the document's modules")],
    "O11.1": [V(form_handlers)],
    "O11.2": [V(form_attributes)],
    "O12.1": [V(names_in(SRC("owner"), "Templates"))],
    "O12.2": [V(dcs_params, "first")],
    "O12.3": [V(dcs_reads, "first", note="tables are picked from the query texts of the reply")],
    "O13.1": [V(roles_of, note="find_references names the roles, not the right: the matrix of each is read. A role that gives the right "
                               "only by \"Set rights for new objects\" does not refer to the object and is missed"),
              V(roles_read, mode="F", note="the matrix of every role; the flag \"Set rights for new objects\" gives the rights not named")],
    "O13.2": [V(role_objects)],
    "O14.1": [V(module_queries, "first", note="search_in_code in the module; tables are picked from the lines here")],
    "O15.1": [V(platform_help, "own")],
    "O19.1": [V(http_service)],
    "O19.2": [V(web_service, note="the procedure is shown by assignable=true of each operation only")],
    "O19.3": [V(job_method, "first")],
    "O19.4": [V(ref_owners("ScheduledJob", lambda v: "CommonModule." + v["module"], lambda i: i[:1] == ["Method name"])),
              V(owners_read("ScheduledJob", "Method Name", lambda v, xs: any(x.removeprefix("commonmodule.").split(".")[0] == v["module"].casefold() for x in xs)),
                mode="F", note="all the jobs with full=true")],
    "O19.5": [V(plan_content, note="the reply shows 200 items at most and has no paging")],
    "O19.6": [V(ref_owners("FunctionalOption", SRC("object"), lambda i: i[:1] != ["Location"])),
              V(owners_read("FunctionalOption", "Content", lambda v, xs: v["object"].casefold() in xs), mode="F",
                note="all the options with full=true; an attribute in the content is shown without its owner (CatalogAttribute.X), so it cannot be told")],
    "O19.7": [V(xdto_namespace, "first")],
}
