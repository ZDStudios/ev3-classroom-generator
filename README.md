# EV3 Classroom Generator

Generate LEGO MINDSTORMS **EV3 Classroom** projects (`.lmsp`) from a simple JSON description. It's built so Claude Code (or you) can write a robot program as text, and you open the result in EV3 Classroom with File → Open.

## Requirements

- Python 3.9+. It uses only the standard library.
- EV3 Classroom 1.5.x to open the generated files.

## Usage

```bash
python ev3_tools/ev3lmsp.py build examples/feature_test.json      # JSON -> .lmsp
python ev3_tools/ev3lmsp.py dump  "My Project.lmsp" -o my.json    # .lmsp -> JSON, to edit an existing project
python ev3_tools/ev3lmsp.py blocks motor                          # search the block list
python ev3_tools/ev3lmsp.py reference -o ev3_tools/BLOCKS.md      # regenerate the block reference
```

A minimal program:

```json
{
  "name": "Square",
  "scripts": [[
    {"op": "whenProgramStarts"},
    {"op": "repeat", "TIMES": 4, "SUBSTACK": [
      {"op": "move", "DIRECTION": "forward", "VALUE": 2, "UNIT": "rotations"},
      {"op": "steer", "STEERING": 100, "VALUE": 0.5, "UNIT": "rotations"}
    ]}
  ]]
}
```

The full format is in [CLAUDE.md](CLAUDE.md), and every block with its arguments and allowed values is in [ev3_tools/BLOCKS.md](ev3_tools/BLOCKS.md).

## What's supported

- All 80 EV3 blocks: motors, movement, display, sound, sensors and events.
- Control blocks, operators, variables, lists, broadcasts and My Blocks.
- Dropdowns accept friendly values, such as port `"A"`, color `"red"` or `"pressed"`.
- Input is validated, and errors say what to fix.

## How it works

An `.lmsp` file is a zip containing `manifest.json`, `icon.svg` and `scratch.sb3`. The `scratch.sb3` file is itself a zip holding a Scratch-3 `project.json`. The block catalogue (`ev3_tools/ev3_blocks.json`) was extracted from the installed EV3 Classroom app with `ev3_tools/extract_spec.py`. If the app is updated, re-run that script.

Not affiliated with or endorsed by the LEGO Group. LEGO and MINDSTORMS are trademarks of the LEGO Group.
