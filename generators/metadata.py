"""Ground truth from configuration metadata: Configurator XML dump or 1C:EDT project.

The truth is computed from the user's own dump, so tasks are not tied to a configuration version.
Only names are compared (attributes, tabular sections and their columns, register dimensions/resources).
"""

from __future__ import annotations

import random
import xml.etree.ElementTree as ET
from functools import lru_cache
from pathlib import Path

# kind -> folder name (identical in XML dumps and EDT projects)
FOLDERS = {
    "Catalog": "Catalogs",
    "Document": "Documents",
    "AccumulationRegister": "AccumulationRegisters",
    "InformationRegister": "InformationRegisters",
    "AccountingRegister": "AccountingRegisters",
    "ChartOfCharacteristicTypes": "ChartsOfCharacteristicTypes",
    "DataProcessor": "DataProcessors",
    "Report": "Reports",
    "Enum": "Enums",
    "CommonModule": "CommonModules",
    "ChartOfAccounts": "ChartsOfAccounts",
    "ChartOfCalculationTypes": "ChartsOfCalculationTypes",
    "CalculationRegister": "CalculationRegisters",
    "ExchangePlan": "ExchangePlans",
    "BusinessProcess": "BusinessProcesses",
    "Task": "Tasks",
    "DocumentJournal": "DocumentJournals",
    "Constant": "Constants",
}

# Russian singular / plural names of kinds, used by spelling tasks and answer normalisation
RU_SINGULAR = {
    "Catalog": "Справочник", "Document": "Документ", "AccumulationRegister": "РегистрНакопления",
    "InformationRegister": "РегистрСведений", "AccountingRegister": "РегистрБухгалтерии",
    "ChartOfCharacteristicTypes": "ПланВидовХарактеристик", "DataProcessor": "Обработка", "Report": "Отчет",
    "Enum": "Перечисление", "CommonModule": "ОбщийМодуль",
}
RU_PLURAL = {
    "Catalog": "Справочники", "Document": "Документы", "AccumulationRegister": "РегистрыНакопления",
    "InformationRegister": "РегистрыСведений", "AccountingRegister": "РегистрыБухгалтерии",
    "ChartOfCharacteristicTypes": "ПланыВидовХарактеристик", "DataProcessor": "Обработки", "Report": "Отчеты",
    "Enum": "Перечисления", "CommonModule": "ОбщиеМодули",
}
EN_PLURAL = {k: v for k, v in FOLDERS.items()}

MEMBER_FIELDS = ("attributes", "tabular_sections", "dimensions", "resources")


def detect_format(root: Path) -> str:
    root = Path(root)
    if (root / "Configuration.xml").exists():
        return "xml"
    if (root / "src" / "Configuration" / "Configuration.mdo").exists() or (root / "Configuration" / "Configuration.mdo").exists():
        return "edt"
    raise ValueError(f"{root}: neither Configuration.xml nor Configuration.mdo found")


def _edt_src(root: Path) -> Path:
    return root / "src" if (root / "src" / "Configuration").exists() else root


def list_objects(root: Path, kind: str) -> list[str]:
    root = Path(root)
    folder = FOLDERS[kind]
    if detect_format(root) == "xml":
        return sorted(p.stem for p in (root / folder).glob("*.xml"))
    base = _edt_src(root) / folder
    return sorted(p.name for p in base.iterdir() if (p / f"{p.name}.mdo").exists()) if base.exists() else []


def pick_objects(root: Path, kind: str, count: int, seed: int) -> list[str]:
    names = list_objects(root, kind)
    rnd = random.Random(seed)
    return sorted(rnd.sample(names, min(count, len(names))))


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _child(el: ET.Element, name: str) -> ET.Element | None:
    for c in el:
        if _local(c.tag) == name:
            return c
    return None


def _xml_name(el: ET.Element) -> str:
    props = _child(el, "Properties")
    name = _child(props, "Name") if props is not None else None
    return (name.text or "").strip() if name is not None else ""


@lru_cache(maxsize=4096)
def _members_xml(path: str) -> dict:
    tree = ET.parse(path)
    obj = next(iter(tree.getroot()))  # <MetaDataObject><Document>...
    out = {"attributes": [], "tabular_sections": {}, "dimensions": [], "resources": []}
    children = _child(obj, "ChildObjects")
    if children is None:
        return out
    for c in children:
        tag = _local(c.tag)
        if tag == "Attribute":
            out["attributes"].append(_xml_name(c))
        elif tag == "Dimension":
            out["dimensions"].append(_xml_name(c))
        elif tag == "Resource":
            out["resources"].append(_xml_name(c))
        elif tag == "TabularSection":
            cols = []
            ts_children = _child(c, "ChildObjects")
            if ts_children is not None:
                cols = [_xml_name(a) for a in ts_children if _local(a.tag) == "Attribute"]
            out["tabular_sections"][_xml_name(c)] = cols
    return out


