"""Long-lived COM worker: one connection to an infobase, JSON lines on stdin/stdout.

Runs under a Python that has pywin32 (`python_com` in machine.yaml). The connector is loaded from comcntr.dll of the
given platform version without relying on the registry: the COM class id is shared by all 1C versions, and the
registered one is whichever was installed last.

Requests:  {"op": "query", "text": ..., "max_rows": 5000}
           {"op": "schema_add_field", "text": ..., "expr": ..., "alias": ...}
           {"op": "schema_add_condition", "text": ..., "cond": ...}
           {"op": "ping"}
Responses: {"ok": true, ...} or {"ok": false, "error": "..."}
"""

from __future__ import annotations

import ctypes
import datetime as dt
import json
import os
import sys
from ctypes import POINTER, byref, c_long, c_void_p
from ctypes.wintypes import BYTE, DWORD, WORD

import pythoncom
import win32com.client


class GUID(ctypes.Structure):
    _fields_ = [("Data1", DWORD), ("Data2", WORD), ("Data3", WORD), ("Data4", BYTE * 8)]


def _guid(text: str) -> GUID:
    g = GUID()
    ctypes.oledll.ole32.CLSIDFromString(text, byref(g))
    return g


def connector(bin_dir: str):
    os.add_dll_directory(bin_dir)
    lib = ctypes.WinDLL(os.path.join(bin_dir, "comcntr.dll"))
    factory = c_void_p()
    hr = lib.DllGetClassObject(byref(_guid("{181E893D-73A4-4722-B61D-D604B3D67D47}")),
                               byref(_guid("{00000001-0000-0000-C000-000000000046}")), byref(factory))
    if hr != 0 or not factory.value:
        raise RuntimeError("DllGetClassObject 0x%08X" % (hr & 0xFFFFFFFF))
    table = ctypes.cast(factory, POINTER(POINTER(c_void_p)))[0]
    create = ctypes.WINFUNCTYPE(c_long, c_void_p, c_void_p, POINTER(GUID), POINTER(c_void_p))(table[3])
    obj = c_void_p()
    hr = create(factory, None, byref(_guid("{00020400-0000-0000-C000-000000000046}")), byref(obj))
    if hr != 0:
        raise RuntimeError("CreateInstance 0x%08X" % (hr & 0xFFFFFFFF))
    return win32com.client.Dispatch(pythoncom.ObjectFromAddress(obj.value, pythoncom.IID_IDispatch))


