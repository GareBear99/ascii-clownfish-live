# ASCII Clownfish Live

A live ASCII clownfish, with a school of minnows now. Not a video. The fish
swims on its own in a room, it never repeats, and every time you run it is a
different swim. Now he has a window of his own: **The Reef Code**, a
complete-glass app — black glass, phone-sized windowed, fullscreen when you
want the whole screen.

## Play it in the browser

**The Reef Code, live on the web:
https://garebear99.github.io/ascii-clownfish-live/**

The same reef in a browser tab — clownfish, minnow school, plankton and
wake, black glass with the bright theme option, cameras, zoom, code panel,
pause and minnow count. Nothing to install: it runs entirely in the
browser, and their memory lives in your browser's local storage, so they
pick up where they left off. Phone-sized windowed, fullscreen fills the
screen. Keys: `1` `2` `3` cameras, `+` `-` `0` zoom, `c` code, space
pause, `t` theme, `f` fullscreen.

## What this is

A live ASCII clownfish, and now a school of minnows with him. Not a video,
not a loop — they are alive in the room.

He swims free. He steers himself sixty times a second. He cruises, he
goes to the anemone, he rests, he hunts, and since 1.3 he chooses all of
it himself. Nothing is forced on him.

He remembers. Every swim, every meal, every choice he makes is written
down in his life file, about sixty bytes each, and nothing is ever deleted.
He remembers where food showed up before, so he goes back there. He
remembers his favourite rest spot in the anemone, so he goes back to that
too. Close him and open him tomorrow and he picks up right where he left
off — same age, same memories, same favourite spot.

He sees. He has eyes now, a first-person view out of his own head, a
hundred degrees wide. He sees the morsel, the anemone looming, the rocks
and the coral. What he sees is tied to the Vision Rune, the formula, the
picture bound to it by its hash. His eyes store nothing — only what he
chooses is remembered.

He chooses. He sees a morsel and he decides, hunt or ignore. Food was
good here before, he is more likely to go for it. It is dead center in
his eye, more likely again. He has had luck hunting, more likely again.
He can change his mind halfway there, food on the way to the anemone, he
might go for it. He can get tempted out of a rest early. He can give up
on a hunt. Every choice becomes a memory, and his past choices shape his
next ones.

He is not alone now. A school of minnows swims with him, seven of them,
small and striped, darting together through the room. They remember
together: the school shares one memory bank, one store, so if one minnow
finds food somewhere the whole school knows it. But each minnow is still
its own fish in the room — its own body, its own swim. The memory is
shared, the fish are individuals.

The water is alive too. Plankton hangs in it, hundreds of small motes,
the glow dots that light up as a fish rushes by. And when the clownfish
swims fast he sheds a wake behind his tail, sparks that drift and fade.

And down on the sand bed — their home — live Carlos the crab and the
starfish. Carlos spectates from his burrow. The starfish starts as a cube
on his bed and grows his arms as he feeds, until he is grown. The sand
bed, Carlos, and the starfish each have their own toggle. A jellyfish is
coming too: her toggle is already in The Reef Code window, waiting.

It lasts. The clownfish makes about 30,100 memories a day if he runs all
day and night, each one about 60 bytes, about 660 MB a year — a 1 TB drive
holds about 1,400 years of his life. The minnow school's shared bank adds
about 1.8 GB a year, so the whole room together uses about 2.5 GB a year,
and a 1 TB drive holds about 400 years of the room.

Things far away are darker and softer now, while the fish and the anemone
stay sharp and bright. You can turn the blur off if you want, it is a
toggle: `--depth-blur 0`, or `--no-depth-blur`, and `--depth-dark` for the
darkening.

What they cannot do yet: they do not talk, they have no full brain, no
voice. That comes later, once LLMBuilder 3.0 is up — then the clownfish
will be the showcase for it.

## Watch it swim

The live fish, swimming free. This is a slice of the live simulation — every
run is different, the fish never repeats.

![The fish swimming free](live-clownfish-choice.gif)

## Watch it eat

The fish hunting down a morsel and eating it, out in open water. A real
eat from a real run — he hunts, he grabs it, he swims off to rest.

![The fish eating, out in open water](live-clownfish-eat.gif)

## Watch the minnows

The newest addition to the aquarium: a school of minnows, swimming with the
clownfish. Seven of them, small and striped, darting together through the
room.

![The minnow school, darting together](live-clownfish-minnows.gif)

