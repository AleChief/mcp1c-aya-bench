"""unica 0.18.0 adapters for the second olympiad.

The reply is structuredContent; wire.text_of puts it first, then the text block. Collections and searches page by
cursor. Addresses: main:<Kind>.<Name>[.<Branch>...]; a module is main:CommonModule.X or main:<Kind>.<Name>.Module.<Role>,
a form module main:<Kind>.<Name>.Form.<F>.Module.Form, the configuration modules main:Module.<Role>.

Paging. wire.call_paged follows every cursor up to 30 pages. Two things need more control, so the unica branch of
call_paged is replaced here (only in this process, only for unica):
    args["_single"] = True    one page, no cursor following (totals of a search, the first page of a collection)
    args["_maxpages"] = N     follow up to N pages (names search returns 1 match per page, a role has hundreds of rights)
    args["_also"] = [args2]   the same question to another source set: both replies come joined, first the main one
and a reply "call graph branch is not ready" is repeated every 5 s, as unica asks.

Extension. It is a source set of its own (v8project.yaml), its name is the address prefix: <Name>:Catalog.X. A view answers
one set only, so with ctx["ext_name"] an object is asked in main: and in <Name>:. Literal, regex and names searches without
scope cover every set; role=symbol / semantic take the first set only and are asked once more with scope <Name>:Configuration.
"""
import json, re, time
import wire as hp
import scoring as w
import layout as lay

# ---------------------------------------------------------------- transport


def _call_paged(c, server, tool, args):
    args = dict(args)
    also = args.pop("_also", None)
    if also:
        rs = [_call_paged(c, server, tool, a) for a in [args, *also]]
        return next((r for r, _, _ in rs if r.ok), rs[0][0]), "\n".join(t for _, t, _ in rs), sum(n for _, _, n in rs)
    single = args.pop("_single", False)
    maxp = args.pop("_maxpages", 30)
    for _ in range(180):                                   # the call graph is built in the background after start
        r, t = _call_once(c, tool, args)
        if "is not ready" not in t:
            break
        time.sleep(5)
    else:                                                  # "ok": true with no items would read as "nobody calls it"
        raise RuntimeError("unica: the call graph is not ready after 15 minutes")
    n, parts = 1, [t]
    while not single and r.ok and r.structured and n < maxp:
        if (r.structured.get("data") or {}).get("approximate"):
            break                                          # nearest names, none of them a match: they are dropped anyway
        cur = hp.sp._unica_cursor(r.structured)
        if not cur:
            break
        r, t = _call_once(c, tool, {**args, "cursor": cur}); n += 1; parts.append(t)
    return r, "\n".join(parts), n


def _call_once(c, tool, args):
    """one call; a transport-level failure (empty reply, JSON-RPC error, task_transport_failed with outcome retry -
    unica gives it while an earlier long scan still occupies the daemon) is repeated for up to ~5 minutes"""
    for attempt in range(20):
        r, t = _await_task(c, c.call(tool, args, timeout=900))
        if "outcome_uncertain" in t:                       # the task died on a page: what came before is not the answer
            raise RuntimeError("unica: task failed, outcome_uncertain")
        if r.ok or (t.strip() and "task_transport_failed" not in t):
            return r, t
        time.sleep(15)
    return r, t if t.strip() else f"transport failure: protocol_error={r.protocol_error} timed_out={r.timed_out}"


def _task_id(r):
    """the task whose result is still to be asked for: a receipt has the task and nothing else. "completed" may be a receipt
    too (the scan ended while the receipt was written): its matches come with unica.task.result only"""
    st = r.structured if isinstance(r.structured, dict) else {}
    d = st.get("data") or {}
    task = d.get("task") or {}
    return task.get("taskId") if task.get("status") == "working" or task.get("status") == "completed" and set(d) == {"task"} else None


def _await_task(c, r):
    """a long search turns into a task ("Task is still working", next: unica.task.result): wait for its result.
    Returns the final reply and its text, so that paging reads the cursor of the real result."""
    for _ in range(400):
        tid = _task_id(r)
        if not tid:
            break
        r2 = c.call("unica.task.result", {"taskId": tid, "waitMs": 7000}, timeout=900)
        t2 = hp.text_of(r2)
        if not r2.ok and (not t2.strip() or "task_transport_failed" in t2):
            time.sleep(3)                                  # a failed poll: poll again, the task is still there
            continue
        r = r2
    if _task_id(r):                                        # "ok": true without matches would read as "nothing found"
        raise RuntimeError(f"unica: no result of the task {_task_id(r)}")
    return r, hp.text_of(r)


_orig_call_paged = hp.call_paged
hp.call_paged = lambda c, server, tool, args: (_call_paged(c, server, tool, args) if server == "unica"
                                              else _orig_call_paged(c, server, tool, args))

# ---------------------------------------------------------------- reply readers


def pages(t):
    """every JSON page of a (paged) reply: lines that start with '{' and carry data"""
    out = []
    for line in (t or "").splitlines():
        if line.startswith("{"):
            try:
                d = json.loads(line)
            except Exception:
                continue
            if isinstance(d, dict) and ("data" in d or "ok" in d):
                out.append(d)
    return out


def first(t):
    p = pages(t)
    return next((x for x in p if x.get("ok")), p[0]) if p else {}      # an object of the extension only: main: refuses first


def data(t):
    return first(t).get("data") or {}


def items(t):
    return [i for p in pages(t) for i in ((p.get("data") or {}).get("items") or [])]


def set_items(t):
    """items with the source set they were read in: the address of the page's node, else the item's own"""
    return [(i, set_of(d.get("at") or i.get("at"))) for p in pages(t) for d in [p.get("data") or {}] for i in d.get("items") or []]


def set_of(at):
    return at.split(":", 1)[0] if at and ":" in at else None


def part(s, c):
    """source set name -> 'main' | 'ext' | None (the extension is off, or a set we did not ask about)"""
    e = lay.ext_name(c)
    return {"main": "main", e: "ext"}.get(s) if e else None


def sets(v, c):
    """the source sets an object is asked in"""
    e = lay.ext_name(c)
    return ["main"] if not e else [e] if lay.is_ext(v) else ["main", e]


def file_set(v, c):
    """the source set of the file the question names"""
    return lay.ext_name(c) if lay.ext_name(c) and lay.is_ext(v) else "main"


def both(a, v, c):
    """args with a main: address (at or scope) -> the same for every set of the question"""
    rs = [{k: s + x[4:] if k in ("at", "scope") and x.startswith("main:") else x for k, x in a.items()} for s in sets(v, c)]
    return rs[0] if len(rs) == 1 else {**rs[0], "_also": rs[1:]}


def role_args(a, c):
    """role=symbol / semantic without scope reads one source set only: the first by name, so AddOn comes before main and
    main before Дополнение. With an extension both sets are named"""
    e = lay.ext_name(c)
    return {**a, "scope": "main:Configuration", "_also": [{**a, "scope": f"{e}:Configuration"}]} if e else a


def named(pairs, c, order=False):
    """[(name, source set)] -> the answer. A name both parts have is an adopted object: one item of the main configuration"""
    if not lay.ext_name(c):
        xs = [x for x, _ in pairs]
        return sorted(set(xs)) if order else xs
    got = {}
    for x, s in pairs:
        got.setdefault(str(x).casefold(), (x, part(s, c)))
    xs = sorted(got.values()) if order else list(got.values())
    return lay.pack([x for x, _ in xs], [o for _, o in xs], c)


def filed(pairs, c):
    """[(file item, source set)] -> sorted answer; the same path of both parts stays as two items"""
    xs = sorted({(tuple(x) if isinstance(x, list) else x, part(s, c)) for x, s in pairs}, key=lambda y: (y[0], y[1] == "ext"))
    return lay.pack([list(x) if isinstance(x, tuple) else x for x, _ in xs], [o for _, o in xs], c)


def each_set(fn):
    """a function that reads one source set (c["_set"]) -> the answer over the sets of the question"""
    def run(call, v, c):
        ss = sets(v, c)
        if ss == ["main"]:
            return fn(call, v, c)
        return by_parts(call, [(lambda call, s=s: fn(call, v, {**c, "_set": s}), part(s, c)) for s in ss], c)
    return run


def by_parts(call, jobs, c):
    """[(fn(call) -> answer of one set, origin)] -> one answer. A set that refused leaves the answer of the other one marked; when
    the other one has no such object, it is a refusal"""
    parts, gaps = [], []
    for fn, o in jobs:
        codes = []

        def seen(tool, args, codes=codes):
            r = call(tool, args)
            codes += refused(r[1])
            return r
        a = fn(seen)
        if a is None or a == [] and codes:
            a = None
            gaps.append(codes[0] if codes else "no answer")
        parts.append((a, o))
    if gaps and all(a is None or isinstance(a, dict) and a.get("not_found") for a, _ in parts):
        return None
    return w.with_partial(lay.merge(parts, c), gaps[0] if gaps else None)


def S(c):
    return (c or {}).get("_set") or "main"


