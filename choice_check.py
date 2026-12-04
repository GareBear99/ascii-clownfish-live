"""v1.3.0 choice check: run the live sim long, count what the fish chooses.

Also the memory round-trip: run 60 s with a life file, close, restart from
the same file, and check the memories / age / favourite rest / choice stats
carried over.

Run: ~/workspace/ascii-lab-venv/bin/python choice_check.py [seconds] [seed]
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import live_clownfish as lc

SECONDS = float(sys.argv[1]) if len(sys.argv) > 1 else 600.0
SEED = int(sys.argv[2]) if len(sys.argv) > 2 else 1
LIFE = "/tmp/choice-life.jsonl"

# --- long run: the choice distribution ---
lc.SIM = lc.LiveSim(seed=SEED)
for i in range(int(SECONDS * 60)):
    lc.SIM.step()
ch = dict(lc.SIM.choices)
life = lc.SIM.life
sight = ch.get("sightings", 0)
hunts = ch.get("hunt", 0)
ignores = ch.get("ignore", 0)
mix = round(hunts / max(hunts + ignores, 1), 2) if sight else None
print(f"--- {SECONDS:.0f}s seed {SEED}: choice distribution ---")
print(f"sightings (morsel seen, decision made): {sight}")
print(f"  hunt chosen: {hunts} | ignore chosen: {ignores} | hunt share: {mix}")
print(f"  rest chosen: {ch.get('rest', 0)} | pass chosen: {ch.get('pass', 0)}")
print(f"  give_up: {ch.get('give_up', 0)} | leave_rest: {ch.get('leave_rest', 0)}")
print(f"  wander: {ch.get('wander', 0)} | food_spot: {ch.get('food_spot', 0)} "
      f"| anemone: {ch.get('anemone', 0)}")
print(f"  hunts paid (ate): {ch.get('hunt_paid', 0)} | "
      f"hunt success rate: {life.hunt_success_rate()}")
print(f"life: {life.count} memories | age {life.base + lc.SIM.time:.1f}s | "
      f"favourite rest {life.favorite_rest()} | food spots {len(life.food)}")
print(f"choice_stats: {json.dumps(life.choice_stats)}")
lc.SIM.close()

# --- memory round-trip: 60 s with a life file, then restart from it ---
if os.path.exists(LIFE):
    os.remove(LIFE)
lc.SIM = lc.LiveSim(seed=SEED, life_path=LIFE)
lc.SIM.advance_to(60.0)
before = {"count": lc.SIM.life.count,
          "age": round(lc.SIM.life.base + lc.SIM.time, 1),
          "fav": (None if lc.SIM.life.favorite_rest() is None
                  else [round(float(x), 1) for x in lc.SIM.life.favorite_rest()]),
          "stats": json.loads(json.dumps(lc.SIM.life.choice_stats))}
lc.SIM.close()
lc.SIM2 = lc.LiveSim(seed=SEED, life_path=LIFE)
after = {"count": lc.SIM2.life.count,
         "age": round(lc.SIM2.life.base, 1),
         "fav": (None if lc.SIM2.life.favorite_rest() is None
                 else [round(float(x), 1) for x in lc.SIM2.life.favorite_rest()]),
         "stats": json.loads(json.dumps(lc.SIM2.life.choice_stats))}
lc.SIM2.close()
print("--- memory round-trip (60 s, restart) ---")
print(f"before: {before}")
print(f"after:  {after}")
ok = (before["count"] == after["count"] and abs(before["age"] - after["age"]) < 0.1
      and before["fav"] == after["fav"] and before["stats"] == after["stats"])
print("round-trip OK" if ok else "round-trip MISMATCH")
