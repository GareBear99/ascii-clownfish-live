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

## What the fish chooses

The fish chooses now. Nothing is forced. It sees a morsel in its eye view
and it may go for it — or it may ignore it and keep swimming. It is near the
anemone and it may rest there — or it may pass it by and find somewhere new.
It reacts to what it sees and remembers, but nothing tells it it HAS to. It
decides, every moment, for itself.

![The fish choosing — ignoring a morsel, resting, then hunting](live-clownfish-choice.gif)

In these 6 seconds: it ignores a morsel 1.6 m away and keeps swimming, then
it rests at its favourite spot, then it sees a morsel and goes for it —
because food was there before, and because its past hunts paid off. The
amber line under the vision line is the choice: what it chose, and why.

Memory is the past — where food showed up before, where it likes to rest,
how its past hunts went. Vision is the present — the morsel dead center,
the anemone looming large. The fish uses both to choose, and every choice
is recorded as a memory, so its choices shape its future choices: hunting
that paid off before makes hunting more likely next time. A fish that hunts
every time it sees food is not choosing — it is still forced. In a 10-minute
run it saw food 14 times, hunted 10, and ignored 4; it rested 11 times and
passed the anemone by 8.

It still stays in the room (that is the room, not a rule on the fish) and it
still moves. It is still the little rule brain — but now it chooses instead
of being forced. See the v1.3.0 section below.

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
the anemone and rests among the arms, chooses whether to hunt a morsel when
one appears — it can ignore it and keep swimming — and turns back at the
room's edge. The anemone is a separate entity, and its arms bend and light
up when the fish brushes past them. The room holds the entities, updates
them every frame, and draws the room. That is the live environment.

This is not the fixed 22-second loop. There is no loop. The fish is alive in
the room.

To repeat one swim, run `python3 live_clownfish.py live --seed 1` (any number
works as the seed). Without a seed, every run is a different swim.

## v1.3.4 — depth, and a toggle for the blur

Things far away sit in deeper water now: they lose a little light and their
letters soften, while the fish and the anemone stay sharp and bright. The
far red coral is the clearest example — darker pink, soft dots instead of
sharp branches — and the fish is untouched. Nothing closer than a little
way out changes at all; the farthest things lose about 30% of their light.

The shadow blur is changeable from the command line. It only changes how
much far things soften; the darkness stays as it is unless you change that
too:

```sh
sh run-live.sh --depth-blur 0
```

Turns the blur off: far things stay sharp (they still go darker with
depth). `--no-depth-blur` means the same thing. `--depth-blur 0.5` is half
the blur — only the farthest things soften. `1.0` is the full blur, the
default, what you see when you run it with no toggle. The darkness has its
own toggle the same way: `--depth-dark 0` turns the darkening off,
`--depth-dark 0.15` halves it. Both toggles also work on single frames.
See `README-LIVE.md` for the full note.

The main GIF and the choice GIF on this page were re-rendered from the new
code, so they show the depth. The eye GIF is unchanged — it is a
first-person view from the fish's own eyes, and the depth is a property of
the main view. Nothing else changed: the fish still swims free, remembers,
sees, and chooses, exactly as in v1.3.3.

## v1.3.3 — back to v1.3.0, exactly

Gary asked to go back to v1.3.0, deliberately. So this release IS v1.3.0 —
the same files, byte for byte. v1.3.1 and v1.3.2 tried to fix the fins and
did not match it, so they are superseded. The main GIF and the choice GIF
in this release were v1.3.0's own GIFs, restored exactly as they were — not
re-rendered, not tweaked. (The GIFs on the front page are now v1.3.4's
re-renders, showing the depth.) The fish you see here is the 1.3: thin-line
fins in the right orange, the purple tone and glow, choosing to ignore a
morsel and keep swimming.

The one thing kept from the later versions is the em-dash crash fix: the
vision fallback line is a plain hyphen, not the em dash the glyph atlas
does not have (it would have crashed the renderer if vision failed to
load). That changes nothing you can see — it only shows when vision fails
to import. Everything else is v1.3.0 exactly: same memory, same vision,
same choice, same modes, same HUD, same GIFs.

## v1.3.2 — the fins are v1.3.0's again (SUPERSEDED in v1.3.3 — its GIFs were re-rendered, not v1.3.0's)

v1.3.1 changed the wrong thing. It changed the fins' characters — thin line
glyphs to shading letters — but the fins' characters were never the problem.
The issue was the fin pigment, the colour, and the thin lines were right
all along. So v1.3.2 puts the thin-line fins back, exactly as in v1.3.0.

The pigment, measured: the fin ink is bright orange — the fin strokes read
(218, 162, 118), the same orange as the body. The thin lines carry it. What
made the fins read as dark blocks in v1.3.1 was the shading letters: they
made the dark purple margin band render as dense letters, so the fins looked
like solid dark blocks. Thin lines again, and the margin is a thin dark edge,
not a block. Raising the fin ink was tested and does not help — the ink is
already near full brightness, and pushing it further gains almost nothing —
so the ink stays exactly as v1.3.0 has it. The rendered frames are
byte-identical to v1.3.0's. The fish IS v1.3.0 again, in every way: same
memory, same vision, same choice, same modes, same HUD.

The purple tone and glow are back too. The choice GIF had lost its purple:
the nearest-neighbour downscale was dropping the anemone's thin purple arms
when shrinking the frames 3×. The choice GIF now uses a blending downscale,
which keeps the thin purple arms, matching v1.3.0. The main GIF uses
nearest-neighbour, which matches v1.3.0 there.

The em-dash crash fix from v1.3.1 stays: the vision fallback line is a
plain hyphen now, not the em dash the glyph atlas does not have.

