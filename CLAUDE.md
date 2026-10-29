# EV3 Classroom projects

This folder builds LEGO MINDSTORMS **EV3 Classroom** (word-blocks, v1.5.x) projects. To make a robot program, write a JSON program and compile it to a `.lmsp` file, which the user opens with File → Open in EV3 Classroom.

```
python ev3_tools/ev3lmsp.py build programs/my_robot.json        # -> programs/my_robot.lmsp
python ev3_tools/ev3lmsp.py dump  "path/to/Project.lmsp"        # existing project -> JSON (edit, then build)
python ev3_tools/ev3lmsp.py blocks gyro                          # search blocks
```

**Before writing a program, read `ev3_tools/BLOCKS.md`.** It lists every block, its arguments, and the legal dropdown values. The build checks everything and gives a specific error (bad block name, bad argument, bad dropdown choice). Fix the error and run the build again.

## Program format

```json
{
  "name": "Square Drive",                 // shown as the project name in EV3 Classroom
  "variables": {"laps": 0},               // optional; variables used elsewhere are created automatically
  "lists": {"log": []},                   // optional
  "scripts": [                            // each script = one stack of blocks
    [
      {"op": "whenProgramStarts"},
      {"op": "setMovementPair", "LEFT_PORT": "B", "RIGHT_PORT": "C"},
      {"op": "repeat", "TIMES": 4, "SUBSTACK": [
        {"op": "move", "DIRECTION": "forward", "VALUE": 2, "UNIT": "rotations"},
        {"op": "steer", "STEERING": 100, "VALUE": 0.5, "UNIT": "rotations"}
      ]}
    ]
  ]
}
```

- **`op`**: either the full opcode (`ev3motor_motorTurnFor`) or the part after the underscore (`motorTurnFor`, `repeat`, `if_else`, `gt`).
- **Arguments** use the UPPERCASE names from BLOCKS.md. If you leave one out, it gets the block's default value.
- **Dropdowns** take either the stored value or the visible text: motor port `"A"` or `"1"`, color `"red"` or `"5"`, `"pressed"`, `"degrees"`, `"red pulse"`, and so on.
  - Motor ports A–D are stored as `"1"`–`"4"`.
  - Sensor ports are `1`–`4`.
- **Reporters/booleans** go in an argument as a nested block: `"CONDITION": {"op": "isEV3TouchSensorPressed", "PORT": 1}`. Number, text and port inputs also accept a reporter.
- **C-blocks** take lists of blocks: `SUBSTACK` for `repeat`, `forever`, `if` and `repeat_until`, plus `SUBSTACK2` for the else branch of `if_else`. A `forever` block has to be the last block in its stack.
- **Variables**:
  - read a variable with `{"var": "laps"}`
  - set it with `{"op": "setvariableto", "VARIABLE": "laps", "VALUE": 0}`
  - change it with `changevariableby`
  - read a whole list with `{"list": "log"}`
- **Broadcasts**: `{"op": "broadcast", "BROADCAST_INPUT": "go"}` sends a message, and a script starting with `{"op": "whenbroadcastreceived", "BROADCAST_OPTION": "go"}` receives it.
- **My Blocks**: the script that defines the block starts with `{"op": "define", "proccode": "turn %s degrees", "args": ["deg"]}`.
  - Inside the definition, read an argument with `{"arg": "deg"}`.
  - Call the block with `{"op": "call", "proccode": "turn %s degrees", "args": [90]}`.
  - `%s` marks a number/text argument and `%b` a boolean one (use `{"arg": "x", "type": "boolean"}`).
- **Hat blocks** (`whenProgramStarts`, the `when...` sensor events, `whenTimer`, `whenCondition`, `whenbroadcastreceived`) must come first in their script.

## Hardware conventions (EV3 defaults)

- Drive motors are B (left) and C (right). Set them with `setMovementPair`.
- Medium motor is on A or D.
- Default sensor ports: touch on 1, gyro on 2, color on 3, ultrasonic/infrared on 4.
- `steer` / `startSteer` take STEERING from -100 to 100 (0 = straight, ±100 = spin in place).
- `beep` / `beepForTime` take NOTE as a MIDI number (60 = middle C).

## Workflow

1. Put programs in `programs/` (one `.json` per project) and build each one to `.lmsp` next to its JSON.
2. To change a project the user exported, `dump` it to JSON, edit the JSON, and `build` it again.
3. Example covering most features: `examples/feature_test.json`.

## Files

- `ev3_tools/ev3lmsp.py`: builder, decompiler and reference generator. Core Scratch blocks (control/operators/variables) are defined in its `CORE` table.
- `ev3_tools/ev3_blocks.json`: EV3 block catalogue, extracted from the installed app.
- `ev3_tools/extract_spec.py`: run this to regenerate `ev3_blocks.json` after an EV3 Classroom update. Then run `ev3lmsp.py reference -o ev3_tools/BLOCKS.md`.
- `.lmsp` format: a zip of `manifest.json`, `icon.svg` and `scratch.sb3`. `scratch.sb3` is itself a zip holding a Scratch-3 `project.json`.