They school together, five to ten of them, turning and staying together.
They swim fast and dart — quick turns, bursts and glides. They feed
together: when a fish food piece appears, every minnow must ping a nibble
on it, and only when the whole school has pinged is the whole piece
devoured — nobody finishes it alone. A minnow that has not nibbled the
piece eats plankton instead, grazing the glow dots, so nobody goes
hungry; a fed minnow leaves the plankton alone. They are
skittish: they dart from threats and hide in the coral. They remember food
spots and safe spots, and they choose fast — school, or dart to food, or
hide. They see with a full eye view, a hundred degrees wide, like the
clownfish. And they have depth, like the clownfish.

They remember together. The school shares one memory bank, one store —
every minnow puts what it learns into it, and every minnow reads from it.
If one minnow finds food somewhere, the whole school knows it: a different
minnow will swim to that spot even though it never found it itself. The
bank remembers even when the school starts again. But each minnow is still
its own fish in the room — its own body, its own spot, its own swim. The
memory is shared, the fish are individuals.

### How long the school remembers

And it lasts. The school's shared bank makes about 50,000 memories a day
running 24/7, about 1.8 GB a year. The clownfish's own memory is about
660 MB a year. Together, the clownfish and the minnows use about 2.5 GB a
year, so a 1 TB drive holds about 400 years of the room. The
shared bank is what keeps it that low: one bank, not seven. If each
minnow kept its own memory like the clownfish does, there would be seven
stores instead of one, and the minnow memory alone would be about seven
times bigger, about 12.6 GB a year — and 1 TB would last only about 75
years. The school chooses constantly, fast and skittish, always deciding,
so the bank grows faster than the clownfish's own memory — but one bank
for seven fish is what makes seven fish affordable. The feeding receipts
(nibbles, devours, plankton spots) add a little on top of that rate, so
the bank grows somewhat faster than the round numbers above.

You can add or take minnows away from the command line:

```sh
python3 reef.py minnows add 3
python3 reef.py minnows remove 2
python3 reef.py live --camera minnows
```

The room has seven minnows and the one clownfish — just the two of them in
there. That is the minnow build: clownfish and school, plankton
and wake, and nothing else in the room yet.

### The plankton in the water

The glow dots in the water are plankton. They hang there in the room,
hundreds of small motes, and they light up as the fish rushes by.

![The plankton flashing and the wake trailing behind the fish](live-clownfish-plankton.gif)

A mote starts as a dim speck. As it lights up it becomes a `+`, and then
a `*` at its brightest. The faster the fish goes, the brighter they
flash — a hunt lights the water around him. To the clownfish they are not food. To a hungry minnow that missed the
food piece, they are the fallback meal. The food piece is the one golden
bit in the water.

The trail of dots behind him is something else: his wake. When he swims
fast, he sheds sparks behind his tail, up to 130 a second at full speed.
They stay where they were born, drift up slowly, and fade over about two
and a half seconds. They are drawn as the same little dots as the
plankton, so they look alike. But the plankton hangs in the water and
flashes as he passes; the trail is sparks off his own tail.

And the glow dots are all through the water, around the minnows and the
clownfish alike, lighting up as they pass.

![The plankton all through the water in the whole reef](live-clownfish-reef.gif)

## The sand bed — Carlos the crab and the starfish

Down on the bottom, the sand bed is their home: one pale home ground
holding both Carlos's burrow and the starfish's bed.

Carlos the crab spectates from the sand — he watches the reef, he does
not interfere. The starfish starts as a cube on his bed, and as he feeds
his arms grow out of him, until he is grown, moving by his own will in
the least steps to what he wants.

The sand bed toggle is the spectator toggle: it switches the view to
the sand bed home and back to the clownfish, it never removes the sand
bed (removal is a CLI command only). Carlos and the starfish each have
their own toggle, live with no restart. Mussels show full on the sand
bed and minnows views, reduced in full reef, hidden on the clownfish,
with a CLI toggle (`--no-mussels`). Whose dominant in front on the
sand bed, Carlos or the starfish, swaps by CLI
(`--sandbed-front carlos`). Here they are at home together:

![Carlos the crab and the starfish at home on the sand bed, with the sand bed, Carlos, and starfish toggles](sandbed-carlos-starfish-toggles.gif)

## The sea serpent — the tank's ritual clock

Way above the reef passes the sea serpent: the exact original gigantic
black-and-white banded sand-snake, arching above the anemone, mostly out
of frame so it reads far larger than the room. It is not decoration and
it is not a predator. **Its purpose is ritual time continuity.**

