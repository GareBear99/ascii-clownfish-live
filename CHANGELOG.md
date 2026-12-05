# Changelog

## v1.6.7 — web anemone is the original anemone

- Arm dice tabled from the original numpy rng (11/31): same 50 arms,
  same roots, curl, beat and phase — the browser anemone was rolled
  with a different RNG and was a different animal
- draw_arms 1:1: Hermite curve at 34 points resampled to 90, each
  cell takes its nearest sample, arms painted far-to-near by mean z,
  broken rim on the original 90-sample pattern
- Touch glow diffuses the decayed glow, as the original

Every version of the living clownfish, in order. Plain language: what
changed, what was fixed. Every new release gets an entry here.

## v1.6.6 — web paint() is the original paint(), 1:1

Gary: closer, but why not the same. Because the web glow was an
approximation (grown mip quads, ink-thresholded, alpha 0.30/0.42,
no rays, bold native atlas) of the original paint() (sharp glyph
layer + 0.6 near Gaussian blur + 0.5 far Gaussian blur + 0.10
vertical rays, original font(20) regular atlas). Now the browser
runs the actual pipeline on the GPU: sharp layer at exact 12x18
cell pixels with the original atlas bytes, BOX 4x downsample,
separable Gaussian near sigma 2.2 / far sigma 9 on the small
layer, rays, composite at the original alphas. Same grid fed to
Python paint() and the web canvas at 1080x1296: mean pixel diff
0.84/255. Composition back to original frame(): code on 90x72
scene over the panel, code off 90x106 filling the frame, note at
(96,130), panel font 21 / 30px lines, 3 HUD rows in the
clownfish camera (reef line only on minnows/full), minnows dimmed
0.65 in the clownfish camera, no invented coral dim. Software
WebGL that crawls under 12 fps now falls back to canvas in 4 s
(canvas 35 fps headless; real GPU runs the pipeline trivially).

## v1.6.5 — web matches the reference frame

Gary's reference (live-clownfish-choice) is a 1080x1920 portrait:
scene edge-to-edge in the top 67.5% on a 90x72 grid, HUD rows and
tail/speed/chars + @ascii.lab at the top, code panel in the bottom
32.5% showing real source with real line numbers, dense dotted
glyph body from the original near/far glow paint, quiet grey
rock/coral behind the fish, and no title/control chrome eating
the picture. The web build had a title bar, badge, controls and
status in flow, a 90x106 code-off grid that shrank the fish to a
third of the frame, HUD hidden with code off, the note at the
bottom, curated fake code sections, one weak glow pass, and
bright coral blobs. Now: full-bleed 9:16 composition, scene
pinned to the reference top 67.5% at 90x72 always (code toggle
never changes framing), HUD always on, note/handle at the top,
two additive mip-blurred glow passes like the original paint(),
background rock/coral dimmed, code panel with 20 real source
lines and true line numbers, chrome as a small translucent
overlay. Verified by eye against the reference frame side by
side; canvas fallback 20 fps headless (software rendering).

## v1.6.4 — web matches the local build, clean edge

The browser was still not the same picture as the native window:
a wide 133x43 grid at ~12px cells instead of the native portrait
90x106/90x72 at ~5.3px, minnows camera and a random seed by
default instead of clownfish and seed 7, HUD worn with code off,
an upscaled mipmapped atlas making letters thick, a raw-source
code panel, pill chrome, and a radial vignette / inset shadow /
backdrop-blur edge glow that flashed as adaptive tiers switched
glow strength, threshold and backing-store size. Now fullscreen
scales the native 540x1006 portrait composition to fill the
height on flat clean black — same grid, crop, cell size, camera,
seed, HUD rule, curated code sections and square chrome as
shell.c; atlas is the exact native 12x18 bitmap sampled LINEAR
with no mipmaps and one crisp pass; glow alpha/threshold and dpr
are fixed across tiers and tier walks use slow hysteresis, so
nothing at the edge can flash. Frame-for-frame proof at seed 7,
t=10s, clownfish, code on: sim state identical, 4,191 lit cells
both, 14 of 6,480 glyph cells differ (99.78% identical).

## v1.6.2 — web featherweight further (local, unreleased)

