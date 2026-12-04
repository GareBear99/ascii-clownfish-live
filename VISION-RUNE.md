# The Vision Rune — how the fish sees

## What the Vision Rune is

The Vision Rune is **NCO_VISION_RUNE_VR001**, #11 in the 21 immutables.
It is a mathematical formula: a finite identity drawn as a symbol.

Its canonical token is:

```
VR1|ORI=N|CENTER=1|COGS=1011001|CHORDS=03,26|EYE=56|CHK=PASS
```

- **ORI** — the orientation, the north notch: which way the rune faces.
- **CENTER** — the center dot: something is at the center, 1 or 0.
- **COGS** — 7 bits, one per cog around the ring: what is present in each sector.
- **CHORDS** — pairs of sectors that hold the same thing (here `0->3` and `2->6`).
- **EYE** — the sector pair where the eye looks (here sectors `5-6`).
- **CHK** — PASS when every feature was read cleanly.

The pipeline is:

```
drawing -> raster capture -> normalized finite feature extraction
-> VR-001 identity -> hash-verified bound image reconstruction
```

Mode: **retrieval**. Decode states: `RECONSTRUCT`, `HOLD`, `FAIL_CLOSED`.

## The bound image is not a random picture

This is the picture bound to the rune. It is what describes how we gave
the fish vision — the whole formula is right there in it, and that is the
point: you can look at it and not understand it, and you can look at it and
see that it is complete.

![The Vision Rune, IMG-VISION-001 — the picture bound to the rune](assets/IMG-VISION-001.png)

The rune is bound to this one specific image by its SHA-256 hash
(`5b703d044bd86aec688a263b07075d6f8746bff6b99de769fd4d9767a60bf94f`). The
rune reconstructs that exact picture and no other. If the hash does not
match, the decode is `FAIL_CLOSED` and no image is claimed. The rune does
not contain arbitrary unseen scene information — the image has to be
causally bound to it.

The full spec is in this repo: `vision_rune_spec.json`. The source is the
NCO package `NCO_VISION_RUNE_VR001_v1_0_COMPLETE`. The whole 6 MB package
is not copied here — the repo carries the formula, not the package.

## How the fish's vision uses it

The fish used to sense by checking coordinates. Now it sees: a first-person
view from its eye position in the room, looking along its heading and pitch
(`fish_vision.py`).

The rune's formula is applied to that live view, in the same shape as the
canonical token:

- **ORI** — the fish's heading, as a compass sector (N, NE, E, SE, S, SW,
  W, NW). The north notch is the fish's forward direction.
- **CENTER** — 1 when something is at the center of the view (within 6
  degrees of where the fish is looking), else 0.
- **COGS** — 7 bits, one per sector of the fish's 100° field of view: 1
  when something (anemone, rock, coral, morsel) is in that sector.
- **CHORDS** — pairs of sectors holding the same kind of thing, like the
  rune's `03,26`.
- **EYE** — the sector pair where the fish is looking (the look target's
  sector, plus its neighbour), like the rune's eye sector `5-6`.

Those features form a canonical token for the view, for example:

```
VR1|ORI=SE|CENTER=1|COGS=0011110|CHORDS=25,34|EYE=34|CHK=PASS
```

And the image the fish sees is hashed (SHA-256) and bound to that token —
exactly like the rune's bound image. So the reconstructed image is exactly
what the fish saw, hash-checked. If the hash does not match, the decode is
`FAIL_CLOSED`.

Every view has its own token, because every view is different — the fish
is free, so what it sees changes as it swims and turns.

## Seeing what the fish sees

- The HUD shows a vision line under the memory line:
  `sees morsel 0.8m | cogs 0011110` — what the fish is looking at, how far
  away it is, and the rune's 7 cogs for this view.
- `python3 live_clownfish.py vision <seconds> <view.png>` renders the
  fish's eye view at that time, and saves the rune record next to it as
  `<view>.json` (token, image hash, decode check).
- `live-clownfish-eye.gif` is a slice of the fish's eye view as it hunts —
  the gold morsel dead center, then the fish turning and the anemone arms
  looming large.
