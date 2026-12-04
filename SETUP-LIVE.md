# ASCII Clownfish — LIVE (not the video)

This one is alive. The fish swims on its own, it never repeats, and every
time you run it is a different swim. It is not the video — the video plays
when your Mac sits idle, this one you run when you want to watch the fish live.

## Run it

1. Open **Terminal** (in Applications, under Utilities).
2. Paste this and press Return:

```
cd ~/ascii-clownfish-live && sh run-live.sh
```

The first time, it installs two things it needs (numpy and Pillow). That is
one time only, then the fish starts.

3. Make the Terminal fullscreen for the full background effect: click the
green button at the top left of the Terminal window, or View > Enter Full
Screen. The fish needs a big window to show every letter.

4. Press **Ctrl+C** to stop it. Your Terminal goes back to normal.

## What you will see

The orange clownfish swimming around its anemone, in letters. It wanders on
its own, it goes and rests among the anemone's arms, and when a little morsel
shows up it goes for it flat out and eats it. The anemone's arms bend and
light up when the fish brushes past them. The bottom of the screen shows the
code that is driving the picture right now.

The top of the screen shows what the fish remembers: how many memories it
has, how old it is, and where its favourite rest spot is.

## He remembers you (well, his life)

The fish has a memory now. Everything he does — eating, resting, changing
what he is doing — is saved in a file called `fish-life.jsonl` in the same
folder. It never gets deleted. So when you close him and open him tomorrow,
he is the same fish, just a day older, with yesterday still in him. He
checks the spots where food showed up before first, and he goes back to the
resting spot he likes most. On the very first run he has no memories yet, so
he swims like he always did, and the memory grows from there.

## He sees now

The fish sees out of his own eyes now. A line under the memory line at the
top of the screen tells you what he is looking at — for example `sees
morsel 0.8m | cogs 0011110` when he is hunting the little gold morsel. It
works through the Vision Rune: his view is put through the rune's formula,
and the picture he sees is hash-checked, so what you see is exactly what he
saw. There is a short GIF of his eye view in the repo if you want to see it
without running him.

## If it is choppy

That is your Mac's speed, not the fish. The fish still swims at the right
speed, it just draws fewer frames. Make the Terminal window a bit smaller and
it will smooth out.

## The video screensaver is separate

The video I gave you before (the 22-second loop) is still in your Movies
folder, and Aerial still plays it when your Mac sits idle. This live one does
not replace it — it is the fish actually swimming, live, when you run it.

## Files on your Mac

Everything is in the folder `ascii-clownfish-live` in your home folder:

- `live_clownfish.py` — the live fish and the room
- `fish_vision.py` — the fish's vision (his eye view + the Vision Rune)
- `vision_rune_spec.json` — the Vision Rune's formula
- `VISION-RUNE.md` — how he sees, in plain language
- `terminal_player.py` — the thing that draws it in the Terminal
- `run-live.sh` — the launcher you run
- `README-LIVE.md` — the short technical notes
- `fish-life.jsonl` — the fish's life (appears after the first run; his memories — do not delete it, it is him)
