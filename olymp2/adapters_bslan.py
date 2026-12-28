"""bsl-analyzer 0.4.10 (its MCP server, profile workspace) adapters for the second olympiad.

The workspace is a folder with bsl-analyzer.toml: the main dump in src/cf, the extension in src/cfe/<Name> (project_file()).
One index covers both; an answer names the part by root_id: "" is the main dump, "src/cfe/<Name>" the extension. Cards of
metadata merge an adopted object with its main one and do not say what came from where.

Tools used: metadata (tree, object, form, template), graph (resolve, neighbors, node, source), outline, search (search_code),
syntax_help and, for O8.1 F and O8.3, references (off by default: --enable-tool references).
Nothing here calls execute, debug, event_log or query.

Errors: a JSON-RPC error with a Russian or English text for metadata, {"error": code} inside a good reply for graph and outline.
"Not found" becomes {"not_found": True}, everything else raises: a refusal, a reply "still loading", a cut reply.
READY / is_ready() tell when the index is complete: see the text there.

NO_DATA lists the operations with no tool behind them and why.
"""
import json, re
from pathlib import Path

import scoring as w
import layout as ly
from adapters_edt import blocks_at, code_only, split_obj, tables_in, uncomment, words_of

ALL = 1_000_000                 # max_nodes, top, max_output_tokens: the server has no ceiling of its own for them
ROLE = 10_000_000               # the rights of one role of a large configuration take 2.8 MB of XML, one composition schema 1 MB
SITES = 200                     # the largest max_call_sites
HITS = 50                       # the largest limit of search_code; the reply does not say that there were more
DEPTHS = (1, 3, 8, 20, 60)      # O7.4: how far the callers are asked, step by step
MAIN = "src/cf/"

NO_DATA = {
    "O2.8": "no tool gives the types of a defined type: metadata object answers \"Unknown MDO type: DefinedType\", the graph has no "
            "node for it, symbol_info says not_found",
    "O2.9": "BasedOn is not read: no card, edge or search shows it (the word is only in the rename code of the server)",
    "O3.1": "no search of text by lines: search_code finds methods by whole words, at most 50, without line numbers",
    "O3.2": "no search by a regular expression",
    "O3.3": "no search of text by lines, search_code has no folder or object filter",
    "O3.6": "no count of text matches: total of search_code is cut by its limit",
    "O3.7": "XML files are not searched: search_code indexes .bsl only",
    "O4.3": "no search of regions: outline needs the file, search_code and resolve do not know region names",
    "O6.3": "no tool reads lines of a file: graph source gives whole methods only",
    "O8.5": "no tool looks for a path between objects by data references: the graph has no edges of attribute types",
    "O9.1": "the sources of a subscription are in its card only, as text, and a source DefinedType.X cannot be opened (see O2.8); the "
            "graph links a subscription with its handler, not with its sources",
    "O19.7": "metadata object answers \"Unknown MDO type: XDTOPackage\", the tree has no such category",
}


class NotFound(Exception):
    """the server says that the object, module, method or form does not exist"""


class BslanError(Exception):
    """any other refusal or an incomplete reply: the row keeps its text as an error"""


# ---------------------------------------------------------------- readiness

# the three statuses to poll: each starts its own build when it is asked first
READY = [("metadata", {"action": "status"}), ("graph", {"action": "status"}), ("search", {"action": "status"})]


def is_ready(st):
    """is this status reply final? state "ready" alone is not enough: after a change of files the graph of the last run is
    served as "ready" with "stale": true or "reload": "running" until the new one is built"""
    st = st or {}
    return st.get("state") == "ready" and not st.get("stale") and st.get("reload") in (None, "none")


def project_file(ext=None):
    """bsl-analyzer.toml for the workspace of the bench"""
    e = f'\n  {{ name = "{ext}", path = "src/cfe/{ext}", scope = "InfoBase" }},\n' if ext else ""
    return f'[source]\nroot = "src/cf"\nextensions = [{e}]\n'


# ---------------------------------------------------------------- calls

NOT_FOUND_RX = re.compile(r"не найден[оаы]?\b|\bnot found\b", re.I)
CUT = "усечён под max_output_tokens"
NOT_AN_OBJECT = re.compile(r"^(?:Категория|Unknown MDO type|Unsupported)")


def ask(call, tool, **args):
    """-> (text, structured) of a complete reply"""
    ok, t, st = call(tool, args)
    st = st if isinstance(st, dict) else w.jparse(t)
    st = st if isinstance(st, dict) else {}
    if not ok:
        msg = (t or "").strip() or str(st.get("message") or "empty error reply")
        if NOT_FOUND_RX.search(msg) and not NOT_AN_OBJECT.match(msg):
            raise NotFound(msg)
        raise BslanError(msg)
    if st.get("status") in ("loading", "failed") or re.search(r"^Метаданные загружаются", t or "", re.M):
        raise BslanError(f"{tool}: the index is not ready: {st.get('detail') or t[:200]}")
    if CUT in (t or ""):
        raise BslanError(f"{tool}: the reply is cut ({args})")
    for x in (st, st.get("result")):
        if isinstance(x, dict) and x.get("error"):
            if x["error"] in ("not_found", "not_in_workspace"):
                raise NotFound(str(x.get("id") or x.get("path") or args))
            raise BslanError(f"{tool}: {x['error']}: {x.get('detail') or x.get('message') or args}")
        if isinstance(x, dict) and (x.get("truncated") or x.get("budget_exhausted")):
            raise BslanError(f"{tool}: the reply is cut ({args})")
    return t or "", st


def card(call, kind, name, **kw):
    """metadata object -> (text, object of the structured part)"""
    t, st = ask(call, "metadata", action="object", object_type=kind, object_name=name, max_output_tokens=ROLE if kind == "Role" else ALL, **kw)
    return t, st.get("object") or {}


def graph(call, action, **args):
    r = ask(call, "graph", action=action, **args)[1].get("result")
    if not isinstance(r, dict):
        raise BslanError(f"graph {action}: no result in the reply")
    return r


def edges(call, node, dir, *kinds, depth=1, **kw):
    """neighbors -> ([(from id, to id, edge)], {id: node}); the server leaves out the end of an edge that is the asked node.
    Without max_output_tokens the places of the calls (call_sites) are cut by a budget of 6000"""
    r = graph(call, "neighbors", id=node, dir=dir, max_nodes=ALL, max_output_tokens=ALL, **({"edge_kinds": list(kinds)} if kinds else {}),
              **({"depth": depth} if depth > 1 else {}), **kw)
    if r.get("dropped_count") or r.get("connectors_dropped"):
        raise BslanError(f"graph neighbors {node}: {r.get('dropped_count')} nodes left out")
    root = (r.get("root") or {}).get("id") or node
    nodes = {n["id"]: n for n in r.get("nodes") or []}
    nodes[root] = r.get("root") or {"id": root}
    return [(e.get("from") or root, e.get("to") or root, e) for e in r.get("edges") or [] if not kinds or e["kind"] in kinds], nodes


def object_edges(call, obj, dir, *kinds):
    """edges of a metadata object; an object nothing refers to may have no node: its card says whether it exists"""
    kind, name = split_obj(obj)
    try:
        return edges(call, f"mdo/{kind}/{name}", dir, *kinds)
    except NotFound:
        card(call, kind, name)
        return [], {}


def resolve(call, query):
    """every candidate for a name or a part of it"""
    r = graph(call, "resolve", query=query, top=ALL)
    gone = [p["provider"] for p in r.get("providers") or [] if p.get("state") != "answered"]
    if gone:
        raise BslanError(f"graph resolve: no answer from {', '.join(gone)}")
    return r.get("candidates") or []


