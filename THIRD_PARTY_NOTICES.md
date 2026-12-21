# Third-party notices

## 3dcodeverse (Apache-2.0)

The design rounds (request, plan, gates, blind judge, score with caps, refine rounds; `src/robotics_harness/cad/rounds.py`,
`src/robotics_harness/cad/rubrics/looks.json`) and the looks judge (`agents/looks-judge.md`) are adapted from the
harness of [3dcodeverse](https://github.com/gaoypeng/3dcodeverse/tree/main/harness), licensed under the Apache License,
Version 2.0 (<https://www.apache.org/licenses/LICENSE-2.0>). Changes: rewritten for build123d designs, mechanical gates
(`rh verify`), product-only questions and exceptions recorded with the owner's reason.

## The live viewer's engines (downloaded, not shipped)

`rh viewer` downloads into the user's cache, each file checked by its sha256, and copies into the page it writes:
[three.js](https://github.com/mrdoob/three.js) r147 (`three.min.js`, `OrbitControls`, `RoomEnvironment`,
`BufferGeometryUtils`; MIT License) and [MuJoCo](https://github.com/google-deepmind/mujoco)'s WebAssembly build,
npm `@mujoco/mujoco` 3.10.0 (Apache License 2.0). Neither is part of this repository or its wheel.

## text-to-cad (MIT)

General FDM printing rules in `docs/method/cad-rules.md` §3.6 are taken from the printing reference of
[text-to-cad](https://github.com/earthtojake/text-to-cad), MIT License, where this harness had no measured rule.