The grid itself was the cost: about 24k point stamps a frame through
posed/view/project closures, a fresh sort and several array copies
per frame, exp() per light-shaft cell, HUD vision/state rebuilt
every frame. Now the pose and camera compose into one matrix per
frame and the stamp loops are flat typed arrays; sway, anemone
samples, shaft falloff and glyph ids are tabled; motes bucket-sort
into a reused array; HUD strings refresh at 5 Hz; the sim steps
allocate nothing steady-state. On top of that, four adaptive
quality tiers (full / balanced / low / potato) walk grid size,
point-cloud stride, glow passes, backing-store dpr, anemone
samples and paint cap by measured frame time, starting from the
device profile — phones and low-end devices start lower instead of
clunking down, and the tier is remembered for the next visit.
`?quality=0..3` pins a tier; the status line names the live tier
and the fps counter counts paints, not display ticks. Measured
headless on the VM (software rendering, shared CPU, noisy):
full-tier grid about a third cheaper (desktop median 15.7 → 10.5 ms,
phone 15.5 → 9.8 ms in a paired micro-bench); auto tiers settled
desktop at 26 fps / 3.4 ms grid and phone at about 38 fps /
3.8 ms grid where the old build fell back at about 11–14 fps.
Feeding verified: collective devour lands, plankton grazed,
plankton_by_fed stays 0. Same reef, same memory.

## v1.6.1 — web featherweight

The browser version was visually clunky next to the native shell.
Cause: a viewport-sized backdrop blur over the live canvas, two
full-screen canvas filter-blur draws every frame, per-cell text
painting, and the whole glyph layer resampled at a fractional scale
so letters crawled. Fixed the featherweight way: one WebGL
glyph-atlas draw for every lit cell (glow is the same instances,
mip-softened), exact 1:1 cells in fullscreen, no backdrop blur when
the window fills the tab, DOM counters at 5 Hz, sim backlog capped
at 2 steps like native, portrait grids derived from the real width
instead of 90 columns squeezed into a phone. Canvas2D remains as a
filter-free fallback, and a crawling software-WebGL tab reloads
itself into it once. Measured headless on the VM (software
rendering, no GPU): canvas fallback 4.5 → about 20 fps desktop,
about 35 fps phone; WebGL paint about 0.2 ms a frame. Same reef,
same feeding, same memory.

## v1.6.0 — featherweight

The Reef Code goes native and featherweight. One native C binary —
no Electron, no Node, no Python sidecar, no browser at runtime. Sim and
glyph paint in C, GL glyph-atlas draw in one pass, dirty cells only,
adaptive cadence (60 fps watched, 4 fps hidden). Black glass default,
bright option (`t`), phone-sized windowed, fullscreen fills, zoom
40–300%, cameras clownfish / minnows / full, code panel (`c`, off by
default now), pause, minnow count, jellyfish toggle waiting for her
coming build. Same room: one clownfish with his own memory, seven
minnows with one collective bank, collective feeding, plankton for
whoever missed the piece, fed minnows never touch plankton.

Measured: 183 KB Mac binary, 60 fps displayed on an Intel Mac mini,
CPU about 5–8%, memory about 35 MB — roughly a quarter of the RAM and
a fraction of the CPU of the Electron window. Headless bench 225 fps
Mac / 199 fps Linux. Build it: `reef-code/native-shell/build-mac.sh`
on a Mac, `make` in `reef-code/native-shell/` on Linux.

The web version is live on GitHub Pages and opens fullscreened, code
panel off by default (the `code` button or `c` brings it back):
https://garebear99.github.io/ascii-clownfish-live/

## v1.5.1 — The Reef Code on the web (shipped in v1.6.0)

The Reef Code now plays in the browser:
https://garebear99.github.io/ascii-clownfish-live/

The same living reef, running entirely in the tab — no server, no sidecar,
static files only (`docs/` on GitHub Pages). One clownfish choosing from
what he sees and remembers, his school of minnows with their one shared
memory bank, collective feeding (every minnow pings a nibble before the
piece is devoured), plankton grazing for whoever missed it, wake sparks,
coral, anemone and sand, all in letters over black glass. Bright glass is
the theme option (`t`), cameras are clownfish / minnows / full (`1` `2`
`3`), zoom runs 40–300% and stays crisp, the code panel shows the very
file driving the picture, and fullscreen widens the glyph grid to fill
the display. Phone-sized windowed, like the app.