# ---------------------------------------------------------------- places and names

def main_root(ctx):
    """the folder of the main dump inside the workspace"""
    return ly.main_dir(ctx, "src/cf", "cf", "base") if (ctx or {}).get("ws") else MAIN


def ext_root(ctx):
    return f"src/cfe/{ly.ext_name(ctx)}"


def roots(ctx):
    """[(root_id, origin)]"""
    return [("", "main")] + ([(ext_root(ctx), "ext")] if ly.ext_name(ctx) else [])


def raw(loc, ctx):
    """a location {root_id, path} -> the path from the workspace, so that layout sees the part"""
    return f"{loc['root_id']}/{loc['path']}" if loc.get("root_id") else main_root(ctx) + loc["path"]


def place(node, ctx):
    """the module file of a graph node or a candidate"""
    loc = node.get("location") or (node.get("address") or {}).get("location")
    if loc and loc.get("path"):
        return raw(loc, ctx)
    m = re.match(r"(?:method|module)/file/(.+?)(?:::|$)", node["id"])
    if m:
        return m.group(1)
    raise BslanError(f"no file for {node['id']}: {node.get('location_unavailable')}")


MODULE_FILE = {"ManagerModule.bsl": "manager", "ObjectModule.bsl": "object", "RecordSetModule.bsl": "recordset"}


def modules(path, v, ctx):
    """ids of the module of a file, the likely one first: a module of an object has a name of its own, the rest go by path"""
    p = w.rel_path(path)
    out = [f"file/{ext_root(ctx) + '/' if ly.is_ext(v) and ly.ext_name(ctx) else main_root(ctx)}{p}"]
    m = re.fullmatch(r"CommonModules/([^/]+)/Ext/Module\.bsl", p)
    if m:
        return ["common/" + m.group(1)] + out
    m = re.fullmatch(r"([^/]+)/([^/]+)/Ext/(\w+\.bsl)", p)
    if m and m.group(3) in MODULE_FILE and m.group(1) in w.DIR_KIND:
        return [f"{MODULE_FILE[m.group(3)]}/{w.DIR_KIND[m.group(1)]}/{m.group(2)}"] + out
    return out


def first(fn, xs):
    """fn of the first x that exists"""
    for i, x in enumerate(xs):
        try:
            return x, fn(x)
        except NotFound:
            if i == len(xs) - 1:
                raise


def method_id(mod, name):
    return f"method/{mod}::{name}" if mod.startswith("file/") else f"method/{mod}/{name}"


def is_code(node_id):
    return node_id.startswith(("method/", "module/"))


def address(c):
    """the location of a candidate, {} when the server gives none (an object known only by references to it, a subscription)"""
    return (c.get("address") or {}).get("location") or {}


def kind_dir(c):
    """'Catalog' of a candidate, by the folder of its file"""
    return w.DIR_KIND.get(str(address(c).get("path", "")).split("/")[0])


def V(fn, mode="0", note=None):
    """fn(call, v, ctx) -> the answer in the shape of scoring"""
    def run(call, v, ctx):
        try:
            return fn(call, v, ctx or {})
        except NotFound:
            return {"not_found": True}
    return {"mode": mode, "run": run, **({"note": note} if note else {})}


def merged(fn):
    """a card that merges both parts: with an extension the source of the items is not told"""
    return lambda call, v, ctx: ly.told(fn(call, v, ctx), None, ctx)


# ---------------------------------------------------------------- lists of objects

def tree(call, kind):
    """names of one kind in the main configuration; the listing leaves the extension out without a word"""
    try:
        t = ask(call, "metadata", action="tree", filter=kind, max_output_tokens=ALL)[0]
    except BslanError as e:
        if str(e).startswith("Категория"):                  # the same words for an empty and an unknown category
            if counts(call)[0].get(kind, 0) == 0 and kind in COUNTED:
                return []
        raise
    out = []
    for line in t.split("\n## Расширение ")[0].split("\n"):
        m = re.match(r"- ([^\s\[]+)", line)
        if m:
            out.append(m.group(1).removeprefix("ФункциональнаяОпция."))
    return out


# the categories of the summary table; a kind of this list that is not in the table has no objects
COUNTED = {"Catalog", "Document", "InformationRegister", "AccumulationRegister", "AccountingRegister", "CalculationRegister", "Enum",
           "ChartOfCharacteristicTypes", "ChartOfAccounts", "ChartOfCalculationTypes", "BusinessProcess", "Task", "ExchangePlan",
           "Constant", "DataProcessor", "Report", "CommonModule", "EventSubscription", "Subsystem", "Role", "ScheduledJob",
           "DefinedType", "HTTPService", "WebService", "FunctionalOption"}


def counts(call):
    """({kind: number} of the main configuration, the same of the extension) from the summary tables"""
    t = ask(call, "metadata", action="tree", max_output_tokens=ALL)[0]
    out = []
    for part in (re.split(r"^# Расширение: ", t, maxsplit=1, flags=re.M) + [""])[:2]:
        out.append({w.ru_kind(k) or k: int(n) for k, n in re.findall(r"^\| ([^|]+?) \| (\d+) \|", part, re.M)})
    if not out[0]:
        raise BslanError("metadata tree: no table in the reply")
    return out


def kind_count(call, v, ctx):
    kind = v["kind"]
    if kind == "Subsystem":                                 # the table counts the nested ones too, the address in the listing tells them
        n = len([x for x in tree(call, kind) if ".Subsystem." not in x])
        if not ly.ext_name(ctx):
            return n
        t = ask(call, "metadata", action="tree", filter=kind, max_output_tokens=ALL)[0].partition("\n## Расширение ")[2]
        own = [x for x in re.findall(r"^- (\S+)\n\s+ObjectBelonging=Own;", t, re.M) if ".Subsystem." not in x]
        return ly.told(n + len(own), None if own else "main", ctx)
    main, ext = counts(call)
    if kind not in main and kind not in COUNTED:
        raise BslanError(f"metadata tree does not count {kind}")
    if not ly.ext_name(ctx):
        return main.get(kind, 0)
    if kind == "FunctionalOption":                          # resolve does not know the options, but their cards name the parts
        own = options(call, ctx)[1]
    elif kind == "ScheduledJob":
        own = len(jobs(call, v, ctx)[1])
    elif ext.get(kind) or kind in UNCOUNTED:
        own = len(ext_own(call, kind, tree(call, kind), ctx))
        if kind not in UNCOUNTED and own > ext[kind]:
            raise BslanError(f"metadata tree counts {ext[kind]} {kind} in the extension, graph resolve finds {own} of its own")
        if own != ext.get(kind):                            # the rest is taken for adopted; asking about each name of main is too long
            note_partial({"outcome": "partial", "total": ext.get(kind), "metadata_incomplete_reasons": [f"{own} own objects found"]}, v)
    else:
        own = 0
    return ly.told(main.get(kind, 0) + own, None if own else "main", ctx)


# kinds the summary table of the extension leaves out without a word
UNCOUNTED = {"Role", "EventSubscription", "DefinedType", "HTTPService", "WebService"}


def name_prefix(ctx):
    """NamePrefix of the extension, from its Configuration.xml, which a user knows; the name of the extension without a workspace"""
    ws = ctx.get("ws")
    if not ws:
        return ly.ext_name(ctx)
    m = re.search(r"<NamePrefix>([^<]+)<", (Path(ws) / ext_root(ctx) / "Configuration.xml").read_text(encoding="utf-8-sig"))
    if not m:
        raise BslanError("the extension has no NamePrefix: resolve has nothing to look for its objects by")
    return m.group(1)


