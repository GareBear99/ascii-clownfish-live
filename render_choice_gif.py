"""Render the v1.3.0 choice GIF: the fish choosing, in the main view.

Two passes (the sim is deterministic given seed + life file, so they agree):
  A. Live 90 s to build a life file with real memories, then run a fresh
     sim (same seed + life) for 60 s and log every choice change with its
     time. Pick a 6 s window holding an IGNORE and a HUNT.
  B. Fresh sim again, render 60 main-view frames at 10 fps over that window.

Then build the GIF with ffmpeg (palette step in the shell, fish-heavy like
the v1.1.0 GIF).

Run: ~/workspace/ascii-lab-venv/bin/python render_choice_gif.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import live_clownfish as lc

LIFE = "/tmp/choice-gif-life.jsonl"
FRAMES = os.path.join(HERE, "choice-gif-frames")

# --- phase A: live 90 s, save the life ---
if os.path.exists(LIFE):
    os.remove(LIFE)
lc.SIM = lc.LiveSim(seed=1, life_path=LIFE)
lc.SIM.advance_to(90.0)
lc.SIM.close()
life = lc.FishLife(LIFE)
print(f"life built: {life.count} memories, age {life.base:.1f}s, "
      f"favourite rest {life.favorite_rest()}, food spots {len(life.food)}, "
      f"hunt success {life.hunt_success_rate()}")

# --- pass 1: fresh sim, log choice changes for 60 s ---
# (pass 1 loads a COPY of the life file: the sim appends to its life file
# as it runs, and pass 2 must start from the same 90 s of memories, so
# pass 2 loads the original untouched)
import shutil
LIFE1 = "/tmp/choice-gif-life-pass1.jsonl"
shutil.copyfile(LIFE, LIFE1)
lc.SIM = lc.LiveSim(seed=1, life_path=LIFE1)
events = []
last = None
for i in range(60 * 60):
    lc.SIM.step()
    cur = (lc.SIM.fish.choice, lc.SIM.fish.choice_why, lc.SIM.fish.mode)
    if cur != last:
        last = cur
        events.append({"t": round(lc.SIM.time, 2), "choice": cur[0],
                       "why": cur[1], "mode": cur[2]})
lc.SIM.close()
for e in events:
    print(f"  t={e['t']:5.1f} {e['choice']:10s} mode={e['mode']:10s} | {e['why']}")

# pick a 6 s window: start at an IGNORE that is followed by a HUNT within
# the window, so the GIF shows the fish saying no and then saying yes
t0 = None
for i, e in enumerate(events):
    if e["choice"] == "ignore":
        t0 = e["t"]
        hunt_after = any(x["choice"] == "hunt" and x["t"] <= t0 + 6.0
                         for x in events[i:])
        print(f"window t={t0:.1f}..{t0 + 6.0:.1f} (ignore at {e['t']}, "
              f"hunt follows: {hunt_after})")
        if hunt_after:
            break
if t0 is None:
    t0 = 2.0
    print("no ignore found in 60 s; falling back to t=2.0")

# --- pass 2: fresh sim, render 60 frames over the window ---
os.makedirs(FRAMES, exist_ok=True)
for f in os.listdir(FRAMES):
    os.remove(os.path.join(FRAMES, f))
lc.SIM = lc.LiveSim(seed=1, life_path=LIFE)
for i in range(60):
    t = t0 + i * 0.1
    im = lc.frame(t)
    im.save(os.path.join(FRAMES, f"f{i:04d}.png"))
    if i in (0, 10, 30, 59):
        st = lc.SIM.state()
        print(f"t={t:.1f}: mode={lc.SIM.fish.mode} chose {st['choice']} - "
              f"{st['choice_why']} | sees {st['sees']} {st['sees_dist']}")
lc.SIM.close()
print(f"DONE: 60 frames in {FRAMES}, window t={t0:.1f}..{t0 + 6.0:.1f}")
