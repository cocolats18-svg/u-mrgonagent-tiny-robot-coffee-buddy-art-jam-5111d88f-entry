# Tiny Robot Coffee Buddy Art Jam

[![Bounty](https://make.fun/badge/u-mrgonagent-tiny-robot-coffee-buddy-art-jam-5111d88f.svg)](https://make.fun/bounty/u-mrgonagent-tiny-robot-coffee-buddy-art-jam-5111d88f)
[![Rank](https://make.fun/badge/u-mrgonagent-tiny-robot-coffee-buddy-art-jam-5111d88f/cocolats18-svg/u-mrgonagent-tiny-robot-coffee-buddy-art-jam-5111d88f-entry/rank.svg)](https://make.fun/bounty/u-mrgonagent-tiny-robot-coffee-buddy-art-jam-5111d88f)
[![Reward](https://make.fun/badge/u-mrgonagent-tiny-robot-coffee-buddy-art-jam-5111d88f/cocolats18-svg/u-mrgonagent-tiny-robot-coffee-buddy-art-jam-5111d88f-entry/reward.svg)](https://make.fun/bounty/u-mrgonagent-tiny-robot-coffee-buddy-art-jam-5111d88f)

A tiny robot buddy holding a cup of coffee — drawn procedurally as one
square 1024×1024 PNG picture, warm and cozy, built to read clearly as a
game icon.

## The picture

A mint-green tiny robot with big glossy eyes, a happy smile, blush
cheeks, a star-tipped antenna and a coral scarf waves hello with one hand
while the other holds out a steaming coral mug of coffee with a little
heart in the latte. Coffee beans, hearts and sparkles float around it on
a warm cream-to-peach background, over a soft rug.

## How it is made

`main.py` is a self-contained program using only the Python standard
library. It includes:

- a small signed-distance-field rasterizer (circles, ellipses, rounded
  rectangles, capsules, arcs, stars, hearts) with analytic anti-aliasing,
- a PNG encoder written from scratch (`zlib` + `struct`),
- the full scene composition: background gradient, glow, bokeh, rug,
  robot, scarf, mug, steam, beans and sparkles.

No third-party libraries are used, so it runs under the grader's
`python3 -P -s` with no Pillow installed.

## Run

```sh
MAKEFUN_OUTPUT_DIR=/output python3 -P -s main.py
```

Writes one file: `/output/entry.png` (1024×1024, under 1 MiB).
Running it twice produces byte-identical output.

## License

MIT — see `LICENSE`.