Memory lives in the browser's local storage: the clownfish's own memories
and the school's bank persist between visits. The fps counter is measured
from real animation frames, not promised. The jellyfish toggle waits in
the window for her coming build, same as the app.

## v1.5.0 — The Reef Code

The minnow build gets its window. **The Reef Code** is a complete-glass app
window — like a Lucid / Warp terminal, one unified glass section: titlebar,
scene, code panel and controls all glass, the clownfish and his minnows
painted in letters over it. It is a clean app window of its own, not a
browser tab.

Black glass is the default. The bright glass is still there as a theme
option — the theme button or the `t` key switches, and the choice is
remembered. Windowed, the app is phone-sized; the green button takes it
fullscreen and it fills the whole screen, the engine widening its glyph
grid to the display instead of sitting as a phone column in black margins.

Zoom in and out with the `−` / `100%` / `+` buttons, 40% to 300%, click the
percent or press `0` to reset. Zoomed out, the glow shrinks with the fish
so the letters stay crisp instead of washing out. Cameras (clownfish /
minnows / full), code panel, pause, minnow count, and keyboard for all of
it; camera, zoom, code and theme persist across launches. It has its own
icon, and on a Mac `sh reef-code/setup-reef-code-mac.sh` puts a
**The Reef Code.app** launcher on the Desktop.

Faster, too: triple atomic buffer SPSC everything. The clownfish is one
unit, the minnow school is one unit with its one collective memory bank;
each has a triple-buffer snapshot channel and a bounded tick ring, frames
publish latest-complete-wins, and commands ride a bounded ring — nothing
queues up, nothing tears, nothing leaks. Glyph painting has a compiled
native hot path (built on first run where a compiler is available) with an
exact Python fallback. Measured: grid paint median about 155.6 ms in Python
to about 94.6 ms native, roughly 6 to 11 frames a second paint-only, and
the native picture is bit-identical — same letters, same ink.

Run it with `cd reef-code/electron && npm install && npm start` (Python 3 +
numpy + Pillow, Node.js for the shell), or the sidecar alone anywhere
Python runs. Honest limit: the app ships as source in this release, no
signed installers yet; the packaging configuration is in
`reef-code/electron/package.json`.

Same room as v1.4.0: one clownfish, seven minnows, one bank, collective
feeding, plankton and wake, nothing else in the room yet. A starfish is
still coming soon, and the jellyfish toggle waits in the window for her
coming build. Memory unchanged: clownfish about 30,100 records a day,
about 660 MB a year; minnow bank about 50,000 a day, about 1.8 GB a year
(feeding receipts add a little); together about 2.5 GB a year, and a 1 TB
drive holds about 400 years of the room.

## v1.4.0 — the minnows

The clownfish is not alone now. A school of seven minnows swims with him:
small, striped, fast and darting, schooling together, skittish, hiding in
the coral, seeing a hundred degrees wide like he does.

They remember together. The school shares one memory bank, one store, for
the whole school as a unit: every minnow reads from it and writes to it, so
if one minnow finds food somewhere the whole school knows it. Each minnow
is still its own fish in the room. Nothing else is collective: the
clownfish keeps his own individual memory, his own file.

They feed together. When a fish food piece appears, every minnow must ping
a nibble on it, and only when the whole school has pinged is the whole
piece devoured — nobody finishes it alone. A minnow that has not nibbled
the piece eats plankton instead, grazing the glow dots that hang in the
water and flash as fish rush by, so nobody goes hungry. A fed minnow
leaves the plankton alone. Devour spots and plankton spots both go in the
bank: the school learns together. The clownfish can still snatch a piece
first; whoever missed it falls back to plankton. When he swims fast he
sheds a wake behind his tail, sparks that drift and fade.

This is the minnow build: clownfish and school, plankton and wake, and
nothing else in the room yet. Run it with
`sh run-reef-live.sh --camera minnows`, and add or take minnows away with
`python3 reef.py minnows add 3` / `python3 reef.py minnows remove 2`.
Counts live in `reef-counts.json`.

Memory: the clownfish makes about 30,100 records a day at 24/7, about
660 MB a year, a 1 TB drive lasts about 1,400 years of his life alone. The
minnow school's shared bank makes about 50,000 records a day, about
1.8 GB a year — the feeding receipts (nibbles, devours, plankton spots)
add a little on top, so the bank grows somewhat faster than that round
rate. Together the room uses about 2.5 GB a year, and a 1 TB drive holds
about 400 years of it. One bank for seven fish is what makes seven fish
affordable: seven separate memories would be about 12.6 GB a year for the
minnows alone.

