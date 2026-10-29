"""Build LEGO MINDSTORMS EV3 Classroom projects (.lmsp) from a JSON description.

Commands:
    python ev3lmsp.py build program.json [-o out.lmsp]   JSON  -> .lmsp
    python ev3lmsp.py dump  project.lmsp [-o out.json]    .lmsp -> JSON (to read/edit existing projects)
    python ev3lmsp.py reference [-o BLOCKS.md]            print every supported block
    python ev3lmsp.py blocks [filter]                     list block opcodes and arguments

See ../CLAUDE.md for the JSON program format.
"""
import argparse
import datetime
import io
import json
import os
import random
import string
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ID_CHARS = string.ascii_letters + string.digits + "!#%()*+,-./:;=?@[]^_`{|}~"

# Scratch primitive codes used in compressed sb3 inputs.
MATH_NUMBER, POSITIVE_NUMBER, WHOLE_NUMBER, INTEGER, TEXT = 4, 5, 6, 7, 10
BROADCAST, VARIABLE, LIST = 11, 12, 13


def num(prim, default=""):
    return {"kind": "number", "prim": prim, "default": default}


def txt(default=""):
    return {"kind": "text", "prim": TEXT, "default": default}


BOOL = {"kind": "boolean"}
STACK = {"kind": "substack"}
VAR = {"kind": "variable"}
LST = {"kind": "list"}
MATHOPS = ["abs", "floor", "ceiling", "sqrt", "sin", "cos", "tan", "asin", "acos", "atan", "ln", "log", "e ^", "10 ^"]