class Session:
    def __init__(self, ib):
        self.ib = ib
        self._types = {}
        self._first = {}

    def _type(self, name: str):
        if name not in self._types:
            self._types[name] = self.ib.NewObject("TypeDescription", name).Types().Get(0)
        return self._types[name]

    def _value_for(self, type_desc):
        """A deterministic parameter value for a type description: the first type wins."""
        types = type_desc.Types()
        if types.Count() == 0:
            return None
        t = types.Get(0)
        for prim, val in (("Date", dt.datetime(2100, 1, 1)), ("Boolean", True), ("Number", 0), ("String", "")):
            if type_desc.ContainsType(self._type(prim)) and types.Count() == 1:
                return val
        md = self.ib.Metadata.FindByType(t)
        if md is None:
            return None
        full = md.FullName()
        if full not in self._first:
            q = self.ib.NewObject("Query")
            q.Text = f"ВЫБРАТЬ ПЕРВЫЕ 1 Т.Ссылка КАК Ссылка ИЗ {full} КАК Т УПОРЯДОЧИТЬ ПО Т.Ссылка"
            sel = q.Execute().Select()
            self._first[full] = sel.Ссылка if sel.Next() else None
        return self._first[full]

    def prepare(self, text: str):
        q = self.ib.NewObject("Query")
        q.Text = text
        filled = {}
        for p in q.FindParameters():  # the collection has no Get(i) over COM, iteration works
            v = self._value_for(p.ValueType)
            q.SetParameter(p.Name, v)
            filled[p.Name] = self._cell(v)
        return q, filled

    def _cell(self, v):
        if v is None:
            return None
        if isinstance(v, (bool, int, float, str)):
            return v
        if isinstance(v, dt.datetime):
            return v.strftime("%Y-%m-%dT%H:%M:%S")
        try:
            return self.ib.XMLString(v)
        except Exception:  # noqa: BLE001 - COM objects without XML form (value tables, etc.)
            return self.ib.String(v)

    def query(self, text: str, max_rows: int = 5000) -> dict:
        q, filled = self.prepare(text)
        table = q.Execute().Unload()
        cols = [table.Columns.Get(i).Name for i in range(table.Columns.Count())]
        n = table.Count()
        rows = []
        for r in range(min(n, max_rows)):
            row = table.Get(r)
            rows.append([self._cell(row.Get(c)) for c in range(len(cols))])
        return {"columns": cols, "rows": rows, "count": n, "truncated": n > max_rows, "params": filled}

    def _type_names(self, type_desc) -> list[str]:
        out = []
        types = type_desc.Types()
        for i in range(types.Count()):
            t = types.Get(i)
            md = self.ib.Metadata.FindByType(t)
            name = md.FullName() if md is not None else self.ib.String(t)
            if name != "Null":  # query result columns add Null to every type of a nullable field
                out.append(name)
        return out

    def describe(self, text: str) -> dict:
        """Selected field expressions, column aliases and column types of the last query of a batch."""
        s = self._schema(text)
        batch = s.QueryBatch.Get(s.QueryBatch.Count() - 1)
        op = batch.Operators.Get(0)
        fields = [self.ib.String(op.SelectedFields.Get(i)) for i in range(op.SelectedFields.Count())]
        aliases = [batch.Columns.Get(i).Alias for i in range(batch.Columns.Count())]
        q, _ = self.prepare(text)
        res = q.Execute()
        types = {res.Columns.Get(i).Name: self._type_names(res.Columns.Get(i).ValueType) for i in range(res.Columns.Count())}
        sources = [self.ib.String(op.Sources.Get(i).Source.TableName) for i in range(op.Sources.Count())]
        return {"fields": fields, "aliases": aliases, "types": types, "sources": sources}

    def _schema(self, text: str):
        s = self.ib.NewObject("QuerySchema")
        s.SetQueryText(text)
        return s

    def schema_add_field(self, text: str, expr: str, alias: str) -> dict:
        s = self._schema(text)
        batch = s.QueryBatch.Get(s.QueryBatch.Count() - 1)
        batch.Operators.Get(0).SelectedFields.Add(expr)
        batch.Columns.Get(batch.Columns.Count() - 1).Alias = alias
        return {"text": s.GetQueryText()}

    def schema_add_join(self, text: str, table: str, alias: str, cond: str, field: str, field_alias: str) -> dict:
        """Left join of a new source to the source the condition refers to, plus one selected field from it."""
        s = self._schema(text)
        batch = s.QueryBatch.Get(s.QueryBatch.Count() - 1)
        op = batch.Operators.Get(0)
        op.Sources.Add(table, alias)
        left_alias = cond.split("=")[1].strip().split(".")[0]
        left = next(op.Sources.Get(i) for i in range(op.Sources.Count()) if op.Sources.Get(i).Source.Alias == left_alias)
        # the platform links a new source by itself (new LEFT JOIN old, by a guessed condition): drop that link
        for i in range(op.Sources.Count()):
            src = op.Sources.Get(i)
            for k in reversed(range(src.Joins.Count())):
                if alias in (src.Source.Alias, src.Joins.Get(k).Source.Source.Alias):
                    src.Joins.Delete(k)
        left.Joins.Add(alias, cond)  # returns no join object through COM: look it up
        join = next(left.Joins.Get(k) for k in range(left.Joins.Count()) if left.Joins.Get(k).Source.Source.Alias == alias)
        join.JoinType = self.ib.QuerySchemaJoinType.LeftOuter
        op.SelectedFields.Add(field)
        batch.Columns.Get(batch.Columns.Count() - 1).Alias = field_alias
        return {"text": s.GetQueryText()}

    def schema_add_condition(self, text: str, cond: str) -> dict:
        s = self._schema(text)
        batch = s.QueryBatch.Get(s.QueryBatch.Count() - 1)
        batch.Operators.Get(0).Filter.Add(cond)
        return {"text": s.GetQueryText()}


def main() -> None:
    bin_dir, conn_str = sys.argv[1], sys.argv[2]
    pythoncom.CoInitialize()
    ib = connector(bin_dir).Connect(conn_str)
    sess = Session(ib)
    out = sys.stdout
    out.write(json.dumps({"ok": True, "ready": True}) + "\n")
    out.flush()
    for line in sys.stdin:
        if not line.strip():
            continue
        req = json.loads(line)
        op = req.pop("op")
        try:
            if op == "ping":
                res = {}
            else:
                res = getattr(sess, op)(**req)
            res["ok"] = True
        except Exception as e:  # noqa: BLE001 - report every 1C error back to the caller
            res = {"ok": False, "error": str(getattr(e, "excepinfo", None) and e.excepinfo[2] or e)}
        out.write(json.dumps(res, ensure_ascii=False) + "\n")
        out.flush()


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stdin.reconfigure(encoding="utf-8")
    main()