The serpent's rare, regular pass is the tank's ritual clock. One
60-second crossing every 4 minutes marks time in the reef the way a bell
marks the hour: you can tell where you are in the tank's rhythm by
whether the serpent is passing, which way it is travelling, and how
long until it returns. Later, that same interval can be used to keep
time on intervals inside the tank, with other reef events timed against
the serpent's pass instead of against a wall clock.

Today the pass itself is the clock: first pass 45 seconds after launch,
then a 60-second crossing every 240 seconds, passes alternating
direction, head to tail fully out of frame before the pass ends — it
always shows up for exactly 60 seconds and never snap-disappears
mid-crossing. It never occludes the clownfish and the auto spectator
does not chase it. It has no memory, no choices, and no appetite: a
passing shadow of a much bigger world, keeping the reef's time.

The serpent and the jellyfish are either/or, never both: turning one on
forces the other off. Toggle the serpent with the `serpent` button, key
`e`, or CLI `--no-serpent`. Jellyfish are not in the current desktop
build yet. Here is one full pass, start to finish: before, head
entering, full arch above the anemone, tail leaving, after.

![Sea serpent pass start to finish](sea-serpent-start-to-finish-20261207-170942.gif)

## What the fish sees

The fish sees now, out of its own eyes. This is a slice of its eye view as
it hunts — the gold morsel dead center, then the fish turning and the anemone
arms looming large.

![What the fish sees, from its own eyes](live-clownfish-eye.gif)

The view is rendered from the fish's eye position, looking along its heading
and pitch, and it is bound to the Vision Rune's formula: the view's features
form a canonical token, and the image is hash-checked, so the image you see
is exactly what the fish saw. See `VISION-RUNE.md`.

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

- **It sees a morsel, it chooses whether to hunt it.** More likely if the
  morsel is dead center in its eye view, more likely if food was good in
  that spot before, more likely if its past hunts paid off — but never
  forced. In a 10-minute run it saw food 14 times, hunted 10, ignored 4.
- **It is near the anemone, it chooses whether to rest there.** More likely
  at its favourite rest spot, more likely if it has not rested for a while —
  but it can pass it by. In that same run it rested 11 times and passed by 8.
- **It can change its mind.** On its way to the anemone, food appears in its
  eye view and it may go for it instead. While it hunts, the morsel may
  leave its view and it may give up on the chase. While it rests, a morsel
  may tempt it out early.
- **It chooses a new direction when it is done.** Wandering, checking where
  food showed up before, or visiting the anemone — a weighted pick, not a
  fixed rule.

Every choice is recorded in `fish-life.jsonl` as a memory, alongside the
eats and rests, so the fish's choices become part of its life and shape its
future choices. The HUD shows the choice as a third line, under the memory
and vision lines, in warm amber: what it chose, and why — for example
`chose hunt - saw morsel 1.31m, food was here before` or
`chose ignore - ignored morsel 1.6m, kept swimming`.

Memory is the past — where food showed up before, where it likes to rest,
how its past hunts went. Vision is the present — the morsel dead center,
the anemone looming large. The fish uses both to choose, and every choice
is recorded as a memory, so its choices shape its future choices: hunting
that paid off before makes hunting more likely next time. A fish that hunts
every time it sees food is not choosing — it is still forced.

### He remembers what he chooses

Every choice he makes is a memory. Each choice is written to
`fish-life.jsonl` as a `choice` event, and each hunt outcome as a
`choice_outcome` — whether the hunt paid off or faded away. His past
choices shape his future ones: hunting that paid off before makes hunting
more likely next time, and it all carries over when you close him and open
him tomorrow. Nothing is ever deleted, and a restart restores everything
exactly — his age, his favourite rest spot, his hunt record.

And it lasts. He makes about 30,100 memories a day running 24/7, each one
about 60 bytes, so about 660 MB a year — a 1 TB drive holds about 1,400
years of his life. Before choices, it was about 15,120 a day, about 323 MB
a year, about 2,900 years on a 1 TB drive. Squeezing the file does not
help — zipped, each memory is 62 bytes, bigger than the 59 bytes plain.
His eyes store nothing: what he sees is rendered on demand and never
written down. Only what he chooses is remembered. That is the clownfish on
his own; with the minnow school's shared bank the whole room uses about
2.5 GB a year, about 400 years on a 1 TB drive.

It still stays in the room (that is the room, not a rule on the fish) and it
still moves. No LLM brain, no talking, no voice — the minnows swim with
him now, but the choosing is still his own. Later, once LLMBuilder 3.0 is
up, this fish will be its showcase.

## The fish remembers

Every time it eats, rests somewhere, or changes what it is doing, that is a
memory, and it is saved in `fish-life.jsonl` next to the program. One
record per line, about 60 bytes each, kept forever — nothing is ever
deleted.