The main GIF and the choice GIF on this page were re-rendered from the
reverted code. The eye GIF is unchanged — it is a first-person view from
the fish's own eyes, and its own fins are never in it. The revert is also
applied to the laptop ladder zips for every earlier version, so no version
shows the v1.3.1 shading-letter fins.

## v1.3.1 — the fins are ASCII now

The fins were wrong. The body is clean orange and white ASCII with a clear
gradient, but the tail fin, the dorsal fin and the pectoral fins rendered as
dark, dense, flat shapes — they read as solid blocks, not as ASCII art. Gary
spotted it running the older versions on his laptop.

The cause: the fins were drawn with thin line glyphs (`|`, `-`, `/`, `\`)
while the body uses the heavy shading letters (`$QB%8&0#@oauenjzt[]{}<>rcvx+=1il!;:,"`).
A line glyph covers about half as much of its cell as a shading letter
(the `-` glyph covers only 4.7% of the cell), so at the same ink colour the
fins looked about twice as dim as the body — and the line glyphs never change
with brightness, so the fins had no gradient at all. About a quarter of the
fin cells sit in the dark purple margin band, which made it worse. In
sapozhkov's original preview (a painted image with blur and glow) the thin
lines glow and look fine; in a terminal they read as dark solid blocks.

The fix: the fins now use the same shading letters as the body, chosen by
their own brightness — the inner orange takes the heavy letters, the margin
band takes a medium letter, the rim takes a heavy pale letter. Same shape,
same colours, same brightness — only the letters changed. The fins now read
as ASCII art, with the same gradient as the rest of the fish, matching the
original.

Also fixed in this release: the vision fallback line used an em dash (`—`)
that the 96-glyph atlas does not have, so it would have crashed the renderer
if the vision module ever failed to load. It is a plain hyphen now.

The main GIF and the choice GIF on this page were re-rendered from the fixed
code, so the front page shows the fixed fish. The eye GIF is unchanged — it
is a first-person view from the fish's own eyes, and its own fins are never
in it. The fix is also applied to the laptop ladder zips for every earlier
version (v1.0.0–v1.3.0), so no version shows the old dark fins.

## v1.3.0 — the fish chooses

Nothing is forced any more. Before, the fish HAD to hunt when it saw food,
HAD to rest in the anemone sometimes, HAD to turn back at the wall in a
fixed way. Now it chooses.

- **It sees a morsel, it chooses whether to hunt it.** The choice is
  weighted by what it sees and remembers: more likely if the morsel is dead
  center in its eye view, more likely if food was good in that spot before,
  more likely if its past hunts paid off — but never forced. It can ignore
  the morsel and keep swimming, and it does: in a 10-minute run it saw food
  14 times, hunted 10, ignored 4.
- **It is near the anemone, it chooses whether to rest there.** More likely
  at its favourite rest spot, more likely if it has not rested for a while —
  but it can pass it by. In that same run it rested 11 times and passed by 8.
- **It can change its mind.** On its way to the anemone, food appears in its
  eye view and it may go for it instead. While it hunts, the morsel may
  leave its view and it may give up on the chase. While it rests, a morsel
  may tempt it out early — leaving early takes more wanting.
- **It chooses a new direction when it is done.** Wandering, checking where
  food showed up before, or visiting the anemone — a weighted pick, not a
  fixed rule.

Every choice is recorded in `fish-life.jsonl` as a memory, alongside the
eats and rests, so the fish's choices become part of its life and shape its
future choices. The memory now keeps choice stats: how many hunts it chose,
how many paid off, how many times it ignored food, rested, passed by, gave
up. Those stats carry over when you close it and open it tomorrow — the fish
remembers what it chose, not just what happened to it.

The HUD shows the choice as a third line, under the memory and vision lines,
in warm amber: what it chose, and why — for example
`chose hunt - saw morsel 1.31m, food was here before` or
`chose ignore - ignored morsel 1.6m, kept swimming`.

It still stays in the room (that is the room, not a requirement on the fish)
and it still moves. It is still the little rule brain — but now it chooses
instead of being forced. No LLM brain, no talking, no voice, no other fish.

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
- `live-clownfish.gif` — the live fish swimming free (its main view)
- `live-clownfish-eye.gif` — what the fish sees as it hunts (its eye view)
- `live-clownfish-choice.gif` — the fish choosing: ignoring a morsel, resting at its favourite spot, then hunting (its main view)
- `choice_check.py` — the choice distribution check (long run + memory round-trip)
- `choice_moments.py` — find the choice moments in a long run (ignores, passes, give-ups)
- `render_choice_gif.py` — render the choice GIF (finds a window with an ignore + a hunt)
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

v1.3.4 — depth, and a toggle for the blur (far things a little darker and
softer; `--depth-blur 0` turns the blur off, `0.5` is half, `1.0` is the
default full blur; memory rate unchanged).
v1.3.3 — back to v1.3.0, exactly (v1.3.1 and v1.3.2 did not match it and are
superseded; its GIFs were v1.3.0's own files, restored byte for byte — the
GIFs on this page are now v1.3.4's re-renders, showing the depth).
v1.3.2 — the fins are v1.3.0's again (SUPERSEDED in v1.3.3 — its GIFs were
re-rendered with different settings, not v1.3.0's files).
v1.3.1 — the fins are ASCII now (REVERTED in v1.3.2 — the thin lines were
right; the issue was the pigment, the colour).
v1.3.0 — the fish chooses (full choice-based autonomy, nothing forced:
memory + vision drive its choices, every choice recorded as a memory).
v1.2.0 — the fish sees (first-person eye view + the Vision Rune).
v1.1.0 — the fish remembers (memory + a life that carries over).
v1.0.0 — the working original live fish. The video version (the fixed
22-second loop as a Mac background) is separate.