def ext_own(call, kind, main, ctx):
    """names of the extension's own objects of a kind; main: the names of the main configuration, an adopted object is among them.
    No tool lists them, resolve finds them by a part of the name (the prefix), of the graph id or of the path of a module. An own
    object without the prefix, edges and modules is missed"""
    have, out = {n.casefold() for n in main}, {}
    folder = next(d for d, k in w.DIR_KIND.items() if k == kind)
    for q in (name_prefix(ctx), f"mdo/{kind}/", f"{ext_root(ctx)}/{folder}/"):
        for c in resolve(call, q):
            if address(c).get("root_id") and kind_dir(c) == kind:
                n = address(c)["path"].split("/")[1].removesuffix(".xml")
                if n.casefold() not in have:
                    out[n] = None
    return sorted(out)


def in_ext(call, kind, name):
    """has the extension an object of this kind and name; an adopted object is a candidate twice, once for each part"""
    return any(address(c).get("root_id") and kind_dir(c) == kind and c["display"].casefold() == name.casefold() for c in resolve(call, name))


def by_prefix(call, v, ctx):
    p = v["prefix"].casefold()
    names = [n for n in tree(call, v["kind"]) if n.casefold().startswith(p)]
    if not ly.ext_name(ctx):
        return names
    own = [c["display"] for c in resolve(call, v["prefix"]) if c["category"] in OBJECTS and address(c).get("root_id")
           and kind_dir(c) == v["kind"] and c["display"].casefold().startswith(p)]
    return ly.merge([(names, "main"), (own, "ext")], ctx)


OBJECTS = ("metadata_object", "common_module")


def by_name(call, v, ctx):
    if v["match"] not in ("name", "name_or_synonym"):       # name_or_synonym: what the names give, a synonym alone is missed
        raise BslanError("synonyms are not searched: resolve looks at names only")
    q = v["query"].casefold()
    got = {"main": [], "ext": []}
    for c in resolve(call, v["query"]):
        if c["category"] in OBJECTS and q in c["display"].casefold() and kind_dir(c) in v["kinds"]:
            got["ext" if address(c).get("root_id") else "main"].append(f"{kind_dir(c)}.{c['display']}")
    return ly.merge([(list(dict.fromkeys(got[o])), o) for o in ("main", "ext")], ctx)


def attribute_owners(call, v, ctx):
    """members of the objects themselves: attribute/<Kind>/<Object>/<Name>; columns of tabular sections are ts_attr/..."""
    out = {}
    for c in resolve(call, v["attribute"]):
        x = (c.get("id") or "").split("/")
        if x[0] == "attribute" and len(x) == 4 and x[3].casefold() == v["attribute"].casefold():
            out[f"{x[1]}.{x[2]}"] = None
    return sorted(out)


def subsystem_content(call, v, ctx):
    return card(call, "Subsystem", ".Subsystem.".join(v["subsystem"].split("/")))[1]["content"]


def subsystems_of(call, v, ctx):
    """the graph names a subsystem without its parents: the address comes from the tree, namesakes are told apart by content"""
    names = {f.split("/", 2)[2].casefold() for f, _, _ in object_edges(call, v["object"], "in", "subsystem_membership")[0]}
    if not names:
        return []
    t = ask(call, "metadata", action="tree", filter="Subsystem", max_output_tokens=ALL)[0]
    alls = list(dict.fromkeys(re.findall(r"^- (\S+)", t, re.M)))
    out = []
    for n in names:
        same = [a for a in alls if a.split(".")[-1].casefold() == n]
        if not same:
            raise BslanError(f"subsystem {n} of the graph is not in the tree")
        out += same if len(same) == 1 else [a for a in same if v["object"].casefold() in
                                            {x.casefold() for x in card(call, "Subsystem", a)[1]["content"]}]
    return sorted(a.replace(".Subsystem.", "/") for a in out)


# ---------------------------------------------------------------- cards of objects

def own_paths(o):
    """[["Attribute", X], ["TabularSection", T], ["TabularSection", T, "Attribute", X], ...]: members written in the XML; the
    lists of the card also hold the standard attributes"""
    ps = o.get("read_properties") or {}
    if "members" not in ps:
        raise BslanError("the card has no list of its own members")
    return [m["path"] for m in ps["members"]]


FIELDS = ("Attribute", "Dimension", "Resource", "AddressingAttribute", "AccountingFlag", "ExtDimensionAccountingFlag")


def members(call, v, ctx):
    ps = own_paths(card(call, v["kind"], v["name"])[1])
    return [p[1] for p in ps if len(p) == 2 and p[0] in FIELDS + ("TabularSection",)]


def type_names(t):
    """an attribute type of a card -> ['CatalogRef.X', 'string', ...]"""
    if isinstance(t, str):
        t = {t: None}
    if not isinstance(t, dict) or len(t) != 1:
        raise BslanError(f"unknown type in the card: {t}")
    (k, x), = t.items()
    if k == "Composite":
        return [n for y in x["types"] for n in type_names(y)]
    if k == "Ref":
        return [f"{x['mdo_type']}Ref.{x['name']}"]
    if k == "DefinedType":
        return ["DefinedType." + x["name"]]
    if k == "CharacteristicValue":
        return ["Characteristic." + x["name"]]
    if k == "AnyObjectRef":
        return [x["mdo_type"] + "Ref"]
    if k in ("Platform", "PlatformNamed", "UnknownNamed"):
        return [x]
    simple = {"String": "string", "Number": "decimal", "Boolean": "boolean", "Date": "dateTime", "DateTime": "dateTime",
              "Uuid": "UUID"}
    return [simple.get(k, k)]                               # AnyRef, ValueStorage, Unknown stay as they are


def value_types(o):
    """types of the values of a chart of characteristic types: a property of the chart, not of an attribute"""
    t = (o.get("read_properties") or {}).get("characteristic_value_type")
    return type_names(t) if t else []


def typed(o):
    """[(name, type)] of the object's own attributes, dimensions, resources and of the columns of its tabular sections"""
    own = {p[1].casefold() for p in own_paths(o) if len(p) == 2 and p[0] in FIELDS}
    out = [(a["name"], a.get("attr_type", a.get("type"))) for f in ("dimensions", "resources", "attributes") for a in o.get(f) or []
           if a["name"].casefold() in own]
    return out + [(a["name"], a.get("attr_type", a.get("type"))) for s in o.get("tabular_sections") or [] for a in s.get("attributes") or []]


def attr_type(call, v, ctx):
    for n, t in typed(card(call, *split_obj(v["object"]))[1]):
        if n.casefold() == v["attribute"].casefold():
            return type_names(t)
    raise NotFound(v["attribute"])                          # the card lists every attribute of the object


def data_refs_out(call, v, ctx):
    o = card(call, *split_obj(v["object"]))[1]
    ts = [x for _, t in typed(o) for x in type_names(t)] + value_types(o)
    out = dict.fromkeys(w.kind_name(x) for x in ts if re.match(r"\w+Ref\.|DefinedType\.", x))
    return [x for x in out if x.casefold() != v["object"].casefold()]      # a reference to itself is not asked about


def enum_values(call, v, ctx):
    return [x["name"] for x in card(call, "Enum", v["name"])[1]["enum_values"]]


def predefined(call, v, ctx):
    o = card(call, *split_obj(v["object"]))[1]
    if o.get("predefined_unread"):
        raise BslanError("the card says that the predefined items were not read")
    return [x["name"] for x in o["predefined_items"]]