@lru_cache(maxsize=4096)
def _members_mdo(path: str) -> dict:
    root = ET.parse(path).getroot()
    out = {"attributes": [], "tabular_sections": {}, "dimensions": [], "resources": []}

    def name_of(el):
        n = _child(el, "name")
        return (n.text or "").strip() if n is not None else ""

    for c in root:
        tag = _local(c.tag)
        if tag == "attributes":
            out["attributes"].append(name_of(c))
        elif tag == "dimensions":
            out["dimensions"].append(name_of(c))
        elif tag == "resources":
            out["resources"].append(name_of(c))
        elif tag == "tabularSections":
            out["tabular_sections"][name_of(c)] = [name_of(a) for a in c if _local(a.tag) == "attributes"]
    return out


def members(root: Path, kind: str, name: str) -> dict:
    root = Path(root)
    folder = FOLDERS[kind]
    if detect_format(root) == "xml":
        return _members_xml(str(root / folder / f"{name}.xml"))
    return _members_mdo(str(_edt_src(root) / folder / name / f"{name}.mdo"))


def spellings(kind: str, name: str) -> dict[str, str]:
    """Ways an agent writes the same object name; key = spelling id."""
    return {
        "canonical": f"{RU_SINGULAR[kind]}.{name}",
        "ru_plural": f"{RU_PLURAL[kind]}.{name}",
        "en_singular": f"{kind}.{name}",
        "en_plural": f"{EN_PLURAL[kind]}.{name}",
        "lower": f"{RU_SINGULAR[kind]}.{name}".lower(),
        "bare": name,
    }


# --- document register records and event subscriptions (Configurator XML) ---------------------

def _props(path: Path) -> ET.Element:
    obj = next(iter(ET.parse(path).getroot()))
    return _child(obj, "Properties")


def register_records(root: Path, document: str) -> list[str]:
    """Registers a document may write movements to (Document.RegisterRecords), as 'AccumulationRegister.Name'."""
    props = _props(Path(root) / "Documents" / f"{document}.xml")
    rr = _child(props, "RegisterRecords")
    return sorted((i.text or "").strip() for i in rr) if rr is not None else []


def documents_with_register_records(root: Path, minimum: int = 2, maximum: int = 8) -> list[str]:
    out = []
    for name in list_objects(root, "Document"):
        n = len(register_records(root, name))
        if minimum <= n <= maximum:
            out.append(name)
    return out


@lru_cache(maxsize=1)
def _defined_types(root: str) -> dict[str, set[str]]:
    out = {}
    for p in (Path(root) / "DefinedTypes").glob("*.xml"):
        props = _props(p)
        t = _child(props, "Type")
        out[p.stem] = {(x.text or "").strip().removeprefix("cfg:") for x in t if _local(x.tag) == "Type"} if t is not None else set()
    return out


@lru_cache(maxsize=1)
def subscriptions(root: str) -> list[dict]:
    """All event subscriptions with their sources expanded: direct types, type sets (all objects of a kind)
    and defined types."""
    out = []
    for p in sorted((Path(root) / "EventSubscriptions").glob("*.xml")):
        props = _props(p)
        src = _child(props, "Source")
        direct, kinds, defined = set(), set(), set()
        for x in (src if src is not None else []):
            text = (x.text or "").strip().removeprefix("cfg:")
            if _local(x.tag) == "Type":
                direct.add(text)
            elif text.startswith("DefinedType."):
                defined.add(text.split(".", 1)[1])
            else:
                kinds.add(text)  # e.g. CatalogObject -> every catalog object
        out.append({"name": _xml_name(next(iter(ET.parse(p).getroot()))), "event": (_child(props, "Event").text or "").strip(),
                    "handler": (_child(props, "Handler").text or "").strip(), "direct": direct, "kinds": kinds,
                    "defined": defined})
    return out


def subscriptions_for(root: Path, kind: str, name: str, events: tuple[str, ...] = ("BeforeWrite", "OnWrite")) -> list[dict]:
    """Subscriptions fired for an object, e.g. kind='Catalog' -> source type 'CatalogObject.<name>'."""
    obj_type = f"{kind}Object.{name}"
    dts = _defined_types(str(root))
    res = []
    for s in subscriptions(str(root)):
        if s["event"] not in events:
            continue
        how = None
        if obj_type in s["direct"]:
            how = "direct"
        elif f"{kind}Object" in s["kinds"]:
            how = "all-of-kind"
        elif any(obj_type in dts.get(d, set()) for d in s["defined"]):
            how = "defined-type"
        if how:
            res.append({"subscription": s["name"], "event": s["event"], "handler": s["handler"], "how": how})
    return sorted(res, key=lambda r: r["subscription"])