def matches(t):
    return [m for p in pages(t) for m in ((p.get("data") or {}).get("matches") or [])]


NF_RX = re.compile(r'"code"\s*:\s*"not_found"')


def refusals(t):
    """the refused replies of t: JSON lines with diagnostics and without "ok": true"""
    out = []
    for line in (t or "").splitlines():
        if line.startswith("{"):
            try:
                d = json.loads(line)
            except Exception:
                continue
            if isinstance(d, dict) and d.get("diagnostics") and not d.get("ok"):
                out.append(d)
    return out


def refused(t):
    """codes of the refusals that are not "no such object": the source set was not read"""
    cs = [[x.get("code") for x in d["diagnostics"] if isinstance(x, dict)] for d in refusals(t)]
    return [str(next(iter(c), None) or "refused") for c in cs if "not_found" not in c]


def not_found(t):
    """unica says explicitly that the addressed owner/member/path does not exist. With an extension the replies of both sets come
    joined (_also): one set without the object says nothing while the other one refused"""
    return bool(NF_RX.search(t or "")) and not pages_ok(t) and not refused(t)


def pages_ok(t):
    return any(p.get("ok") for p in pages(t))


def last(at):
    return at.split("#", 1)[0].rsplit(".", 1)[-1]


def kind_name(at):
    """main:Catalog.X[.more] -> Catalog.X"""
    p = at.split(":", 1)[-1].split(".")
    return ".".join(p[:2])


ROLE_FILE = {"Object": "ObjectModule.bsl", "Manager": "ManagerModule.bsl", "RecordSet": "RecordSetModule.bsl",
             "ValueManager": "ValueManagerModule.bsl", "Command": "CommandModule.bsl", "WebService": "Module.bsl",
             "HTTPService": "Module.bsl", "Module": "Module.bsl"}
APP_FILE = {"Session": "SessionModule.bsl", "ManagedApplication": "ManagedApplicationModule.bsl",
            "ExternalConnection": "ExternalConnectionModule.bsl", "OrdinaryApplication": "OrdinaryApplicationModule.bsl"}


def module_of(at):
    """an address inside a module (method, body line) -> the module address without the source set"""
    a = at.split(":", 1)[-1].split("#", 1)[0]
    a = a.split(".Method.", 1)[0]
    if a.endswith(".Body"):
        a = a[: -len(".Body")]
    return a


def addr2path(at):
    """module address (or an address inside it) -> dump-relative path; None when the shape is unknown"""
    p = module_of(at).split(".")
    if p[0] in ("Module", "Configuration"):
        role = p[-1]
        return f"Ext/{APP_FILE.get(role, role + 'Module.bsl')}"
    if len(p) < 2 or p[0] not in w.KIND_DIR:
        return None
    kind, name, rest = p[0], p[1], p[2:]
    d = w.KIND_DIR[kind]
    if kind == "CommonModule" and not rest:
        return f"CommonModules/{name}/Ext/Module.bsl"
    if kind == "CommonForm":
        return f"CommonForms/{name}/Ext/Form/Module.bsl"
    if kind == "CommonCommand":
        return f"CommonCommands/{name}/Ext/CommandModule.bsl"
    if len(rest) >= 2 and rest[0] == "Form":
        return f"{d}/{name}/Forms/{rest[1]}/Ext/Form/Module.bsl"
    if len(rest) >= 2 and rest[0] == "Command":
        return f"{d}/{name}/Commands/{rest[1]}/Ext/CommandModule.bsl"
    if len(rest) == 2 and rest[0] == "Module":
        return f"{d}/{name}/Ext/{ROLE_FILE.get(rest[1], rest[1] + 'Module.bsl')}"
    return None


FILE_ROLE = {"ObjectModule.bsl": "Object", "ManagerModule.bsl": "Manager", "RecordSetModule.bsl": "RecordSet",
             "ValueManagerModule.bsl": "ValueManager"}
APP_ROLE = {v: k for k, v in APP_FILE.items()}


def path2addr(path):
    """dump-relative module path -> module address; None when the path is not a module of the layout"""
    s = path.replace("\\", "/").split("/")
    if len(s) == 2 and s[0] == "Ext" and s[1] in APP_ROLE:
        return f"main:Module.{APP_ROLE[s[1]]}"
    if len(s) < 4 or s[0] not in w.DIR_KIND:
        return None
    kind, name = w.DIR_KIND[s[0]], s[1]
    tail = "/".join(s[2:])
    if kind == "CommonModule" and tail == "Ext/Module.bsl":
        return f"main:CommonModule.{name}"
    if kind == "CommonForm" and tail == "Ext/Form/Module.bsl":
        return f"main:CommonForm.{name}.Module.Form"
    if kind == "CommonCommand" and tail == "Ext/CommandModule.bsl":
        return f"main:CommonCommand.{name}.Module.Command"
    m = re.fullmatch(r"Forms/(\w+)/Ext/Form/Module\.bsl", tail)
    if m:
        return f"main:{kind}.{name}.Form.{m.group(1)}.Module.Form"
    m = re.fullmatch(r"Commands/(\w+)/Ext/CommandModule\.bsl", tail)
    if m:
        return f"main:{kind}.{name}.Command.{m.group(1)}.Module.Command"
    m = re.fullmatch(r"Ext/(\w+\.bsl)", tail)
    if m and m.group(1) in FILE_ROLE:
        return f"main:{kind}.{name}.Module.{FILE_ROLE[m.group(1)]}"
    if m and m.group(1) == "Module.bsl" and kind in ("WebService", "HTTPService"):
        return f"main:{kind}.{name}.Module.{kind}"
    return None


def ws_path(v, c):
    """the path unica.resolve takes. With an extension the same relative path may be in both sets, so it goes from the
    workspace root; without one it stays as asked"""
    if not lay.ext_name(c):
        return v["path"]
    return (f"src/cfe/{lay.ext_name(c)}/" if lay.is_ext(v) else lay.main_dir(c, "src/cf", "cf")) + v["path"]


def module_addr(call, v, c):
    """path -> module address: the layout rule, else unica.resolve; (addr, None) or (None, not-found answer)"""
    a = path2addr(v["path"])
    if a:
        return file_set(v, c) + a[4:], None
    ok, t, st = call("unica.resolve", {"paths": [ws_path(v, c)]})
    it = (data(t).get("items") or [{}])[0]
    if it.get("at"):
        return it["at"], None
    return None, ({"not_found": True} if it.get("code") == "not_found" else None)


def obj_addr(full, c=None):
    """'Catalog.X' -> 'main:Catalog.X'"""
    return f"{S(c)}:{full}"


def body_text(t):
    """a Body reply (one page): the JSON line, then the source lines"""
    lines = (t or "").split("\n")
    while lines and lines[0].startswith("{"):          # text_of may prepend the structured JSON too
        try:
            json.loads(lines[0])
        except Exception:
            break
        lines.pop(0)
    return "\n".join(lines)


TYPE_PRIM = {"string": "string", "number": "decimal", "boolean": "boolean", "date": "dateTime", "binaryData": "base64Binary",
             "valueStorage": "ValueStorage", "fixedStructure": "FixedStructure", "uuid": "UUID"}
TYPE_GEN = {"reference": "Ref", "object": "Object", "recordSet": "RecordSet"}


def type_names(tp):
    """unica type JSON {variants: [...]} -> type strings of the dump (CatalogRef.X, string, DefinedType.X)"""
    out = []
    for v in (tp or {}).get("variants") or []:
        k = v.get("kind")
        mp = v.get("metadataPath")
        if k in TYPE_GEN and mp:
            kk, _, nn = mp.partition(".")
            out.append(f"{kk}{TYPE_GEN[k]}.{nn}")
        elif k == "definedType" and mp:
            out.append(mp)
        elif k == "characteristicTypes" and mp:
            out.append("Characteristic." + mp.split(".", 1)[1])
        elif k == "referenceFamily":
            out.append(v.get("typeName") or "")
        elif k in TYPE_PRIM:
            out.append(TYPE_PRIM[k])
        else:
            out.append(json.dumps(v, ensure_ascii=False))
    return out


def symbol_path(h):
    """a symbol-search hit -> dump path"""
    g = (h.get("attributes") or {}).get("graphId") or ""
    m = re.match(r"method/file/(.+)::", g)
    if m:
        return lay.rel(m.group(1), None)
    m = re.match(r"method/common/(\w+)/", g)
    if m:
        return f"CommonModules/{m.group(1)}/Ext/Module.bsl"
    mp = (h.get("location") or {}).get("metadataPath") or ""
    mp = re.sub(r"\.FormModule$", ".Module.Form", mp)
    mp = re.sub(r"\.(Object|Manager|RecordSet|ValueManager|Command)Module$", r".Module.\1", mp)
    mp = re.sub(r"^CommonModule\.(\w+)\.Module$", r"CommonModule.\1", mp)
    return addr2path("main:" + mp)


