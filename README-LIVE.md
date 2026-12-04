# ASCII Clownfish — LIVE

The clownfish, live. Not a video. The fish is a free entity in a live room:
it steers itself, wanders, visits the anemone and rests among the arms,
chooses whether to hunt a morsel when one appears — it can ignore it and keep
swimming — and turns back at the room's edge. Nothing is precomputed, nothing
loops, every run is a different swim.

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

## The vision (v1.2.0)

The fish sees now, out of its own eyes. A first-person view from its eye
position in the room, looking along its heading and pitch — the anemone arms
looming large when it is close, the gold morsel dead center when it is
hunting it. It sees through the Vision Rune (NCO_VISION_RUNE_VR001, #11 in
the 21 immutables): the view's features form a canonical token in the rune's
own shape, and the image is hashed (SHA-256) and bound to that token, so the
image is exactly what the fish saw, hash-checked. See `VISION-RUNE.md` and
`vision_rune_spec.json`. The HUD shows a vision line under the memory line:
what the fish is looking at, how far away, and the rune's 7 cogs.

```sh
python3 live_clownfish.py vision 12.0 eye.png --seed 1
```

Renders the eye view at 12 seconds to `eye.png`, with the rune record next
to it as `eye.json` (token, image hash, decode check).

## The choice (v1.3.0)

The fish chooses now. Nothing is forced. When it sees a morsel in its eye
view, it chooses whether to hunt it — weighted by what it sees and remembers
(dead center, food was good in that spot before, its past hunts paid off)
but never forced. When it is near the anemone, it chooses whether to rest
there — more likely at its favourite rest spot, more likely if it has not
rested for a while — but it can pass it by. It can change its mind: food
appears on its way to the anemone and it may go for it instead; the morsel
leaves its view while it hunts and it may give up. Every choice is recorded
in `fish-life.jsonl` as a memory, so its choices shape its future choices,
and the choice stats carry over when you close it and open it tomorrow. The
HUD shows the choice as a third line, under the memory and vision lines, in
warm amber: what it chose, and why.

In a 10-minute run it saw food 14 times, hunted 10, ignored 4; rested 11
times, passed the anemone by 8. A fish that hunts every time it sees food is
not choosing — it is still forced. This one is not.

```sh
python3 choice_check.py 600 1
```

Runs the sim for 10 minutes and prints the choice distribution (how many
times it hunted vs ignored, rested vs passed by) plus the memory round-trip
(save then restart — memories, age, favourite rest and choice stats carry
over).

## The fins (v1.3.1)

The fins were rendering as dark, dense, flat shapes — solid blocks, not
ASCII art — while the body was clean orange and white ASCII with a gradient.
The cause was in `fish()` in `live_clownfish.py`: the fins were flagged as
`ray`, so `grid()` drew them with thin line glyphs (`|`, `-`, `/`, `\`)
instead of the shading ramp the body uses. A line glyph covers about half
as much of its cell as a shading letter (the `-` glyph only 4.7%), so the
fins looked about twice as dim as the body at the same ink colour, with no
gradient at all. The fix is one flag: the fins are no longer marked `ray`,
so they take the same shading letters as the body, chosen by their own
brightness. Same shape, same colours — only the letters changed. The main
GIF and the choice GIF were re-rendered from the fixed code. Also fixed: the
vision fallback line used an em dash the glyph atlas does not have (it
would have crashed the renderer); it is a plain hyphen now.

## Files

- `live_clownfish.py` — the live simulation (fish + anemone + room + renderer)
- `fish_vision.py` — the fish's vision: its eye view + the Vision Rune formula
- `vision_rune_spec.json` — the Vision Rune's formula/spec (NCO_VISION_RUNE_VR001)
- `VISION-RUNE.md` — how the fish sees, and the Vision Rune, in plain language
- `live-clownfish.gif` — the live fish swimming free (its main view)
- `live-clownfish-eye.gif` — what the fish sees as it hunts (its eye view)
- `live-clownfish-choice.gif` — the fish choosing: ignoring a morsel, resting at its favourite spot, then hunting (its main view)
- `choice_check.py` — the choice distribution check (long run + memory round-trip)
- `choice_moments.py` — find the choice moments in a long run (ignores, passes, give-ups)
- `render_choice_gif.py` — render the choice GIF (finds a window with an ignore + a hunt)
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
