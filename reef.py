"""The living reef, minnow build: the clownfish and his school of minnows.

Built on the clownfish engine, reusing it as-is: this module only READS
live_clownfish. The minnows live in the same room and are drawn into the
same grid/frame, with the same projection, depth and glyphs.

  - Minnows: 7 fish, black and white stripes, fast darting, real
    schooling (cohesion + alignment + separation), skittish (darts away
    from the clownfish, hides in the coral), memory via the school's
    ONE MinnowMemoryBank. Feeding: the fish food piece is devoured
    COLLECTIVELY - the whole school must ping a nibble on it to devour
    the whole, nobody finishes it alone. A minnow that has not nibbled
    food eats PLANKTON instead (the glow motes): whoever missed the
    piece grazes the glow, nobody goes hungry. Fed minnows leave the
    plankton alone. Devour spots and plankton spots both go in the
    bank: the school learns together.
  - Plankton hangs in the water, glow motes that flash brighter as a
    fish rushes by, and the clownfish sheds a wake of sparks behind
    his tail when he swims fast.

Memory - minnows ONLY are collective:
  - The minnows share ONE memory bank unit (MinnowMemoryBank): one bank,
    one store, for the whole school as a unit. Every minnow reads from
    it and writes to it.
  - The clownfish keeps his OWN individual FishLife (clownfish-life.jsonl).
  - reef-life.jsonl is the reef's RECORD: one append-only log of what
    happened, for the record, not a choice memory for any creature.

Counts + CLI: reef-counts.json holds the counts, and
`python3 reef.py minnows add|remove|set|...` changes them.
`python3 reef.py live --camera minnows` runs it live in the terminal.
"""
import hashlib
import json
import math
import os
import sys

import numpy as np
from PIL import Image, ImageDraw

def _find_repo():
    """Where live_clownfish.py lives. No hardcoded path: the reef runs on
    the VM (the repo clone next to this folder) and on the Mac mini (the
    clownfish live folder), so look in every place it can be, in order.
    ASCII_CLOWNFISH_REPO overrides all of them."""
    env = os.environ.get("ASCII_CLOWNFISH_REPO") or os.environ.get("CLOWNFISH_REPO")
    here = os.path.dirname(os.path.abspath(__file__))
    candidates = []
    if env:
        candidates.append(env)
    candidates += [
        here,
        os.path.join(here, "ascii-clownfish-live-repo"),
        os.path.join(here, "ascii-clownfish-live"),
        os.path.expanduser("~/workspace/ascii-clownfish-live-repo"),
        os.path.expanduser("~/workspace/ascii-clownfish-live"),
        "/Users/gary/ascii-clownfish-live",
        os.path.expanduser("~/ascii-clownfish-live"),
        "/home/hatch/workspace/ascii-clownfish-live-repo",
    ]
    for c in candidates:
        if os.path.isfile(os.path.join(c, "live_clownfish.py")):
            return c
    return candidates[0] if env else "/home/hatch/workspace/ascii-clownfish-live-repo"


REPO = _find_repo()
if REPO not in sys.path:
    sys.path.insert(0, REPO)

import live_clownfish as lc

HERE = os.path.dirname(os.path.abspath(__file__))
STEP = lc.STEP
FLOOR = lc.FLOOR

# ---------------------------------------------------------------------------
# camera override: the engine's camera follows the clownfish, and the
# clownfish is rarely near the school — so a preview that
# uses the default camera shows an empty room where the new creatures
# should be. For previews, the camera can be pointed at a subject instead:
# set_camera(target, zoom) centres the view on target (a world point, or a
# callable returning one — so it can track a moving school) and scales the zoom. The override applies to BOTH grid() (via a
# temporary patch of lc.swimmer in reef_frame) and ReefProjector, so the
# clownfish's own parts and the reef creatures project through the same
# camera. Only the camera keys change — the fish pose, the HUD and the sim
# itself are untouched. Call set_camera() with no arguments to clear it.
# ---------------------------------------------------------------------------
_CAMERA_OVERRIDE = None


def set_camera(target=None, zoom=None):
    global _CAMERA_OVERRIDE
    if target is None and zoom is None:
        _CAMERA_OVERRIDE = None
    else:
        _CAMERA_OVERRIDE = {"target": target, "zoom": zoom}


def _override_state(st):
    """Apply the camera override to a state dict (a copy), or return st
    unchanged when no override is set. grid() turns cam_y into
    0.62 * cam_y - 0.10, so the override stores (target_y + 0.10) / 0.62
    to land the camera centre exactly on the target."""
    if _CAMERA_OVERRIDE is None:
        return st
    st = dict(st)
    tgt = _CAMERA_OVERRIDE.get("target")
    if tgt is not None:
        p = tgt() if callable(tgt) else np.asarray(tgt, float)
        st["cam_x"] = float(p[0])
        st["cam_y"] = (float(p[1]) + 0.10) / 0.62
        st["cam_z"] = float(p[2])
        st["lead"] = 0.0
    if _CAMERA_OVERRIDE.get("zoom") is not None:
        st["zoom"] = float(_CAMERA_OVERRIDE["zoom"])
    return st


# colours (lc.rgb returns 0..1 float arrays, like the engine uses)
MINNOW_WHITE = lc.rgb(250, 248, 240)
MINNOW_BLACK = lc.rgb(25, 25, 30)
REEF_HUD = np.array([150, 200, 170]) / 255

# background glyphs: cells the minnows may paint over. The fish body,
# anemone arms and rocks use heavier letters, so they are never
# overwritten; water and motes are fair game.
_BG = {0}
for _ch in ".*~/+:;,":
    _BG.add(lc.glyph_id(_ch))

# the plankton glyphs: an eaten mote's cell is cleared in reef's draw
_MOTE_GLYPHS = {lc.glyph_id(_ch) for _ch in ".+*"}

# counts: how many of each creature the reef has. They live in
# reef-counts.json, so a count Gary sets from the command line is still
# there on the next sim run. ReefSim reads them at construction.
# ---------------------------------------------------------------------------
COUNTS_FILE = os.path.join(HERE, "reef-counts.json")
CLOWNFISH_LIFE = os.path.join(HERE, "clownfish-life.jsonl")
DEFAULT_COUNTS = {"minnows": 7, "clownfish": 1}
COUNT_LIMITS = {"minnows": (0, 30), "clownfish": (0, 1)}