# Standard Scratch blocks that EV3 Classroom uses (control / operators / variables / broadcasts).
CORE = {
    "control_wait": ("command", "wait [DURATION] seconds", {"DURATION": num(POSITIVE_NUMBER, "1")}),
    "control_repeat": ("c", "repeat [TIMES]", {"TIMES": num(WHOLE_NUMBER, "10"), "SUBSTACK": STACK}),
    "control_forever": ("cap-c", "forever", {"SUBSTACK": STACK}),
    "control_if": ("c", "if [CONDITION] then", {"CONDITION": BOOL, "SUBSTACK": STACK}),
    "control_if_else": ("c", "if [CONDITION] then ... else ...",
                        {"CONDITION": BOOL, "SUBSTACK": STACK, "SUBSTACK2": STACK}),
    "control_wait_until": ("command", "wait until [CONDITION]", {"CONDITION": BOOL}),
    "control_repeat_until": ("c", "repeat until [CONDITION]", {"CONDITION": BOOL, "SUBSTACK": STACK}),
    "operator_add": ("reporter", "[NUM1] + [NUM2]", {"NUM1": num(MATH_NUMBER), "NUM2": num(MATH_NUMBER)}),
    "operator_subtract": ("reporter", "[NUM1] - [NUM2]", {"NUM1": num(MATH_NUMBER), "NUM2": num(MATH_NUMBER)}),
    "operator_multiply": ("reporter", "[NUM1] * [NUM2]", {"NUM1": num(MATH_NUMBER), "NUM2": num(MATH_NUMBER)}),
    "operator_divide": ("reporter", "[NUM1] / [NUM2]", {"NUM1": num(MATH_NUMBER), "NUM2": num(MATH_NUMBER)}),
    "operator_mod": ("reporter", "[NUM1] mod [NUM2]", {"NUM1": num(MATH_NUMBER), "NUM2": num(MATH_NUMBER)}),
    "operator_random": ("reporter", "pick random [FROM] to [TO]",
                        {"FROM": num(MATH_NUMBER, "1"), "TO": num(MATH_NUMBER, "10")}),
    "operator_round": ("reporter", "round [NUM]", {"NUM": num(MATH_NUMBER)}),
    "operator_mathop": ("reporter", "[OPERATOR] of [NUM]",
                        {"OPERATOR": {"kind": "field", "default": "abs",
                                      "values": [{"value": v, "text": v} for v in MATHOPS]},
                         "NUM": num(MATH_NUMBER)}),
    "operator_gt": ("boolean", "[OPERAND1] > [OPERAND2]", {"OPERAND1": txt(), "OPERAND2": txt("50")}),
    "operator_lt": ("boolean", "[OPERAND1] < [OPERAND2]", {"OPERAND1": txt(), "OPERAND2": txt("50")}),
    "operator_equals": ("boolean", "[OPERAND1] = [OPERAND2]", {"OPERAND1": txt(), "OPERAND2": txt("50")}),
    "operator_and": ("boolean", "[OPERAND1] and [OPERAND2]", {"OPERAND1": BOOL, "OPERAND2": BOOL}),
    "operator_or": ("boolean", "[OPERAND1] or [OPERAND2]", {"OPERAND1": BOOL, "OPERAND2": BOOL}),
    "operator_not": ("boolean", "not [OPERAND]", {"OPERAND": BOOL}),
    "operator_join": ("reporter", "join [STRING1] [STRING2]", {"STRING1": txt("apple"), "STRING2": txt("banana")}),
    "operator_letter_of": ("reporter", "letter [LETTER] of [STRING]",
                           {"LETTER": num(WHOLE_NUMBER, "1"), "STRING": txt("apple")}),
    "operator_length": ("reporter", "length of [STRING]", {"STRING": txt("apple")}),
    "operator_contains": ("boolean", "[STRING1] contains [STRING2]?", {"STRING1": txt("apple"), "STRING2": txt("a")}),
    "data_variable": ("reporter", "[VARIABLE]", {"VARIABLE": VAR}),
    "data_setvariableto": ("command", "set [VARIABLE] to [VALUE]", {"VARIABLE": VAR, "VALUE": txt("0")}),
    "data_changevariableby": ("command", "change [VARIABLE] by [VALUE]",
                              {"VARIABLE": VAR, "VALUE": num(MATH_NUMBER, "1")}),
    "data_listcontents": ("reporter", "[LIST]", {"LIST": LST}),
    "data_addtolist": ("command", "add [ITEM] to [LIST]", {"ITEM": txt("thing"), "LIST": LST}),
    "data_deleteoflist": ("command", "delete [INDEX] of [LIST]", {"INDEX": num(INTEGER, "1"), "LIST": LST}),
    "data_deletealloflist": ("command", "delete all of [LIST]", {"LIST": LST}),
    "data_insertatlist": ("command", "insert [ITEM] at [INDEX] of [LIST]",
                          {"ITEM": txt("thing"), "INDEX": num(INTEGER, "1"), "LIST": LST}),
    "data_replaceitemoflist": ("command", "replace item [INDEX] of [LIST] with [ITEM]",
                               {"INDEX": num(INTEGER, "1"), "LIST": LST, "ITEM": txt("thing")}),
    "data_itemoflist": ("reporter", "item [INDEX] of [LIST]", {"INDEX": num(INTEGER, "1"), "LIST": LST}),
    "data_itemnumoflist": ("reporter", "item # of [ITEM] in [LIST]", {"ITEM": txt("thing"), "LIST": LST}),
    "data_lengthoflist": ("reporter", "length of [LIST]", {"LIST": LST}),
    "data_listcontainsitem": ("boolean", "[LIST] contains [ITEM]?", {"LIST": LST, "ITEM": txt("thing")}),
    "event_broadcast": ("command", "broadcast [BROADCAST_INPUT]", {"BROADCAST_INPUT": {"kind": "broadcast"}}),
    "event_broadcastandwait": ("command", "broadcast [BROADCAST_INPUT] and wait",
                               {"BROADCAST_INPUT": {"kind": "broadcast"}}),
    "event_whenbroadcastreceived": ("hat", "when I receive [BROADCAST_OPTION]",
                                    {"BROADCAST_OPTION": {"kind": "broadcast_field"}}),
}