It uses its memories: it checks the spots where food showed up before
first, and it rests at its favourite spot — the place it has rested at
most. When you close it and open it tomorrow, it is the same fish, just
older. The top of the screen shows what it remembers: how many memories it
has, how old it is in total, and where its favourite rest spot is.

On a first run there are no memories yet, so it behaves exactly as the
working original did. The memory grows from there.

## The depth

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

## The Reef Code — the glass window

The reef has a window now. **The Reef Code** is a clean app window of its
own — not a browser tab — in complete glass like a Lucid / Warp terminal:
titlebar, scene, code panel and controls all one glass section, the fish
painted in letters over it. **Black glass is the default**; a theme button
(or the `t` key) switches to the bright glass theme, and it remembers your
choice.

![The Reef Code, black glass fullscreen](reef-code-black-glass.png)

Windowed, it is phone-sized. Click the green button and it fills the whole
screen — the engine widens its grid to the display, so fullscreen is the
whole reef wide, not a phone column in black margins. Zoom in and out with
the `−` / `100%` / `+` buttons (40%–300%; zoomed out the glow shrinks with
the fish, so the letters stay crisp). Cameras for the clownfish, the
minnow school, or the whole reef pulled back; code panel, pause, minnow
count; keyboard for all of it (`1`/`2`/`3`, `+`/`−`/`0`, `c`, `t`, `f`,
space). Camera, zoom, code and theme persist between launches.

![The Reef Code live, black glass](reef-code-black-glass.gif)

It is faster now, too. Triple atomic buffer SPSC everything: the clownfish
is one unit, the minnow school is one unit with its one memory bank. Frames
publish into a triple buffer and the window always takes the latest
complete frame — nothing queues, nothing tears, nothing leaks. Glyph
painting has a compiled native hot path with an exact Python fallback:
measured grid paint went from about 156 ms to about 95 ms a frame, roughly
6 to 11 frames a second, with a bit-identical picture.

Run it (Python 3 + numpy + Pillow, Node.js for the shell):

```sh
cd reef-code/electron
npm install
npm start
```

On a Mac, `sh reef-code/setup-reef-code-mac.sh` puts a **The Reef Code.app**
launcher with its icon on your Desktop. Honest limit: this release ships
the app as source — no signed installers yet. The packaging configuration
is in `reef-code/electron/package.json`; until installers land, `npm
install && npm start` is the way in, and the sidecar alone
(`python3 reef-code/app/reef_server.py`) runs the same glass UI anywhere
Python does. See `reef-code/README.md`.


### Desktop v0.1.9 — download

**Download:** https://github.com/GareBear99/ascii-clownfish-live/releases/tag/desktop-v0.1.9
(macOS Intel/Apple Silicon, Windows, Linux; unsigned).

Everything in the desktop reef: the clownfish default on launch with
its memory and priority view (small out-of-focus starfish, sand bed
and Carlos auto-hidden there); up to ten sentinel minnows, each
sensing, self-checking, holding instead of guessing, fusing a
collective fact only when at least two agree, deca swap pointer at
ten; the sand bed home with Carlos spectating and the starfish
lineage solver; a declared spectator view naming who you are viewing
(clownfish, minnows, sand bed, full reef), camera pan between
minnows and sand bed with the clownfish skipping straight to its
default; auto spectator with the cleanest views, elongated clownfish,
long moments on minnows to sand bed when there is action, returning
through the minnows, and any manual actor choice stopping auto; the
sea serpent above, or the jellyfish, never both. Fullscreen has no
cutoff line, the exit-wallpaper pill appears only when the mouse hits
the corner, and it runs as wallpaper behind the desktop icons.
Memory is compacted into memory cards and gzipped toward the 99-year
goal. Controls: spectator next/previous and direct actor keys, `b`
sand bed view, `k` Carlos, `s` starfish, `a` auto spectator, `e`
sea serpent; CLI toggles for mussels, sandbed front, serpent, and
sand bed removal.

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

Or start the whole room, clownfish and minnow school together:

```sh
sh run-reef-live.sh --camera minnows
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
up when the fish brushes past them. The minnows are entities too, each its
own fish, sharing one memory bank between them. The room holds the
entities, updates them every frame, and draws the room. That is the live
environment.

This is not the fixed 22-second loop. There is no loop. The fish is alive in
the room.

To repeat one swim, run `python3 live_clownfish.py live --seed 1` (any number
works as the seed). Without a seed, every run is a different swim.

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
- `reef.py` — the minnow build: the school, its one memory bank, collective feeding, plankton fallback (clownfish + minnows only)
- `reef-counts.json` — how many minnows (7) and clownfish (1) the reef starts with
- `run-reef-live.sh` — launcher for the reef (installs numpy + Pillow on first run if needed)
- `reef-code/` — The Reef Code: the complete-glass app window (Electron shell + Python sidecar, black/bright glass, zoom, fullscreen, triple-buffer SPSC speed) — see `reef-code/README.md`
- `reef-code-black-glass.png` / `reef-code-black-glass.gif` — The Reef Code in black glass, fullscreen and live
- `fish_vision.py` — the fish's vision: its eye view + the Vision Rune formula
- `vision_rune_spec.json` — the Vision Rune's formula/spec (NCO_VISION_RUNE_VR001)
- `assets/IMG-VISION-001.png` — the picture bound to the rune, the picture that describes how we gave the fish vision
- `VISION-RUNE.md` — how the fish sees, and the Vision Rune, in plain language
- `live-clownfish.gif` — the live fish swimming free (its main view)
- `live-clownfish-eye.gif` — what the fish sees as it hunts (its eye view)
- `live-clownfish-choice.gif` — the fish choosing: ignoring a morsel, resting at its favourite spot, then hunting (its main view)
- `live-clownfish-eat.gif` — the fish eating, out in open water (its eat view)
- `live-clownfish-minnows.gif` — the minnow school, darting together (the newest addition to the aquarium)
- `live-clownfish-plankton.gif` — the plankton, flashing as the fish rushes by (the glow dots in the water)
- `live-clownfish-reef.gif` — the whole reef, the plankton all through the water around the minnows and the clownfish
- `sandbed-carlos-starfish-toggles.gif` — Carlos the crab and the starfish at home on the sand bed, with the sand bed, Carlos, and starfish toggles switched in turn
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
that state as AI-readable JSON. The fish, the minnows, and the anemone are
separate entities in the room. The room updates every entity each frame and
draws the room.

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

## Versions

- desktop v0.1.9 — camera pan minnows to sand bed, clownfish skip
  to default, sandbed-front CLI, mussel visibility, auto spectator,
  exact sea serpent arching above the anemone (ritual time
  continuity), serpent or jellyfish never both. Download above.

- v1.6.0 — featherweight. One native C binary, no Electron, no
  sidecar: 183 KB, 60 fps on an Intel Mac mini at about 5–8% CPU and
  35 MB RAM. Code panel off by default. The web version opens
  fullscreened on GitHub Pages. See `reef-code/native-shell/`.
- v1.5.0 — The Reef Code. The minnow build gets its glass window: a clean
  app window (no browser), complete black glass by default with a bright
  glass theme option, phone-sized windowed and true fullscreen, zoom
  buttons with crisp zoom-out, cameras, keyboard, settings that persist,
  icon and a Mac Desktop launcher. Triple atomic buffer SPSC speed
  (clownfish one unit, minnows one bank) with a compiled native paint hot
  path: grid paint about 156 ms → 95 ms, roughly 6 → 11 fps, bit-identical.
  Memory unchanged: clownfish about 660 MB a year, minnow bank about
  1.8 GB a year, together about 2.5 GB a year, a 1 TB drive about 400
  years. Starfish and jellyfish still coming. App ships as source, no
  signed installers yet.

- v1.4.0 — the minnows. A school of seven, one shared memory bank, collective feeding (the whole school pings the food piece to devour it; whoever missed it grazes plankton), plankton and wake in the water. Memory: clownfish about 30,100 records a day, about 660 MB a year; minnow bank about 50,000 a day, about 1.8 GB a year (feeding receipts add a little); together about 2.5 GB a year, a 1 TB drive lasts about 400 years.

- v1.3.4 — depth, and a toggle for the blur. Memory: about 30,100 records a day at 24/7, about 660 MB a year, a 1 TB drive lasts about 1,400 years.
- v1.3.0 — the fish chooses. Memory: about 30,100 records a day at 24/7, about 660 MB a year, a 1 TB drive lasts about 1,400 years.
- v1.2.0 — the fish sees. Memory: about 15,120 records a day at 24/7, about 323 MB a year, a 1 TB drive lasts about 2,900 years. Vision stores nothing.
- v1.1.0 — the fish remembers. Memory: about 15,120 records a day at 24/7, about 323 MB a year, a 1 TB drive lasts about 2,900 years.
- v1.0.0 — the working original. Memory: none, it starts fresh every run.

See `CHANGELOG.md` for the full history.