And down on the sand, a starfish is still coming soon.

## v1.3.4 — depth, and a toggle for the blur

Things far away sit in deeper water now: they lose a little light and their
letters soften, while the fish and the anemone stay sharp and bright. The
far red coral is the clearest example — darker pink, soft dots instead of
sharp branches — and the fish is untouched. Nothing closer than a little
way out changes at all; the farthest things lose about 30% of their light.
The main GIF and the choice GIF on the front page were re-rendered from the
new code, so they show the depth.

The shadow blur is changeable from the command line:

```sh
sh run-live.sh --depth-blur 0
```

Turns the blur off: far things stay sharp (they still go darker with
depth). `--no-depth-blur` means the same thing. `--depth-blur 0.5` is half
the blur — only the farthest things soften. `1.0` is the full blur, the
default, what you see when you run it with no toggle. The darkness has its
own toggle the same way: `--depth-dark 0` turns the darkening off,
`--depth-dark 0.15` halves it. Both toggles also work on single frames
(`python3 live_clownfish.py png 8.0 frame.png --seed 1 --depth-blur 0`).

Memory — UNCHANGED. The depth effect is rendering only: it does not add,
remove, or change any memory. The rate stays at the v1.3.0 level: about
30,100 records a day at 24/7, about 660 MB a year at 24/7, a 1 TB drive
lasts about 1,400 years at 24/7.

Nothing else changed: the fish still swims free, remembers, sees, and
chooses, exactly as in v1.3.3.

## v1.3.3 — back to v1.3.0, exactly

Gary asked to go back to v1.3.0, deliberately. So this release IS v1.3.0 —
the same files, byte for byte. v1.3.1 and v1.3.2 tried to fix the fins and
did not match it, so they are superseded.