def load_counts():
    """The counts Gary set, or the defaults if he never set any."""
    try:
        with open(COUNTS_FILE, encoding="utf-8") as fh:
            counts = dict(DEFAULT_COUNTS)
            counts.update(json.load(fh))
    except (FileNotFoundError, ValueError):
        return dict(DEFAULT_COUNTS)
    for k, (lo, hi) in COUNT_LIMITS.items():
        try:
            counts[k] = max(lo, min(hi, int(counts.get(k, DEFAULT_COUNTS[k]))))
        except (TypeError, ValueError):
            counts[k] = DEFAULT_COUNTS[k]
    return counts


def save_counts(counts):
    with open(COUNTS_FILE, "w", encoding="utf-8") as fh:
        json.dump({k: int(counts[k]) for k in DEFAULT_COUNTS}, fh, indent=1)
        fh.write("\n")
    return counts



class ReefLife(lc.FishLife):
    """The reef's RECORD. One append-only life file for the reef - every
    event lands in it, so the record of what happened is in one place.
    It is a record, NOT a choice memory: no creature draws its choices
    from it. The clownfish reads his own FishLife and the minnows read
    their school's one MinnowMemoryBank."""


# the projector: the same camera math as live_clownfish.grid(), so the new
# creatures land in the same place the clownfish's own parts do.
# ---------------------------------------------------------------------------
class ReefProjector:
    """Replicates grid()'s camera exactly (orbit swing, tilt, zoom, pull-back)
    for a given row count, so reef creatures project onto the same pixels."""

    def __init__(self, rows):
        st = _override_state(lc.SIM.state())
        which = 0 if rows == lc.ROWS_CODE else 1
        scale = lc.LAYOUT["scale"][which]
        self.mid_y = lc.LAYOUT["mid"][which]
        cam_x = st["cam_x"]
        cam_y = 0.62 * st["cam_y"] - 0.10
        lead = 0.11 * st["lead"]
        scale = scale * st["zoom"]
        self.swing = lc.ORBIT * (cam_x - lc.PIVOT[0])
        self.tilt = -lc.TILT * (cam_y - 0.15)
        aim = np.array([cam_x + lead, cam_y, st["cam_z"]])
        if self.swing or self.tilt:
            self.centre = self._view(aim[None])[0]
        else:
            self.centre = np.array([cam_x + lead, cam_y, 0.0])
        near = self._view(np.array([[cam_x, cam_y, st["cam_z"]]]))[0, 2]
        self.scale = scale * ((lc.CAM_D + near) / lc.CAM_D) ** 0.85

    def _view(self, v):
        if self.swing == 0.0 and self.tilt == 0.0:
            return v
        return lc.rot_x(lc.rot_y(v - lc.PIVOT, self.swing), self.tilt) + lc.PIVOT

    def project(self, pts):
        """World points (N, 3) -> (sx, sy, shrink) in pixels, like grid()."""
        v = self._view(np.atleast_2d(np.asarray(pts, float)))
        shrink = self.scale * lc.CAM_D / (lc.CAM_D + v[:, 2])
        sx = lc.W / 2 + shrink * (v[:, 0] - self.centre[0])
        sy = self.mid_y - shrink * (v[:, 1] - self.centre[1])
        return sx, sy, shrink


def _depth_tone(ink, z):
    """The engine's depth rule: far things darker and softer. Returns
    (ink, soften) for a world depth z."""
    soft = float(np.clip((z - lc.DEPTH_NEAR) / (lc.DEPTH_FAR - lc.DEPTH_NEAR), 0.0, 1.0))
    ink = np.asarray(ink, float) * (1.0 - lc.DEPTH_DARK * soft)
    soften = soft > 1.0 - 0.5 * lc.DEPTH_BLUR
    return np.clip(ink, 0, 1), soften


def _soften_glyph(g):
    return int(lc.SOFT_G[g])




class MinnowMemoryBank:
    def __init__(self, life_path=None):
        self.food = {}      # rounded pos -> {"n": times, "by": minnow idx, "lt": last seen}
        self.safe = {}      # rounded pos -> {"n": times, "by": minnow idx}
        self.threats = {}   # rounded pos -> {"n": times, "by": minnow idx}
        self.plankton = {}  # rounded pos -> {"n": times, "by": minnow idx, "lt": last}
        self.life_path = life_path
        if life_path is not None:
            self.replay()

    @staticmethod
    def _key(pos):
        return tuple(round(float(x), 1) for x in pos)

    def note_food(self, pos, by, lt=0.0):
        slot = self.food.setdefault(self._key(pos), {"n": 0, "by": by, "lt": 0.0})
        slot["n"] += 1
        slot["by"] = by
        slot["lt"] = max(slot["lt"], float(lt))

    def note_plankton(self, pos, by, lt=0.0):
        slot = self.plankton.setdefault(self._key(pos),
                                        {"n": 0, "by": by, "lt": 0.0})
        slot["n"] += 1
        slot["by"] = by
        slot["lt"] = max(slot["lt"], float(lt))

    def note_safe(self, pos, by, lt=0.0):
        slot = self.safe.setdefault(self._key(pos), {"n": 0, "by": by})
        slot["n"] += 1
        slot["by"] = by

    def note_threat(self, pos, by, lt=0.0):
        slot = self.threats.setdefault(self._key(pos), {"n": 0, "by": by})
        slot["n"] += 1
        slot["by"] = by

    def favorite_food_entry(self):
        """The food spot the school knows best: (pos, {"n", "by", "lt"}).
        "by" is the minnow that put it there most recently — so a choice
        that uses it can say which minnow the school learned it from."""
        if not self.food:
            return None, None
        key = max(self.food, key=lambda k: (self.food[k]["n"], self.food[k]["lt"]))
        return np.array(key, float), self.food[key]

    def favorite_food(self):
        pos, _ = self.favorite_food_entry()
        return pos

    def favorite_safe(self):
        if not self.safe:
            return None
        key = max(self.safe, key=lambda k: self.safe[k]["n"])
        return np.array(key, float)

    def replay(self):
        """Rebuild the bank from the reef's record: only the minnows' own
        events. A torn line from a crash is skipped, like FishLife.load."""
        try:
            with open(self.life_path, encoding="utf-8") as fh:
                for line in fh:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        r = json.loads(line)
                    except ValueError:
                        continue
                    ev, pos = r.get("event"), r.get("pos")
                    if pos is None:
                        continue
                    by = r.get("by", -1)
                    lt = float(r.get("lt", 0.0))
                    if ev in ("minnow_nibble", "minnow_devour"):
                        self.note_food(pos, by, lt)
                    elif ev == "minnow_plankton":
                        self.note_plankton(pos, by, lt)
                    elif ev == "minnow_safe":
                        self.note_safe(pos, by, lt)
                    elif ev == "minnow_threat":
                        self.note_threat(pos, by, lt)
        except (FileNotFoundError, TypeError):
            pass


