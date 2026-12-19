# Print plates

Slicer projects (.3mf), ready to print with the settings in `../harness.toml` (`[printer]`, `[slicer]`). Open one,
check it and send it.

A plate is `print/<group>/<name>.3mf` and its picture `print/<group>/images/<name>.png`, one plate per colour. A plate
is committed once, for the version that is printed. Every part is its own object. Made by the harness's
`print-plater` agent (`uv run rh plate`, `uv run rh print-report`).

| Plate | Parts (orientation `@rx,ry,rz`) | Time | Filament | Support |
|---|---|---|---|---|