def symbol_set(h):
    """the source set of a symbol hit"""
    loc = h.get("location") or {}
    s = loc.get("sourceSet")
    if isinstance(s, dict):
        s = s.get("name")
    return s or set_of(h.get("at")) or ("main" if loc else None)


def symbol_hits(t):
    out = []
    for m in matches(t):
        out += m.get("hits") or []
    return out


def nf_or(t, fn, c=None):
    """a reply -> fn(t), or the explicit not-found answer, or None when unica refused otherwise. With an extension the reply is of
    both sets: when one of them refused, the answer of the other one is marked as incomplete"""
    if not_found(t):
        return {"not_found": True}
    if not pages_ok(t):
        return None
    return w.with_partial(fn(t), next(iter(refused(t)), None) if lay.ext_name(c) else None)


# ---------------------------------------------------------------- r1 overview


def kind_count(call, v, c):
    """data.total of the kind collection. The extension's collection lists adopted objects too (they are already counted in
    main), and its rows do not tell them from its own: the node does (props.belonging)"""
    ok, t, st = call("unica.view", {"at": f"main:{v['kind']}", "limit": 1, "_single": True})
    n = nf_or(t, lambda t: data(t).get("total"))
    e = lay.ext_name(c)
    if not e:
        return n
    gaps = refused(t)
    ok, t, st = call("unica.view", {"at": f"{e}:{v['kind']}", "limit": 50, "_maxpages": 100})
    gaps += refused(t)
    if not pages_ok(t):
        return w.with_partial(n, gaps[0]) if gaps and isinstance(n, int) else None if gaps else n
    own = 0
    for i in items(t):
        b = (i.get("props") or {}).get("belonging")
        if b is None:
            ok, nt, st = call("unica.view", {"at": i["at"], "limit": 1, "_single": True})
            b = (data(nt).get("props") or {}).get("belonging")
        own += b == "own"
    return w.with_partial((n if isinstance(n, int) else 0) + own, gaps[0] if gaps else None)


def prefix_all(t, st, v, c):
    pre = v["prefix"].lower()
    return nf_or(t, lambda t: named([(last(i["at"]), s) for i, s in set_items(t) if last(i["at"]).lower().startswith(pre)], c), c)


def prefix_from(call, v, c):
    """view(from=prefix): read pages only while the names still start with the prefix"""
    pre = v["prefix"].lower(); at = f"{S(c)}:{v['kind']}"
    ok, t, st = call("unica.view", {"at": at, "from": v["prefix"], "limit": 50, "_single": True})
    if not pages_ok(t):
        return {"not_found": True} if not_found(t) else None
    out = []
    for _ in range(50):
        names = [last(i["at"]) for i in items(t)]
        good = [n for n in names if n.lower().startswith(pre)]
        out += good
        cur = first(t).get("cursor")
        if not cur or len(good) < len(names):
            break
        ok, t, st = call("unica.view", {"at": at, "limit": 50, "cursor": cur, "_single": True})
    return out


def subsystem_at(path):
    return "main:Subsystem." + ".Subsystem.".join(path.split("/"))


def subsystem_content(t, st, v, c):
    return nf_or(t, lambda t: named([(kind_name(i["at"]), s) for i, s in set_items(t) if i.get("relation") == "content"], c), c)


# ---------------------------------------------------------------- r2 object composition

MEMBER_BRANCHES = ("Attribute", "TabularSection", "Dimension", "Resource")


def members_node(call, v, c):
    at = f"{S(c)}:{v['kind']}.{v['name']}"
    ok, t, st = call("unica.view", {"at": at})
    if not pages_ok(t):
        return {"not_found": True} if not_found(t) else None
    out = []
    for b in data(t).get("branches") or []:
        if last(b["at"]) in MEMBER_BRANCHES and b.get("count"):
            ok, bt, st = call("unica.view", {"at": b["at"], "limit": 50, "_maxpages": 100})
            out += [last(i["at"]) for i in items(bt)]
    return out


KIND_MEMBERS = {"InformationRegister": ("Dimension", "Resource", "Attribute"),
                "AccumulationRegister": ("Dimension", "Resource", "Attribute"),
                "AccountingRegister": ("Dimension", "Resource", "Attribute"),
                "CalculationRegister": ("Dimension", "Resource", "Attribute")}


def members_direct(call, v, c):
    """the member branches of the kind, without reading the node first"""
    at = f"{S(c)}:{v['kind']}.{v['name']}"
    out, seen_ok = [], False
    for b in KIND_MEMBERS.get(v["kind"], ("Attribute", "TabularSection")):
        ok, t, st = call("unica.view", {"at": f"{at}.{b}", "limit": 50, "_maxpages": 100})
        if not_found(t) and not seen_ok:
            return {"not_found": True}
        seen_ok = seen_ok or pages_ok(t)
        out += [last(i["at"]) for i in items(t)]
    return out


def full_type(call, node, key):
    """the type of a node or collection item; a type over 2048 bytes is left out of props ("read it whole at
    <at>.Props.<key>") and is read at that address"""
    p = node.get("props") or {}
    if p.get(key):
        return p[key]
    if not node.get("at"):
        return None
    ok, t, st = call("unica.view", {"at": f"{node['at']}.Props.{key}"})
    return (data(t).get("props") or {}).get(key) if pages_ok(t) else None


def attr_type(call, v, c):
    for b in ("Attribute", "Dimension", "Resource"):
        ok, t, st = call("unica.view", {"at": f"{S(c)}:{v['object']}.{b}.{v['attribute']}"})
        if pages_ok(t):
            return type_names(full_type(call, data(t), "type"))
        if not not_found(t):
            return None
    return {"not_found": True}


def names_of_branch(t, st, v, c):
    return nf_or(t, lambda t: named([(last(i["at"]), s) for i, s in set_items(t)], c), c)


PROP_ALIAS = {"InformationRegisterPeriodicity": ["Periodicity"]}


def object_property(t, st, v, c):
    def get(t):
        p = data(t).get("props") or {}
        prop = v["property"]
        if "commonModule" in p:
            cm = p["commonModule"]
            key = prop[0].lower() + prop[1:]
            val = cm.get(key)
        else:
            val = None
            for k in [prop] + PROP_ALIAS.get(prop, []):
                if k in p:
                    val = p[k]
                    break
        if val is None:
            return named([], c)
        return named([(str(val).lower() if isinstance(val, bool) else str(val), set_of(data(t).get("at")))], c)
    return nf_or(t, get, c)


def defined_type(call, v, c):
    ok, t, st = call("unica.view", {"at": f"{S(c)}:DefinedType.{v['name']}"})
    if not pages_ok(t):
        return {"not_found": True} if not_found(t) else None
    return type_names(full_type(call, data(t), "Type"))


def relation_of(rel):
    return lambda t, st, v, c: nf_or(t, lambda t: named([(kind_name(i["at"]), s) for i, s in set_items(t)
                                                         if i.get("relation") == rel], c), c)


# ---------------------------------------------------------------- r3/r4 text search


def text_hits(t):
    """((path, line), source set) of addressed literal/regex matches; unaddressed ones carry no path and are dropped"""
    out = []
    for m in matches(t):
        if m.get("at") and m.get("line"):
            p = addr2path(m["at"])
            if p:
                out.append(((p, int(m["line"])), set_of(m["at"])))
    return out


def text_lines(t, st, v, c):
    return nf_or(t, lambda t: filed(text_hits(t), c), c)


def scope_at(v):
    k, n = v["scope_object"].split(".", 1)
    return f"main:{k}.{n}"


def text_in_proc(t, st, v, c):
    def get(t):
        out = set()
        for m in matches(t):
            at = m.get("at") or ""
            if ".Method." in at:
                p = addr2path(at)
                if p:
                    out.add(((p, at.split(".Method.", 1)[1].split(".")[0].split("#")[0]), set_of(at)))
        return filed(out, c)
    return nf_or(t, get, c)


def _match_keys(t):
    files, lines = set(), set()
    for m in matches(t):
        f = addr2path(m["at"]) if m.get("at") else None
        f = (set_of(m["at"]), f) if f else ("fileId", str(m.get("fileId")))
        files.add(f); lines.add((f, m.get("line")))
    return files, lines


def text_count(call, v, c):
    """data.totals of the first page when the scan finished inside it; otherwise the page stream is read to its end
    (up to 60 pages) and counted here, else the partial totals of the first page are the answer"""
    a = {"query": v["pattern"], "ignoreCase": True, "limit": 50}
    ok, t, st = call("unica.search", {**a, "_single": True})
    if not pages_ok(t):
        return {"not_found": True} if not_found(t) else None
    d = data(t); tot = d.get("totals") or {}
    complete = (d.get("fileCoverage") or {}).get("scanComplete", True)
    cur = first(t).get("cursor")
    if complete and not cur:
        files, lines = _match_keys(t)
        return {"files": tot.get("files", len(files)), "lines": len(lines)}
    if complete:
        return {"files": tot.get("files", 0)}
    texts = [t]
    for _ in range(60):
        if not cur:
            break
        ok, t2, st = call("unica.search", {**a, "cursor": cur, "_single": True})
        texts.append(t2); cur = first(t2).get("cursor")
    if cur:
        return {"files": tot.get("files", 0)}
    files, lines = _match_keys("\n".join(texts))
    return {"files": len(files), "lines": len(lines)}


