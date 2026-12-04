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
- `terminal_player.py` — the thing that draws it in the Terminal
- `run-live.sh` — the launcher you run
- `README-LIVE.md` — the short technical notes
