"""Tasks: load task.yaml, expand instances with generators, compute truth, freeze to JSON.

A frozen instance = task + concrete variables + prompt + truth. Freezing happens once per configuration before the
first run; runs only read frozen instances, so every configuration of the agent gets identical questions.
"""

from __future__ import annotations

import hashlib
import importlib
import inspect
import json
import re
from pathlib import Path

from . import env

GEN_PACKAGE = "generators"


def all_tasks(block: str | None = None) -> list[dict]:
    out = []
    for p in sorted((env.ROOT / "tasks").glob("*/*/task.yaml")):
        if p.parent.name.startswith("_"):
            continue
        t = env.load_yaml(p)
        t["_dir"] = str(p.parent)
        if block is None or t.get("block") == block:
            out.append(t)
    return out


def _gen(name: str):
    mod, fn = name.rsplit(".", 1)
    return getattr(importlib.import_module(f"{GEN_PACKAGE}.{mod}"), fn)


def _subst(value, ctx: dict):
    """'{item}', '{item.module}', '{object}' -> values from ctx."""
    if isinstance(value, str):
        def rep(m):
            path = m.group(1).split(".")
            v = ctx
            for part in path:
                v = v[part] if isinstance(v, dict) else getattr(v, part)
            return str(v)
        return re.sub(r"\{([\w.]+)\}", rep, value)
    if isinstance(value, dict):
        return {k: _subst(v, ctx) for k, v in value.items()}
    if isinstance(value, list):
        return [_subst(v, ctx) for v in value]
    return value


def _items(spec: dict, root: Path, config_id: str, used: set) -> list:
    args = dict(spec.get("args") or {})
    fn = _gen(spec["generator"])
    params = inspect.signature(fn).parameters
    if "config_id" in params:
        args["config_id"] = config_id
    if "exclude" in params:
        args["exclude"] = used  # places already taken by other templates of the set
    count = (spec.get("count_by_config") or {}).get(config_id, spec.get("count"))
    if "count" in params and "seed" in params:
        return fn(root, count=count, seed=spec["seed"], **args)
    items = fn(root, **args)
    import random
    rnd = random.Random(spec.get("seed", 0))
    return sorted(rnd.sample(items, min(count or len(items), len(items))), key=str)


def _jsonable(x):
    if isinstance(x, set):
        return sorted(x)
    raise TypeError(type(x))


def expand(task: dict, root: Path, config_id: str, used: set | None = None) -> list[dict]:
    specs = task["instances"] if isinstance(task["instances"], list) else [task["instances"]]
    out, seen = [], set()
    for spec in specs:
        used = used if used is not None else set()
        for item in _items(spec, root, config_id, used):
            if isinstance(item, dict) and "file" in item and "procedure" in item:
                used.add((item["file"], item["procedure"]))
            ctx = {"item": item}
            ctx.update({k: _subst(v, ctx) for k, v in (task.get("vars") or {}).items()})
            if "from_item" in task["truth"]:
                truth = item[task["truth"]["from_item"]]
            else:
                truth_args = _subst(task["truth"].get("args") or {}, ctx)
                truth = _gen(task["truth"]["generator"])(root, **truth_args)
            key = json.dumps({k: v for k, v in ctx.items() if k != "item"}, ensure_ascii=False, sort_keys=True)
            iid = f'{task["id"]}#{hashlib.sha1(key.encode()).hexdigest()[:8]}'
            if iid in seen:
                print(f"warning: {iid} drawn twice, kept once")
                continue
            seen.add(iid)
            out.append({"instance": iid, "task": task["id"], "block": task["block"], "hard_class": task.get("hard_class", ""),
                        "access": task.get("access", "read"), "vars": json.loads(key), "prompt": _subst(task["prompt"], ctx),
                        "truth": json.loads(json.dumps(truth, default=_jsonable, ensure_ascii=False)),
                        "check": task["check"], "budget": task.get("budget", {"minutes": 10}),
                        "item": json.loads(json.dumps(item, default=_jsonable, ensure_ascii=False))})
    return out


def freeze(config_id: str, out_dir: Path, block: str | None = None, only_task: str | None = None) -> list[dict]:
    root = Path(env.config_paths(config_id)["xml"])
    from generators import metadata  # synonyms in the language of this configuration
    metadata.set_language(env.manifest("configs", config_id).get("language", "ru"))
    out_dir.mkdir(parents=True, exist_ok=True)
    all_inst, used = [], set()
    for prev in load_frozen(out_dir):  # places taken by templates frozen earlier (another level) stay taken
        item = prev.get("item")
        if isinstance(item, dict) and "file" in item and "procedure" in item:
            used.add((item["file"], item["procedure"]))
    for t in all_tasks(block):
        if t.get("configs") and config_id not in t["configs"]:
            continue
        if only_task and t["id"] != only_task:
            continue  # re-freeze one template; others keep their files (exclusions are not recomputed)
        for inst in expand(t, root, config_id, used):
            (out_dir / f'{inst["instance"].replace("#", "__")}.json').write_text(
                json.dumps(inst, ensure_ascii=False, indent=1), encoding="utf-8")
            all_inst.append(inst)
    return all_inst


def load_frozen(out_dir: Path) -> list[dict]:
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(Path(out_dir).glob("*.json"))]