# --- attribute synonyms (Configurator XML): what a user calls a field ---------------------------

# Synonyms are read in the language of the configuration (configs/<id>.yaml `language`); freezing sets it.
LANG = "ru"


def set_language(lang: str) -> None:
    global LANG
    LANG = lang or "ru"


# Full names of metadata objects as an English-script infobase reports them -> the Russian form the generators
# use (the query language accepts both, so queries built from either run in any configuration).
RU_KIND_BY_EN = {"Catalog": "Справочник", "Document": "Документ", "InformationRegister": "РегистрСведений",
                 "AccumulationRegister": "РегистрНакопления", "AccountingRegister": "РегистрБухгалтерии",
                 "CalculationRegister": "РегистрРасчета", "ChartOfCharacteristicTypes": "ПланВидовХарактеристик",
                 "ChartOfAccounts": "ПланСчетов", "ChartOfCalculationTypes": "ПланВидовРасчета",
                 "ExchangePlan": "ПланОбмена", "BusinessProcess": "БизнесПроцесс", "Task": "Задача",
                 "Enum": "Перечисление", "DocumentJournal": "ЖурналДокументов", "Constant": "Константа"}
RU_VIRTUAL_BY_EN = {"SliceLast": "СрезПоследних", "SliceFirst": "СрезПервых", "Balance": "Остатки",
                    "Turnovers": "Обороты", "BalanceAndTurnovers": "ОстаткиИОбороты"}


def ru_full_name(name: str) -> str:
    """'Catalog.Products' -> 'Справочник.Products', 'InformationRegister.X.SliceLast' -> 'РегистрСведений.X.СрезПоследних';
    names already in Russian form and anything else are returned as is."""
    parts = name.split(".")
    if len(parts) >= 2 and parts[0] in RU_KIND_BY_EN:
        parts[0] = RU_KIND_BY_EN[parts[0]]
        if len(parts) >= 3:
            parts[2] = RU_VIRTUAL_BY_EN.get(parts[2], parts[2])
    return ".".join(parts)


KIND_BY_RU = {"Справочник": "Catalog", "Документ": "Document", "ПланВидовХарактеристик": "ChartOfCharacteristicTypes",
              "ПланСчетов": "ChartOfAccounts", "ПланОбмена": "ExchangePlan", "БизнесПроцесс": "BusinessProcess",
              "Задача": "Task"}
KIND_BY_EN = {v: v for v in KIND_BY_RU.values()}


def _synonym(props: ET.Element, lang: str) -> str:
    syn = _child(props, "Synonym")
    for item in (syn if syn is not None else []):
        if (_child(item, "lang").text or "") == lang:
            return (_child(item, "content").text or "").strip()
    return ""


def attributes(root: Path, full_name: str, lang: str | None = None) -> list[dict]:
    """Header attributes of 'Справочник.X' / 'Catalog.X': [{name, synonym, types}]."""
    lang = lang or LANG
    kind_word, name = full_name.split(".", 1)
    kind = KIND_BY_RU.get(kind_word) or KIND_BY_EN.get(kind_word)
    if kind is None or kind not in FOLDERS or detect_format(Path(root)) != "xml":
        return []
    path = Path(root) / FOLDERS[kind] / f"{name}.xml"
    if not path.exists():
        return []
    obj = next(iter(ET.parse(path).getroot()))
    return _fields(obj, "Attribute", lang)


def _fields(obj: ET.Element, tag: str, lang: str) -> list[dict]:
    """[{name, synonym, types}] of the object's children with this tag (Attribute, Dimension, Resource)."""
    co = _child(obj, "ChildObjects")
    out = []
    for el in (co if co is not None else []):
        if _local(el.tag) != tag:
            continue
        props = _child(el, "Properties")
        t = _child(props, "Type")
        types = [(x.text or "").strip() for x in (t if t is not None else []) if _local(x.tag) == "Type"]
        out.append({"name": (_child(props, "Name").text or "").strip(), "synonym": _synonym(props, lang), "types": types})
    return out


REF_TYPE_RU = {"CatalogRef": "Справочник", "DocumentRef": "Документ", "ChartOfCharacteristicTypesRef": "ПланВидовХарактеристик",
               "ChartOfAccountsRef": "ПланСчетов"}


def ref_object(xml_type: str) -> str:
    """'cfg:CatalogRef.Валюты' -> 'Справочник.Валюты'; '' for anything else."""
    kind, _, name = xml_type.removeprefix("cfg:").partition(".")
    return f"{REF_TYPE_RU[kind]}.{name}" if kind in REF_TYPE_RU and name else ""


