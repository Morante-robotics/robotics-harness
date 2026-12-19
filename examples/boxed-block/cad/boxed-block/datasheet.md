# boxed-block datasheet

## 0. Where it stands

Full check PASS (`verify-result.txt`); round r00 packed without a judge (no reference). Decided, not planned yet: none.

## Numbers

All in `build.py`: `BLOCK_W`, `POCKET_W` (= `BLOCK_W + 2 × fits.WINDOW.side`), `LEDGE_Z`, `CAP_*`, `SCREW_X`, `SCREW_L`.

## Commands (from the project root)

```bash
(cd cad/boxed-block && uv run python build.py)
uv run rh verify cad/boxed-block/verify.py --smoke
uv run rh verify cad/boxed-block/verify.py --out cad/boxed-block/verify-result.txt --render cad/boxed-block/images/verify
uv run rh rounds validate cad/boxed-block
```
