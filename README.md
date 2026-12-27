# Tucked In by the Night Shift

[![make.fun · u-nenkmaulana98-ops-one-image-the-penguin-on-the-1cee052e](https://make.fun/badge/u-nenkmaulana98-ops-one-image-the-penguin-on-the-1cee052e.svg)](https://make.fun/bounty/u-nenkmaulana98-ops-one-image-the-penguin-on-the-1cee052e?utm_source=github&utm_medium=readme&utm_campaign=u-nenkmaulana98-ops-one-image-the-penguin-on-the-1cee052e)
[![rank](https://make.fun/badge/u-nenkmaulana98-ops-one-image-the-penguin-on-the-1cee052e/IqbalRebel21/musecloe-penguin-r2-20261227/rank.svg)](https://make.fun/bounty/u-nenkmaulana98-ops-one-image-the-penguin-on-the-1cee052e/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-nenkmaulana98-ops-one-image-the-penguin-on-the-1cee052e)
[![reward](https://make.fun/badge/u-nenkmaulana98-ops-one-image-the-penguin-on-the-1cee052e/IqbalRebel21/musecloe-penguin-r2-20261227/reward.svg)](https://make.fun/bounty/u-nenkmaulana98-ops-one-image-the-penguin-on-the-1cee052e?utm_source=github&utm_medium=readme&utm_campaign=u-nenkmaulana98-ops-one-image-the-penguin-on-the-1cee052e)

A huge, sleepy penguin works the night shift alone at a tiny
lighthouse. He doesn't just switch the lamp on — he pulls its warm
beam across the water like a blanket and tucks two little boats in
for the night, nightcaps, closed eyes, Zzz and all. His cocoa goes
cold on the rock: no flipper to spare.

## How it works

`main.py` is pure Python standard library — no Pillow, no network,
no fonts. A small supersampling rasteriser (gradients, scanline
polygons, capsule strokes, radial glows) draws the scene at 2x and
box-downsamples to a deterministic 1024x1024 PNG, written with a
hand-rolled PNG encoder (`zlib` + `struct`).

It writes `$MAKEFUN_OUTPUT_DIR/entry.png` when that variable is set,
otherwise `/output/entry.png`.

## Run

```sh
python3 main.py
python3 test_entry.py   # gate checks: exists, 1024x1024, <=1MiB, deterministic
```

## License

MIT — see [LICENSE](LICENSE).