def load_spec():
    with open(os.path.join(HERE, "ev3_blocks.json"), encoding="utf8") as f:
        spec = json.load(f)
    for op, (shape, label, args) in CORE.items():
        spec[op] = {"shape": shape, "label": label, "args": args}
    for b in spec.values():  # number inputs on EV3 blocks are plain math_number
        for a in b["args"].values():
            if a["kind"] == "number":
                a.setdefault("prim", MATH_NUMBER)
            elif a["kind"] == "text":
                a.setdefault("prim", TEXT)
    return spec


SPEC = load_spec()
SHAPE_IS_STACK = {"command", "c", "cap-c"}


class BuildError(Exception):
    pass


def new_id(n=20):
    return "".join(random.choice(ID_CHARS) for _ in range(n))


def fmt_value(v):
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return str(v)


def resolve_op(name):
    if name in SPEC:
        return name
    low = name.lower()
    hits = [op for op in SPEC if op.split("_", 1)[1].lower() == low]
    if len(hits) == 1:
        return hits[0]
    if hits:
        raise BuildError(f"block '{name}' is ambiguous: {hits}")
    near = [op for op in SPEC if low in op.lower()][:8]
    raise BuildError(f"unknown block '{name}'" + (f"; did you mean one of {near}?" if near else
                                                    ". Run `python ev3lmsp.py blocks` for the list."))


def resolve_choice(op, arg_name, arg, value):
    """Map a user-friendly dropdown value ('A', 'red', 'degrees') to the stored value."""
    values = arg.get("values") or []
    if not values:
        return fmt_value(value)
    s = fmt_value(value).strip()
    for v in values:
        if s == v["value"]:
            return v["value"]
    for v in values:
        if s.lower() in (v["text"].lower(), v["value"].lower()):
            return v["value"]
    for v in values:  # 'no color' vs 'NoColor', 'backward' vs 'back'
        if s.lower().replace(" ", "") == v["text"].lower().replace(" ", ""):
            return v["value"]
    allowed = ", ".join(f"{v['value']!r}" + (f" ({v['text']})" if v["text"] != v["value"] else "")
                        for v in values)
    raise BuildError(f"{op}.{arg_name}: {value!r} is not a valid choice. Allowed: {allowed}")


