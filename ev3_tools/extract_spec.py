"""Extract the EV3 Classroom block catalogue from the installed app.

Reads the EV3 Classroom executable (which embeds the app's JavaScript) and
writes ev3_blocks.json: every EV3 block's opcode, shape, English label,
arguments, and the legal values of each dropdown.

Only needed again if EV3 Classroom is updated. Usage:
    python extract_spec.py [path-to-EV3-Classroom.exe]
"""
import glob
import json
import mmap
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def find_exe():
    pats = [
        r"C:\Program Files\WindowsApps\LEGOEducation.EV3Classroom*\EV3 Classroom*.exe",
        r"C:\Program Files\EV3 Classroom\EV3 Classroom*.exe",
    ]
    for p in pats:
        hits = sorted(glob.glob(p))
        if hits:
            return hits[-1]
    sys.exit("Could not find EV3 Classroom; pass the .exe path as an argument.")


def match_brace(s, i):
    """s[i] is an opening bracket; return index just past its partner."""
    pairs = {"{": "}", "[": "]", "(": ")"}
    stack, q = [], None
    j = i
    while j < len(s):
        c = s[j]
        if q:
            if c == "\\":
                j += 1
            elif c == q:
                q = None
        elif c in "\"'`":
            q = c
        elif c in pairs:
            stack.append(pairs[c])
        elif stack and c == stack[-1]:
            stack.pop()
            if not stack:
                return j + 1
        j += 1
    raise ValueError("unbalanced")


def split_top(s, sep=","):
    out, depth, q, cur = [], 0, None, ""
    i = 0
    while i < len(s):
        c = s[i]
        if q:
            cur += c
            if c == "\\":
                cur += s[i + 1]
                i += 1
            elif c == q:
                q = None
        elif c in "\"'`":
            q = c
            cur += c
        elif c in "{[(":
            depth += 1
            cur += c
        elif c in "}])":
            depth -= 1
            cur += c
        elif c == sep and depth == 0:
            out.append(cur)
            cur = ""
        else:
            cur += c
        i += 1
    if cur.strip():
        out.append(cur)
    return out


def obj_pairs(body):
    """'a:1,b:{..}' -> [(key, raw value)] for one JS object body."""
    res = []
    for part in split_top(body):
        if part.startswith("..."):
            res.append(("...", part[3:]))
            continue
        k, _, v = part.partition(":")
        res.append((k.strip().strip('"'), v.strip()))
    return res


def js_str(v):
    v = v.strip()
    if v[:1] in "\"'":
        return json.loads('"' + v[1:-1].replace('\\"', '"').replace('"', '\\"') + '"')
    return None


