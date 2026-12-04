# ASCII Clownfish Live

A live ASCII clownfish. Not a video. The fish swims on its own in a room, it
never repeats, and every time you run it is a different swim.

## Watch it swim

The live fish, swimming free. This is a slice of the live simulation — every
run is different, the fish never repeats.

![Live ASCII clownfish swimming free](live-clownfish.gif)

## What the fish sees

The fish sees now, out of its own eyes. This is a slice of its eye view as
it hunts — the gold morsel dead center, then the fish turning and the anemone
arms looming large.

![What the fish sees, from its own eyes](live-clownfish-eye.gif)

The view is rendered from the fish's eye position, looking along its heading
and pitch, and it is bound to the Vision Rune's formula: the view's features
form a canonical token, and the image is hash-checked, so the image you see
is exactly what the fish saw. See `VISION-RUNE.md`.

## Run it (Mac)

1. Get it. Open Terminal and run:

```sh
git clone https://github.com/GareBear99/ascii-clownfish-live.git
cd ascii-clownfish-live
```

No git? Download the zip from
https://github.com/GareBear99/ascii-clownfish-live instead, unzip it, and
open Terminal in that folder.

2. Start the fish:

```sh
sh run-live.sh
```

The first time, it installs two things it needs (numpy and Pillow). That is
one time only, then the fish starts.

3. Make the Terminal fullscreen for the full background effect: click the
green button at the top left of the Terminal window, or View > Enter Full
Screen. The fish needs a big window to show every letter (at least 91
columns by 73 rows).

4. Press **Ctrl+C** to stop it. Your Terminal goes back to normal.

That is all. There is nothing else to set up.

## Run it (other computers)

The same commands work on Linux. You need Python 3, and numpy + Pillow
(the launcher installs them on first run if they are missing). It needs a
true-color terminal at least 91 columns by 73 rows.

## What it is

The fish is a free entity in a live room. It steers itself, wanders, visits
the anemone and rests among the arms, hunts a morsel when one appears, and
turns back at the room's edge. The anemone is a separate entity, and its arms
bend and light up when the fish brushes past them. The room holds the
entities, updates them every frame, and draws the room. That is the live
environment.

This is not the fixed 22-second loop. There is no loop. The fish is alive in
the room.

To repeat one swim, run `python3 live_clownfish.py live --seed 1` (any number
works as the seed). Without a seed, every run is a different swim.

## v1.2.0 — the fish sees

The fish sees now, out of its own eyes. A first-person view from its eye
position in the room, looking along its heading and pitch: the anemone arms
looming large when it is close to them, the gold morsel dead center when it
is hunting it, the rocks and corals and sand as it swims past.

It sees through the **Vision Rune** (NCO_VISION_RUNE_VR001, #11 in the 21
immutables). The rune is a mathematical formula — a finite identity drawn as
a symbol, token `VR1|ORI=N|CENTER=1|COGS=1011001|CHORDS=03,26|EYE=56|CHK=PASS`.
This is the picture bound to it — the picture that describes how we gave
the fish vision:

![The Vision Rune, IMG-VISION-001](assets/IMG-VISION-001.png)

The fish's view is put through that same formula: the view's features
(heading, center, the 7 sectors, the sector pairs, where it is looking)
form a canonical token for the view, and the image the fish sees is hashed
(SHA-256) and bound to that token — so the image is exactly what the fish
saw, hash-checked, not a random picture. See `VISION-RUNE.md` and
`vision_rune_spec.json` (the formula and the picture are stored in the repo;
the whole 6 MB NCO package is not copied here).

The HUD shows a vision line under the memory line: what the fish is looking
at, how far away it is, and the rune's 7 cogs for this view — for example
`sees morsel 0.8m | cogs 0011110`.

To render what the fish sees at a time:

```sh
python3 live_clownfish.py vision 12.0 eye.png --seed 1
```

That saves the eye view to `eye.png` and the rune record next to it as
`eye.json` (token, image hash, decode check).

## v1.1.0 — the fish remembers