def info_registers(root: str, lang: str | None = None) -> list[dict]:
    return _info_registers(root, lang or LANG)


@lru_cache(maxsize=4)
def _info_registers(root: str, lang: str) -> list[dict]:
    """[{name, synonym, periodic, dimensions, resources}] of information registers (XML dump only)."""
    out = []
    for p in sorted((Path(root) / "InformationRegisters").glob("*.xml")):
        obj = next(iter(ET.parse(p).getroot()))
        props = _child(obj, "Properties")
        per = _child(props, "InformationRegisterPeriodicity")
        out.append({"name": p.stem, "synonym": _synonym(props, lang),
                    "periodic": per is not None and (per.text or "").strip() != "Nonperiodical",
                    "dimensions": _fields(obj, "Dimension", lang), "resources": _fields(obj, "Resource", lang)})
    return out


def deprecated(attr: dict) -> bool:
    """Attributes kept only for old data: 'Удалить…' by the vendor rule, or '(не используется)' in the synonym."""
    return attr["name"].lower().startswith(("удалить", "delete")) or attr["synonym"].lower().startswith(("(не используется)", "(не исп"))


FOLDER_BY_RU = {"Справочник": "Catalogs", "Документ": "Documents", "РегистрСведений": "InformationRegisters",
                "РегистрНакопления": "AccumulationRegisters", "РегистрБухгалтерии": "AccountingRegisters",
                "ПланВидовХарактеристик": "ChartsOfCharacteristicTypes", "ПланСчетов": "ChartsOfAccounts",
                "Перечисление": "Enums", "ЖурналДокументов": "DocumentJournals", "Константа": "Constants"}


def object_synonym(root: Path, full_name: str, lang: str | None = None) -> str:
    """'РегистрСведений.X' or 'РегистрСведений.X.СрезПоследних' -> synonym of X ('' if unknown)."""
    lang = lang or LANG
    parts = full_name.split(".")
    folder = FOLDER_BY_RU.get(parts[0])
    if folder is None or len(parts) < 2:
        return ""
    path = Path(root) / folder / f"{parts[1]}.xml"
    if not path.exists():
        return ""
    obj = next(iter(ET.parse(path).getroot()))
    return _synonym(_child(obj, "Properties"), lang)


# --- object composition, the kind named the way a user or another tool writes it ------------------------------

SPELLINGS = ("ru-word", "en-plural", "en-lower")
KIND_RU_WORD = {"Catalog": "справочник", "Document": "документ"}


def composition(root: Path, kind: str, name: str) -> list[str]:
    """Names of the header attributes and tabular sections of an object (XML dump)."""
    path = Path(root) / FOLDERS[kind] / f"{name}.xml"
    obj = next(iter(ET.parse(path).getroot()))
    co = _child(obj, "ChildObjects")
    out = []
    for el in (co if co is not None else []):
        if _local(el.tag) in ("Attribute", "TabularSection"):
            out.append((_child(_child(el, "Properties"), "Name").text or "").strip())
    return sorted(out)


def pick_compositions(root: Path, count: int, seed: int, kinds: tuple[str, ...] = ("Catalog", "Document"),
                      min_members: int = 4, max_members: int = 25) -> list[dict]:
    """Objects with a moderate number of attributes and tabular sections; each gets one spelling of its kind in turn:
    'справочник «X»', 'Catalogs.X', 'catalog x'. Item: {kind, name, spelled}."""
    rnd = random.Random(seed)
    cands = []
    for kind in kinds:
        for name in list_objects(root, kind):
            if name.lower().startswith(("delete", "удалить")):
                continue
            n = len(composition(root, kind, name))
            if min_members <= n <= max_members:
                cands.append((kind, name))
    picked = sorted(rnd.sample(cands, min(count, len(cands))))
    out = []
    for i, (kind, name) in enumerate(picked):
        style = SPELLINGS[(i + seed) % len(SPELLINGS)]
        spelled = {"ru-word": f"{KIND_RU_WORD[kind]} «{name}»", "en-plural": f"{FOLDERS[kind]}.{name}",
                   "en-lower": f"{kind.lower()} {name.lower()}"}[style]
        out.append({"kind": kind, "name": name, "spelled": spelled, "style": style})
    return out


def pick_objects_via_defined_type(root: Path, kind: str, count: int, seed: int, min_defined: int = 2) -> list[str]:
    """Objects that at least min_defined write subscriptions reach only through a defined type: the object's name
    is not in the subscription's file at all."""
    names = list_objects(root, kind)
    random.Random(seed).shuffle(names)
    out = []
    for name in names:
        if sum(s["how"] == "defined-type" for s in subscriptions_for(root, kind, name)) >= min_defined:
            out.append(name)
        if len(out) == count:
            break
    return sorted(out)