# ---------------------------------------------------------------------------
# the minnows: 7 fish, fast, darting, schooling
# ---------------------------------------------------------------------------
class Minnow:
    BODY = 0.28
    CRUISE = 0.55
    BURST = 1.6
    MAX_SPEED = 1.7

    def __init__(self, rng, pos, vel, idx=0):
        self.rng = rng
        self.idx = idx              # which minnow this is, in the school
        self.p = np.asarray(pos, float)
        self.v = np.asarray(vel, float)
        self.a = float(np.arctan2(self.v[2], self.v[0])) if np.linalg.norm(self.v) > 1e-6 else 0.0
        self.th = 0.0
        self.burst_t = 0.0
        self.dart_t = rng.uniform(2.5, 7.0)
        self.nibble_t = 0.0
        # feeding state (Gary, 2026-12-04): fed_until is when this
        # minnow last nibbled food (a ping on the piece feeds ~25 s, a
        # plankton mote ~12 s). Hungry = past it. Only a hungry minnow
        # that has not nibbled the piece eats plankton.
        self.fed_until = -1.0
        self.mote_idx = None    # the glow mote it is darting to, if any

    def steer(self, dt, school, sim):
        # --- schooling: cohesion (to the centre) + alignment (with the
        # neighbours) + separation (don't crowd). ---
        centre = school.centre()
        avg_v = school.avg_vel(self)
        acc = np.zeros(3)
        to_centre = centre - self.p
        d = float(np.linalg.norm(to_centre))
        if d > 0.05:
            acc += 0.5 * to_centre / d
        acc += 0.7 * (avg_v - self.v)
        for other in school.fish:
            if other is self:
                continue
            diff = self.p - other.p
            dd = float(np.linalg.norm(diff))
            if 0.01 < dd < 0.25:
                # capped: uncapped separation blows the school apart at
                # close range and they can never converge on the piece
                acc += diff / dd * min(1.5 / dd, 3.0)
        # school mode steers the whole school. Food is a live morsel when
        # there is one — and when there isn't, it is the spot the BANK
        # remembers: a food spot another minnow put in the bank. That is
        # the collective memory working: this minnow steers to a place it
        # never found itself, because the school learned it together.
        if school.mode == "food":
            if sim.sim.morsel is not None:
                to = sim.sim.morsel["pos"] - self.p
                dd = max(float(np.linalg.norm(to)), 1e-6)
                # the collective mechanic: minnows who still need their
                # ping get the priority lane; pingers ease off so they
                # don't crowd the piece and block the rest
                acc += (1.7 if self.idx not in school.pings else 0.35) * to / dd
            elif school.food_target is not None:
                to = school.food_target - self.p
                dd = max(float(np.linalg.norm(to)), 1e-6)
                acc += 0.9 * to / dd
        elif school.mode == "hide":
            to = school.hide_spot - self.p
            dd = max(float(np.linalg.norm(to)), 1e-6)
            acc += 1.1 * to / dd
        elif school.mode == "school" and self.mote_idx is not None:
            # plankton fallback: this hungry minnow missed the piece,
            # so it darts to a glow mote — still inside the school's
            # cohesion, just leaning out to graze
            to = school.mote_pos(sim, self.mote_idx) - self.p
            dd = max(float(np.linalg.norm(to)), 1e-6)
            acc += 0.9 * to / dd
        # wander: a little noise, so the school never looks marching
        acc += 0.25 * np.array([self.rng.normal(), 0.3 * self.rng.normal(),
                                self.rng.normal()])
        # soft bounds: turn home near the room's edge, like the clownfish
        out = (np.maximum(lc.LiveFish.SOFT_MIN - self.p, 0)
               + np.maximum(self.p - lc.LiveFish.SOFT_MAX, 0))
        pull = float(np.clip(np.linalg.norm(out) / 0.4, 0, 1))
        if pull > 0:
            to_home = lc.LiveFish.HOME - self.p
            acc += 2.0 * pull * to_home / max(float(np.linalg.norm(to_home)), 1e-6)
        # --- darting: quick turns, sudden bursts, then a glide. ---
        self.dart_t -= dt
        if self.dart_t <= 0:
            fwd = np.array([np.cos(self.a), 0.0, np.sin(self.a)])
            self.v = self.v + fwd * 1.0
            self.burst_t = 0.45
            self.dart_t = self.rng.uniform(2.5, 7.0)
            sim.note_dart()
        if self.burst_t > 0:
            self.burst_t -= dt
            target_speed = self.BURST
        else:
            target_speed = self.CRUISE
        self.v = self.v + acc * dt
        speed = float(np.linalg.norm(self.v))
        if speed > 1e-6:
            want = target_speed if speed < target_speed else speed
            want = min(want, self.MAX_SPEED)
            self.v = self.v / speed * (speed + (want - speed) * min(1.0, 2.0 * dt))
        self.v = np.clip(self.v, -self.MAX_SPEED, self.MAX_SPEED)
        self.p = self.p + self.v * dt
        clamped = np.clip(self.p, lc.LiveFish.BOX_MIN, lc.LiveFish.BOX_MAX)
        if not np.array_equal(clamped, self.p):
            self.p = clamped
            self.v *= 0.5
        if float(np.linalg.norm(self.v)) > 0.05:
            self.a = float(np.arctan2(self.v[2], self.v[0]))
            self.th = float(np.clip(np.arcsin(np.clip(self.v[1] / max(float(np.linalg.norm(self.v)), 1e-6), -0.6, 0.6)), -0.6, 0.6))
        # --- the fish food piece: ping a nibble on it (Gary,
        # 2026-12-04). One ping per minnow per piece; the piece is
        # devoured only when the WHOLE school has pinged — see
        # MinnowSchool.ping. The ping feeds this minnow and goes into
        # the BANK, so the whole school learns the spot. ---
        m = sim.sim.morsel
        if m is not None:
            school._track_piece(sim)
            if (self.idx not in school.pings
                    and float(np.linalg.norm(m["pos"] - self.p)) < 0.17):
                school.ping(self, sim)