def ru_code(name, c):
    """is Russian code to be expected: the configuration says so, or the name asked is Russian"""
    return bool(lay.russian(c)) or not name.isascii()


def region_args(v, c):
    if ru_code(v["region"], c):                            # Russian code opens a region with either word
        return {"query": r"(?i)^\s*#(?:Region|Область)\s+" + re.escape(v["region"]) + r"\b", "regex": True, "limit": 50, "_maxpages": 3000}
    return {"query": f"#Region {v['region']}", "ignoreCase": True, "limit": 50, "_maxpages": 3000}


def regions(t, st, v, c):
    rx = re.compile(r"^\s*#(?:Region|Область)\s+" + re.escape(v["region"]) + r"(?![\w])", re.I)
    return nf_or(t, lambda t: filed([(addr2path(m["at"]), set_of(m["at"])) for m in matches(t)
                                     if m.get("at") and rx.search(m.get("snippet") or "") and addr2path(m["at"])], c), c)


def camel_words(name):                                   # as the ground truth
    return [x.lower() for x in re.findall(r"[A-Z]+(?=[A-Z][a-z]|\d|\b)|[A-Z]?[a-z]+|\d+|[А-ЯЁ]?[а-яё]+", name)] + sorted(w.camel_ru(name))


HEAD_RX = re.compile(r"^\s*(?:Async\s+|Асинх\s+)?(?:Procedure|Function|Процедура|Функция)\s+(\w+)", re.I)


def proc_words_regex(t, st, v, c):
    """headers whose name holds the longest word, then the camel-word check of the ground truth on the client"""
    ws = {x.lower() for x in v["words"]}
    def get(t):
        out = []
        for m in matches(t):
            hm = HEAD_RX.match(m.get("snippet") or "")
            if hm and ws <= set(camel_words(hm.group(1))) and m.get("at"):
                p = addr2path(m["at"])
                x = ([p, hm.group(1)], set_of(m["at"]))
                if p and x not in out:
                    out.append(x)
        return lay.pack([x for x, _ in out], [part(s, c) for _, s in out], c)
    return nf_or(t, get, c)


def proc_words_args(v, c):
    w0 = max(v["words"], key=len)
    rx = r"(?i)^\s*(?:Async\s+|Асинх\s+)?(?:Procedure|Function|Процедура|Функция)\s+\w*" + re.escape(w0)
    return {"query": rx, "regex": True, "limit": 50, "_maxpages": 3000}


def object_by_name(t, st, v, c):
    kinds = set(v.get("kinds") or [])
    def get(t):
        out = []
        for m in matches(t):
            at = m.get("at") or ""
            parts = at.split(":", 1)[-1].split(".")
            # reason "nearest:*" (data.approximate = true) is a nearest name offered when nothing matched, not a match
            if len(parts) == 2 and parts[0] in kinds and not str(m.get("reason") or "").startswith("nearest"):
                out.append((".".join(parts), set_of(at)))
        return named(sorted(out, key=lambda x: x[1] != "main"), c, order=True)
    return nf_or(t, get, c)


# ---------------------------------------------------------------- r5 definitions and modules


def symbol_gap(t):
    """role=symbol says itself that it did not look through everything: 50 hits is the limit of the provider, there is no next page"""
    return next((f"symbol search: {m.get('status') or 'searchComplete=false'}" for m in matches(t) if m.get("searchComplete") is False), None)


def definition(t, st, v, c):
    def get(t):
        out = set()
        for h in symbol_hits(t):
            if h.get("kind") in ("procedure", "function") and (h.get("symbol") or "").lower() == v["name"].lower():
                p = symbol_path(h)
                if p:
                    out.add((p, symbol_set(h)))
        return w.with_partial(filed(out, c), symbol_gap(t))
    return nf_or(t, get, c)


def definition_or_text(call, v, c):
    """definition(); when the symbol search stopped at its limit - the regex search over method headers with this very name"""
    ok, t, st = call("unica.search", role_args({"query": v["name"], "role": "symbol", "limit": 50, "_maxpages": 4}, c))
    a = definition(t, st, v, c)
    if not symbol_gap(t):
        return a
    rx = r"(?i)^\s*(?:Async\s+|Асинх\s+)?(?:Procedure|Function|Процедура|Функция)\s+" + re.escape(v["name"]) + r"\s*\("
    ok, t, st = call("unica.search", {"query": rx, "regex": True, "limit": 50, "_maxpages": 3000})
    def get(t):
        out = set()
        for m in matches(t):
            hm = HEAD_RX.match(m.get("snippet") or "")
            p = addr2path(m["at"]) if m.get("at") else None
            if hm and hm.group(1).lower() == v["name"].lower() and p:
                out.add((p, set_of(m["at"])))
        return filed(out, c)
    return nf_or(t, get, c) if pages_ok(t) else a


def exports(t, st, v, c):
    return nf_or(t, lambda t: named([(last(i["at"]), s) for i, s in set_items(t) if (i.get("props") or {}).get("export")], c), c)


CM_FLAGS = {"global": "Global", "clientManagedApplication": "ClientManagedApplication", "server": "Server",
            "externalConnection": "ExternalConnection", "clientOrdinaryApplication": "ClientOrdinaryApplication",
            "serverCall": "ServerCall", "privileged": "Privileged"}


def module_flags(t, st, v, c):
    def get(t):
        cm = (data(t).get("props") or {}).get("commonModule") or {}
        out = [CM_FLAGS[k] for k in CM_FLAGS if cm.get(k) is True]
        r = cm.get("returnValuesReuse")
        if r and r != "DontUse":
            out.append(f"ReturnValuesReuse={r}")
        return lay.pack(out, part(set_of(data(t).get("at")), c), c)
    return nf_or(t, get, c)


# ---------------------------------------------------------------- r6 reading code


def body_by_symbol(call, v, c):
    """no path narrowing: the symbol index by name, the hit in the question's file; the header line is the first one
    after the annotations (&AtServer ...) of the snippet"""
    fs = file_set(v, c)
    ok, t, st = call("unica.search", {"query": v["method"], "role": "symbol", "limit": 50, "_maxpages": 4,
                                      **({"scope": f"{fs}:Configuration"} if lay.ext_name(c) else {})})
    if not pages_ok(t):
        return None
    for h in symbol_hits(t):
        if (h.get("symbol") or "").lower() == v["method"].lower() and symbol_path(h) == v["path"] \
                and (not lay.ext_name(c) or symbol_set(h) == fs):
            snip = (h.get("snippet") or "").split("\n")
            skip = 0
            for l in snip:
                if l.lstrip().startswith("&"):
                    skip += 1
                else:
                    break
            return lay.pack({"start": int(h["line"]) + skip, "end": int(h["endLine"])}, part(symbol_set(h), c), c)
    # the index answered completely and has no such method in the file: an explicit "no such symbol"
    complete = all(m.get("searchComplete") for m in matches(t))
    return {"not_found": True} if complete else None


def body_by_address(call, v, c):
    mod, nf = module_addr(call, v, c)
    if not mod:
        return nf
    ok, t, st = call("unica.view", {"at": f"{mod}.Method.{v['method']}"})
    if not pages_ok(t):
        return {"not_found": True} if not_found(t) else None
    p = data(t).get("props") or {}
    return lay.pack({"start": p.get("declarationLine") or p.get("line"), "end": p.get("endLine")}, part(set_of(mod), c), c)


def outline(call, v, c):
    if lay.in_both(v, c):
        one = {k: x for k, x in v.items() if k not in ("part", "origin")}
        return by_parts(call, [(lambda call, o=o: outline(call, {**one, **({"origin": "ext"} if o == "ext" else {})}, c), o)
                               for o in ("main", "ext")], c)
    mod, nf = module_addr(call, v, c)
    if not mod:
        return nf
    ok, t, st = call("unica.view", {"at": f"{mod}.Method", "limit": 50, "_maxpages": 100})
    if not pages_ok(t):
        return {"not_found": True} if not_found(t) else None
    return lay.pack(sorted({last(i["at"]) for i in items(t)}), part(set_of(mod), c), c)


def _range_text(call, mod, a, b):
    ok, t, st = call("unica.view", {"at": f"{mod}.Body#L{a}-L{b}"})
    return t, pages_ok(t)


def read_range_direct(call, v, c):
    mod, nf = module_addr(call, v, c)
    if not mod:
        return nf
    t, ok = _range_text(call, mod, v["from"], v["to"])
    if not ok:
        if "exceeds the file's last line" in t:          # said also when only the end is past the last line, which it does not name
            return read_range_whole(call, v, c)
        if "result_too_large" in t:                       # over the 16 KiB reply budget: halves, as unica advises
            text = _range_halves(call, mod, v["from"], v["to"])
            return None if text is None else lay.pack({"text": text}, part(set_of(mod), c), c)
        return {"not_found": True} if not_found(t) else None
    return lay.pack({"text": body_text(t)}, part(set_of(mod), c), c)