class Builder:
    def __init__(self, program):
        self.program = program
        self.blocks = {}
        self.variables = {}  # name -> id
        self.lists = {}
        self.broadcasts = {}
        self.procs = {}  # proccode -> {"ids": [...], "names": [...], "kinds": [...]}
        self.extensions = []
        for name, value in (program.get("variables") or {}).items():
            self.var_id(name, value)
        for name, items in (program.get("lists") or {}).items():
            self.list_id(name, items)
        self.var_values = {n: fmt_value(v) for n, v in (program.get("variables") or {}).items()}
        self.list_values = {n: [fmt_value(i) for i in v] for n, v in (program.get("lists") or {}).items()}

    def var_id(self, name, _value=0):
        return self.variables.setdefault(name, new_id())

    def list_id(self, name, _items=None):
        return self.lists.setdefault(name, new_id())

    def broadcast_id(self, name):
        return self.broadcasts.setdefault(name, new_id())

    def use_ext(self, op):
        ext = op.split("_")[0]
        if ext.startswith("ev3") and ext not in self.extensions:
            self.extensions.append(ext)

    # --- stacks -------------------------------------------------------------------
    def build_stack(self, items, parent, where):
        if not isinstance(items, list):
            raise BuildError(f"{where}: expected a list of blocks, got {items!r}")
        first, prev = None, None
        for idx, item in enumerate(items):
            bid = self.build_block(item, prev or parent, f"{where}[{idx}]", stack=True)
            shape = self.shape_of(item)
            if shape == "hat" and idx != 0:
                raise BuildError(f"{where}[{idx}]: hat block {item.get('op')} must be first in a script")
            if prev:
                self.blocks[prev]["next"] = bid
            else:
                first = bid
            prev = bid
            if shape == "cap-c" and idx != len(items) - 1:
                raise BuildError(f"{where}[{idx}]: nothing can come after a forever loop")
        return first

    def shape_of(self, item):
        op = item.get("op", "")
        if op == "define":
            return "hat"
        if op == "call":
            return "command"
        return SPEC[resolve_op(op)]["shape"] if op else "reporter"

    # --- blocks -------------------------------------------------------------------
    def build_block(self, item, parent, where, stack=False, top=None):
        if not isinstance(item, dict):
            raise BuildError(f"{where}: expected a block object, got {item!r}")
        if "var" in item:
            return self.add("data_variable", parent, fields={"VARIABLE": [item["var"], self.var_id(item["var"])]})
        if "list" in item:
            return self.add("data_listcontents", parent, fields={"LIST": [item["list"], self.list_id(item["list"])]})
        if "arg" in item:
            opcode = "argument_reporter_boolean" if item.get("type") == "boolean" else "argument_reporter_string_number"
            return self.add(opcode, parent, fields={"VALUE": [item["arg"], None]})
        if "op" not in item:
            raise BuildError(f"{where}: block is missing 'op': {item!r}")
        if item["op"] == "define":
            return self.build_define(item, where)
        if item["op"] == "call":
            return self.build_call(item, parent, where)

        op = resolve_op(item["op"])
        spec = SPEC[op]
        if stack and spec["shape"] in ("reporter", "boolean"):
            raise BuildError(f"{where}: {op} is a {spec['shape']} and must go inside another block's input")
        if not stack and spec["shape"] not in ("reporter", "boolean"):
            raise BuildError(f"{where}: {op} is a {spec['shape']} block and cannot be used as a value")
        unknown = set(item) - set(spec["args"]) - {"op"}
        if unknown:
            raise BuildError(f"{where}: {op} has no argument(s) {sorted(unknown)}; "
                             f"it takes {list(spec['args'])} — label: \"{spec['label']}\"")
        self.use_ext(op)
        bid = self.add(op, parent)
        blk = self.blocks[bid]
        for name, arg in spec["args"].items():
            value = item.get(name)
            self.fill_arg(bid, blk, op, name, arg, value, f"{where}.{name}")
        return bid

    def fill_arg(self, bid, blk, op, name, arg, value, where):
        kind = arg["kind"]
        if kind == "substack":
            if value:
                blk["inputs"][name] = [2, self.build_stack(value, bid, where)]
        elif kind == "boolean":
            if value is not None:
                blk["inputs"][name] = [2, self.build_block(value, bid, where)]
        elif kind == "field":
            blk["fields"][name] = [resolve_choice(op, name, arg, value if value is not None else arg.get("default", "")), None]
        elif kind == "variable":
            if value is None:
                raise BuildError(f"{where}: variable name required")
            blk["fields"][name] = [value, self.var_id(value)]
        elif kind == "list":
            if value is None:
                raise BuildError(f"{where}: list name required")
            blk["fields"][name] = [value, self.list_id(value)]
        elif kind == "broadcast_field":
            if value is None:
                raise BuildError(f"{where}: message name required")
            blk["fields"][name] = [value, self.broadcast_id(value)]
        elif kind == "broadcast":
            if isinstance(value, dict):
                blk["inputs"][name] = [3, self.build_block(value, bid, where), [BROADCAST, "message1", self.broadcast_id("message1")]]
            else:
                if value is None:
                    raise BuildError(f"{where}: message name required")
                blk["inputs"][name] = [1, [BROADCAST, value, self.broadcast_id(value)]]
        elif kind in ("menu", "custom"):
            default = arg.get("default", "")
            shown = default if isinstance(value, dict) or value is None else value
            shown = resolve_choice(op, name, arg, shown) if kind == "menu" else fmt_value(shown)
            sid = self.add(arg["shadow"], bid, fields={arg["field"]: [shown, None]}, shadow=True)
            if isinstance(value, dict):
                blk["inputs"][name] = [3, self.build_block(value, bid, where), sid]
            else:
                blk["inputs"][name] = [1, sid]
        else:  # number / text
            prim = arg.get("prim", TEXT)
            default = arg.get("default")
            default = "" if default is None else default
            if isinstance(value, dict):
                if "var" in value:
                    blk["inputs"][name] = [3, [VARIABLE, value["var"], self.var_id(value["var"])], [prim, default]]
                elif "list" in value:
                    blk["inputs"][name] = [3, [LIST, value["list"], self.list_id(value["list"])], [prim, default]]
                else:
                    blk["inputs"][name] = [3, self.build_block(value, bid, where), [prim, default]]
            else:
                blk["inputs"][name] = [1, [prim, fmt_value(default if value is None else value)]]

    def add(self, opcode, parent, inputs=None, fields=None, shadow=False, mutation=None):
        bid = new_id()
        self.blocks[bid] = {
            "opcode": opcode, "next": None, "parent": parent,
            "inputs": inputs or {}, "fields": fields or {},
            "shadow": shadow, "topLevel": parent is None,
        }
        if mutation:
            self.blocks[bid]["mutation"] = mutation
        return bid

    # --- My Blocks ----------------------------------------------------------------
    def register_proc(self, item, where):
        code = item.get("proccode")
        if not code:
            raise BuildError(f"{where}: define needs a 'proccode', e.g. \"turn %s degrees\"")
        names = item.get("args", [])
        kinds = [p for p in code.split("%")[1:] if p[:1] in ("s", "n", "b")]
        kinds = ["boolean" if k[0] == "b" else "text" for k in kinds]
        if len(kinds) != len(names):
            raise BuildError(f"{where}: proccode {code!r} has {len(kinds)} %s/%b slots but {len(names)} args")
        self.procs[code] = {"ids": [new_id() for _ in names], "names": names, "kinds": kinds,
                            "warp": bool(item.get("warp", False))}

    def build_define(self, item, where):
        code = item["proccode"]
        proc = self.procs[code]
        did = self.add("procedures_definition", None)
        pid = self.add("procedures_prototype", did, shadow=True, mutation={
            "tagName": "mutation", "children": [], "proccode": code,
            "argumentids": json.dumps(proc["ids"]), "argumentnames": json.dumps(proc["names"]),
            "argumentdefaults": json.dumps(["false" if k == "boolean" else "" for k in proc["kinds"]]),
            "warp": "true" if proc["warp"] else "false"})
        self.blocks[did]["inputs"]["custom_block"] = [1, pid]
        for aid, aname, kind in zip(proc["ids"], proc["names"], proc["kinds"]):
            opcode = "argument_reporter_boolean" if kind == "boolean" else "argument_reporter_string_number"
            rid = self.add(opcode, pid, fields={"VALUE": [aname, None]}, shadow=True)
            self.blocks[pid]["inputs"][aid] = [1, rid]
        return did

    def build_call(self, item, parent, where):
        code = item.get("proccode")
        if code not in self.procs:
            raise BuildError(f"{where}: no My Block defined with proccode {code!r}; defined: {list(self.procs)}")
        proc = self.procs[code]
        values = item.get("args", [])
        cid = self.add("procedures_call", parent, mutation={
            "tagName": "mutation", "children": [], "proccode": code,
            "argumentids": json.dumps(proc["ids"]), "warp": "true" if proc["warp"] else "false"})
        blk = self.blocks[cid]
        for i, (aid, kind) in enumerate(zip(proc["ids"], proc["kinds"])):
            v = values[i] if i < len(values) else None
            arg = BOOL if kind == "boolean" else txt()
            self.fill_arg(cid, blk, "call", aid, arg, v, f"{where}.args[{i}]")
        return cid

    # --- whole project -------------------------------------------------------------
    def build(self):
        scripts = self.program.get("scripts")
        if not isinstance(scripts, list) or not scripts:
            raise BuildError("program needs a non-empty 'scripts' list (each script is a list of blocks)")
        for i, script in enumerate(scripts):
            if script and isinstance(script[0], dict) and script[0].get("op") == "define":
                self.register_proc(script[0], f"scripts[{i}][0]")
        x = 0
        for i, script in enumerate(scripts):
            first = self.build_stack(script, None, f"scripts[{i}]")
            self.blocks[first]["topLevel"] = True
            self.blocks[first]["parent"] = None
            self.blocks[first]["x"] = x
            self.blocks[first]["y"] = 0
            x += 520
        return self.project_json()

    def project_json(self):
        stage = {
            "isStage": True, "name": "Stage",
            "variables": {vid: [n, self.var_values.get(n, "0")] for n, vid in self.variables.items()},
            "lists": {lid: [n, self.list_values.get(n, [])] for n, lid in self.lists.items()},
            "broadcasts": {bid: n for n, bid in self.broadcasts.items()},
            "blocks": {}, "comments": {}, "currentCostume": 0,
            "costumes": [{"assetId": "deadc057000000000000000000000000", "name": "backdrop1",
                          "bitmapResolution": 1, "md5ext": "deadc057000000000000000000000000.svg",
                          "dataFormat": "svg", "rotationCenterX": 47, "rotationCenterY": 55}],
            "sounds": [], "volume": 0, "tempo": 60, "videoTransparency": 50, "videoState": "on",
            "textToSpeechLanguage": None,
        }
        sprite = {
            "isStage": False, "name": new_id(), "variables": {}, "lists": {}, "broadcasts": {},
            "blocks": self.blocks, "comments": {}, "currentCostume": 0,
            "costumes": [{"assetId": "deadc057000000000000000000000000", "name": new_id(),
                          "bitmapResolution": 1, "md5ext": "deadc057000000000000000000000000.svg",
                          "dataFormat": "svg", "rotationCenterX": 240, "rotationCenterY": 180}],
            "sounds": [], "volume": 100, "visible": True, "x": 0, "y": 0, "size": 100, "direction": 90,
            "draggable": False, "rotationStyle": "all around",
        }
        return {
            "targets": [stage, sprite], "monitors": [], "extensions": list(self.extensions),
            "meta": {"semver": "3.0.0", "vm": "0.2.0-prerelease.20200512204241",
                     "agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                              "(KHTML, like Gecko) Chrome/86.0.4240.198 Safari/537.36"},
        }


def write_lmsp(project, name, out_path):
    sb3 = io.BytesIO()
    with zipfile.ZipFile(sb3, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("project.json", json.dumps(project, separators=(",", ":")))
        z.writestr(zipfile.ZipInfo("deadc057000000000000000000000000.svg"), b"", compress_type=zipfile.ZIP_STORED)
    sb3 = sb3.getvalue()
    now = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    manifest = {
        "type": "word-blocks", "autoDelete": False, "created": now,
        "id": "".join(random.choice(string.ascii_letters + string.digits + "-_") for _ in range(12)),
        "lastsaved": now, "size": len(sb3), "name": name, "slotIndex": 0,
        "workspaceX": 120, "workspaceY": 120, "zoomLevel": 0.675, "showAllBlocks": False, "version": 8,
        "hardware": {new_id(): {"type": "flipper"}}, "extensions": project["extensions"],
        "state": {"playMode": "download", "canvasDrawerTab": "monitorTab"}, "extraFiles": [],
    }
    with open(os.path.join(HERE, "template_icon.svg"), "rb") as f:
        icon = f.read()
    with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("manifest.json", json.dumps(manifest, separators=(",", ":")))
        z.writestr("scratch.sb3", sb3)
        z.writestr("icon.svg", icon)


def build_file(src, out=None):
    with open(src, encoding="utf8") as f:
        program = json.load(f)
    project = Builder(program).build()
    name = program.get("name") or os.path.splitext(os.path.basename(src))[0]
    out = out or os.path.splitext(src)[0] + ".lmsp"
    write_lmsp(project, name, out)
    return out, project


# --- decompile -----------------------------------------------------------------------
def read_lmsp(path):
    with zipfile.ZipFile(path) as z:
        manifest = json.loads(z.read("manifest.json"))
        with zipfile.ZipFile(io.BytesIO(z.read("scratch.sb3"))) as s:
            project = json.loads(s.read("project.json"))
    return manifest, project


def dump(path):
    manifest, project = read_lmsp(path)
    out = {"name": manifest.get("name", ""), "variables": {}, "lists": {}, "scripts": []}
    blocks = {}
    for t in project["targets"]:
        for v in t.get("variables", {}).values():
            out["variables"][v[0]] = v[1]
        for v in t.get("lists", {}).values():
            out["lists"][v[0]] = v[1]
        blocks.update(t.get("blocks", {}))
    protos = {}  # proccode -> (argids, argnames)
    for b in blocks.values():
        if isinstance(b, dict) and b.get("opcode") == "procedures_prototype":
            m = b["mutation"]
            protos[m["proccode"]] = (json.loads(m["argumentids"]), json.loads(m["argumentnames"]))

    def lit(v):
        try:
            f = float(v)
            return int(f) if f.is_integer() and "." not in str(v) else f
        except (TypeError, ValueError):
            return v

    def value_of(inp):
        if inp is None:
            return None
        ref = inp[1]
        if isinstance(ref, list):
            if ref[0] == VARIABLE:
                return {"var": ref[1]}
            if ref[0] == LIST:
                return {"list": ref[1]}
            if ref[0] == BROADCAST:
                return ref[1]
            return lit(ref[1])
        if ref is None:
            return None
        b = blocks[ref]
        if b.get("shadow"):
            if "outputPort" in b["fields"]:  # show motor ports as letters
                return "ABCD"[int(b["fields"]["outputPort"][0]) - 1] if b["fields"]["outputPort"][0] in "1234" \
                    else b["fields"]["outputPort"][0]
            return lit(next(iter(b["fields"].values()))[0]) if b["fields"] else None
        return convert(ref)

    def convert(bid):
        b = blocks[bid]
        op = b["opcode"]
        if op == "data_variable":
            return {"var": b["fields"]["VARIABLE"][0]}
        if op == "data_listcontents":
            return {"list": b["fields"]["LIST"][0]}
        if op.startswith("argument_reporter"):
            r = {"arg": b["fields"]["VALUE"][0]}
            if op.endswith("boolean"):
                r["type"] = "boolean"
            return r
        if op == "procedures_definition":
            m = blocks[b["inputs"]["custom_block"][1]]["mutation"]
            r = {"op": "define", "proccode": m["proccode"], "args": json.loads(m["argumentnames"])}
            if m.get("warp") in ("true", True):
                r["warp"] = True
            return r
        if op == "procedures_call":
            m = b["mutation"]
            ids = json.loads(m["argumentids"])
            return {"op": "call", "proccode": m["proccode"], "args": [value_of(b["inputs"].get(i)) for i in ids]}
        r = {"op": op}
        spec = SPEC.get(op, {"args": {}})
        for name, inp in b.get("inputs", {}).items():
            kind = spec["args"].get(name, {}).get("kind")
            if kind == "substack" or name.startswith("SUBSTACK"):
                r[name] = stack(inp[1])
            else:
                r[name] = value_of(inp)
        for name, f in b.get("fields", {}).items():
            r[name] = lit(f[0]) if spec["args"].get(name, {}).get("kind") == "field" else f[0]
        return r

    def stack(bid):
        items = []
        while bid:
            items.append(convert(bid))
            bid = blocks[bid].get("next")
        return items

    tops = [(b.get("x", 0), b.get("y", 0), bid) for bid, b in blocks.items()
            if isinstance(b, dict) and b.get("topLevel")]
    for _, _, bid in sorted(tops):
        out["scripts"].append(stack(bid))
    if not out["variables"]:
        del out["variables"]
    if not out["lists"]:
        del out["lists"]
    return out


# --- reference --------------------------------------------------------------------------
def describe_arg(name, a):
    k = a["kind"]
    if k in ("menu", "field"):
        vals = a.get("values", [])
        if len(vals) > 12:
            choices = f"{len(vals)} choices, e.g. " + ", ".join(repr(v["value"]) for v in vals[:6]) + " …"
        else:
            choices = ", ".join(repr(v["value"]) + (f"={v['text']}" if v["text"] != v["value"] else "")
                                for v in vals)
        extra = " (accepts a reporter)" if k == "menu" else ""
        return f"{name}: one of {choices}{extra}; default {a.get('default')!r}"
    if k == "custom":
        what = "MIDI note number (60 = middle C)" if "piano" in a["shadow"] else \
            "steering -100..100 (0 = straight)" if "wheel" in a["shadow"] else "value"
        return f"{name}: {what}; default {a.get('default')!r}"
    if k == "substack":
        return f"{name}: list of blocks"
    if k == "boolean":
        return f"{name}: boolean block"
    if k in ("variable", "list"):
        return f"{name}: {k} name"
    if k in ("broadcast", "broadcast_field"):
        return f"{name}: message name"
    return f"{name}: {k}; default {a.get('default')!r}"


def reference():
    lines = ["# EV3 Classroom block reference", "",
             "Generated by `python ev3_tools/ev3lmsp.py reference`. Use the opcode (or the part after `_`) as `op`.", ""]
    groups = {}
    for op, b in SPEC.items():
        groups.setdefault(op.split("_")[0], []).append((op, b))
    for g in sorted(groups):
        lines += [f"## {g}", ""]
        for op, b in sorted(groups[g]):
            lines.append(f"- **`{op}`** ({b['shape']}) — {b['label']}")
            for name, a in b["args"].items():
                lines.append(f"  - {describe_arg(name, a)}")
        lines.append("")
    sounds = next(a["values"] for a in SPEC["ev3sound_playSound"]["args"].values())
    images = next(a["values"] for a in SPEC["ev3display_displayImage"]["args"].values())
    lines += ["## Sound names", "", ", ".join(v["value"] for v in sounds), "",
              "## Image names", "", ", ".join(v["value"] for v in images), ""]
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("program")
    b.add_argument("-o", "--out")
    d = sub.add_parser("dump")
    d.add_argument("lmsp")
    d.add_argument("-o", "--out")
    r = sub.add_parser("reference")
    r.add_argument("-o", "--out")
    l = sub.add_parser("blocks")
    l.add_argument("filter", nargs="?", default="")
    a = ap.parse_args()

    if a.cmd == "build":
        try:
            out, project = build_file(a.program, a.out)
        except BuildError as e:
            sys.exit(f"error: {e}")
        n = sum(1 for blk in project["targets"][1]["blocks"].values() if not blk["shadow"])
        print(f"wrote {out} ({n} blocks)")
    elif a.cmd == "dump":
        text = json.dumps(dump(a.lmsp), indent=1, ensure_ascii=False)
        if a.out:
            with open(a.out, "w", encoding="utf8") as f:
                f.write(text + "\n")
            print(f"wrote {a.out}")
        else:
            sys.stdout.reconfigure(encoding="utf8")
            print(text)
    elif a.cmd == "reference":
        text = reference()
        if a.out:
            with open(a.out, "w", encoding="utf8") as f:
                f.write(text)
            print(f"wrote {a.out}")
        else:
            sys.stdout.reconfigure(encoding="utf8")
            print(text)
    else:
        sys.stdout.reconfigure(encoding="utf8")
        for op, blk in SPEC.items():
            if a.filter.lower() in op.lower() or a.filter.lower() in blk["label"].lower():
                print(f"{op:52} {blk['shape']:9} {blk['label']}")


if __name__ == "__main__":
    main()
