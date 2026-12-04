# ASCII Clownfish — LIVE

The clownfish, live. Not a video. The fish is a free entity in a live room:
it steers itself, wanders, visits the anemone and rests among the arms, hunts
a morsel when one appears, and turns back at the room's edge. Nothing is
precomputed, nothing loops, every run is a different swim.

Based on ASCII Lab's clownfish.py (the fish and anemone geometry and the
renderer are theirs); the swimmer is replaced by a live one, and the room
follows ARC-Room entity logic.

## Run it

```sh
sh run-live.sh
```

That opens the live reef fullscreen in your terminal. Make the terminal
fullscreen first (green button, or View > Enter Full Screen) for the full
background effect. It needs a true-color terminal at least 91 columns by
73 rows. Press Ctrl+C to stop.

Every run is a different swim. To repeat one, run
`python3 live_clownfish.py live --seed 1` (any number works as the seed).

## The memory (v1.1.0)

The fish remembers. Every time it eats, rests somewhere, or changes what it
is doing, that is a memory, saved in `fish-life.jsonl` next to the program —
one record per line, about 60 bytes each, kept forever, nothing ever deleted.
It uses its memories: it checks the spots where food appeared before first,
and it rests at its favourite spot (the place it has rested at most). When
you close it and open it tomorrow, it is the same fish, just older. The top
of the screen shows how many memories it has, how old it is, and where its
favourite rest spot is.

## Files

- `live_clownfish.py` — the live simulation (fish + anemone + room + renderer)
- `terminal_player.py` — the ANSI true-color terminal player
- `tail_sway.py` — the original body-wave example, unchanged
- `run-live.sh` — launcher (installs numpy + Pillow on first run if needed)
- `fish-life.jsonl` — the fish's life (created on first run; its memories, kept forever)
- `verify/` — headless proof the fish moves freely (positions, frames, room JSON)

## Check that it is really free

```sh
python3 live_clownfish.py verify --seconds 70 --seed 1 --out verify/seed1
python3 live_clownfish.py verify --seconds 70 --seed 2 --out verify/seed2
```

`verify` runs the sim headless, samples where the fish is every half second,
renders frames, and writes `report.json` with the checks: where the fish is
22 seconds apart (it must not repeat), how much its heading changes, whether
it stays in the room, whether it visits the anemone, and how many morsels it
ate. Two different seeds must give two different swims.

## The room (ARC-Room shape)

The room holds entities — fish, anemone, rocks, corals, morsel — each with an
id, name, position, rotation, scale, tags, bounds and visible, plus a receipt
log of what happened (mode changes, morsel spawns and eats). `verify` writes
a room snapshot (`room_30.json` etc.) in that shape, and the live sim keeps
one in memory (`SIM.room.export()`).

## One frame

```sh
python3 live_clownfish.py png 30.0 frame.png --seed 1
```

Runs the live sim to 30 seconds, then renders that moment to a PNG.