class MinnowSchool:
    HIDE_SPOT = np.array([-2.25, FLOOR + 0.45, 0.85])   # in the coral

    def __init__(self, rng, n=7, life_path=None):
        self.rng = rng
        # ONE bank for the whole school: the school is the unit, the bank
        # is the unit's memory. Every minnow reads and writes this one.
        self.bank = MinnowMemoryBank(life_path)
        self.fish = []
        self._next_idx = 0
        self._centre = np.array([0.3, 0.1, -0.2])
        self.food_target = None     # the bank's remembered food spot, when
        # the school is going back to it (no live morsel in sight)
        for _ in range(n):
            self._spawn_fish()
        self.mode = "school"        # school | food | hide
        # the piece + plankton (Gary, 2026-12-04): pings on the live
        # piece (devoured when every minnow has pinged), eaten motes
        # waiting to regrow, and the counters that prove the design
        self.piece_id = None
        self.pings = set()
        self.devoured = 0
        self.plankton_eaten = {}    # mote idx -> regrow time
        self.plankton_total = 0
        self.plankton_by_fed = 0    # must stay 0: fed minnows don't
        self.decide_t = 0.0
        self.startle_cooldown = 0.0
        self.startles = []          # times of recent startles, for the hide call
        self.hide_t = 0.0
        self.hide_spot = self.HIDE_SPOT

    def _spawn_fish(self):
        centre = np.array([0.3, 0.1, -0.2])
        pos = centre + self.rng.normal(0, 0.15, 3)
        pos = np.clip(pos, lc.LiveFish.BOX_MIN + 0.1, lc.LiveFish.BOX_MAX - 0.1)
        vel = self.rng.normal(0, 0.2, 3)
        f = Minnow(self.rng, pos, vel, idx=self._next_idx)
        self._next_idx += 1
        self.fish.append(f)
        return f

    def add_fish(self, k):
        """Add k minnows to the school (the CLI's `minnows add k`)."""
        for _ in range(int(k)):
            self._spawn_fish()

    def remove_fish(self, k):
        """Remove k minnows from the school (the CLI's `minnows remove k`).
        Indices are never reused: the bank remembers which minnow learned
        what, so a minnow that leaves keeps its number."""
        for _ in range(min(int(k), len(self.fish))):
            self.fish.pop()

    def centre(self):
        if not self.fish:
            return self._centre.copy()
        self._centre = np.mean([f.p for f in self.fish], axis=0)
        return self._centre

    def avg_vel(self, skip):
        vs = [f.v for f in self.fish if f is not skip]
        if not vs:
            return np.zeros(3)
        return np.mean(vs, axis=0)

    def spread(self):
        """(rms, max) distance of the fish from the school centre, in metres.
        A school stays together: both stay bounded, they never scatter."""
        if not self.fish:
            return 0.0, 0.0
        c = self.centre()
        ds = [float(np.linalg.norm(f.p - c)) for f in self.fish]
        return float(np.sqrt(np.mean(np.square(ds)))), float(max(ds))

    # --- feeding: the piece devoured together, plankton fallback ---
    def mote_pos(self, sim, idx):
        return lc.MOTES[idx] + sim.sim.anemone.off[idx]

    def ping(self, fish, sim):
        """One minnow pings its nibble on the piece. When the WHOLE
        school has pinged, the piece is devoured — together, as a
        unit, never by one minnow alone."""
        m = sim.sim.morsel
        self.pings.add(fish.idx)
        fish.fed_until = sim.time + 25.0
        fish.mote_idx = None
        self.bank.note_food(m["pos"], by=fish.idx, lt=sim.time)
        sim.receipt("minnow_nibble", by=fish.idx, pings=len(self.pings),
                    needed=len(self.fish),
                    pos=[round(float(x), 2) for x in m["pos"]])
        sim.events.append({"t": round(sim.time, 2),
                           "event": "minnow_nibble", "by": fish.idx})
        if self.fish and all(f.idx in self.pings for f in self.fish):
            self._devour(fish, sim)

    def _devour(self, last_fish, sim):
        m = sim.sim.morsel
        pos = m["pos"].copy()
        # mirror the engine's eaten transition (crumbs burst, usual gap
        # before the next piece) from reef code: engine files untouched,
        # and no clownfish receipt is faked — this devour is the
        # school's, recorded in the reef record and the bank
        sim.sim.morsel_eaten = {"pos": pos, "t": sim.time}
        sim.sim.morsel = None
        sim.sim.next_morsel_at = self.rng.uniform(lc.PREY_MIN_GAP,
                                                  lc.PREY_MAX_GAP)
        self.devoured += 1
        self.bank.note_food(pos, by=last_fish.idx, lt=sim.time)
        sim.receipt("minnow_devour", by=last_fish.idx,
                    pings=len(self.pings), needed=len(self.fish),
                    devoured=self.devoured,
                    pos=[round(float(x), 2) for x in pos])
        sim.events.append({"t": round(sim.time, 2),
                           "event": "minnow_devour"})
        self.piece_id, self.pings = None, set()

    def _choose_mote(self, sim, fish):
        """Nearest live glow mote for a hungry minnow, biased toward
        motes near plankton spots the BANK remembers the school fed
        at. None if no mote is close enough to bother."""
        pts = lc.MOTES + sim.sim.anemone.off
        d = np.linalg.norm(pts - fish.p, axis=1)
        if self.plankton_eaten:
            d[list(self.plankton_eaten)] = np.inf
        for key in self.bank.plankton:
            near = np.linalg.norm(pts - np.array(key, float), axis=1) < 0.5
            d[near] -= 0.15
        idx = int(np.argmin(d))
        return idx if d[idx] < 1.2 else None

    def _eat_mote(self, sim, fish):
        idx = fish.mote_idx
        pos = self.mote_pos(sim, idx)
        if sim.time <= fish.fed_until:
            self.plankton_by_fed += 1   # must stay 0
        self.plankton_eaten[idx] = sim.time + self.rng.uniform(30.0, 60.0)
        self.plankton_total += 1
        fish.fed_until = sim.time + 12.0
        fish.mote_idx = None
        self.bank.note_plankton(pos, by=fish.idx, lt=sim.time)
        sim.receipt("minnow_plankton", by=fish.idx,
                    pos=[round(float(x), 2) for x in pos])
        sim.events.append({"t": round(sim.time, 2),
                           "event": "minnow_plankton", "by": fish.idx})

    def _track_piece(self, sim):
        """Piece identity: a new piece resets the pings, a gone piece
        clears them. Called from the feeding step and from a minnow's
        ping check, so the piece is tracked whenever it is there."""
        m = sim.sim.morsel
        if m is None:
            if self.piece_id is not None:
                self.piece_id, self.pings = None, set()
        elif id(m) != self.piece_id:
            self.piece_id, self.pings = id(m), set()

    def _feeding_step(self, sim):
        """Plankton regrowth and the fallback: hungry minnows who have
        not nibbled food dart to glow motes. Never in food mode (the
        piece comes first — it needs every ping) and never in hide
        mode (safety first)."""
        self._track_piece(sim)
        m = sim.sim.morsel
        # collective commitment: once one minnow has pinged the piece
        # (or is right at it), the whole school knows and converges to
        # finish it together — it needs every ping
        if (m is not None and self.mode != "hide" and self.fish
                and (self.pings or min(float(np.linalg.norm(
                    m["pos"] - f.p)) for f in self.fish) < 1.2)):
            self.mode = "food"
            self.food_target = None
        for idx in [i for i, t in self.plankton_eaten.items()
                    if sim.time >= t]:
            del self.plankton_eaten[idx]
        for f in self.fish:
            if sim.time <= f.fed_until or self.mode != "school":
                f.mote_idx = None
                continue
            if f.mote_idx is None or f.mote_idx in self.plankton_eaten:
                f.mote_idx = self._choose_mote(sim, f)
            if f.mote_idx is not None and float(np.linalg.norm(
                    self.mote_pos(sim, f.mote_idx) - f.p)) < 0.07:
                self._eat_mote(sim, f)

    def _sees_morsel(self, sim):
        # full eye view like the clownfish: 100 degrees wide, within 5 m.
        if not self.fish:
            return None
        m = sim.sim.morsel
        if m is None:
            return None
        c = self.centre()
        to = m["pos"] - c
        d = float(np.linalg.norm(to))
        if d > 5.0:
            return None
        heading = float(np.mean([f.a for f in self.fish]))
        fwd = np.array([np.cos(heading), np.sin(heading)])
        side = np.array([-np.sin(heading), np.cos(heading)])
        horiz = np.array([to[0], to[2]])
        b = float(np.degrees(np.arctan2(horiz @ side, horiz @ fwd)))
        if abs(b) > 50.0:
            return None
        return {"target": "morsel", "dist": d, "bearing": round(b, 1)}

    def step(self, dt, sim):
        self.decide_t -= dt
        self.startle_cooldown -= dt
        self.hide_t -= dt
        if self.hide_t <= 0 and self.mode == "hide":
            self.mode = "school"
            self.food_target = None
        # --- skittish: the clownfish looms, the school darts away. ---
        clown = sim.sim.fish.p
        if self.startle_cooldown <= 0 and self.fish:
            if float(np.linalg.norm(clown - self.centre())) < 0.45:
                away = self.centre() - clown
                away = away / max(float(np.linalg.norm(away)), 1e-6)
                for f in self.fish:
                    f.v = f.v + away * 1.2
                    f.burst_t = 0.5
                self.startle_cooldown = 5.0
                self.startles.append(sim.time)
                self.startles = [t for t in self.startles if sim.time - t < 20.0]
                # the threat goes into the BANK: the whole school learns
                # where the clownfish loomed, not just the minnow nearest it.
                nearest = min(self.fish, key=lambda f: float(np.linalg.norm(f.p - clown)))
                self.bank.note_threat(clown, by=nearest.idx, lt=sim.time)
                sim.receipt("minnow_startle", by=nearest.idx,
                            dist=round(float(np.linalg.norm(clown - self.centre())), 2))
                sim.events.append({"t": round(sim.time, 2), "event": "minnow_startle"})
                if len(self.startles) >= 2:
                    # startled twice in 20 s: hide in the coral for a while.
                    # Where? The safe spot the BANK remembers, if the school
                    # has learned one — otherwise the coral hide spot.
                    safe = self.bank.favorite_safe()
                    self.hide_spot = safe if safe is not None else self.HIDE_SPOT
                    self.bank.note_safe(self.hide_spot, by=nearest.idx, lt=sim.time)
                    sim.receipt("minnow_safe", by=nearest.idx,
                                pos=[round(float(x), 2) for x in self.hide_spot])
                    self.mode = "hide"
                    self.hide_t = 6.0
        # --- choice, fast: school, dart to food, hide. The food choice
        # reads the BANK: with no live morsel in sight, the school can
        # still go back to a food spot another minnow learned. ---
        if self.decide_t <= 0:
            self.decide_t = 2.0
            seen = self._sees_morsel(sim)
            if (self.mode != "hide" and sim.sim.morsel is not None
                    and self.pings):
                pick = "food"
                why = (f"finishing the piece together "
                       f"({len(self.pings)}/{len(self.fish)} pinged)")
                self.mode = "food"
                self.food_target = None
            elif self.mode == "hide":
                pick, why = "hide", "startled twice, hiding in the coral"
            elif seen is not None:
                pick, why = "food", f"saw morsel {seen['dist']:.1f}m, darting to it"
                self.mode = "food"
                self.food_target = None
            else:
                spot, info = self.bank.favorite_food_entry()
                if spot is not None and self.rng.random() < 0.5:
                    pick = "food"
                    why = (f"back to a food spot minnow {info['by']} found "
                           f"({info['n']}x in the bank)")
                    self.mode = "food"
                    self.food_target = spot
                    sim.receipt("minnow_bank_food", learned_by=info["by"],
                                pos=[round(float(x), 2) for x in spot])
                else:
                    pick, why = "school", "staying with the school"
                    if self.mode != "hide":
                        self.mode = "school"
                    self.food_target = None
            sim.receipt("minnow_choice", chose=pick, why=why)
        self._feeding_step(sim)
        for f in self.fish:
            f.steer(dt, self, sim)