PROPS = {"InformationRegisterPeriodicity": "periodicity", "WriteMode": "write_mode", "Hierarchical": "hierarchical",
         "HierarchyType": "hierarchy_type", "CodeLength": "code_length", "CodeType": "code_type"}


def property_value(call, v, ctx):
    kind, name = split_obj(v["object"])
    key = PROPS.get(v["property"]) or re.sub(r"(?<!^)(?=[A-Z])", "_", v["property"]).lower()
    x = (common_module(call, name) if kind == "CommonModule" else card(call, kind, name)[1]["read_properties"]).get(key)
    if x is None:
        raise BslanError(f"the card gives no value for {v['property']}" if v["property"] in PROPS else f"no card shows {v['property']}")
    return [str(x).lower() if isinstance(x, bool) else str(x)]


FLAGS = {"Глобальный": "Global", "Клиент": "ClientManagedApplication", "Сервер": "Server", "ВызовСервера": "ServerCall",
         "Привилегированный": "Privileged"}


def module_flags(call, v, ctx):
    t = ask(call, "metadata", action="tree", filter="CommonModule", max_output_tokens=ALL)[0]
    for name, flags in re.findall(r"^- (\S+)(?: \[([^\]]*)\])?\s*$", t, re.M):
        if name.casefold() == v["module"].casefold():
            return ly.told([FLAGS.get(f, f) for f in flags.split(", ") if f], "main", ctx)
    if ly.ext_name(ctx):                                   # the listing is of the main configuration only
        common_module(call, v["module"])
        raise BslanError(f"metadata tree does not list the modules of the extension: no flags for {v['module']}")
    raise NotFound(v["module"])


def http_service(call, v, ctx):
    t, out, url = card(call, "HTTPService", v["service"])[0], [], None
    for line in t.split("\n"):
        m = re.match(r"- URLTemplate: (.*)$", line)
        if m:
            url = m.group(1).strip()
        m = re.match(r"\| ([^|]+) \| ([^|]+) \| ([^|]+) \|$", line)
        if m and url is not None and m.group(1) != "Метод":
            out.append(f"{url} {m.group(2).strip()} {m.group(3).strip()}")
    return out


def web_service(call, v, ctx):
    t = card(call, "WebService", v["service"])[0]
    return [f"{a.strip()}:{b.strip()}" for a, b in re.findall(r"^\| ([^|]+) \| ([^|]+) \| .*\|$", t, re.M) if a.strip() != "Операция"]


def job_method(call, name):
    return (card(call, "ScheduledJob", name)[1].get("handler") or "").removeprefix("CommonModule.")


def job(call, v, ctx):
    x = job_method(call, v["job"])
    if not x:
        raise BslanError("the card gives no method")
    return [x]


def common_module(call, name):
    """raises NotFound for a missing one; metadata object says "не найден" about every common module"""
    return graph(call, "node", id="module/common/" + name)["node"]


def jobs_of(call, v, ctx):
    m = v["module"].casefold() + "."
    out = [[x for x in xs if job_method(call, x).casefold().startswith(m)] for xs in jobs(call, v, ctx)]
    if not any(out):
        common_module(call, v["module"])
    return ly.merge(list(zip(out, ("main", "ext"))), ctx)


def jobs(call, v, ctx):
    """(names of the jobs of the main configuration, names of the extension's own ones)"""
    names, own = tree(call, "ScheduledJob"), []
    n = counts(call)[1].get("ScheduledJob", 0) if ly.ext_name(ctx) else 0
    if n:
        own = ext_own(call, "ScheduledJob", names, ctx)
        left = n - len(own)                                 # the table counts the adopted jobs too: the rest must be among them
        for x in names:
            if left <= 0:
                break
            left -= in_ext(call, "ScheduledJob", x)
        if left:
            if v.get("module"):
                common_module(call, v["module"])            # a missing module is an answer all the same
            raise BslanError(f"metadata tree counts {n} scheduled jobs in the extension, graph resolve finds {n - left} of them")
    return names, own


def plan_content(call, v, ctx):
    ps = card(call, "ExchangePlan", v["plan"])[1]["read_properties"]
    if ps.get("exchange_plan_content") is None:
        raise BslanError("the card has no content of the plan")
    return w.with_partial(ly.told([x["metadata"] for x in ps["exchange_plan_content"]], None, ctx),
                          None if ps.get("exchange_plan_content_complete") else "exchange_plan_content_complete: false")


def options(call, ctx):
    """({name: card} of the options of the main configuration, the number of the extension's own ones). The table counts the options of
    the extension, adopted ones too; an adopted one has both parts in source_roots of its card"""
    n = counts(call)[1].get("FunctionalOption", 0) if ly.ext_name(ctx) else 0
    out = {}
    for x in tree(call, "FunctionalOption"):
        st = ask(call, "metadata", action="object", object_type="FunctionalOption", object_name=x, max_output_tokens=ALL)[1]
        out[x] = st.get("object") or {}
        n -= bool(ly.ext_name(ctx)) and len(st["source_roots"]) > 1
    if n < 0:
        raise BslanError("the cards name more adopted options than metadata tree counts in the extension")
    return out, n


def options_of(call, v, ctx):
    """options whose content names the object, an attribute of it or a column of its tabular section"""
    obj = v["object"].casefold()
    out = []
    cards, own = options(call, ctx)
    if own:                                                 # a card opens by the name, but resolve does not know functional options
        card(call, *split_obj(v["object"]))                 # a missing object is an answer all the same
        raise BslanError(f"the extension has {own} functional options of its own (metadata tree, source_roots of the cards), no tool tells their names")
    for n, o in cards.items():
        if o.get("resolution_incomplete"):
            raise BslanError(f"the card of {n} is not complete")
        if any(x.casefold() == obj or x.casefold().startswith(obj + ".") for x in o["content"]):
            out.append(n)
    if not out:
        card(call, *split_obj(v["object"]))                 # raises NotFound for a missing object
    return ly.told(out, "main", ctx)


# ---------------------------------------------------------------- forms and templates

def scope(ctx):
    """forms, templates and roles are read from the main dump alone unless root_id names the extension (its name here, not
    its folder as in the locations); then the main dump and the extension are read together"""
    return {"root_id": ly.ext_name(ctx)} if ly.ext_name(ctx) else {}


def items_of(action, field):
    def fn(call, v, ctx):
        kind, name = split_obj(v[field])
        xs = ask(call, "metadata", action=action, object_type=kind, object_name=name, max_output_tokens=ALL, **scope(ctx))[1]["object"]["items"]
        if not xs:
            card(call, kind, name)                          # an empty list is also the answer for a missing object
        return ly.merge([([x["name"] for x in xs if bool(x["root_id"]) == (o == "ext")], o) for o in ("main", "ext")], ctx)
    return fn


def inner(call, action, obj, name, ctx):
    """the card of a form or a template -> its object"""
    kind, owner = split_obj(obj)
    a = {"form_name" if action == "form" else "template_name": name or owner}
    if kind not in ("CommonForm", "CommonTemplate"):
        a["object_name"] = owner
    return ask(call, "metadata", action=action, object_type=kind, max_output_tokens=ROLE if action == "template" else ALL, **a, **scope(ctx))[1]["object"]


# reasons about what no question asks: parameters, pages, data paths of elements, the age of a sidecar. Unread attributes come
# as attributes: null and are an error for O11.2 only
HARMLESS = {"inherited_parameters_unread", "inherited_attributes_unread", "page_order_unread", "nested_data_paths_unread",
            "legacy_freshness_mtime_only"}