def _range_halves(call, mod, a, b, depth=0):
    t, ok = _range_text(call, mod, a, b)
    if ok:
        x = body_text(t)
        return x[:-1] if x.endswith("\n") else x
    if "result_too_large" not in t or a >= b or depth > 12:
        return None
    m = (a + b) // 2
    left = _range_halves(call, mod, a, m, depth + 1)
    right = _range_halves(call, mod, m + 1, b, depth + 1)
    return None if left is None or right is None else left + "\n" + right


def read_range_whole(call, v, c):
    """no narrowing: the whole module Body; a module over the reply budget is read in the ranges unica proposes"""
    mod, nf = module_addr(call, v, c)
    if not mod:
        return nf
    ok, t, st = call("unica.view", {"at": f"{mod}.Body"})
    if pages_ok(t):
        lines = body_text(t).split("\n")
    else:
        if not_found(t):
            return {"not_found": True}
        nxt = [n for n in (first(t).get("next") or []) if "#L" in (n.get("args") or {}).get("at", "")]
        if not nxt:
            return None
        m = re.search(r"#L(\d+)-L(\d+)", nxt[0]["args"]["at"])
        step = int(m.group(2)) - int(m.group(1)) + 1
        lines, a = [], 1
        while a <= v["to"]:
            b = min(a + step - 1, v["to"])
            rt, rok = _range_text(call, mod, a, b)
            ended = False
            if not rok:
                ended = True
                if "exceeds the file's last line" not in rt:
                    return None
                # the file ends inside a..b: find its last line with single-line selectors
                lo, hi = a - 1, b - 1                      # lo: known to exist (or a-1), hi: candidate upper bound
                while lo < hi:
                    mid = (lo + hi + 1) // 2
                    if _range_text(call, mod, mid, mid)[1]:
                        lo = mid
                    else:
                        hi = mid - 1
                if lo < a:
                    break
                rt, rok = _range_text(call, mod, a, lo)
                if not rok:
                    return None
            chunk = body_text(rt)
            chunk = chunk[:-1] if chunk.endswith("\n") else chunk
            lines += chunk.split("\n")
            if ended:
                break
            a = b + 1
    if v["from"] > len(lines):
        return {"out_of_range": True}
    sel = lines[v["from"] - 1: v["to"]]
    return lay.pack({"text": "\n".join(sel)}, part(set_of(mod), c), c)


def line_context(t, st, v, c):
    def get(t):
        it = (data(t).get("items") or [{}])[0]
        if it.get("code") == "not_found":   # a line past the end comes as not_found with the file length in the message
            return {"out_of_range": True} if "past the end" in (it.get("message") or "") else {"not_found": True}
        if it.get("line") == "inMethod":
            return named([(last(it["at"]), set_of(it["at"]))], c)
        if it.get("line") == "outsideMethod":
            return named([("", set_of(it.get("at")))], c)
        return None
    if not pages_ok(t):
        return None
    return get(t)


# ---------------------------------------------------------------- r7 calls


def callers_graph(t, st, v, c):
    def get(t):
        out = set()
        for i in items(t):
            at = i.get("at") or ""
            if set_of(at) not in ("main", lay.ext_name(c)):
                continue
            p = addr2path(at)
            if p:
                out.add(((p, at.split(".Method.", 1)[1].split(".")[0] if ".Method." in at else ""), set_of(at)))
        return filed(out, c)
    return nf_or(t, get, c)


HEADER_RX = re.compile(r"^\s*(?:Async\s+|Асинх\s+)?(?:Procedure|Function|Процедура|Функция)\s+(\w+)", re.I)


INSTEAD_RX = re.compile(r'^[\s\ufeff]*&(?:Around|Вместо)\s*\(\s*"([^"]+)"', re.I | re.M)
PROCEED_RX = re.compile(r"(?<![\w.])(?:ProceedWithCall|ПродолжитьВызов)\s*\(", re.I)


def callers_text(t, st, v, c):
    """no scope: the literal search for the method name over the whole code; a call is `Module.Method` anywhere or a
    bare `Method(` in the module itself; the definition line and comments are not calls. &Around("Method") in the same module of the
    extension: the method under it is a caller too, its address names it"""
    own = f"CommonModules/{v['module']}/Ext/Module.bsl"
    # ModuleX = Common.CommonModule("X"); МодульX = ОбщегоНазначения.ОбщийМодуль("X"): counted as for code-index-mcp
    qual = re.compile(r"\b(?:Module|Модуль)?" + re.escape(v["module"]) + r"\s*\.\s*" + re.escape(v["method"]) + r"\b", re.I)
    bare = re.compile(r"(?<![\w.])" + re.escape(v["method"]) + r"\s*\(", re.I)
    def get(t):
        out = set()
        for m in matches(t):
            at = m.get("at") or ""
            s = (m.get("snippet") or "").split("//")[0]
            hm = HEADER_RX.match(s)
            if hm and hm.group(1).lower() == v["method"].lower():
                continue
            p = addr2path(at) if at else None
            d = INSTEAD_RX.match(s)
            if d and p == own and ".Method." in at and lay.ext_name(c) and set_of(at) == lay.ext_name(c) and d.group(1).lower() == v["method"].lower():
                out.add(((p, at.split(".Method.", 1)[1].split(".")[0].split("#")[0]), set_of(at)))
                continue
            if p and (qual.search(s) or p == own and bare.search(s)):
                out.add(((p, at.split(".Method.", 1)[1].split(".")[0].split("#")[0] if ".Method." in at else ""), set_of(at)))
        return filed(out, c)
    return nf_or(t, get, c)


def callees(call, v, c):
    mod, nf = module_addr(call, v, c)
    if not mod:
        return nf
    ok, t, st = call("unica.view", {"at": f"{mod}.Method.{v['method']}.Callee", "limit": 50, "_maxpages": 20})
    if not pages_ok(t):
        return {"not_found": True} if not_found(t) else None
    out = set()
    for i in items(t):
        at = i.get("at") or ""
        if ".Method." not in at:
            continue
        m_mod, name = at.split(".Method.", 1)
        name = name.split(".")[0]
        m_mod = m_mod.split(":", 1)[-1]                  # an adopted module calls the main one's methods by the bare name
        if m_mod == mod.split(":", 1)[1]:
            out.add(name)
        elif m_mod.startswith("CommonModule."):
            out.add(f"{m_mod.split('.', 1)[1]}.{name}")
        else:   # a manager module method: Catalog.X.Module.Manager -> Catalog.X, as the call is written
            out.add(f"{re.sub(r'[.]Module[.][A-Za-z]+$', '', m_mod)}.{name}")
    gap = None
    if lay.is_ext(v) and lay.ext_name(c):                # ProceedWithCall() is no edge of the graph: its target is named by the directive
        ok, bt, st = call("unica.view", {"at": f"{mod}.Method.{v['method']}.Body"})
        text = body_text(bt) if pages_ok(bt) else None
        if "result_too_large" in bt:                      # over the 16 KiB reply budget: by lines of the module, in halves
            ok, nt, st = call("unica.view", {"at": f"{mod}.Method.{v['method']}"})
            p = data(nt).get("props") or {}
            a = p.get("line") or p.get("declarationLine")
            text = _range_halves(call, mod, max(1, a - 3), p["endLine"]) if a and p.get("endLine") else None
        if text is None:
            gap = f"method body: {(refused(bt) or ['no answer'])[0]}"
        else:
            d = [m for m in INSTEAD_RX.finditer(text)][-1:]
            if d and any(PROCEED_RX.search(l.split("//")[0]) for l in text.split("\n")):
                out.add(d[0].group(1))
    return w.with_partial(lay.pack(sorted(out), part(set_of(mod), c), c), gap)


# ---------------------------------------------------------------- r8 object usage


def references_files(t, st, v, c):
    return nf_or(t, lambda t: filed([(addr2path(m["at"]), set_of(m["at"])) for m in matches(t)
                                     if m.get("area") == "modules" and m.get("at") and addr2path(m["at"])], c), c)


def data_refs_in(call, v, c):
    """references corpus, property Type: the owner object. A defined type is kept only when its own variants hold the
    reference type (unica reports DefinedType.XObject = CatalogObject.X under the same property Type)"""
    me = v["object"]
    ok, t, st = call("unica.search", {"corpus": "references", "at": obj_addr(me, c), "limit": 50, "_maxpages": 100})
    if not pages_ok(t):
        return {"not_found": True} if not_found(t) else None
    owners = {(kind_name(m["at"]), set_of(m["at"])) for m in matches(t)
              if m.get("area") == "properties" and m.get("property") in ("Type", "CommandParameterType")
              and m.get("at") and kind_name(m["at"]) != me}
    kk, _, nn = me.partition(".")
    ref = f"{kk}Ref.{nn}"
    out = set()
    for o, s in owners:
        if o.startswith("DefinedType."):
            ok, dt, st = call("unica.view", {"at": f"{s}:{o}"})
            if ref not in type_names(full_type(call, data(dt), "Type")):
                continue
        out.add((o, s))
    return named(sorted(out, key=lambda x: x[1] != "main"), c, order=True)