def main():
    exe = sys.argv[1] if len(sys.argv) > 1 else find_exe()
    with open(exe, "rb") as f:
        m = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)

        def window(anchor, before, after):
            i = m.find(anchor)
            if i < 0:
                sys.exit(f"anchor not found: {anchor!r}")
            return m[max(0, i - before):i + after].decode("utf8", "replace")

        # --- enums (Color, MotorDirection, DisplayImage, Sound, ...) -------------
        enums = {}
        s = window(b'e.Clockwise="clockwise",e.Counterclockwise="counterclockwise"}(t.MotorDirection', 4000, 12000)
        for body, name in re.findall(r'function\(e\)\{(.*?)\}\(t\.(\w+)\|\|', s):
            enums[name] = dict(re.findall(r'e\.(\w+)="([^"]*)"', body))
        note = re.search(r't\.Note=\{(.*?)\}', s)
        if note:
            enums["Note"] = {k: v for k, v in re.findall(r'(\w+):([\d.]+)', note.group(1))}

        # --- EV3 Opcode enum: short name -> opcode suffix ------------------------
        s = window(b'e.motorPosition="position"', 3000, 6000)
        body = s[s.rfind("t.Opcode=void 0", 0, 3000):]
        body = body[:body.find("}(t.Opcode")]
        opcode_enum = dict(re.findall(r'e\.(\w+)="(\w+)"', body))

        # --- full opcode names (from the compiler's block tables) ----------------
        full_ops = set()
        i = m.find(b"t.blocks={ev3")
        while i != -1:
            seg = m[i:i + 4000].decode("utf8", "replace")
            seg = seg[:seg.find("}")]
            full_ops.update(re.findall(r'(ev3[a-z]+_[A-Za-z0-9]+):', seg))
            i = m.find(b"t.blocks={ev3", i + 1)

        prefixes = ["ev3control", "ev3display", "ev3events", "ev3motor", "ev3move", "ev3sensors", "ev3sound"]

        def full_opcode(short):
            suffix = opcode_enum.get(short, short)
            c = [o for o in full_ops if o.split("_", 1)[1] == suffix]
            if not c:
                c = [f"{p}_{suffix}" for p in prefixes if m.find(f'{p}_{suffix}"'.encode()) != -1]
            return c[0] if len(c) == 1 else None

        # --- shared argument definitions (xxxArgument:{...}) ----------------------
        s = window(b'outputPortArgument:{defaultValue:"1",menu:"outputPort"', 12000, 4000)
        s = s[s.rfind("function(e,t,o)", 0, 12000):]
        s = s[:s.find("t.default=")]
        arg_defs = {}
        for name, body in re.findall(r'(\w+Argument):\{(.*?)\}', s):
            arg_defs[name] = dict(obj_pairs(body))

        # --- menus ---------------------------------------------------------------
        s = window(b"ev3OutputPortMenu:e=>(", 20000, 20000)
        start = s.rfind("function(e,t,o)", 0, 20000)
        s = s[start:]
        s = s[:s.find("t.default=")]
        menus = {}
        for mm in re.finditer(r'(\w+Menu):(?:e|\(\))=>\(\{(\w+):\{items:', s):
            j = mm.end()
            k = match_brace(s, j) if s[j] == "[" else s.find(",acceptReporters", j)
            items_src = s[j:k]
            acc = s[k:k + 40]
            accept = "acceptReporters:!0" in acc
            values = []
            if "a.map(" in items_src or "r.map(" in items_src:
                enum = "Sound" if "sound" in mm.group(2).lower() else "DisplayImage"
                values = [{"value": v, "text": v} for v in enums[enum].values()]
            else:
                if "s(e)" in items_src:
                    values += [{"value": v, "text": n} for n, v in enums["Color"].items()]
                for it in re.finditer(r'\{(?:text:(.*?),)?value:([^}]*)\}|"([^"]*)"', items_src):
                    raw_text, raw_val, bare = it.groups()
                    if bare is not None:
                        values.append({"value": bare, "text": bare})
                        continue
                    val = js_str(raw_val)
                    if val is None:
                        ref = raw_val.strip().split(".")
                        val = enums.get(ref[-2], {}).get(ref[-1], raw_val)
                    t = js_str(raw_text) if raw_text and js_str(raw_text) is not None else None
                    if t is None and raw_text:
                        t = re.search(r'translate\("([^"]+)"\)', raw_text)
                        t = t.group(1) if t else raw_text
                    values.append({"value": val, "text": t or val})
            menus[mm.group(1)] = {"name": mm.group(2), "acceptReporters": accept, "values": values}

        # --- English labels ------------------------------------------------------
        labels = {}
        i = m.find(b'e.exports={"en-US":{')
        while i != -1:
            seg = m[i + len(b'e.exports={"en-US":'):i + 60000].decode("utf8", "replace")
            try:
                src = seg[:match_brace(seg, 0)]
            except ValueError:
                src = ""

            def walk(src, prefix):
                for k, v in obj_pairs(src[1:-1]):
                    if v.startswith("{"):
                        walk(v, prefix + k + ".")
                    else:
                        sv = js_str(v)
                        if sv is not None:
                            labels.setdefault(prefix + k, sv)
            if src:
                walk(src, "")
            i = m.find(b'e.exports={"en-US":{', i + 1)

        # --- block definitions -----------------------------------------------------
        lo = m.find(b"this.opcode=n.Opcode.displayClear}")
        region = m[lo - 400000:lo + 400000].decode("utf8", "replace")
        blocks = {}
        for mod in region.split("function(e,t,o){")[1:]:
            ev3_enum_vars = re.findall(r'(\w)=o\(10\)', mod)
            om = re.search(r'this\.opcode=(\w)\.Opcode\.(\w+)\}blockDefinition\(e\)\{return\{', mod)
            if not om or om.group(1) not in ev3_enum_vars:
                continue
            j = om.end() - 1
            defn = dict(obj_pairs(mod[j + 1:match_brace(mod, j) - 1]))
            short = om.group(2)
            op = full_opcode(short)
            if not op:
                print("  ! no opcode for", short)
                continue
            ext = op.split("_")[0]
            menu_vars = re.findall(r'(\w)=o\(16\)', mod)
            used_menus = re.findall(r'\b\w\.default\.(\w+Menu)\(e\)', mod[mod.find("requiredMenus"):]) if "requiredMenus" in mod else []
            text_key = re.search(r'translate\("([^"]+)"\)', defn.get("text", ""))
            text_key = text_key.group(1) if text_key else ""
            btype = defn.get("blockType", "").split(".")[-1].lower()
            args = {}
            for an, av in obj_pairs(defn.get("arguments", "{}")[1:-1]):
                if av.startswith("{"):
                    d = dict(obj_pairs(av[1:-1]))
                else:
                    d = arg_defs.get(av.split(".")[-1], {})
                arg = {}
                typ = d.get("type", "")
                dv = d.get("defaultValue")
                if dv is not None:
                    sv = js_str(dv)
                    if sv is None and re.fullmatch(r'-?\d*\.?\d+', dv):
                        sv = str(float(dv)).removesuffix(".0")
                    if sv is None:
                        ref = dv.split(".")
                        sv = enums.get(ref[-2], {}).get(ref[-1]) if len(ref) > 1 else dv
                        if sv is None and "defaultSound" in dv:
                            sv = "Hello"
                    arg["default"] = sv
                if "CustomFieldType" in typ:
                    cft = typ.split(".")[-1]
                    custom = {"Piano": "custom-piano", "RotationWheel": "rotation-wheel",
                              "SoundSelector": "sound-selector", "EV3MotorUnit": "motor-unit"}.get(cft, cft)
                    arg.update(kind="custom", shadow=f"{ext}_{custom}", field=f"field_{ext}_{custom}")
                elif "menu" in d:
                    menu_name = js_str(d["menu"])
                    menu = next((mv for mv in menus.values() if mv["name"] == menu_name and
                                 any(k for k in used_menus if menus.get(k) is mv)), None) \
                        or next((mv for mv in menus.values() if mv["name"] == menu_name), None)
                    if menu is None:
                        arg.update(kind="field", menu=menu_name, values=[])
                    elif menu["acceptReporters"]:
                        arg.update(kind="menu", shadow=f"{ext}_menu_{menu_name}", field=menu_name,
                                   values=menu["values"])
                    else:
                        arg.update(kind="field", values=menu["values"])
                elif typ.endswith("BOOLEAN"):
                    arg.update(kind="boolean")
                elif typ.endswith("NUMBER"):
                    arg.update(kind="number")
                else:
                    arg.update(kind="text")
                if f"[{an}]" in labels.get(text_key, f"[{an}]"):
                    args[an] = arg  # skip arguments the label never shows
            blocks[op] = {
                "shape": {"command": "command", "reporter": "reporter", "boolean": "boolean",
                          "hat": "hat"}.get(btype, btype),
                "label": labels.get(text_key, text_key),
                "args": args,
            }

        for b in blocks.values():
            for a in b["args"].values():
                for v in a.get("values", []):
                    v["text"] = labels.get(v["text"], v["text"])

    # Timer blocks are defined in shared code rather than the EV3 block modules.
    blocks.setdefault("ev3sensors_timer", {"shape": "reporter", "label": "timer", "args": {}})
    blocks.setdefault("ev3sensors_resetTimer", {"shape": "command", "label": "reset timer", "args": {}})

    missing = sorted(full_ops - set(blocks) - {o for o in full_ops if "_menu_" in o or "CustomIcon" in o})
    if missing:
        print("  blocks referenced by the compiler but not extracted:", missing)
    out = os.path.join(HERE, "ev3_blocks.json")
    with open(out, "w", encoding="utf8") as f:
        json.dump(dict(sorted(blocks.items())), f, indent=1, ensure_ascii=False)
    print(f"wrote {len(blocks)} EV3 blocks to {out}")


if __name__ == "__main__":
    main()