def form_view(call, v, ctx):
    f = inner(call, "form", v["object"], v.get("form"), ctx)["form"]
    if f is None:
        raise BslanError("the server could not read the form")
    bad = [x for x in map(str, f.get("incomplete_reasons") or []) if x not in HARMLESS]
    if bad:                                                 # e.g. the main form of an adopted one was not found
        raise BslanError(f"the form is not complete: {', '.join(bad)}")
    return f


def form_handlers(call, v, ctx):
    return sorted({b["procedure"] for b in form_view(call, v, ctx)["bindings"] if b["owner_kind"] != "command" and b.get("procedure")})


def form_attributes(call, v, ctx):
    xs = form_view(call, v, ctx)["attributes"]
    if xs is None:
        raise BslanError("the server could not read the attributes of the form")
    return [x["path"][0] for x in xs if len(x["path"]) == 1]


def composition(call, v, ctx):
    """the data composition schema of a template, {} when the template is something else"""
    return (inner(call, "template", v["owner"], v.get("template"), ctx).get("content") or {}).get("composition") or {}


def dcs_params(call, v, ctx):
    return [c["text"] for p in composition(call, v, ctx).get("parameters") or [] for c in p["children"] if c["name"] == "name"]


def dcs_reads(call, v, ctx):
    """the reply leaves out the parts of a union and says so (completeness partial, composition_content_unsupported): the answer keeps the mark"""
    out, gaps, todo = set(), [], list(composition(call, v, ctx).get("data_sets") or [])
    for d in todo:
        inside = d.get("data_sets") or []
        if d["kind"].endswith("DataSetUnion") and not inside:
            gaps.append(d["name"])
        todo += inside
        out |= tables_in(re.sub(r"(?<!:)//[^\n]*", "", d.get("query") or ""))
    return w.with_partial(ly.told(sorted(out), None, ctx), f"composition_content_unsupported: no parts of the union {', '.join(gaps)}" if gaps else None)


# ---------------------------------------------------------------- roles

def ext_roles(call, ctx):
    """names of the extension's own roles; the listing of metadata tree leaves them out"""
    if not ly.ext_name(ctx):
        return set()
    return {c["display"] for c in resolve(call, "mdo/Role/") if c["category"] == "metadata_object" and address(c).get("root_id")}


def role_rights(call, name, ctx, own=None):
    """({object: {right: given or not}}, set_for_new_objects of the main part) of a role; an adopted role has rights of its own in
    each part, a right given by one of them is given. own: the roles of the extension, when many roles are read: the refusal for a
    role the extension does not hold takes the server seconds"""
    out, found, new = {}, False, False
    for label in [""] + ([ly.ext_name(ctx)] if ly.ext_name(ctx) and (own is None or name in own) else []):
        try:
            o = card(call, "Role", name, root_id=label)[1]
        except NotFound:
            continue
        r = o["rights"]
        if r is None:
            # an adopted role mostly has no Rights.xml: the server says rights_unavailable, the rights of the main part stand
            if found and (o.get("identity") or {}).get("object_belonging") == "Adopted":
                continue
            raise BslanError(f"the rights of {name} were not read")
        found = True
        new = new or (not label and r.get("set_for_new_objects") is True)
        for o in r["objects"]:
            d = out.setdefault(o["object"], {})
            for x in o["rights"]:
                d[x["name"].casefold()] = d.get(x["name"].casefold(), False) or x["value"] is True
    if not found:
        raise NotFound(name)
    return out, new


def role_objects(call, v, ctx):
    return sorted({".".join(o.split(".")[:2]) for o, rs in role_rights(call, v["role"], ctx)[0].items()
                   if any(rs.values()) and not o.startswith("Configuration")})


def roles_of(call, v, ctx):
    """The file of a role names only what differs from its defaults: in a role with set_for_new_objects a right that is not named is
    given, and the object itself may be not named at all. The graph does not link such a role, so every card is read"""
    named = {f.split("/", 2)[2] for f, _, _ in object_edges(call, v["object"], "in", "role_reference")[0]}
    out, obj, right, own = [], v["object"].casefold(), v["right"].casefold(), ext_roles(call, ctx)
    roles = sorted(named | set(tree(call, "Role")) | own)
    if ly.ext_name(ctx):                                    # the graph has an adopted role once, as one of main, with the edges of both parts
        own |= {n for n in named - own if in_ext(call, "Role", n)}
    for name in roles:
        objs, new = role_rights(call, name, ctx, own)
        if next((rs for o, rs in objs.items() if o.casefold() == obj), {}).get(right, new):
            out.append(name)
    return out


# ---------------------------------------------------------------- subscriptions

def subs_by(call, v, ctx):
    if v.get("handler_module"):
        out = set()
        for m in common_module(call, v["handler_module"])["methods"]:
            if m["is_export"]:                              # a handler must be exported
                out |= {f.split("/", 2)[2] for f, _, _ in edges(call, m["id"], "in", "event_subscription")[0]}
        return ly.told(sorted(out), None, ctx)
    names, own = tree(call, "EventSubscription"), []
    if ly.ext_name(ctx):
        own = [c["display"] for c in resolve(call, "mdo/EventSubscription/") if c["category"] == "metadata_object"
               and address(c).get("root_id")]
    hit = lambda n: re.search(rf"^- Событие: {re.escape(v['event'])}\s*$", card(call, "EventSubscription", n)[0], re.M | re.I)
    return ly.merge([([n for n in names if hit(n)], "main"), ([n for n in own if hit(n)], "ext")], ctx)


# ---------------------------------------------------------------- modules

def outline(call, path, root):
    """[{name, export, start, end}] of a module, lines from 1; start is the line of the header, below the directives"""
    st = ask(call, "outline", path=path, root_id=root, max_output_tokens=ALL)[1]
    out, todo = [], [st]
    while todo:
        x = todo.pop()
        todo += x.get("regions") or []
        out += [{"name": m["name"], "export": m["export"], "start": m["range"]["start_line"] + 1, "end": m["enclosing_range"]["end_line"] + 1}
                for m in x.get("members") or [] if m["kind"] in ("procedure", "function")]
    return sorted(out, key=lambda m: m["start"])


def of_file(fn):
    """fn(methods, v) for the file the question names, or for the module as both parts make it"""
    def run(call, v, ctx):
        if ly.in_both(v, ctx):
            got = []
            for root, o in roots(ctx):
                try:
                    got.append((fn(outline(call, w.rel_path(v["path"]), root), v), o))
                except NotFound:
                    continue
            if not got:
                raise NotFound(v["path"])
            return ly.merge(got, ctx)
        ext = ly.is_ext(v) and ly.ext_name(ctx)
        ans = fn(outline(call, w.rel_path(v["path"]), ext_root(ctx) if ext else ""), v)
        return ly.told(ans, "ext" if ext else "main", ctx)
    return run


def method_range(ms, v):
    for m in ms:
        if m["name"].casefold() == v["method"].casefold():
            return {"start": m["start"], "end": m["end"]}
    raise NotFound(v["method"])


def exports(call, v, ctx):
    got = []
    for root, o in roots(ctx):
        try:
            got.append(([m["name"] for m in outline(call, f"CommonModules/{v['module']}/Ext/Module.bsl", root) if m["export"]], o))
        except NotFound:
            continue
    if not got:
        raise NotFound(v["module"])
    return ly.merge(got, ctx)


# ---------------------------------------------------------------- methods by name and by text