Why v1.3.2 was still not v1.3.0, measured not guessed: the code WAS v1.3.0
(the only difference was the 1-line em-dash crash fix), but the GIFs were
NOT v1.3.0's. v1.3.1 and v1.3.2 both re-rendered the GIFs instead of keeping
v1.3.0's exact files, and every re-render changes the pixels. The choice
GIF: v1.3.0 used a nearest-neighbour downscale; v1.3.2 used a blending
downscale to restore the purple, which made it softer and gave it more
purple (3.98% of pixels vs v1.3.0's 2.74%) — every one of the 60 frames
differs by 1.4–1.8 per pixel. The main GIF: v1.3.0's was the v1.1.0 GIF
carried forward unchanged (it was never re-rendered in v1.2.0 or v1.3.0);
v1.3.2 re-rendered it from the v1.3.2 sim, which has choice and vision, so
the fish moves differently — the frames differ by up to 13.5 per pixel.
Re-rendering can never match the original file, so this release does not
re-render at all: the main GIF (md5 `4faa2309…`) and the choice GIF (md5
`21085da5…`) are v1.3.0's own files, restored byte for byte from the tag.
The fish on the front page IS the 1.3.

The one thing kept from the later versions is the em-dash crash fix: the
vision fallback line is a plain hyphen, not the em dash the glyph atlas
does not have. That changes nothing you can see — it only shows when vision
fails to import. The code is v1.3.0 plus that one invisible line.

Memory — UNCHANGED. This is v1.3.0 in every characteristic: the fish swims
free, sees, chooses, and remembers, at the v1.3.0 rate: about 30,100
records a day at 24/7, about 660 MB a year at 24/7, a 1 TB drive lasts
about 1,400 years at 24/7.

## v1.3.2 — the fins are v1.3.0's again (SUPERSEDED in v1.3.3 — its GIFs were re-rendered, not v1.3.0's files)

v1.3.1 changed the wrong thing. It changed the fins' characters — thin line
glyphs to shading letters — but the fins' characters were never the problem.
Gary corrected it: the issue was the fin pigment, the colour, and the thin
lines were right all along. v1.3.2 puts the thin-line fins back, exactly as
in v1.3.0.

The pigment, measured not guessed: the fin ink is bright orange — the fin
strokes read (218, 162, 118), the same orange as the body. The thin lines
carry it. What made the fins read as dark blocks in v1.3.1 was the shading
letters: they made the dark purple margin band (about a fifth of the fin
cells) render as dense letters, so the fins looked like solid dark blocks.
Thin lines again, and the margin is a thin dark edge, not a block — the
pigment is v1.3.0's pigment, restored. Raising the fin ink was tested and
does NOT help: the ink is already near full brightness, and pushing it
further gains almost nothing (the lines are thin, so how much of the cell
they cover sets how bright they read, not the ink). So the ink stays
exactly as v1.3.0 has it. The rendered frames are byte-identical to
v1.3.0's — the fish IS v1.3.0 again, in every way.

The purple tone and glow are back too. The choice GIF had lost its purple:
the nearest-neighbour downscale was dropping the anemone's thin purple arms
when shrinking the frames 3×, so the choice GIF showed washed-out grey arms
instead of the rich purple ones. The choice GIF now uses a blending
downscale, which keeps the thin purple arms — its purple matches v1.3.0's
again. The main GIF uses nearest-neighbour, which matches v1.3.0 there.
(The sim itself never lost purple — measured: v1.3.1's frames had slightly
more purple than v1.3.0's. The loss was only in the GIF build.)

The em-dash crash fix from v1.3.1 stays: the vision fallback line is a
plain hyphen, not the em dash the glyph atlas does not have.

Memory — UNCHANGED. This is v1.3.0 in every characteristic, verified: the
fish still swims free (70 s, all four modes), sees (6/6 eye views decode),
chooses (10 hunts, 4 ignores in 10 minutes — a real mix), and remembers
(round-trip 29/29, age 60.0 s exact). The rate stays at the v1.3.0 level:
about 30,100 records a day at 24/7, about 660 MB a year at 24/7, a 1 TB
drive lasts about 1,400 years at 24/7.

## v1.3.1 — the fins are ASCII now (REVERTED in v1.3.2 — it changed the wrong thing)

Fixed the fins. The body was clean orange and white ASCII with a clear
gradient, but the tail fin, the dorsal fin and the pectoral fins rendered
as dark, dense, flat shapes — solid blocks, not ASCII art. The cause: the
fins were drawn with thin line glyphs (`|`, `-`, `/`, `\`) while the body
uses the heavy shading letters. A line glyph covers about half as much of
its cell as a shading letter, so the fins looked about twice as dim as the
body at the same ink colour, with no gradient at all. The fix: the fins now
use the same shading letters as the body, chosen by their own brightness.
Same shape, same colours — only the letters changed.

**This was the wrong fix, and it was reverted in v1.3.2.** The fins'
characters were never the problem — the thin lines were right. The issue
was the pigment, the colour. v1.3.2 puts the thin-line fins back, exactly
as in v1.3.0, and restores the purple tone and glow. See the v1.3.2 entry
above.

Also fixed: the vision fallback line used an em dash the glyph atlas does
not have, so it would have crashed the renderer if the vision module ever
failed to load. It is a plain hyphen now.

The main GIF and the choice GIF were re-rendered from the fixed code, so
the front page shows the fixed fish. The eye GIF is unchanged — it is a
first-person view from the fish's own eyes, and its own fins are never in
it. The fix is also applied to the laptop ladder zips for every earlier
version (v1.0.0–v1.3.0), so no version shows the old dark fins.

Memory — UNCHANGED by this fix. The fin fix is a rendering fix only: it
does not add, remove, or change any memory. The rate stays at the v1.3.0
level: about 30,100 records a day at 24/7, about 660 MB a year at 24/7, a
1 TB drive lasts about 1,400 years at 24/7.

Nothing else changed: the fish still swims free, remembers, sees, and
chooses, exactly as in v1.3.0.

## v1.3.0 — the fish chooses

Full choice-based autonomy. Nothing is forced any more.

- It sees a morsel and chooses whether to hunt it — weighted by what it
  sees and remembers (dead center in its eye view, food was good in that
  spot before, its past hunts paid off), but never forced. In a 10-minute
  run it saw food 14 times, hunted 10, ignored 4.
- It is near the anemone and chooses whether to rest there — more likely at
  its favourite rest spot, more likely if it has not rested for a while —
  but it can pass it by. In that run it rested 11 times and passed by 8.
- It can change its mind: food appears on its way to the anemone and it may
  go for it instead; the morsel leaves its view while it hunts and it may
  give up; a morsel may tempt it out of rest early.
- It chooses a new direction when it is done: wandering, checking where
  food showed up before, or visiting the anemone.

Every choice is recorded in `fish-life.jsonl` as a memory, so its choices
shape its future choices. The HUD shows the choice as a third line, in warm
amber: what it chose, and why.

Memory — the rate roughly DOUBLED, because choices are memories too. Every
choice is a `choice` event in the life file, and every hunt outcome is a
`choice_outcome` event (paid or not), so the fish remembers what it chose,
not just what happened to it. Measured in a 10-minute run: 209 records in
600 seconds.

- About 30,100 records a day running 24/7.
- Each record about 59 B as JSON, so about 660 MB a year at 24/7.
- On a 1 TB drive, its memory lasts about 1,400 years at 24/7.
- (v1.1.0 was about 15,120 records a day and 323 MB a year — the choices
  added about as many records again as the eats, rests and mode changes
  already made.)

In that 10-minute run it saw food 14 times, hunted 10, ignored 4; rested
11 times, passed the anemone by 8. A fish that hunts every time it sees
food is not choosing — it is still forced. This one is not.

## v1.2.0 — the fish sees

The fish sees now, out of its own eyes. A first-person view from its eye
position in the room, looking along its heading and pitch — the anemone
arms looming large when it is close, the gold morsel dead center when it
is hunting it.

It sees through the Vision Rune (NCO_VISION_RUNE_VR001, #11 in the 21
immutables): the view's features form a canonical token in the rune's own
shape, and the image is hashed (SHA-256) and bound to that token, so the
image is exactly what the fish saw, hash-checked. See `VISION-RUNE.md`.

New command: `python3 live_clownfish.py vision 12.0 eye.png --seed 1`
renders the eye view and saves the rune record next to it as `eye.json`.

Memory — UNCHANGED by vision. The eye views are rendered on demand and
are NOT saved as memories: nothing about what the fish sees goes into the
life file. The memory rate stays exactly at the v1.1.0 level: about 15,120
records a day at 24/7, about 323 MB a year at 24/7, a 1 TB drive lasts
about 2,900 years at 24/7.

## v1.1.0 — the fish remembers

The fish remembers. Every time it eats, rests somewhere, or changes what
it is doing, that is a memory, saved in `fish-life.jsonl` next to the
program — about 60 bytes per record, kept forever, nothing ever deleted.

It uses its memories: it checks the spots where food showed up before
first, and it rests at its favourite spot (the place it has rested at
most). When you close it and open it tomorrow, it is the same fish, just
older. The HUD shows how many memories it has, how old it is, and where
its favourite rest spot is.

Memory — measured from the live sim, not guessed. In a 120-second run it
recorded 21 memories.

- About 15,120 records a day running 24/7 (about 5,040 a day at 8 hours
  a day).
- Each record about 59 B as JSON (smallest 35 B, largest 65 B), so about
  323 MB a year at 24/7 (about 108 MB a year at 8 hours a day).
- On a 1 TB drive, its memory lasts about 2,900 years at 24/7 (about
  8,800 years at 8 hours a day).
- By kind, mode changes dominate: in that 120-second sample, 13 fish_mode
  (it changed what it was doing), 4 morsel_spawn, 3 morsel_eaten,
  1 morsel_faded.
- Compression does NOT help: the deflated mean is 62 B, bigger than the
  59 B plain — the zip overhead is bigger than the savings on records
  this small. So the life file stays plain JSON, one record per line.

## v1.0.0 — the working original

The first release: the live fish, working. It swims free in the room — a
live simulation, not a video, not a loop. It steers itself, wanders, visits
the anemone and rests among the arms, hunts a morsel when one appears, and
turns back at the room's edge. Every run is a different swim.

Built from sapozhkov's ASCII Lab clownfish: the fish geometry, the
renderer, the terminal player, the HUD and the code panel are his,
unchanged. What changed is the swimmer — the fixed 22-second loop was
replaced with a live fish that has its own state and steers itself — plus
a live anemone (50 arms × 14 joints, touch glow, plankton flash) and an
ARC room (16 entities, exported as AI-readable JSON).

Run it: `cd ascii-clownfish-live && sh run-live.sh`, then fullscreen the
terminal. Ctrl+C stops it.

Memory — none. This version has no memory: 0 records, nothing stored, the
fish starts fresh every run. What it did yesterday is gone.
