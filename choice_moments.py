"""v1.3.0: find the choice moments (ignores, passes, give-ups) in a long run,
so the GIF can show the fish choosing. Also pixel-diff the verify frames
for the nothing-static check.

Run: ~/workspace/ascii-lab-venv/bin/python choice_moments.py
"""
import json
import os
import sys

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import live_clownfish as lc

# --- scan 300 s, log every choice with its time ---
lc.SIM = lc.LiveSim(seed=1)
events = []
prev_count = 0
for i in range(300 * 60):
    lc.SIM.step()
    # the life file is in-memory here; read choices from the sim counters
    # is not enough (no times) — instead watch the fish's choice text change
    cur = (lc.SIM.fish.choice, lc.SIM.fish.choice_why)
    if not hasattr(lc.SIM, "_last_choice"):
        lc.SIM._last_choice = cur
    if cur != lc.SIM._last_choice:
        lc.SIM._last_choice = cur
        events.append({"t": round(lc.SIM.time, 2), "choice": cur[0],
                       "why": cur[1], "mode": lc.SIM.fish.mode,
                       "pos": [round(float(x), 2) for x in lc.SIM.fish.p],
                       "morsel": (None if lc.SIM.morsel is None
                                  else [round(float(x), 2)
                                        for x in lc.SIM.morsel["pos"]])})
lc.SIM.close()
print(f"{len(events)} choice changes in 300 s")
for e in events:
    if e["choice"] in ("ignore", "pass", "give_up"):
        print(f"  t={e['t']:6.1f} {e['choice']:8s} mode={e['mode']:10s} "
              f"pos={e['pos']} morsel={e['morsel']} | {e['why']}")
print("--- all choices (first 40) ---")
for e in events[:40]:
    print(f"  t={e['t']:6.1f} {e['choice']:10s} mode={e['mode']:10s} | {e['why']}")

# --- nothing static: pixel diffs of the 70 s verify frames ---
frames = sorted(f for f in os.listdir(os.path.join(HERE, "verify", "seed1-v13"))
                if f.startswith("frame_") and f.endswith(".png"))
print("--- frame pixel diffs (verify/seed1-v13) ---")
prev = None
for f in frames:
    im = np.asarray(Image.open(os.path.join(HERE, "verify", "seed1-v13", f)).convert("L"), float)
    if prev is not None:
        print(f"  {prev_name} -> {f}: mean abs diff {np.abs(im - prev).mean():.2f} / 255")
    prev, prev_name = im, f
# --- eye view diffs ---
eyes = sorted(f for f in os.listdir(os.path.join(HERE, "verify", "seed1-v13"))
              if f.startswith("eye_") and f.endswith(".png"))
prev = None
for f in eyes:
    im = np.asarray(Image.open(os.path.join(HERE, "verify", "seed1-v13", f)).convert("L"), float)
    if prev is not None:
        print(f"  eye {prev_name} -> {f}: mean abs diff {np.abs(im - prev).mean():.2f} / 255")
    prev, prev_name = im, f