def methods(call, query, keep, ctx):
    """[(raw path, name)] of the methods whose name keep() accepts"""
    return [(place(c, ctx), c["display"]) for c in resolve(call, query) if c["category"] == "module_method" and keep(c["display"])]


def definition(call, v, ctx):
    return ly.files(sorted(p for p, _ in methods(call, v["name"], lambda n: n.casefold() == v["name"].casefold(), ctx)), ctx)


def proc_words(call, v, ctx):
    want = {x.lower() for x in v["words"]}
    return ly.files(sorted(methods(call, max(v["words"], key=len), lambda n: want <= words_of(n), ctx)), ctx)


def code_hits(call, query, limit=HITS):
    return ask(call, "search", action="search_code", query=query, limit=limit, max_output_tokens=ALL)[1]["hits"]


PART = re.compile(r" \(часть \d+\)$")                    # a method longer than 32 KB is indexed in pieces, the piece is named so


def hit_id(h, ctx):
    """the graph id of the method of a hit, None for a hit outside methods. The server gives no graph_id for a module whose id is
    a path when src/cf is a link, though the graph knows it: then the id is made of the path and the name in the hit"""
    if h.get("graph_id"):
        return PART.sub("", h["graph_id"]) if h["graph_id"].startswith("method/") else None
    if h.get("kind") not in ("procedure", "function"):
        return None
    return method_id(modules(h["path"], {"origin": "ext"} if h.get("root_id") else {}, ctx)[0], PART.sub("", h["symbol"]))


def in_procs(call, v, ctx):
    """methods with every word. search_code finds whole words and gives at most 50 methods: a full page of every word means that
    there may be more; the text of the methods is checked here"""
    terms = v.get("terms") or [v["pattern"]]
    for x in sorted(terms, key=len, reverse=True):
        hits = code_hits(call, x)
        if len(hits) < HITS:
            break
    else:
        raise BslanError(f"search_code: {HITS} hits, the largest page; there may be more")
    return with_words(call, v, ctx, hits, terms)


def in_procs_together(call, v, ctx):
    """all the words in one query: the server joins them by OR and ranks the methods with every word higher. It does not say that a full
    page may be cut, so the answer has no mark"""
    return with_words(call, v, ctx, code_hits(call, " ".join(v["terms"])), v["terms"])


def with_words(call, v, ctx, hits, terms):
    found = {}
    for h in hits:
        i = hit_id(h, ctx)
        if i:
            found[i] = (raw(h, ctx), PART.sub("", h["symbol"]))
    text = sources(call, list(found))
    if "terms" in v:                                        # the question looks in the body: not in the header, not in comments
        text = {i: body(t) for i, t in text.items()}
    return ly.files(sorted(set(p for i, p in found.items() if all(x.casefold() in text[i].casefold() for x in terms))), ctx)


def body(text):
    """the text of a method without its directives, header and comments"""
    lines = [uncomment(x) for x in text.split("\n")]
    head = next((i for i, x in enumerate(lines) if ")" in x and not x.lstrip().startswith("&")), -1)
    return "\n".join(lines[head + 1:])


def semantic(call, v, ctx):
    return ly.files([(raw(h, ctx), h.get("symbol") or "") for h in code_hits(call, v["query"], 10)], ctx)


def sources(call, ids):
    """{method id: its text, from the directives on}"""
    out = {}
    ids = list(dict.fromkeys(ids))
    for i in range(0, len(ids), 50):
        for x in graph(call, "source", ids=ids[i:i + 50], max_output_tokens=ALL)["items"]:
            if "source" not in x:
                raise BslanError(f"graph source {x.get('id')}: {x.get('error')}")
            out[x["id"]] = x["source"]
    return out


# ---------------------------------------------------------------- calls

def callers(call, v, ctx, depth=1, **kw):
    """who calls a method of a common module -> edges(). Edges of subscriptions are not calls"""
    return edges(call, f"method/common/{v['module']}/{v['method']}", "in", "call", depth=depth, **kw)


def code_name(node):
    """the method of a node, "" for the body of a module"""
    return node["name"] if node["id"].startswith("method/") else ""


def callers_of(depth):
    def fn(call, v, ctx):
        es, nodes = callers(call, v, ctx, depth)
        return ly.files(sorted({(place(nodes[f], ctx), code_name(nodes[f])) for f, _, _ in es}), ctx)
    return fn


def callers_over(call, v, ctx):
    """callers_of(1) with the methods that intercept the asked one through &Вместо: the graph has no such edge, symbol_info gives the
    place of each interceptor without its name, the outline of that module names it"""
    es, nodes = callers(call, v, ctx)
    out = {(place(nodes[f], ctx), code_name(nodes[f])) for f, _, _ in es}
    st = ask(call, "symbol_info", symbol=f"{v['module']}.{v['method']}")[1]
    for d in st.get("definitions") or []:
        if d.get("role") == "instead":
            loc = d["location"]
            line = loc["range"]["start_line"] + 1
            names = [m["name"] for m in outline(call, loc["path"], loc["root_id"]) if m["start"] <= line <= m["end"]]
            out.add((raw(loc, ctx), names[0] if names else ""))
    return ly.files(sorted(out), ctx)


INSTEAD_RX = re.compile(r'^\s*&(?:Around|Вместо)\s*\(\s*"([^"]+)"', re.I | re.M)
PROCEED_RX = re.compile(r"(?<![\w.])(?:ProceedWithCall|ПродолжитьВызов)\s*\(", re.I)


def instead_of(text):
    """the method that this one stands in for and calls through ПродолжитьВызов(), else None"""
    m = INSTEAD_RX.search(text)
    return m.group(1) if m and any(PROCEED_RX.search(code_only(x)) for x in text.split("\n")) else None


def interceptors(call, targets, ctx):
    """[(raw path, method)] of the extension's methods that stand in for these methods of main {(dump path, method)} and call them.
    The graph has no such edge: the outline of the same module in the extension names its methods, their text has the directive"""
    out, want = [], {}
    for path, m in targets:
        want.setdefault(path, set()).add(m.casefold())
    for path in sorted(want):
        try:
            names = [m["name"] for m in outline(call, path, ext_root(ctx))]
        except NotFound:
            continue                                        # the extension does not touch this module
        mod = modules(path, {"origin": "ext"}, ctx)[0]
        text = sources(call, [method_id(mod, n) for n in names]) if names else {}
        out += [(f"{ext_root(ctx)}/{path}", n) for n in names if (instead_of(text[method_id(mod, n)]) or "").casefold() in want[path]]
    return out


def callers_tree_over(call, v, ctx):
    """callers_of(depth) with the methods that intercept the asked one and its callers through &Вместо, as callers_over for one level"""
    depth = v.get("depth", 2)
    es, nodes = callers(call, v, ctx, depth)
    out = {(place(nodes[f], ctx), code_name(nodes[f])) for f, _, _ in es}
    if ly.ext_name(ctx):
        root = next(i for i in nodes if i.casefold() == f"method/common/{v['module']}/{v['method']}".casefold())
        level, seen = {root}, {root}
        for _ in range(depth - 1):                          # the interceptor of a method of level k is a caller of level k + 1
            level = {f for f, to, _ in es if to in level} - seen
            seen |= level
        at = {(f"CommonModules/{v['module']}/Ext/Module.bsl", v["method"])}
        for f in seen - {root}:
            p, name = place(nodes[f], ctx), code_name(nodes[f])
            if name and ly.origin(p, ctx) == "main":
                at.add((ly.rel(p, ctx), name))
        out |= set(interceptors(call, at, ctx))
    return ly.files(sorted(out), ctx)