def data_refs_out(call, v, c):
    at = obj_addr(v["object"], c)
    ok, t, st = call("unica.view", {"at": at})
    if not pages_ok(t):
        return {"not_found": True} if not_found(t) else None
    out = set()

    def take(its):
        for i in its:
            for tn in type_names(full_type(call, i, "type")):
                m = re.match(r"(\w+?)Ref\.(\w+)$", tn)
                if m and m.group(1) in w.KIND_DIR:
                    out.add(f"{m.group(1)}.{m.group(2)}")
                elif tn.startswith("DefinedType."):           # a defined type is an outgoing link too (as the ground truth)
                    out.add(tn)
    for b in data(t).get("branches") or []:
        nm = last(b["at"])
        if nm in ("Attribute", "Dimension", "Resource") and b.get("count"):
            ok, bt, st = call("unica.view", {"at": b["at"], "limit": 50, "_maxpages": 100})
            take(items(bt))
        elif nm == "TabularSection" and b.get("count"):
            ok, bt, st = call("unica.view", {"at": b["at"], "limit": 50, "_maxpages": 100})
            for ts in items(bt):
                for tb in ts.get("branches") or []:
                    if last(tb["at"]) == "Attribute" and tb.get("count"):
                        ok, at2, st = call("unica.view", {"at": tb["at"], "limit": 50, "_maxpages": 100})
                        take(items(at2))
    out.discard(v["object"])
    return sorted(out)


# ---------------------------------------------------------------- r9 subscriptions, r19 jobs: enumerate + read nodes


def _enumerate(call, kind, v, c):
    """(addresses of every set, codes of the sets that refused; without an extension the codes are not looked at)"""
    out, gaps = [], []
    for s in sets(v, c):
        ok, t, st = call("unica.view", {"at": f"{s}:{kind}", "limit": 50, "_maxpages": 100})
        out += [i["at"] for i in items(t)]
        gaps += refused(t) if lay.ext_name(c) else []
    return out, gaps


def _of_sets(out, gaps, c):
    """the picked names, marked when a set refused; no name and a refusal: not an empty answer"""
    return None if gaps and not out else w.with_partial(named(out, c), gaps[0] if gaps else None)


def _module_missing(call, module, v, c):
    """unica says explicitly that the common module does not exist (in any set)"""
    for s in sets(v, c):
        ok, t, st = call("unica.view", {"at": f"{s}:CommonModule.{module}", "limit": 1})
        if not not_found(t):
            return False
    return True


def subscriptions_by(call, v, c):
    if v.get("handler_module") and _module_missing(call, v["handler_module"], v, c):
        return {"not_found": True}
    out, (ats, gaps) = [], _enumerate(call, "EventSubscription", v, c)
    for at in ats:
        ok, t, st = call("unica.view", {"at": at})
        p = data(t).get("props") or {}
        h = p.get("Handler") or ""
        if v.get("handler_module") and not h.split(":", 1)[-1].startswith(f"CommonModule.{v['handler_module']}.Method."):
            continue
        if v.get("event") and p.get("Event") != v["event"]:
            continue
        out.append((last(at), set_of(at)))
    return _of_sets(out, gaps, c)


def jobs_by_module(call, v, c):
    if _module_missing(call, v["module"], v, c):
        return {"not_found": True}
    out, (ats, gaps) = [], _enumerate(call, "ScheduledJob", v, c)
    for at in ats:
        ok, t, st = call("unica.view", {"at": at})
        p = data(t).get("props") or {}
        if p.get("handlerModule") == f"CommonModule.{v['module']}":
            out.append((last(at), set_of(at)))
    return _of_sets(out, gaps, c)


def by_module_refs(kind, prop, key, other):
    """references of the common module: the properties of metadata come first, then its uses in code, so the pages after the
    first code row are not read. A question without a module (by event) goes the other way"""
    def run(call, v, c):
        if not v.get(key):
            return other(call, v, c)
        out, gaps, seen = [], [], False
        for s in sets(v, c):
            a, cur = {"corpus": "references", "at": f"{s}:CommonModule.{v[key]}", "limit": 50, "_single": True}, None
            for _ in range(20):
                ok, t, st = call("unica.search", {**a, "cursor": cur} if cur else a)
                if not_found(t):
                    break
                gaps += refused(t)
                rows = data(t).get("matches") or []
                seen = seen or bool(first(t).get("ok"))
                out += [(last(x["at"]), set_of(x["at"])) for x in rows
                        if x.get("property") == prop and x["at"].split(":", 1)[-1].startswith(f"{kind}.")]
                cur = first(t).get("cursor")
                if not cur or any(x.get("area") == "modules" for x in rows):
                    break
        if not seen and not gaps:
            return {"not_found": True}
        return _of_sets(sorted(set(out)), gaps, c)
    return run


def job_method(t, st, v, c):
    def get(t):
        p = data(t).get("props") or {}
        m = (p.get("handlerModule") or "").split(".", 1)[-1]
        return named([(f"{m}.{p.get('handlerMethod')}", set_of(data(t).get("at")))] if p.get("handlerMethod") else [], c)
    return nf_or(t, get, c)


# ---------------------------------------------------------------- r11 forms


def form_at(v, c=None):
    k, n = v["object"].split(".", 1)
    return f"{S(c)}:CommonForm.{n}" if k == "CommonForm" else f"{S(c)}:{k}.{n}.Form.{v['form']}"


def form_handlers_events(call, v, c):
    """form events (Event branch, state implemented) plus the events of every element that has an Event branch"""
    at = form_at(v, c)
    ok, t, st = call("unica.view", {"at": f"{at}.Event", "limit": 50, "_maxpages": 10})
    if not pages_ok(t):
        return {"not_found": True} if not_found(t) else None
    out = set()

    def take(its):
        for i in its:
            p = i.get("props") or {}
            if p.get("state") == "implemented" or p.get("implementationAt"):
                out.add(p.get("handler") or last(i["at"]))
    take(items(t))
    ok, t2, st = call("unica.view", {"at": f"{at}.Item", "limit": 50, "_maxpages": 50})
    for i in items(t2):
        for b in i.get("branches") or []:
            if last(b["at"]) == "Event" and b.get("count"):
                ok, t3, st = call("unica.view", {"at": b["at"], "limit": 50, "_maxpages": 10})
                take(items(t3))
    return sorted(out)


def form_handlers_module(call, v, c):
    """the form module's methods that unica marks as handlers (props.handles)"""
    at = form_at(v, c)
    ok, t, st = call("unica.view", {"at": f"{at}.Module.Form.Method", "limit": 50, "_maxpages": 50})
    if not pages_ok(t):
        return {"not_found": True} if not_found(t) else None
    return sorted({last(i["at"]) for i in items(t)
                   if any(h.get("owner") != "command" for h in (i.get("props") or {}).get("handles") or [])})


# ---------------------------------------------------------------- r12 templates and DCS

# the words of a Russian query text for the kinds a query reads
RU_QKINDS = [ru for ru, k in w.KIND_RU.items() if k in (
    "Catalog", "Document", "InformationRegister", "AccumulationRegister", "AccountingRegister", "CalculationRegister",
    "ChartOfCharacteristicTypes", "ChartOfAccounts", "ChartOfCalculationTypes", "Enum", "Constant", "DocumentJournal",
    "ExchangePlan", "BusinessProcess", "Task", "Sequence", "FilterCriterion")]
QTABLE_RX = re.compile(r"(?<![\wА-Яа-яЁё.])(" + "|".join(sorted(
    ["Catalog", "Document", "InformationRegister", "AccumulationRegister", "AccountingRegister", "ChartOfCharacteristicTypes",
     "ChartOfAccounts", "Enum", "Constant", "DocumentJournal", "ExchangePlan", "BusinessProcess", "Task", "CalculationRegister",
     "ChartOfCalculationTypes", "Sequence", "FilterCriterion"] + RU_QKINDS, key=len, reverse=True)) + r")\.(\w+)", re.I)
KIND_CI = {k.lower(): k for k in w.KIND_DIR}


def query_tables(text):
    out = set()
    for line in text.split("\n"):
        line = line.split("//")[0]
        for m in QTABLE_RX.finditer(line):
            out.add(f"{KIND_CI.get(m.group(1).lower()) or w.ru_kind(m.group(1)) or m.group(1)}.{m.group(2)}")
    return out