The fish has a memory now. Every time it eats, rests somewhere, or changes
what it is doing, that is a memory, and it is saved in `fish-life.jsonl` next
to the program. One record per line, about 60 bytes each, kept forever —
nothing is ever deleted. A fish running all day and night makes about 323 MB
of memories a year.

It does not just store them. It uses them:

- When it goes looking for food, it checks the spots where food appeared
  before first, instead of wandering at random.
- It has a favourite rest spot — the place it has rested at most — and it goes
  back there to rest.

And it lives on. When you close it and open it tomorrow, it is the same fish,
just older, with yesterday still in it. The top of the screen shows what it
remembers: how many memories it has, how old it is in total, and where its
favourite rest spot is.

On a first run there are no memories yet, so it behaves exactly as v1.0.0
did. The memory grows from there.

No talking, no full AI brain, no other fish. It is still the little rule
brain, just with a memory that never gets wiped. The brain that learns and
talks comes later.

## Check that it is really free

```sh
python3 live_clownfish.py verify --seconds 70 --seed 1 --out verify/seed1
python3 live_clownfish.py verify --seconds 70 --seed 2 --out verify/seed2
```

`verify` runs the sim headlessly, samples where the fish is every half
second, renders frames, and writes `report.json` with the checks: where the
fish is 22 seconds apart (it must not repeat), how much its heading changes,
whether it stays in the room, whether it visits the anemone, and how many
morsels it ate. Two different seeds must give two different swims.

## Files

- `live_clownfish.py` — the live simulation (fish + anemone + room + renderer)
- `fish_vision.py` — the fish's vision: its eye view + the Vision Rune formula
- `vision_rune_spec.json` — the Vision Rune's formula/spec (NCO_VISION_RUNE_VR001)
- `assets/IMG-VISION-001.png` — the picture bound to the rune, the picture that describes how we gave the fish vision
- `VISION-RUNE.md` — how the fish sees, and the Vision Rune, in plain language
- `live-clownfish-eye.gif` — what the fish sees as it hunts (its eye view)
- `terminal_player.py` — the ANSI true-color terminal player
- `tail_sway.py` — the original body-wave example, unchanged
- `run-live.sh` — launcher (installs numpy + Pillow on first run if needed)
- `README-LIVE.md` — the short technical notes
- `SETUP-LIVE.md` — the plain-language Mac setup
- `verify/` — headless proof the fish moves freely (positions, frames, room JSON)

## One frame

```sh
python3 live_clownfish.py png 30.0 frame.png --seed 1
```

Runs the live sim to 30 seconds, then renders that moment to a PNG.

## The room

The live environment follows ARC-Room logic: the room holds entities, each
with an id, name, position, rotation, scale, tags, and bounds, and it exports
that state as AI-readable JSON. The fish and the anemone are separate entities
in the room. The room updates every entity each frame and draws the room.

- ARC-Room: https://github.com/GareBear99/ARC-Room

## Credit — the original

The clownfish itself comes from **ASCII Lab** by **sapozhkov**. Every letter
of the original is placed by Python, the tail pushes the fish through the
water, and the anemone parts to let it in.

This is sapozhkov's original ASCII Lab clownfish — **not ours**. It is the
preview from the original repo, shown here so you can see where ours came
from:

![sapozhkov's original ASCII Lab clownfish](https://sapozhkov.github.io/ascii-lab-public/01-clownfish/preview.webp)

- Original repo: https://github.com/sapozhkov/ascii-lab-public
- Original clownfish: https://sapozhkov.github.io/ascii-lab-public/01-clownfish/
- On Instagram: [@ascii.lab](https://www.instagram.com/ascii.lab) — "Living
  things made of letters. Every frame is drawn by code."

This repo takes that clownfish and rebuilds it as a live entity. The fish is
no longer on a fixed path — it is a free-moving entity in an ARC room,
simulated in real time. The original ASCII Lab code is the reference and the
starting point; the live entity, the room, and the free movement are built on
top of it.

Thank you to sapozhkov for making the original and sharing the code.

## Status

v1.2.0 — the fish sees (first-person eye view + the Vision Rune).
v1.1.0 — the fish remembers (memory + a life that carries over).
v1.0.0 — the working original live fish. The video version (the fixed
22-second loop as a Mac background) is separate.