def callees(call, v, ctx):
    mod, (es, nodes) = first(lambda m: edges(call, method_id(m, v["method"]), "out", "call"), modules(v["path"], v, ctx))
    items = []
    for _, to, _ in es:
        x, name = to.split("/"), nodes[to].get("name")
        if to.startswith(method_id(mod, "")) or x[1] == "file":
            n = name
        elif x[1] == "common":
            n = f"{x[2]}.{name}"
        else:
            n = f"{x[2]}.{x[3]}.{name}"
        items.append(n)
    if ly.is_ext(v) and ly.ext_name(ctx):                   # ПродолжитьВызов() is no edge of the graph: its target is named by the directive
        x = instead_of(sources(call, [method_id(mod, v["method"])]).popitem()[1])
        items += [x] if x else []
    # the source of an item is the part of the calling file, as in the questions; where the target lies is another matter
    return ly.told(list(dict.fromkeys(items)), "ext" if ly.is_ext(v) else "main", ctx)


def call_path(call, v, ctx):
    """from -> to by the callers of `to`, deeper and deeper until `from` is met or no new callers come"""
    start = {method_id(m, v["from"]).casefold() for m in modules(v["from_path"], v, ctx)}
    seen = -1
    for depth in DEPTHS:
        es, nodes = callers(call, {"module": v["to_module"], "method": v["to"]}, ctx, depth)
        root = next(i for i in nodes if i.casefold() == f"method/common/{v['to_module']}/{v['to']}".casefold())
        up = {}
        for f, to, _ in es:
            up.setdefault(to, []).append(f)
        dist, line = {root: 0}, [root]
        for x in line:
            for f in up.get(x, []):
                if f not in dist:
                    dist[f] = dist[x] + 1
                    line.append(f)
        hit = [d for i, d in dist.items() if i.casefold() in start and d]
        if hit:
            return ly.told({"reachable": True, "len": min(hit)}, None, ctx)
        if len(nodes) == seen:
            first(lambda m: graph(call, "node", id=method_id(m, v["from"])), modules(v["from_path"], v, ctx))    # is there such a method
            return ly.told({"reachable": False, "len": None}, None, ctx)
        seen = len(nodes)
    raise BslanError(f"the callers do not end at depth {DEPTHS[-1]}")


def call_place(call, v, ctx):
    es, nodes = callers(call, v, ctx, call_sites=True, max_call_sites=SITES)
    es = [(f, e) for f, _, e in es if f.startswith("method/")]
    for f, e in es:
        if e.get("call_sites_total", -1) != len(e.get("call_sites") or []):
            raise BslanError(f"call sites of {f}: {len(e.get('call_sites') or [])} of {e.get('call_sites_total')} "
                             f"{e.get('call_sites_unavailable', '')}")
    text = sources(call, [f for f, _ in es]) if es else {}
    rx = re.compile(rf"(?<!\w){re.escape(v['method'])}\s*\(", re.I)
    out = []
    for f, e in es:
        lines = text[f].split("\n")
        for s in e["call_sites"]:
            i = s["range"]["start_line"] - s["enclosing_range"]["start_line"]
            if not 0 <= i < len(lines):
                raise BslanError(f"the call in line {s['range']['start_line'] + 1} is outside the text of {f}")
            if blocks_at(lines, i, rx)[v["place"] == "try"] > 0:
                out.append((raw(s, ctx), nodes[f]["name"], s["range"]["start_line"] + 1))
    return ly.files(sorted(set(out)), ctx)


# ---------------------------------------------------------------- objects in code

def files_by(*kinds):
    """modules with an edge to the object"""
    def fn(call, v, ctx):
        es, nodes = object_edges(call, v["object"], "in", *kinds)
        return ly.files(sorted({place(nodes[f], ctx) for f, _, _ in es if is_code(f)}), ctx)
    return fn


def ref_files_graph(call, v, ctx):
    """files_by() plus the modules that call a method of the object's own manager module, Catalogs.X.Method(): such an edge leads to the
    code of that module, not to the object (docs/mcp/TOOLS_AND_EXTENSION.md, provenance). Only literal calls ("resolved"), and
    not those from the module itself: it calls its methods by the bare name"""
    es, nodes = object_edges(call, v["object"], "in")
    at = {place(nodes[f], ctx) for f, _, _ in es if is_code(f)}
    kind, name = split_obj(v["object"])
    try:
        node = first(lambda m: graph(call, "node", id="module/" + m), modules(f"{w.KIND_DIR[kind]}/{name}/Ext/ManagerModule.bsl", v, ctx))[1]["node"]
    except NotFound:
        return ly.files(sorted(at), ctx)                    # no manager module
    own = {m["id"] for m in node.get("methods") or []}
    for i in sorted(own):
        es, nodes = edges(call, i, "in", "call")
        at |= {place(nodes[f], ctx) for f, _, e in es if is_code(f) and f not in own and f != node["id"] and e.get("provenance") in (None, "resolved")}
    return ly.files(sorted(at), ctx)


PARTIAL_FILE = Path(__file__).parent / "runs" / "partial-bslan.jsonl"      # appended, never cleared here: delete it before a run


def note_partial(st, v):
    """references says itself that its answer is not complete: the answer stands, the fact is kept (as note_trunc of mcp-1c)"""
    if st.get("outcome") == "partial" or st.get("total_is_lower_bound"):
        PARTIAL_FILE.parent.mkdir(exist_ok=True)
        with PARTIAL_FILE.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"vars": v, **{k: st.get(k) for k in ("outcome", "total", "total_is_lower_bound", "metadata_incomplete_reasons")}},
                               ensure_ascii=False) + "\n")


def references(call, v):
    """[location] of the files of references; the tool is off until the server gets --enable-tool references"""
    obj = v["object"]
    st = ask(call, "references", symbol=".".join([ly_kind(obj), split_obj(obj)[1]]), limit=500, max_files=ALL, max_output_tokens=ALL)[1]
    if st.get("histogram_truncated"):
        raise BslanError("references: the list of files is cut")
    note_partial(st, v)
    if not st["files"]:                                     # the same empty reply for a missing object
        card(call, *split_obj(obj))
    return [f["location"] for f in st["files"]]


RU_OF = {v: k for k, v in w.KIND_RU.items()}


def ly_kind(obj):
    kind = split_obj(obj)[0]
    return RU_OF.get(kind, kind)


def ref_files(call, v, ctx):
    return ly.files(sorted(raw(f, ctx) for f in references(call, v) if f["path"].endswith(".bsl")), ctx)


def data_refs_in(call, v, ctx):
    """objects whose XML refers to the object, then the types of their attributes. A defined type has no card (see O2.8), but its XML
    can refer to an object only in its list of types: a reference the server finds in that file is the membership itself"""
    out = {}
    for f in references(call, v):
        m = re.fullmatch(r"([^/]+)/([^/]+)\.xml", f["path"])
        kind = w.DIR_KIND.get(m.group(1)) if m else None
        if kind == "DefinedType":
            out[f"{kind}.{m.group(2)}"] = None
        if kind not in CARDS or f"{kind}.{m.group(2)}".casefold() == v["object"].casefold():
            continue
        o = card(call, kind, m.group(2))[1]
        if any(w.kind_name(x).casefold() == v["object"].casefold() for x in [n for _, t in typed(o) for n in type_names(t)] + value_types(o)):
            out[f"{kind}.{m.group(2)}"] = None
    return sorted(out)