def dcs_reads(call, v, c):
    at = f"{S(c)}:{v['owner']}.Template.{v['template']}.DataSet"
    ok, t, st = call("unica.view", {"at": at, "limit": 50, "_maxpages": 10})
    if not pages_ok(t):
        return {"not_found": True} if not_found(t) else None
    out = set()
    stack = items(t)
    while stack:
        ds = stack.pop()
        for b in ds.get("branches") or []:
            nm = last(b["at"])
            if nm == "Query":                       # a collection of {line, text}
                ok, qt, st = call("unica.view", {"at": b["at"], "limit": 50, "_maxpages": 100})
                out |= query_tables("\n".join(i.get("text") or "" for i in items(qt)))
            elif nm in ("DataSet", "Item") and b.get("count"):
                ok, nt, st = call("unica.view", {"at": b["at"], "limit": 50})
                stack += items(nt)
    return existing(call, out, c)


def existing(call, names, c):
    """Kind.Name tokens taken from query text that name real objects: a table alias may look like a kind
    (`NOT ChartOfAccounts.DeletionMark`) and a query may name an object that is gone; the truth takes existing objects only.
    unica.resolve answers for the descriptors of all of them in one call; a path it cannot place is asked by the address"""
    names, e = sorted(names), lay.ext_name(c)
    roots = [("main", lay.main_dir(c, "src/cf", "cf"))] + ([(e, f"src/cfe/{e}/")] if e else [])
    ask = [(n, s, f"{r}{w.KIND_DIR[n.split('.')[0]]}/{n.split('.')[1]}.xml") for n in names for s, r in roots if n.split(".")[0] in w.KIND_DIR]
    keep, unsure = set(), {n for n in names if n.split(".")[0] not in w.KIND_DIR}
    if ask:
        ok, t, st = call("unica.resolve", {"paths": [p for _, _, p in ask]})
        its = items(t)
        for (n, s, _), i in zip(ask, its if len(its) == len(ask) else [{}] * len(ask)):
            if i.get("at"):
                keep.add(n)
            elif i.get("code") != "not_found":
                unsure.add(n)
    for n in sorted(unsure - keep):
        for s in sets({}, c):
            ok, t, st = call("unica.view", {"at": f"{s}:{n}", "limit": 1, "_single": True})
            if not not_found(t):
                keep.add(n)
                break
    return sorted(keep)


# ---------------------------------------------------------------- r13 roles, r14 queries


def role_objects(t, st, v, c):
    def get(t):
        out = []
        for i, s in set_items(t):
            p = i.get("props") or {}
            if p.get("allowedCount"):
                # at: …Right.<Kind>_<Name>[\.Command\.<X>]; a right of a subordinate item belongs to its object
                key = i["at"].split(".Right.", 1)[1]
                k, _, n = key.partition("_")
                out.append((f"{p.get('objectKind') or k}.{n.replace(chr(92) + '.', '.').split('.')[0]}", s))
        return named(out, c, order=True)
    return nf_or(t, get, c)


KINDS_RX = lambda ru: r"\b(?:" + "|".join(sorted((RU_QKINDS if ru else []) + ["Catalog", "Document", "InformationRegister", "AccumulationRegister",
                                        "AccountingRegister", "ChartOfCharacteristicTypes", "ChartOfAccounts", "Enum",
                                        "Constant", "DocumentJournal", "ExchangePlan", "BusinessProcess", "Task", "CalculationRegister",
                                        "ChartOfCalculationTypes", "Sequence", "FilterCriterion"],
                                       key=len, reverse=True)) + r")\.\w+"


def module_queries(call, v, c):
    """the regex search in the module for Kind.Name tokens (the singular spelling is the query-language one)"""
    mod, nf = module_addr(call, v, c)
    if not mod:
        return nf
    ok, t, st = call("unica.search", {"query": KINDS_RX(ru_code(v["path"], c)), "regex": True, "scope": mod, "limit": 50, "_maxpages": 60})
    if not pages_ok(t):
        return {"not_found": True} if not_found(t) else None
    out = set()
    for m in matches(t):
        s = (m.get("snippet") or "").split("//")[0]
        # a query line: a continuation of a multi-line literal (|...) or a line with a query keyword;
        # PredefinedValue("Catalog.X..."), OpenForm("Catalog.X...") on code lines are not queries
        if s.lstrip().startswith("|") or QUERY_WORD.search(s):
            out |= query_tables(s)
    return lay.pack(existing(call, out, c), part(set_of(mod), c), c)


# ИЗ counts in capitals only: in lower case it is a plain word of a message ("Ошибка из ...")
QUERY_WORD = re.compile(r"\b(?:(?i:SELECT|ВЫБРАТЬ|FROM|JOIN|СОЕДИНЕНИЕ)|ИЗ)\b")


# ---------------------------------------------------------------- r15, r19


def syntax_help(t, st, v, c):
    def get(t):
        hs = [h for s in data(t).get("sections") or [] for h in s.get("hits") or []]
        if not hs:
            return ""
        # the search always gives the nearest pages: the answer is the page of this very name, "Owner.Имя (Owner.Name)"
        same = [h for h in hs if v["query"].lower() in {last(x).strip().lower() for x in re.split(r"[()]", h.get("title") or "") if x.strip()}]
        if not same:
            return {"not_found": True}
        return "\n".join(f"{h.get('title')} | {h.get('signature') or ''} | {h.get('snippet') or ''}" for h in same)
    return nf_or(t, get, c)


def http_service(call, v, c):
    ok, t, st = call("unica.view", {"at": f"{S(c)}:HTTPService.{v['service']}.URLTemplate", "limit": 50, "_maxpages": 10})
    if not pages_ok(t):
        return {"not_found": True} if not_found(t) else None
    out = []
    for tpl in items(t):
        ok, mt, st = call("unica.view", {"at": f"{tpl['at']}.Method", "limit": 50})
        for m in items(mt):
            p = m.get("props") or {}
            out.append(f"{(tpl.get('props') or {}).get('template')} {p.get('httpMethod')} {p.get('handler')}")
    return out


def web_service(t, st, v, c):
    return nf_or(t, lambda t: named([(f"{last(i['at'])}:{(i.get('props') or {}).get('procedure')}", s) for i, s in set_items(t)], c), c)


def xdto_ns(t, st, v, c):
    return nf_or(t, lambda t: named([((data(t).get("props") or {}).get("targetNamespace"), set_of(data(t).get("at")))], c), c)


# ---------------------------------------------------------------- the table

