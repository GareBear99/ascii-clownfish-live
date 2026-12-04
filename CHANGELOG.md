# Changelog

Every version of the living clownfish, in order. Plain language: what
changed, what was fixed. Every new release gets an entry here.

## v1.3.1 — the fins are ASCII now

Fixed the fins. The body was clean orange and white ASCII with a clear
gradient, but the tail fin, the dorsal fin and the pectoral fins rendered
as dark, dense, flat shapes — solid blocks, not ASCII art. The cause: the
fins were drawn with thin line glyphs (`|`, `-`, `/`, `\`) while the body
uses the heavy shading letters. A line glyph covers about half as much of
its cell as a shading letter, so the fins looked about twice as dim as the
body at the same ink colour, with no gradient at all. The fix: the fins now
use the same shading letters as the body, chosen by their own brightness.
Same shape, same colours — only the letters changed.

Also fixed: the vision fallback line used an em dash the glyph atlas does
not have, so it would have crashed the renderer if the vision module ever
failed to load. It is a plain hyphen now.

The main GIF and the choice GIF were re-rendered from the fixed code, so
the front page shows the fixed fish. The eye GIF is unchanged — it is a
first-person view from the fish's own eyes, and its own fins are never in
it. The fix is also applied to the laptop ladder zips for every earlier
version (v1.0.0–v1.3.0), so no version shows the old dark fins.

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

## v1.1.0 — the fish remembers

The fish remembers. Every time it eats, rests somewhere, or changes what
it is doing, that is a memory, saved in `fish-life.jsonl` next to the
program — about 60 bytes per record, kept forever, nothing ever deleted.

It uses its memories: it checks the spots where food showed up before
first, and it rests at its favourite spot (the place it has rested at
most). When you close it and open it tomorrow, it is the same fish, just
older. The HUD shows how many memories it has, how old it is, and where
its favourite rest spot is.

Measured: about 15,000 memories a day running 24/7 (about 5,000 a day at
8 hours a day), about 323 MB a year at 24/7 — on a 1 TB drive its memory
lasts about 2,900 years at 24/7.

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