# kinds whose card lists attributes with types
CARDS = {"Catalog", "Document", "InformationRegister", "AccumulationRegister", "AccountingRegister", "CalculationRegister", "ExchangePlan",
         "ChartOfCharacteristicTypes", "ChartOfAccounts", "ChartOfCalculationTypes", "BusinessProcess", "Task", "DataProcessor", "Report"}


def targets(call, module, ctx, kind):
    """ids of the objects that the methods and the body of a module refer to by edges of one kind"""
    node = graph(call, "node", id="module/" + module)["node"]
    out = {}
    for i in [m["id"] for m in node.get("methods") or []] + [node["id"]]:
        try:
            out.update({to: None for _, to, _ in edges(call, i, "out", kind)[0]})
        except NotFound:
            if i != node["id"]:                             # the body of a module may have no edges and no node
                raise
    return list(out)


def module_queries(call, v, ctx):
    xs = first(lambda m: targets(call, m, ctx, "query_ref"), modules(v["path"], v, ctx))[1]
    return sorted({".".join(x.split("/")[1:3]) for x in xs if x.startswith("mdo/")})


def posting_code(call, v, ctx):
    xs = None
    for part in ("object", "manager"):                      # the manager module often writes the records too
        try:
            xs = (xs or []) + targets(call, f"{part}/Document/{v['document']}", ctx, "register_movement")
        except NotFound:
            continue
    if xs is None:
        card(call, "Document", v["document"])               # a document without modules writes nothing there
    return sorted({x.split("/")[2] for x in xs or []})


def register_records(call, v, ctx):
    return [".".join(to.split("/")[1:3]) for _, to, _ in object_edges(call, "Document." + v["document"], "out", "register_records")[0]]


def documents_of(call, v, ctx):
    return [".".join(f.split("/")[1:3]) for f, _, _ in object_edges(call, v["register"], "in", "register_records")[0]]


def platform_help(call, v, ctx):
    t, st = ask(call, "syntax_help", name=v["query"], max_output_tokens=ALL)
    if st.get("status") == "not_found":
        raise NotFound(v["query"])
    return t


# ---------------------------------------------------------------- the table

REFS = "needs --enable-tool references"

ADAPTERS = {
    "O1.1": [V(kind_count, note="metadata tree: the summary table, for subsystems the listing without nested ones; a kind that is not in it has no objects; "
                  "the extension's own objects by graph resolve: NamePrefix, graph id, path of a module")],
    "O1.2": [V(by_prefix, note="metadata tree with filter=kind, the start is checked here; the extension's objects by graph resolve")],
    "O1.3": [V(merged(subsystem_content), note="the address of a nested subsystem is A.Subsystem.B")],
    "O1.4": [V(merged(subsystems_of), note="graph: subsystem_membership; parents are taken from metadata tree")],
    "O2.1": [V(merged(members), note="read_properties.members: the lists of the card also hold standard attributes")],
    "O2.2": [V(merged(attr_type))],
    "O2.3": [V(merged(attribute_owners), note="graph resolve, ids attribute/Kind/Object/Name")],
    "O2.4": [V(merged(enum_values))],
    "O2.5": [V(merged(predefined))],
    "O2.6": [V(items_of("form", "object"), note="registers and other kinds without a folder in the server: error")],
    "O2.7": [V(merged(property_value), note="Posting and ReturnValuesReuse are in no card or node: error after the call")],
    "O3.4": [V(in_procs, "F", "search_code finds whole words, at most 50 methods; the text is checked by graph source")],
    "O3.5": [V(in_procs, "F", "the methods of the rarest word by search_code, the rest by graph source"),
             V(in_procs_together, "F", "all the words in one search_code, the text is checked by graph source")],
    "O4.1": [V(proc_words, note="graph resolve by the longest word; whole words are checked here")],
    "O4.2": [V(by_name, note="graph resolve: names only, an object found by its synonym alone is missed")],
    "O4.4": [V(semantic, note="search_code; without EMBEDDING_URL it matches words only")],
    "O5.1": [V(definition, note="graph resolve")],
    "O5.2": [V(exports, note="outline")],
    "O5.3": [V(module_flags, note="metadata tree shows five flags; ExternalConnection, ClientOrdinaryApplication and ReturnValuesReuse are not shown")],
    "O6.1": [V(of_file(method_range), note="outline: lines from the header to the end")],
    "O6.2": [V(of_file(lambda ms, v: [m["name"] for m in ms]), note="outline")],
    "O6.4": [V(of_file(lambda ms, v: [next((m["name"] for m in ms if m["start"] <= v["line"] <= m["end"]), "")]),
               note="outline does not say how many lines the file has: a line past the end looks like one outside the methods")],
    "O7.1": [V(callers_of(1), note="graph neighbors dir=in edge_kinds=[call]; callers also gives subscriptions"),
             V(callers_over, note="and the interceptors: symbol_info, their names by outline")],
    "O7.2": [V(callees, note="graph neighbors dir=out edge_kinds=[call]; a method of the extension: the target of ПродолжитьВызов() from &Вместо in its text")],
    "O7.3": [V(callers_of(2), note="graph neighbors depth=2"),
             V(callers_tree_over, note="and the interceptors of the method and of its callers: outline of the same module in the extension, "
                                       "the directives by graph source; without an extension the same as the first way")],
    "O7.4": [V(call_path, note="graph neighbors dir=in, deeper until the start is met or no new callers come")],
    "O7.5": [V(call_place, "F", "places by call_sites, the block is found here in the text of graph source")],
    "O8.1": [V(ref_files_graph, note="graph: every edge from code to the object, then the callers of the methods of its manager module"),
             V(ref_files, "F", "references, .bsl files; " + REFS)],
    "O8.2": [V(files_by("query_ref"), note="graph: query_ref")],
    "O8.3": [V(merged(data_refs_in), "F", "XML files of references, then the types in the cards; a defined type by the reference in its XML; " + REFS)],
    "O8.4": [V(merged(data_refs_out))],
    "O9.2": [V(subs_by, note="module: graph, event_subscription of its exported methods; event: every subscription's card")],
    "O10.1": [V(merged(register_records), note="graph: register_records")],
    "O10.2": [V(merged(documents_of), note="graph: register_records")],
    "O10.3": [V(merged(posting_code), note="graph: register_movement of the methods of the object and manager modules")],
    "O11.1": [V(merged(form_handlers), note="bindings of the form and its elements, commands are left out")],
    "O11.2": [V(merged(form_attributes))],
    "O12.1": [V(items_of("template", "owner"), note="the same kinds as in O2.6")],
    "O12.2": [V(merged(dcs_params))],
    "O12.3": [V(dcs_reads, note="tables are picked from the query texts; a union without its parts: the answer is marked incomplete, as the reply says")],
    "O13.1": [V(merged(roles_of), note="the card of every role of metadata tree and of graph role_reference; set_for_new_objects gives the rights not named")],
    "O13.2": [V(merged(role_objects))],
    "O14.1": [V(merged(module_queries), note="graph: query_ref of every method of the module")],
    "O15.1": [V(platform_help, note="syntax_help")],
    "O19.1": [V(merged(http_service))],
    "O19.2": [V(merged(web_service))],
    "O19.3": [V(merged(job))],
    "O19.4": [V(jobs_of, note="metadata tree, the extension's own by graph resolve, checked by the number in the table; then the card of every job")],
    "O19.5": [V(plan_content)],
    "O19.6": [V(options_of, note="metadata tree, then the card of every option; attributes of the object count; error when the extension has "
                                 "options of its own: their number is known, their names are not")],
}