V = lambda at, **kw: (lambda v, c: both({"at": at(v), "limit": 50, **kw}, v, c))
ITEMS100 = {"_maxpages": 100}
ADAPTERS = {
    # r1
    "O1.1": [{"mode": "0", "tool": "unica.view", "run": kind_count,
              "note": "data.total of the kind collection, one page; an extension: its collection and the nodes of it"}],
    "O1.2": [{"mode": "0", "tool": "unica.view", "args": V(lambda v: f"main:{v['kind']}", _maxpages=2000), "norm": prefix_all,
              "note": "the whole kind collection, prefix filtered on the client"},
             {"mode": "F", "run": each_set(prefix_from), "note": "view(from=prefix): pages only while names keep the prefix"}],
    "O1.3": [{"mode": "0", "tool": "unica.view", "args": V(lambda v: subsystem_at(v["subsystem"]) + ".Relation", _maxpages=100),
              "norm": subsystem_content, "note": "Relation of the subsystem, relation=content"}],
    # r2
    "O2.1": [{"mode": "0", "run": each_set(members_node), "note": "node, then its Attribute/TabularSection/Dimension/Resource branches"},
             {"mode": "F", "run": each_set(members_direct), "note": "member branches of the kind straight away, no node read"}],
    "O2.2": [{"mode": "0", "run": each_set(attr_type), "note": "view …Attribute.X (then Dimension, Resource) -> props.type"}],
    "O2.4": [{"mode": "0", "tool": "unica.view", "args": V(lambda v: f"main:Enum.{v['name']}.EnumValue", _maxpages=100),
              "norm": names_of_branch}],
    "O2.5": [{"mode": "0", "tool": "unica.view", "args": V(lambda v: f"main:{v['object']}.PredefinedItem", _maxpages=100),
              "norm": names_of_branch}],
    "O2.6": [{"mode": "0", "tool": "unica.view", "args": V(lambda v: f"main:{v['object']}.Form", _maxpages=100),
              "norm": names_of_branch}],
    "O2.7": [{"mode": "0", "tool": "unica.view", "args": lambda v, c: both({"at": f"main:{v['object']}"}, v, c), "norm": object_property,
              "note": "props; InformationRegisterPeriodicity is props.Periodicity, a common module's flags props.commonModule"}],
    "O2.8": [{"mode": "0", "run": each_set(defined_type), "note": "props.Type; a type over 2048 bytes read at .Props.Type"}],
    "O2.9": [{"mode": "0", "tool": "unica.view", "args": V(lambda v: f"main:Document.{v['document']}.Relation", _maxpages=100),
              "norm": relation_of("basedOn")}],
    # r3
    "O3.1": [{"mode": "0", "tool": "unica.search",
              "args": lambda v, c: {"query": v["pattern"], "ignoreCase": True, "limit": 50, "_maxpages": 3000},
              "norm": text_lines, "note": "literal search, all pages; no narrowing in the question (O3.3 is the scoped one)"}],
    "O3.2": [{"mode": "0", "tool": "unica.search",
              "args": lambda v, c: {"query": v["regex"], "regex": True, "limit": 50, "_maxpages": 3000},
              "norm": text_lines, "note": "regex=true, case-sensitive (Rust regex)"}],
    "O3.3": [{"mode": "F", "tool": "unica.search",
              "args": lambda v, c: both({"query": v["pattern"], "ignoreCase": True, "scope": scope_at(v), "limit": 50,
                                         "_maxpages": 3000}, v, c),
              "norm": text_lines, "note": "scope = main:<scope_object>"}],
    "O3.4": [{"mode": "0", "tool": "unica.search",
              "args": lambda v, c: {"query": v["pattern"], "ignoreCase": True, "limit": 50, "_maxpages": 3000},
              "norm": text_in_proc, "note": "the method is in the match address …Method.X.Body#Ln"}],
    "O3.6": [{"mode": "0", "run": text_count,
              "note": "data.totals of the first page (matches are occurrences, so files); an unfinished scan is paged"}],
    # role=symbol matches whole identifiers only ("Show" does not find ShowTotalsOnOpen): the regex search over
    # method headers instead
    "O4.1": [{"mode": "0", "tool": "unica.search", "args": proc_words_args, "norm": proc_words_regex,
              "note": "regex over Procedure/Function headers with the longest word, camel words checked on the client"}],
    # F (kind=...) is not run: one names search per kind costs ~72 s of full scan each, x10 kinds
    "O4.2": [{"mode": "0", "tool": "unica.search",
              "args": lambda v, c: {"query": v["query"], "corpus": "names", "limit": 50, "_maxpages": 300,
                                    **({"match": "nameContains"} if v["match"] == "name" else {})},
              "norm": object_by_name, "note": "names corpus without kind; top-level objects of the question's kinds kept"}],
    "O4.3": [{"mode": "0", "tool": "unica.search",
              "args": region_args,
              "norm": regions, "note": "view …Region answers one module only; the literal search over all modules instead"}],
    "O4.4": [{"mode": "0", "tool": "unica.search",
              "args": lambda v, c: role_args({"query": v["query"], "role": "semantic", "limit": 10, "_single": True}, c),
              "norm": lambda t, st, v, c: nf_or(t, lambda t: lay.pack([[symbol_path(h), h.get("symbol")] for h in symbol_hits(t)],
                                                                      [part(symbol_set(h), c) for h in symbol_hits(t)], c), c),
              "note": "role=semantic needs an embedding service"}],
    # r5
    "O5.1": [{"mode": "0", "tool": "unica.search",
              "args": lambda v, c: role_args({"query": v["name"], "role": "symbol", "limit": 50, "_maxpages": 4}, c),
              "norm": definition, "note": "role=symbol; hits with the exact name (case-insensitive), procedure/function"},
             {"mode": "0", "run": definition_or_text,
              "note": "role=symbol; stopped at its limit - regex over Procedure/Function headers with this name"}],
    "O5.2": [{"mode": "0", "tool": "unica.view", "args": V(lambda v: f"main:CommonModule.{v['module']}.Method", _maxpages=100),
              "norm": exports}],
    "O5.3": [{"mode": "0", "tool": "unica.view", "args": lambda v, c: both({"at": f"main:CommonModule.{v['module']}"}, v, c),
              "norm": module_flags}],
    # r6
    "O6.1": [{"mode": "0", "run": body_by_symbol, "note": "role=symbol by name, the hit in the file (no address)"},
             {"mode": "F", "run": body_by_address, "note": "view <module>.Method.X: declarationLine..endLine"}],
    "O6.2": [{"mode": "0", "run": outline, "note": "view <module>.Method"}],
    "O6.3": [{"mode": "0", "run": read_range_whole, "note": "view <module>.Body; over the budget - the ranges unica proposes"},
             {"mode": "F", "run": read_range_direct, "note": "view <module>.Body#Lfrom-Lto"}],
    "O6.4": [{"mode": "0", "tool": "unica.resolve", "args": lambda v, c: {"paths": [f"{ws_path(v, c)}:{v['line']}"]},
              "norm": line_context}],
    # r7
    "O7.1": [{"mode": "0", "tool": "unica.search",
              "args": lambda v, c: {"query": v["method"], "ignoreCase": True, "limit": 50, "_maxpages": 3000},
              "norm": callers_text, "note": "literal search for the name, header lines dropped (namesakes merge)"},
             {"mode": "F", "tool": "unica.view",
              "args": V(lambda v: f"main:CommonModule.{v['module']}.Method.{v['method']}.Caller", _maxpages=50),
              "norm": callers_graph, "note": "Caller branch of the call graph"}],
    "O7.2": [{"mode": "0", "run": callees, "note": "Callee branch; the address itself names the module (no other form)"}],
    # r8
    "O8.1": [{"mode": "0", "tool": "unica.search",
              "args": lambda v, c: both({"corpus": "references", "at": "main:" + (v.get("object_ru") or v["object"]), "limit": 50,
                                         "_maxpages": 100}, v, c),
              "norm": references_files, "note": "references corpus, area=modules; Russian spelling passed as is"}],
    "O8.3": [{"mode": "0", "run": each_set(data_refs_in),
              "note": "references corpus, area=properties, property=Type -> owner; a DefinedType checked by its variants"}],
    "O8.4": [{"mode": "0", "run": each_set(data_refs_out),
              "note": "types of the attributes, dimensions, resources, tabular-section columns (not the Relation branch)"}],
    # r9
    "O9.2": [{"mode": "F", "run": subscriptions_by, "note": "view main:EventSubscription, then each node: Handler, Event"},
             {"mode": "F", "run": by_module_refs("EventSubscription", "Handler", "handler_module", subscriptions_by),
              "note": "search corpus=references of the module, property Handler; by event - as the first way"}],
    # r10
    "O10.1": [{"mode": "0", "tool": "unica.view",
               "args": V(lambda v: f"main:Document.{v['document']}.Relation", _maxpages=100),
               "norm": relation_of("registerRecord")}],
    # r11
    "O11.1": [{"mode": "0", "run": each_set(form_handlers_events), "note": "Event branch of the form + Event branches of its items"},
              {"mode": "F", "run": each_set(form_handlers_module), "note": "form module methods with props.handles"}],
    "O11.2": [{"mode": "0", "tool": "unica.view", "args": V(lambda v: form_at(v) + ".Attribute", _maxpages=20),
               "norm": names_of_branch}],
    # r12
    "O12.1": [{"mode": "0", "tool": "unica.view", "args": V(lambda v: f"main:{v['owner']}.Template", _maxpages=20),
               "norm": names_of_branch}],
    "O12.2": [{"mode": "F", "tool": "unica.view",
               "args": V(lambda v: f"main:{v['owner']}.Template.{v['template']}.Parameter", _maxpages=20),
               "norm": names_of_branch, "note": "the Parameter branch of the template"}],
    "O12.3": [{"mode": "F", "run": each_set(dcs_reads), "note": "DataSet branch -> Query text, tables taken by regex on the client"}],
    # r13
    "O13.2": [{"mode": "0", "tool": "unica.view", "args": V(lambda v: f"main:Role.{v['role']}.Right", _maxpages=400),
               "norm": role_objects, "note": "Right branch, allowedCount > 0"}],
    # r14
    "O14.1": [{"mode": "F", "run": module_queries, "note": "regex search for Kind.Name scoped to the module"}],
    # r15
    "O15.1": [{"mode": "0", "tool": "unica.docs", "args": lambda v, c: {"query": v["query"], "limit": 50, "_single": True},
               "norm": syntax_help, "note": "first page of the docs search, the page whose title has the exact name"}],
    # r19
    "O19.1": [{"mode": "0", "run": each_set(http_service), "note": "URLTemplate branch, then each template's Method branch"}],
    "O19.2": [{"mode": "0", "tool": "unica.view",
               "args": V(lambda v: f"main:WebService.{v['service']}.Operation", _maxpages=20), "norm": web_service}],
    "O19.3": [{"mode": "0", "tool": "unica.view", "args": lambda v, c: both({"at": f"main:ScheduledJob.{v['job']}"}, v, c),
               "norm": job_method}],
    "O19.4": [{"mode": "0", "run": jobs_by_module, "note": "view main:ScheduledJob, then each node: handlerModule"},
              {"mode": "F", "run": by_module_refs("ScheduledJob", "MethodName", "module", jobs_by_module),
               "note": "search corpus=references of the module, property MethodName"}],
    "O19.5": [{"mode": "0", "tool": "unica.view",
               "args": V(lambda v: f"main:ExchangePlan.{v['plan']}.Relation", _maxpages=400),
               "norm": relation_of("content"), "note": "Relation of the plan, relation=content"}],
    "O19.7": [{"mode": "0", "tool": "unica.view", "args": lambda v, c: both({"at": f"main:XDTOPackage.{v['package']}"}, v, c),
               "norm": xdto_ns}],
}