class ReefSim:
    """One clownfish (his own memory) + the minnow school (one bank)."""

    def __init__(self, seed=7, life_path=None, counts=None,
                 clownfish_life_path=None):
        self.rng = np.random.default_rng(seed)
        self.seed = seed
        self.counts = {**DEFAULT_COUNTS,
                       **(counts if counts is not None else load_counts())}
        # only this build's creatures count; anything else in an old
        # counts file is ignored, not carried into the room
        self.counts = {k: max(lo, min(hi, int(self.counts.get(k, DEFAULT_COUNTS[k]))))
                       for k, (lo, hi) in COUNT_LIMITS.items()}
        self.sim = lc.LiveSim(seed=seed, life_path=(
            CLOWNFISH_LIFE if clownfish_life_path is None else clownfish_life_path))
        self.life = ReefLife(life_path)
        lc.SIM = self.sim
        self.events = []
        self._last_dart_record = -99.0
        self._closed = False
        self.school = MinnowSchool(self.rng, n=self.counts["minnows"],
                                   life_path=life_path)
        self._register_room()

    @property
    def time(self):
        return self.sim.time

    def receipt(self, event, **kw):
        self.life.record(self.life.base + self.time, self.time, event, **kw)

    def note_dart(self):
        if self.time - self._last_dart_record >= 2.0:
            self._last_dart_record = self.time
            self.events.append({"t": round(self.time, 2), "event": "minnow_dart"})

    def _register_room(self):
        room = self.sim.room
        for f in self.school.fish:
            room.objects[f"minnow_{f.idx + 1:03d}"] = room._entity(
                f"minnow_{f.idx + 1:03d}", "minnow", list(f.p), [0.0, 0.0, 0.0],
                ["fish", "entity", "swim", "school", "live"], [0.16, 0.06, 0.06])

    def step(self, dt=STEP):
        self.sim.step(dt)
        self.school.step(dt, self)
        room = self.sim.room
        live_ids = {f"minnow_{f.idx + 1:03d}" for f in self.school.fish}
        for key in [k for k in room.objects
                    if k.startswith("minnow_") and k not in live_ids]:
            del room.objects[key]
        for f in self.school.fish:
            if f"minnow_{f.idx + 1:03d}" not in room.objects:
                room.objects[f"minnow_{f.idx + 1:03d}"] = room._entity(
                    f"minnow_{f.idx + 1:03d}", "minnow", list(f.p),
                    [0.0, 0.0, 0.0], ["fish", "entity", "swim", "school", "live"],
                    [0.16, 0.06, 0.06])
            o = room.objects[f"minnow_{f.idx + 1:03d}"]
            o["position"] = [round(float(x), 3) for x in f.p]
            o["tags"] = ["fish", "entity", "swim", "school", "live", self.school.mode]

    def advance_to(self, t):
        while self.time < t - 1e-9:
            self.step()

    def close(self):
        if self._closed:
            return
        self._closed = True
        self.sim.close()
        self.life.checkpoint(self.time)
        self.life.close()

    def state(self):
        rms, mx = self.school.spread()
        return {
            "time": round(self.time, 2),
            "school": {"mode": self.school.mode,
                       "n": len(self.school.fish),
                       "centre": [round(float(x), 3) for x in self.school.centre()],
                       "spread_rms": round(rms, 3),
                       "spread_max": round(mx, 3),
                       "piece_pings": len(self.school.pings),
                       "piece_needed": len(self.school.fish),
                       "devoured": self.school.devoured,
                       "plankton_eaten_now": len(self.school.plankton_eaten),
                       "plankton_total": self.school.plankton_total,
                       "plankton_by_fed": self.school.plankton_by_fed,
                       "hungry": sum(1 for f in self.school.fish
                                     if self.time > f.fed_until),
                       "bank": {"food_spots": len(self.school.bank.food),
                                "safe_spots": len(self.school.bank.safe),
                                "threats": len(self.school.bank.threats),
                                "plankton_spots":
                                    len(self.school.bank.plankton)}},
            "counts": dict(self.counts),
            "clownfish_mode": self.sim.fish.mode,
            "clownfish_memories": self.sim.life.count,
            "life_records": self.life.count,
        }


def _put(chars, ink, zbuf, c, r, glyph_ch, color, z, record=None):
    """Write one cell, if it is free water/sand and nearer than what the
    reef has already drawn there. The grid's own z-buffer is not returned
    by grid(), so the fish/anemone/rocks are protected by glyph instead:
    only background glyphs are ever overwritten (see _BG)."""
    rows = chars.shape[0]
    if not (0 <= c < lc.COLS and 0 <= r < rows):
        return
    if z >= zbuf[r, c]:
        return
    if chars[r, c] not in _BG:
        return
    g = lc.glyph_id(glyph_ch)
    col, soften = _depth_tone(color, z)
    if soften:
        g = _soften_glyph(g)
    chars[r, c] = g
    ink[r, c] = col
    zbuf[r, c] = z
    if record is not None:
        record.add((c, r))




def _draw_minnows(chars, ink, zbuf, proj, reef):
    # far fish first, so the nearest wins where they overlap
    fish = sorted(reef.school.fish, key=lambda f: -f.p[2])
    for f in fish:
        nose = f.p + np.array([np.cos(f.a) * 0.14, np.sin(f.th) * 0.14,
                               np.sin(f.a) * 0.14])
        tail = f.p - np.array([np.cos(f.a) * 0.14, np.sin(f.th) * 0.14,
                               np.sin(f.a) * 0.14])
        # the body is a CONTINUOUS striped line, two cells tall: the number
        # of points comes from the projected pixel length, so the fish stays
        # solid at any zoom (seven dots left gaps), and the second row makes
        # each fish read as a body, not a thread.
        tx, ty, _ = proj.project(tail[None])
        nx, ny, _ = proj.project(nose[None])
        n = max(7, int(np.hypot(nx[0] - tx[0], ny[0] - ty[0]) / 9))
        pts = np.linspace(tail, nose, n + 1)
        sx, sy, _ = proj.project(pts)
        facing_right = float(sx[-1] - sx[0]) >= 0
        z = float(f.p[2])
        for i in range(n + 1):
            c, r = int(sx[i] // lc.CW), int(sy[i] // lc.CH)
            frac = i / n
            if frac < 0.08:
                glyph, col = ("<" if facing_right else ">"), MINNOW_BLACK
            elif frac > 0.92:
                glyph, col = (">" if facing_right else "<"), MINNOW_WHITE
            elif 0.75 < frac < 0.88:
                glyph, col = "o", MINNOW_BLACK        # the eye
            else:
                glyph = "="
                col = MINNOW_WHITE if (i % 2 == 0) else MINNOW_BLACK
            _put(chars, ink, zbuf, c, r, glyph, col, z)
            _put(chars, ink, zbuf, c, r + 1, glyph, col, z)



def draw_reef(chars, ink, reef, rows):
    """Draw the minnow school into the grid, clear eaten plankton, and
    put a reef status line under the clownfish's own HUD lines."""
    proj = ReefProjector(rows)
    zbuf = np.full((rows, lc.COLS), 99.0)
    _draw_minnows(chars, ink, zbuf, proj, reef)
    # eaten plankton: the glow is gone where a minnow ate it, until the
    # mote regrows.
    eaten = reef.school.plankton_eaten
    if eaten:
        off = reef.sim.anemone.off
        for idx in eaten:
            pt = (lc.MOTES[idx] + off[idx]
                  + 0.03 * np.sin(lc.W2 * reef.time
                                  + lc.MOTES[idx][::-1] * 9.0))
            sx, sy, _ = proj.project(pt[None])
            c, r = int(sx[0] // lc.CW), int(sy[0] // lc.CH)
            if (0 <= c < lc.COLS and 0 <= r < rows
                    and chars[r, c] in _MOTE_GLYPHS):
                chars[r, c] = 0
                ink[r, c] = 0
    st = reef.state()
    line = (f"reef: clownfish {st['clownfish_mode']} | "
            f"minnows {st['school']['mode']} {st['school']['spread_rms']:.2f}m | "
            f"pings {st['school']['piece_pings']}/{st['school']['piece_needed']}")
    for c, ch in enumerate(line[:lc.COLS]):
        if 3 < chars.shape[0]:
            chars[3, c] = lc.glyph_id(ch)
            ink[3, c] = REEF_HUD
    return proj



# ---------------------------------------------------------------------------
# frames: the same assembly as live_clownfish.frame(), with the reef drawn in
# ---------------------------------------------------------------------------
def reef_grid(reef, t, code=True):
    """The reef as a (chars, ink) grid — the same assembly as reef_frame,
    without the PIL image. This is what the live terminal player eats:
    play_terminal(lambda t: reef_grid(sim, t), fps=lc.FPS, ...)."""
    rows = lc.ROWS_CODE if code else lc.ROWS_FULL
    reef.advance_to(t)
    if _CAMERA_OVERRIDE is not None:
        # point the engine's camera at the override target for this frame:
        # patch lc.swimmer (which grid() calls for its camera state) so it
        # returns the overridden camera, then put it back. The fish pose,
        # the HUD and the sim are untouched — only cam_x/cam_y/cam_z/lead/
        # zoom change, and ReefProjector reads the same override.
        orig_swimmer = lc.swimmer

        def patched_swimmer(tt, _orig=orig_swimmer):
            return _override_state(_orig(tt))

        lc.swimmer = patched_swimmer
        try:
            chars, ink = lc.grid(t, rows)
        finally:
            lc.swimmer = orig_swimmer
    else:
        chars, ink = lc.grid(t, rows)
    draw_reef(chars, ink, reef, rows)
    return chars, ink


def reef_frame(reef, t, code=True):
    rows = lc.ROWS_CODE if code else lc.ROWS_FULL
    chars, ink = reef_grid(reef, t, code=code)
    proj = ReefProjector(rows)
    im = Image.new("RGB", (lc.W, lc.H), (0, 0, 0))
    im.paste(Image.fromarray(lc.paint(chars, ink)), (0, 0))
    d = ImageDraw.Draw(im)
    st = lc.SIM.state()
    note = (f"tail {st['hz']:.1f} Hz   speed {st['speed']:.2f}   "
            f"chars {int((chars > 0).sum())}")
    d.text((96, 130), note, font=lc.font(20), fill=(120, 132, 150))
    d.text((lc.W - 96 - d.textlength(lc.HANDLE, font=lc.font(20)), 130),
           lc.HANDLE, font=lc.font(20), fill=(120, 132, 150))
    if code:
        im.paste(lc.panel(t, rows), (0, rows * lc.CH))
    return im, proj


# ---------------------------------------------------------------------------
# CLI: add or subtract minnows from the command line.
#   python3 reef.py minnows            show how many minnows there are
#   python3 reef.py minnows add 3      add 3 minnows to the school
#   python3 reef.py minnows remove 2   take 2 minnows out of the school
#   python3 reef.py minnows 10         set the school to 10 minnows
#   python3 reef.py live --camera minnows   run it live, following them
# Counts live in reef-counts.json. The clownfish cannot be removed: he
# is the heart of the room.
# ---------------------------------------------------------------------------
_CLI_CREATURES = ("minnows", "clownfish")
_CLI_ALIASES = {"minnow": "minnows"}


def _cli_parse_op(rest):
    if not rest:
        return "show", None
    if len(rest) == 1:
        tok = rest[0].lower()
        if tok in ("list", "show", "count"):
            return "show", None
        if tok.startswith("+") and tok[1:].isdigit():
            return "add", int(tok[1:])
        if tok.startswith("-") and tok[1:].isdigit():
            return "remove", int(tok[1:])
        if tok.isdigit():
            return "set", int(tok)
        raise ValueError(f"don't know what {rest[0]!r} means - try add, remove, set, or a number")
    if len(rest) == 2:
        verb, num = rest[0].lower(), rest[1]
        if not (num.lstrip("+-").isdigit()):
            raise ValueError(f"{num!r} is not a number")
        n = int(num)
        if verb in ("add", "+"):
            return "add", abs(n)
        if verb in ("remove", "sub", "subtract", "-"):
            return "remove", abs(n)
        if verb in ("set", "="):
            return "set", n
        raise ValueError(f"don't know what {verb!r} means - try add, remove or set")
    raise ValueError("too many words - <creature> [add|remove|set] [n]")


def _cli_apply(counts, creature, op, n):
    lo, hi = COUNT_LIMITS[creature]
    cur = counts[creature]
    if op == "show":
        return cur, f"{creature}: {cur}"
    if op == "add":
        new = min(hi, cur + n)
    elif op == "remove":
        new = max(lo, cur - n)
    else:
        new = max(lo, min(hi, n))
    if creature == "clownfish" and new == 0:
        return cur, ("the clownfish can't be removed - it is the heart of "
                     "the room. count stays 1.")
    if new == cur and op != "show":
        return cur, f"{creature}: already {cur} (limit {lo}..{hi})"
    counts[creature] = new
    return new, f"{creature}: {cur} -> {new}"


def _cli_counts_table(counts):
    lines = ["reef counts (reef-counts.json):"]
    for k in DEFAULT_COUNTS:
        lines.append(f"  {k:10s} {counts[k]}")
    return "\n".join(lines)


def _cli_proof(counts):
    sim = ReefSim(seed=7, life_path=None, clownfish_life_path=None,
                  counts=counts)
    st = sim.state()
    sim.close()
    return (f"sim now: {st['school']['n']} minnows, "
            f"{'clownfish' if st['counts']['clownfish'] else 'no clownfish'}")


_CLI_HELP = """usage: python3 reef.py [creature] [add|remove|set] [n]
       python3 reef.py live [--camera minnows|full|clownfish] [--hours N]

creatures: minnows, clownfish
  python3 reef.py minnows          show how many minnows there are
  python3 reef.py minnows add 3    add 3 minnows (also: minnows +3)
  python3 reef.py minnows remove 2 take 2 minnows out (also: minnows -2)
  python3 reef.py minnows 10       set the school to 10 (also: minnows set 10)
  python3 reef.py counts           show all the counts
  python3 reef.py reset            back to the defaults (7 minnows, 1 clownfish)

live: the reef fullscreen in this terminal
  python3 reef.py live                 the clownfish's camera, 24h
  python3 reef.py live --camera minnows   follow the minnow school
  python3 reef.py live --camera full      the whole reef, pulled back
  python3 reef.py live --hours 2 --seed 7

counts live in reef-counts.json, so the next sim run uses what you set.
the clownfish can't be removed - it is the heart of the room."""

_LIVE_CAMERAS = {
    "clownfish": None,
    "minnows": lambda sim: {"target": lambda: sim.school.centre(), "zoom": 1.0},
    "full": lambda sim: {"target": [0.0, -0.5, 0.0], "zoom": 0.45},
}


def _live(rest):
    hours = 24.0
    seed = None
    camera = "clownfish"
    code = True
    life_path = os.path.join(HERE, "reef-life.jsonl")
    i = 0
    while i < len(rest):
        tok = rest[i]
        if tok == "--hours" and i + 1 < len(rest):
            hours = float(rest[i + 1]); i += 2
        elif tok == "--seed" and i + 1 < len(rest):
            seed = int(rest[i + 1]); i += 2
        elif tok == "--camera" and i + 1 < len(rest):
            camera = rest[i + 1].lower(); i += 2
        elif tok == "--no-code":
            code = False; i += 1
        elif tok == "--life" and i + 1 < len(rest):
            life_path = rest[i + 1]; i += 2
        else:
            print(f"reef.py live: don't know {tok!r} - try --hours, --seed, "
                  "--camera, --no-code, --life")
            return 2
    if camera not in _LIVE_CAMERAS:
        print("reef.py live: no camera " + repr(camera) + " - try: "
              + ", ".join(_LIVE_CAMERAS))
        return 2
    sim = ReefSim(seed=seed, life_path=life_path)
    if camera != "clownfish":
        set_camera(**_LIVE_CAMERAS[camera](sim))
    print(f"live reef: camera {camera}, {hours}h (Ctrl+C to stop)")
    from terminal_player import play_terminal
    try:
        play_terminal(lambda t: reef_grid(sim, t, code=code),
                      fps=lc.FPS, duration=hours * 3600)
    finally:
        set_camera()
        sim.close()
    return 0


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    if not args:
        print(_CLI_HELP)
        print()
        print(_cli_counts_table(load_counts()))
        return 0
    first = args[0].lower()
    if first in ("help", "-h", "--help"):
        print(_CLI_HELP)
        return 0
    if first == "live":
        return _live(args[1:])
    if first == "counts":
        print(_cli_counts_table(load_counts()))
        return 0
    if first == "reset":
        counts = save_counts(dict(DEFAULT_COUNTS))
        print("counts reset to the defaults:")
        print(_cli_counts_table(counts))
        return 0
    creature = _CLI_ALIASES.get(first, first)
    if creature not in _CLI_CREATURES:
        print(f"no creature called {args[0]!r} - try: "
              + ", ".join(_CLI_CREATURES))
        print(_CLI_HELP)
        return 2
    try:
        op, n = _cli_parse_op(args[1:])
    except ValueError as e:
        print(f"reef.py: {e}")
        print(_CLI_HELP)
        return 2
    counts = load_counts()
    _, msg = _cli_apply(counts, creature, op, n)
    if op != "show":
        save_counts(counts)
    print(msg)
    if op != "show":
        print(_cli_proof(counts))
    return 0


if __name__ == "__main__":
    sys.exit(main())
