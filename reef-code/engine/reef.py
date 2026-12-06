"""The living reef: starfish + minnows + mussels + Gill the Moorish idol,
in the clownfish's room.

Built on the clownfish engine, reusing it as-is: this module only READS
live_clownfish (it adds the repo clone to sys.path and imports it). It never
writes to the repo, never modifies live_clownfish.py, and never rebuilds the
clownfish. The new creatures live in the same room and are drawn into the
same grid/frame, with the same projection, depth and glyphs.

Creatures:
  - Starfish: brought back as a CUBE (Gary, 2026-12-04). He starts
    as a small blocky body in his BED, a patch of sand along the
    bottom that is his home — no arms yet. He smells the mussels,
    remembers the beds he has fed at, and plans the LEAST STEPS to
    food (distance over stride, plus turning cost), crawling there
    by his own will. Feeding (stomach everted over a mussel, as
    before) GROWS his arms: all five lengthen out of the cube, a
    step of growth per mussel, until he is a full starfish. Bigger
    arms: longer strides, steadier heading, cheaper turns — the same
    trip costs fewer steps every time. Full, he crawls home to his
    bed and rests. Fastest = least steps. Only ONE starfish lives
    at a time, and lifespan is tied to size: ten mussels is a whole
    life, so eating kills him (a bigger body also wears faster).
    On death his child is born as a cube in the bed carrying his
    solving power — skill, bed memory, covered ground — packed
    into 14 binary bytes and bound into a SHA-256 lineage hash
    chain. The lineage lives forever, playable like a game
    (`python3 reef.py lineage`).
  - Carlos the crab: a coded SPECTATOR on the starfish bed area, the
    sand along the bottom (Gary, 2026-12-04). Broad brick-red shell,
    two claws up (left bigger), eye stalks, three legs a side, walks
    SIDEWAYS. He has NO actions: no decisions, no foraging, no
    retreat, no appetite, no memory learning. A deterministic coded
    sidle patrols him back and forth near his burrow and the front of
    the bed, legs cycling with distance walked, claws bobbing and eye
    stalks leaning into the travel, drawn in front as before. He just
    watches the reef go by.
  - Mussels: food, not creatures yet. Closed, in beds on the sand and on
    a rock. The starfish eats them; an eaten mussel disappears.
  - Minnows: 7 fish, black and white stripes, fast darting, real
    schooling (cohesion + alignment + separation), skittish (darts away
    from the clownfish, hides in the coral), memory via the school's
    ONE MinnowMemoryBank (see below). Feeding (Gary, 2026-12-04): the
    fish food piece is devoured COLLECTIVELY — the whole school must
    ping a nibble on it to devour the whole, nobody finishes it alone.
    A minnow that has not nibbled food eats PLANKTON instead (the glow
    motes): whoever missed the piece grazes the glow, nobody goes
    hungry. Fed minnows leave the plankton alone. Devour spots and
    plankton spots both go in the bank: the school learns together.
  - Moorish idol (Gill): ONE solitary fish, tall disc body with bold
    vertical black and white bands, yellow dorsal fin and tail, a long
    white trailing filament, small snout, large dark eye. Slow, graceful,
    glides and hovers, visits the anemone, grazes algae/sponge bits.
    Its own individual memory (IdolMemory), its own choices.

Memory — minnows ONLY are collective (Gary, 2026-12-04):
  - The minnows share ONE memory bank unit (MinnowMemoryBank): one bank,
    one store, for the whole school as a unit. Every minnow reads from
    it and writes to it; a choice by one minnow can draw on what another
    minnow put into the bank.
  - Nothing else is collective. The clownfish keeps its OWN individual
    FishLife (its own file, clownfish-life.jsonl, as the engine has it).
    Gill keeps his OWN individual memory (IdolMemory). Carlos has NO
    memory at all: he is a coded spectator who makes no choices and
    learns nothing (only his legacy foraged/retreats/spots_known
    counts are restored from old records, and they never increase).
    The starfish keeps his OWN too: beds he has fed at and how he
    has grown, replayed from his own events in the record (growth
    survives a restart; a fresh life file is a fresh cube). Mussels
    are food,
    no memory.
  - reef-life.jsonl is the reef's RECORD: one append-only log of
    everything that happened, for the record. It is not a choice memory
    for any creature — no creature draws its choices from it. Each
    creature that has a memory replays only its own events from the
    record; Carlos writes no action receipts or events to it.

Counts + CLI: how many of each creature there are lives in
reef-counts.json, and `python3 reef.py <creature> add|remove|set|...`
changes it (see main() at the bottom of this file). A plain
`python3 reef.py` prints the counts and the commands.

Run (from this folder, with the render venv):
    ~/workspace/ascii-lab-venv/bin/python verify_reef.py
    ~/workspace/ascii-lab-venv/bin/python render_previews.py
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
# clownfish is rarely near the starfish or the school — so a preview that
# uses the default camera shows an empty room where the new creatures
# should be. For previews, the camera can be pointed at a subject instead:
# set_camera(target, zoom) centres the view on target (a world point, or a
# callable returning one — so it can track a crawling starfish or a moving
# school) and scales the zoom. The override applies to BOTH grid() (via a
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

# ---------------------------------------------------------------------------
# colours (lc.rgb returns 0..1 float arrays, like the engine uses)
# ---------------------------------------------------------------------------
STAR_ORANGE = lc.rgb(255, 140, 60)     # warm and soft, not harsh
STAR_DEEP = lc.rgb(220, 110, 40)
STAR_PALE = lc.rgb(255, 175, 135)      # a warm peach, never white
TUBE_FOOT = lc.rgb(255, 200, 160)
STOMACH = lc.rgb(225, 160, 90)         # the everted stomach: warm orange, not a pale sac
MUSSEL_INK = lc.rgb(70, 80, 110)
MUSSEL_RIM = lc.rgb(120, 130, 160)
BED_SAND = lc.rgb(196, 176, 138)     # the starfish's bed: pale sand patch
BED_RIM = lc.rgb(222, 202, 164)      # the bed's rim, a touch lighter
CRAB_SHELL = lc.rgb(198, 72, 44)     # Carlos: brick red, reads on sand
CRAB_LIGHT = lc.rgb(232, 110, 70)    # shell top, eye stalks
CRAB_DARK = lc.rgb(140, 48, 32)      # shell underside, legs, eyes
CRAB_CLAW = lc.rgb(242, 112, 58)     # the claws, brighter than the shell
CRAB_EYE = lc.rgb(255, 232, 200)     # cream eyes on their stalks
MINNOW_WHITE = lc.rgb(250, 248, 240)
MINNOW_BLACK = lc.rgb(25, 25, 30)
IDOL_WHITE = lc.rgb(250, 248, 240)   # the white bands + the filament
IDOL_BLACK = lc.rgb(20, 20, 25)      # the black bands + the eye
IDOL_YELLOW = lc.rgb(245, 200, 40)   # the dorsal fin and the tail
REEF_HUD = np.array([150, 200, 170]) / 255

# background glyphs (by glyph id): cells the reef creatures may paint over.
# The fish body, anemone arms and rocks use heavier letters, so they are
# never overwritten; water, sand specks and motes are fair game.
_BG = {0}
for _ch in ".*~/+:;,":
    _BG.add(lc.glyph_id(_ch))

# the plankton glyphs: an eaten mote's cell is cleared in reef's draw
_MOTE_GLYPHS = {lc.glyph_id(_ch) for _ch in ".+*"}


# ---------------------------------------------------------------------------
# counts: how many of each creature the reef has. They live in
# reef-counts.json, so a count Gary sets from the command line is still
# there on the next sim run. ReefSim reads them at construction.
# ---------------------------------------------------------------------------
COUNTS_FILE = os.path.join(HERE, "reef-counts.json")
CLOWNFISH_LIFE = os.path.join(HERE, "clownfish-life.jsonl")
DEFAULT_COUNTS = {"minnows": 7, "starfish": 1, "idol": 1,
                  "mussels": 14, "clownfish": 1, "crab": 1}
COUNT_LIMITS = {"minnows": (0, 30), "starfish": (0, 1), "idol": (0, 1),
                "mussels": (0, 60), "clownfish": (0, 1), "crab": (0, 1)}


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


def _mussel_bed_sizes(n):
    """Split n mussels over the 3 beds, in the 6/5/3 proportion the reef
    started with (so 14 still gives 6 + 5 + 3, exactly as before)."""
    w = (6, 5, 3)
    sizes = [int(round(n * wi / 14.0)) for wi in w]
    while sum(sizes) < n:
        sizes[sizes.index(max(sizes))] += 1
    while sum(sizes) > n:
        i = sizes.index(max(sizes))
        if sizes[i] > 0:
            sizes[i] -= 1
        else:
            break
    return sizes


# ---------------------------------------------------------------------------
# memory: ReefLife reuses FishLife (append-only life file, ~60 B/record)
# and adds the reef's own memories on top of it.
# ---------------------------------------------------------------------------
class ReefLife(lc.FishLife):
    """The reef's RECORD. One append-only life file for the whole reef —
    every creature's events land in it, so the record of what happened
    is in one place.

    It is a record, NOT a choice memory: no creature draws its choices
    from it. The clownfish reads its own FishLife, Gill reads his own
    IdolMemory, and the minnows read their school's one MinnowMemoryBank.
    Each of those replays only its own events from this record (and the
    starfish replays only his own too — growth and beds fed at — so a
    grown starfish stays grown across a restart). The beds / rests /
    growth index below is the record's own summary, kept so the file
    can be read back."""

    def __init__(self, path=None):
        # these must exist before FishLife.__init__ calls self.load()
        self.beds = set()            # rounded (x, y, z) of known mussel beds
        self.starfish_rests = {}     # rounded rest pos -> times rested there
        self.regrowing = None        # arm index regrowing, or None (old runs)
        self.starfish_growth = 0.0   # arms grown, 0 = cube, 1 = full star
        self.starfish_eaten = 0      # mussels eaten this generation
        self.starfish_generation = 1
        super().__init__(path)

    def load(self):
        super().load()
        try:
            with open(self.path, encoding="utf-8") as fh:
                for line in fh:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        r = json.loads(line)
                    except ValueError:
                        continue
                    self._note_reef_event(r)
        except (FileNotFoundError, TypeError):
            pass

    def _note_reef_event(self, r):
        ev = r.get("event")
        if ev == "mussel_bed" and r.get("pos") is not None:
            self.beds.add(tuple(round(float(x), 1) for x in r["pos"]))
        elif ev == "starfish_rest" and r.get("pos") is not None:
            key = tuple(round(float(x), 1) for x in r["pos"])
            self.starfish_rests[key] = self.starfish_rests.get(key, 0) + 1
        elif ev == "arm_lost" and r.get("arm") is not None:
            self.regrowing = int(r["arm"])
        elif ev == "arm_regrown" and r.get("arm") is not None:
            if self.regrowing == int(r["arm"]):
                self.regrowing = None
        elif ev == "mussel_eaten":
            # per-individual summary: a new generation starts its own
            # count (the lineage total lives in the lineage record)
            gen = int(r.get("generation", 1))
            if gen != getattr(self, "starfish_generation", 1):
                self.starfish_generation = gen
                self.starfish_eaten = 0
                self.starfish_growth = 0.0
            self.starfish_eaten += 1
            if r.get("growth") is not None:
                self.starfish_growth = max(self.starfish_growth,
                                           float(r["growth"]))

    def record(self, lt, t, event, **kw):
        super().record(lt, t, event, **kw)
        self._note_reef_event({"event": event, **kw})

    def favorite_starfish_rest(self):
        if not self.starfish_rests:
            return None
        key = max(self.starfish_rests, key=lambda k: self.starfish_rests[k])
        return np.array(key, float)


# ---------------------------------------------------------------------------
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


# ---------------------------------------------------------------------------
# mussels: food, not creatures yet. Closed, in beds, on the sand and a rock.
# ---------------------------------------------------------------------------
class MusselBed:
    def __init__(self, centre, n, rng, y=None):
        self.centre = np.asarray(centre, float)
        self.mussels = []
        for _ in range(n):
            off = np.array([rng.uniform(-0.13, 0.13), 0.0, rng.uniform(-0.10, 0.10)])
            p = self.centre + off
            p[1] = FLOOR + 0.03 if y is None else y
            self.mussels.append(p)

    def __len__(self):
        return len(self.mussels)

    def nearest(self, pos):
        """Nearest live mussel to pos, and its distance; (None, inf) if empty."""
        best, best_d = None, float("inf")
        for m in self.mussels:
            d = float(np.linalg.norm(m - pos))
            if d < best_d:
                best, best_d = m, d
        return best, best_d

    def eat(self, mussel):
        # list.remove() compares with ==, which is ambiguous for numpy
        # arrays — match by value explicitly instead.
        for i, m in enumerate(self.mussels):
            if np.array_equal(m, mussel):
                del self.mussels[i]
                return


# ---------------------------------------------------------------------------
# starfish lineage: solving power in binary, transferred by hash chain
# (Gary, 2026-12-04: one starfish at a time, eating kills them, the
# lineage passes to a child and lives forever, playable like a game)
#
# The parent's solving power — least-steps skill points, beds known and
# fed at, ground covered, lifetime stats — packs into ONE 14-byte
# bit-packed payload: the small pre-cryptography form. Each death
# appends a transfer record binding that payload to the previous
# record's SHA-256 hash, so the whole lineage is verifiable and any
# edit to an earlier generation breaks every hash after it. The
# lineage file is append-only and lives forever, independent of any
# single run's reef record.
# ---------------------------------------------------------------------------
LINEAGE_VERSION = 1
LINEAGE_PAYLOAD_BYTES = 14
LINEAGE_DOMAIN = b"REEF-STARFISH-LINEAGE-v1\0"
# mussel bed centres are world constants; the payload stores only what
# the parent learned about them, never the coordinates.
MUSSEL_BED_CENTRES = ([-0.55, FLOOR, 0.55], [1.60, FLOOR, -0.40],
                      [0.90, FLOOR + 0.10, 0.42])
# explored-ground grid over the crawl box, 4x4 = 16 bits of coverage
COVER_X = (-2.1, 2.1)
COVER_Z = (-1.35, 0.85)


def coverage_cell(pos):
    """Which 4x4 coverage cell a world position falls in (0..15)."""
    cx = int((float(pos[0]) - COVER_X[0]) / (COVER_X[1] - COVER_X[0]) * 4)
    cz = int((float(pos[2]) - COVER_Z[0]) / (COVER_Z[1] - COVER_Z[0]) * 4)
    cx = max(0, min(3, cx))
    cz = max(0, min(3, cz))
    return cz * 4 + cx


def coverage_centre(cell):
    cx, cz = cell % 4, cell // 4
    return np.array([
        COVER_X[0] + (cx + 0.5) * (COVER_X[1] - COVER_X[0]) / 4,
        FLOOR + 0.04,
        COVER_Z[0] + (cz + 0.5) * (COVER_Z[1] - COVER_Z[0]) / 4])


class _BitWriter:
    def __init__(self):
        self.acc = 0
        self.nbits = 0

    def put(self, value, bits):
        cap = (1 << bits) - 1
        value = max(0, min(cap, int(value)))   # saturate, never wrap
        self.acc = (self.acc << bits) | value
        self.nbits += bits
        return self

    def bytes(self):
        pad = (-self.nbits) % 8
        return (self.acc << pad).to_bytes((self.nbits + pad) // 8, "big")


class _BitReader:
    def __init__(self, data):
        self.acc = int.from_bytes(data, "big")
        self.total = len(data) * 8
        self.pos = 0

    def get(self, bits):
        shift = self.total - self.pos - bits
        if shift < 0:
            raise ValueError("lineage payload truncated")
        self.pos += bits
        return (self.acc >> shift) & ((1 << bits) - 1)


def pack_lineage_payload(state):
    """Solving power -> 14 bytes. Bit layout (111 bits + 1 pad):
    version 4, generation 32, skill_points 16, parent_eaten 6,
    parent_trips 8, parent_efficiency 8 (x255), bed_known_mask 3,
    bed_fed 3x4, bed_left 3x2 (cap 3+), coverage_mask 16."""
    bed_fed = list(state.get("bed_fed", [0, 0, 0]))[:3]
    bed_left = list(state.get("bed_left", [0, 0, 0]))[:3]
    while len(bed_fed) < 3:
        bed_fed.append(0)
    while len(bed_left) < 3:
        bed_left.append(0)
    w = _BitWriter()
    w.put(LINEAGE_VERSION, 4)
    w.put(state["generation"], 32)
    w.put(state.get("skill_points", 0), 16)
    w.put(state.get("parent_eaten", 0), 6)
    w.put(state.get("parent_trips", 0), 8)
    w.put(round(float(state.get("parent_efficiency", 0.0)) * 255), 8)
    w.put(state.get("bed_known_mask", 0), 3)
    for n in bed_fed:
        w.put(n, 4)
    for n in bed_left:
        w.put(n, 2)
    w.put(state.get("coverage_mask", 0), 16)
    data = w.bytes()
    assert len(data) == LINEAGE_PAYLOAD_BYTES, len(data)
    return data


def unpack_lineage_payload(data):
    """14 bytes -> solving-power state. Exact inverse of the packer
    for every field at or under its cap."""
    if len(data) != LINEAGE_PAYLOAD_BYTES:
        raise ValueError(
            f"lineage payload is {len(data)} bytes, "
            f"expected {LINEAGE_PAYLOAD_BYTES}")
    r = _BitReader(data)
    version = r.get(4)
    if version != LINEAGE_VERSION:
        raise ValueError(f"lineage payload version {version}, "
                         f"expected {LINEAGE_VERSION}")
    state = {
        "version": version,
        "generation": r.get(32),
        "skill_points": r.get(16),
        "parent_eaten": r.get(6),
        "parent_trips": r.get(8),
        "parent_efficiency": r.get(8) / 255.0,
        "bed_known_mask": r.get(3),
        "bed_fed": [r.get(4) for _ in range(3)],
        "bed_left": [r.get(2) for _ in range(3)],
        "coverage_mask": r.get(16),
    }
    return state


def _lineage_hash(prev_hash_hex, payload, meta):
    canonical = json.dumps(meta, sort_keys=True,
                           separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(
        LINEAGE_DOMAIN + bytes.fromhex(prev_hash_hex) + payload
        + canonical).hexdigest()


class LineageChain:
    """The append-only lineage record: genesis, then one transfer per
    death, each bound to the previous record by SHA-256. A torn final
    line (crash mid-append) is ignored — that transfer never
    committed. Any other break is tampering or corruption and raises:
    the lineage is never silently reset."""

    def __init__(self, path=None):
        # path None or "" -> in-memory only (probes); the chain still
        # hashes and verifies, it just does not persist.
        self.path = path or None
        self.records = []
        if self.path and os.path.exists(self.path):
            with open(self.path, encoding="utf-8") as fh:
                lines = [ln.strip() for ln in fh if ln.strip()]
            for i, line in enumerate(lines):
                try:
                    self.records.append(json.loads(line))
                except ValueError:
                    if i == len(lines) - 1:
                        break      # torn last append: never committed
                    raise ValueError(
                        f"lineage record line {i + 1} is corrupt")
            ok, msg = self.verify()
            if not ok:
                raise ValueError(f"lineage chain broken: {msg}")

    @property
    def head_hash(self):
        return self.records[-1]["hash"] if self.records else "00" * 32

    @property
    def current_generation(self):
        if not self.records:
            return 1
        return int(self.records[-1]["child_generation"])

    @property
    def current_payload(self):
        if not self.records:
            return None
        return unpack_lineage_payload(
            bytes.fromhex(self.records[-1]["payload"]))

    @property
    def deaths(self):
        return sum(1 for r in self.records if r["type"] == "transfer")

    def _append(self, record):
        self.records.append(record)
        if self.path:
            with open(self.path, "a", encoding="utf-8") as fh:
                fh.write(json.dumps(record, separators=(",", ":")) + "\n")
                fh.flush()
                os.fsync(fh.fileno())
        return record

    def _record(self, kind, parent_gen, child_gen, cause, lifetime_s,
                payload):
        meta = {"type": kind, "parent_generation": int(parent_gen),
                "child_generation": int(child_gen), "cause": cause,
                "lifetime_ms": int(round(float(lifetime_s) * 1000))}
        record = dict(meta)
        record["lifetime_s"] = round(float(lifetime_s), 2)
        record["payload"] = payload.hex()
        record["payload_bytes"] = len(payload)
        record["prev_hash"] = self.head_hash
        record["hash"] = _lineage_hash(self.head_hash, payload, meta)
        return self._append(record)

    def genesis(self):
        """Generation 1: a fresh cube, no inherited power, prev = zero."""
        payload = pack_lineage_payload({"generation": 1})
        return self._record("genesis", 0, 1, "genesis", 0.0, payload)

    def transfer(self, parent_generation, cause, lifetime_s, payload):
        state = unpack_lineage_payload(payload)
        if state["generation"] != int(parent_generation) + 1:
            raise ValueError("payload generation does not follow parent")
        return self._record("transfer", parent_generation,
                            parent_generation + 1, cause, lifetime_s,
                            payload)

    def verify(self):
        return self.verify_records(self.records)

    @staticmethod
    def verify_records(records):
        """Replay the chain: sequence, generation steps, prev-hash
        linkage, recomputed hashes, payload generation agreement."""
        prev_hash = "00" * 32
        prev_child = 0
        for i, rec in enumerate(records):
            try:
                payload = bytes.fromhex(rec["payload"])
                state = unpack_lineage_payload(payload)
                meta = {"type": rec["type"],
                        "parent_generation": int(rec["parent_generation"]),
                        "child_generation": int(rec["child_generation"]),
                        "cause": rec["cause"],
                        "lifetime_ms": int(rec["lifetime_ms"])}
            except (KeyError, TypeError, ValueError) as exc:
                return False, f"record {i + 1} unreadable: {exc}"
            if i == 0 and rec["type"] != "genesis":
                return False, "first record is not genesis"
            if i > 0 and rec["type"] != "transfer":
                return False, f"record {i + 1} is not a transfer"
            if int(rec["parent_generation"]) != prev_child:
                return False, (f"record {i + 1} parent generation "
                               f"{rec['parent_generation']} != {prev_child}")
            if int(rec["child_generation"]) != prev_child + 1:
                return False, f"record {i + 1} generation does not step by one"
            if state["generation"] != int(rec["child_generation"]):
                return False, f"record {i + 1} payload generation mismatch"
            if rec.get("prev_hash") != prev_hash:
                return False, f"record {i + 1} prev_hash does not link"
            if rec.get("hash") != _lineage_hash(prev_hash, payload, meta):
                return False, f"record {i + 1} hash mismatch (tampered?)"
            prev_hash = rec["hash"]
            prev_child = int(rec["child_generation"])
        return True, f"{len(records)} records, chain intact"


def default_lineage_path(life_path):
    """Where the forever lineage record lives: beside the reef record,
    named after it; the reef folder's starfish-lineage.jsonl when the
    reef record itself is the default."""
    if life_path:
        root, _ext = os.path.splitext(life_path)
        return root + "-lineage.jsonl"
    return os.path.join(HERE, "starfish-lineage.jsonl")


# ---------------------------------------------------------------------------
# the starfish: brought back as a cube (Gary, 2026-12-04)
# ---------------------------------------------------------------------------
class Starfish:
    """Gary's starfish: he comes back as a cube, and feeding grows his arms.

    He starts as a CUBE in his BED, a patch of sand along the bottom
    that is his home — no arms yet. He is hungry. He smells the
    mussels, remembers the beds he has fed at, and PLANS: of every
    mussel he knows about, which costs the LEAST STEPS to reach —
    distance over stride, plus the steps turning toward it costs. He
    crawls that route by his own will, everts his stomach over the
    mussel, and feeding GROWS his arms: all five lengthen out of the
    cube, a step of growth per mussel, until he is a full starfish.
    Bigger arms mean longer strides, steadier heading and cheaper
    turns, so the same trip costs him fewer steps every time he makes
    it. Full, he crawls home to his bed and rests there. Fastest =
    least steps, and he gets better at it as he grows.

    His memory is his own (nothing collective): beds he has fed at,
    how he has grown. It replays from his own events in the reef's
    record, so growth survives a restart. A fresh life file is a
    fresh cube.

    The lineage (Gary, 2026-12-04): only one starfish lives at a
    time. Lifespan is tied to size — each mussel is a tenth of a
    whole life's size, so eating is what kills him; a bigger body
    also wears faster, so even a starfish that stops eating ages
    out. On death his child is born as a cube in the bed carrying
    his solving power (skill points, bed memory, covered ground),
    packed into a 14-byte binary payload and bound into the lineage
    hash chain. The individual dies; the lineage lives forever.
    """
    ARM_LEN = 0.16          # full-grown arm length, metres (the mock's size)
    EAT_TIME = 4.0          # seconds draped over a mussel, digesting it
    GROWTH_PER_FEED = 0.20  # arms grow this much per mussel eaten
    GROW_RATE = 0.10        # growth eases in at this rate, per second
    SMELL_R = 1.6           # metres: he smells live mussels this far
    BED = np.array([-0.85, FLOOR, 0.58])   # his bed: home on the sand
    BED_R = 0.30            # bed radius, metres
    HUNGER_RATE = 1.0 / 50.0
    FEED_RELIEF = 0.60
    HUNGRY_AT = 0.30
    DIGEST_TIME = 1.5       # pause after eating, stomach retracting
    SWAY_MAX = 0.80         # heading sway of a new cube, radians
    # lifespan-by-size: ten mussels is a whole life. Wear is the
    # size-scaled aging underneath: (0.5 + 0.5*size)/1800 per second,
    # so a cube that never eats dies of wear at one hour and a
    # full-size star wears twice as fast as a cube.
    SIZE_PER_MEAL = 0.10
    WEAR_BASE_S = 1800.0
    DYING_TIME = 2.0        # the death reads on screen before the child
    SKILL_SATURATION = 360.0  # skill = 1 - exp(-points / this)

    def __init__(self, rng, pos=None, generation=1, inherited=None):
        self.rng = rng
        self.generation = int(generation)
        if pos is None:
            pos = [self.BED[0], FLOOR + 0.04, self.BED[2]]
        self.p = np.asarray(pos, float)
        self.a = 0.0                    # heading, in the x-z plane
        # rest | crawl | eat | return | explore | dying
        self.mode = "rest"
        self.target = None              # world pos he is crawling towards
        self.target_mussel = None       # live mussel he is after, if known
        self.target_bed = None          # bed index of the target, if known
        self.eat_t = 0.0
        self.rest_t = 0.0               # decide on the first step
        self.phase = 0.0                # crawl cycle: arms lift in turn
        self.growth = 0.0               # 0 = cube, 1 = full starfish
        self.growth_target = 0.0
        self.hunger = 0.85              # a new cube wants to grow
        self.eaten = 0
        self.choice = "nothing yet"
        self.choice_why = ""
        self.light = {"level": 0.5, "brightest_arm": 0}
        # least-steps bookkeeping: steps are counted literally, per trip
        self.steps_total = 0.0
        self.trip = None                # the trip he is on, or None
        self.trips = []                 # completed trips, for the record
        # his own memory: beds he has fed at (centre, left, times fed)
        self.bed_memory = {}
        self.visited = [np.array([self.BED[0], FLOOR + 0.04, self.BED[2]])]
        # the lineage life: age, size-wear, solving power. Eating
        # spends life (size); wear spends it slowly, faster the
        # bigger he is. Skill points are earned on trips and
        # inherited whole by the child.
        self.age_s = 0.0
        self.wear = 0.0
        self.skill_points = 0
        self.inherited_skill_points = 0
        self.parent_eaten = 0
        self.parent_trips = 0
        self.parent_efficiency = 0.0
        self.coverage_mask = 1 << coverage_cell(self.p)
        self.dying_t = 0.0
        self.death_cause = None
        self.dead_ready = False     # dying finished: ReefSim transfers
        if inherited:
            self._apply_inherited(inherited)

    def _apply_inherited(self, state):
        """The parent's solving power, unpacked from the binary
        payload: skill points, bed memory, covered ground."""
        self.skill_points = int(state.get("skill_points", 0))
        self.inherited_skill_points = self.skill_points
        self.parent_eaten = int(state.get("parent_eaten", 0))
        self.parent_trips = int(state.get("parent_trips", 0))
        self.parent_efficiency = float(state.get("parent_efficiency", 0.0))
        mask = int(state.get("bed_known_mask", 0))
        for i in range(3):
            if mask & (1 << i):
                self.bed_memory[i] = {
                    "centre": [round(float(x), 3)
                               for x in MUSSEL_BED_CENTRES[i]],
                    "left": int(state["bed_left"][i]),
                    "fed": int(state["bed_fed"][i])}
        self.coverage_mask = int(state.get("coverage_mask", 0)) \
            | (1 << coverage_cell(self.p))
        for cell in range(16):
            if self.coverage_mask & (1 << cell):
                self.visited.append(coverage_centre(cell))

    # --- lifespan by size: eating kills them ---
    @property
    def size(self):
        """Body size as a fraction of a whole life: ten mussels = 1."""
        return self.SIZE_PER_MEAL * self.eaten

    @property
    def life_remaining(self):
        return max(0.0, 1.0 - self.size - self.wear)

    @property
    def skill(self):
        """Solving power, 0..1, saturating as points compound."""
        return 1.0 - math.exp(-self.skill_points / self.SKILL_SATURATION)

    @property
    def mastery(self):
        """What actually steers the body: arms, or inherited skill
        standing in for arms the child has not grown yet."""
        return max(self.growth, 0.8 * self.skill)

    def mean_efficiency(self):
        effs = [t["efficiency"] for t in self.trips
                if t["kind"] == "food" and t["efficiency"] is not None]
        return float(np.mean(effs)) if effs else 0.0

    def payload_for_child(self, sim):
        """This life's solving power, packed for the child: 14 bytes,
        binary before any cryptography touches it."""
        bed_fed, bed_left, mask = [], [], 0
        for i in range(3):
            mem = self.bed_memory.get(i)
            if mem is not None:
                mask |= 1 << i
                bed_fed.append(int(mem.get("fed", 0)))
                # left as it truly is now, for beds he knows
                bed_left.append(len(sim.beds[i]) if i < len(sim.beds)
                                else int(mem.get("left", 0)))
            else:
                bed_fed.append(0)
                bed_left.append(0)
        return pack_lineage_payload({
            "generation": self.generation + 1,
            "skill_points": self.skill_points,
            "parent_eaten": self.eaten,
            "parent_trips": len(self.trips),
            "parent_efficiency": self.mean_efficiency(),
            "bed_known_mask": mask,
            "bed_fed": bed_fed,
            "bed_left": bed_left,
            "coverage_mask": self.coverage_mask})

    def _begin_death(self, sim, cause):
        if self.mode == "dying" or self.dead_ready:
            return
        self._finish_trip(sim, arrived=False)
        self.mode = "dying"
        self.dying_t = self.DYING_TIME
        self.death_cause = cause
        self.choice = "dying"
        self.choice_why = ("eating spent his life" if cause == "eating"
                           else "his size wore him out")
        sim.receipt("starfish_dying", generation=self.generation,
                    cause=cause, eaten=self.eaten,
                    size=round(float(self.size), 3),
                    age_s=round(float(self.age_s), 2),
                    skill_points=self.skill_points)
        sim.events.append({"t": round(sim.time, 2),
                           "event": "starfish_dying",
                           "generation": self.generation, "cause": cause})

    def death_progress(self):
        if self.mode != "dying":
            return 0.0
        return float(np.clip(1.0 - self.dying_t / self.DYING_TIME, 0, 1))

    # --- body: stride, speed and turning improve as arms grow, and
    # inherited solving power stands in for arms not yet grown ---
    def stride(self):
        """Metres per step. Longer arms, longer steps, fewer of them;
        inherited skill lengthens the child cube's stride too."""
        return 0.012 + 0.028 * self.growth + 0.006 * self.skill

    def speed(self):
        return 0.020 + 0.025 * self.growth + 0.008 * self.skill

    def turn_per_step(self):
        """Radians of heading change one step can buy."""
        return 0.5 + 1.0 * max(self.growth, 0.75 * self.skill)

    @property
    def arm_len(self):
        # all five arms the same length: growth IS the state
        return np.full(5, self.growth)

    @property
    def regrowing(self):
        # kept for the verify/state readers: an arm is still growing
        # until he is full-grown
        return None if self.growth >= 1.0 else 0

    def regrow_pct(self):
        return int(round(100 * float(self.growth)))

    def in_bed(self):
        d = self.p - np.array([self.BED[0], self.p[1], self.BED[2]])
        return float(np.linalg.norm(d)) <= self.BED_R

    def eat_progress(self):
        if self.mode != "eat":
            return 0.0
        return float(np.clip(self.eat_t / self.EAT_TIME, 0.0, 1.0))

    def arm_lifted(self, i):
        # arms lift in turn as he crawls: the lifted arm grips next
        return np.sin(self.phase + i * (2 * np.pi / 5)) > 0.55

    # --- vision: eyespots at the arm tips, once he has arm tips. No
    # picture, just light and dark and which way the light comes from.
    def _sense_light(self):
        lv = []
        for i in range(5):
            ang = self.a + i * (2 * np.pi / 5)
            d = np.array([np.cos(ang), 0.15, np.sin(ang)])
            lv.append(float(np.clip(np.dot(d, lc.LIGHT) * 0.5 + 0.5, 0, 1)))
        self.light = {"level": float(np.mean(lv)),
                      "brightest_arm": int(np.argmax(lv))}

    # --- knowledge: smell + memory. He plans only with what he knows.
    def _candidates(self, sim):
        """Every mussel he can plan to: live ones he smells, plus
        remembered beds (their centre, mussels left when last seen).
        Returns [(pos, bed_idx, live_mussel_or_None)]. Smelling a bed
        refreshes his memory of it."""
        out = []
        smelled = {}
        for i, bed in enumerate(sim.beds):
            for m in bed.mussels:
                if float(np.linalg.norm(m - self.p)) <= self.SMELL_R:
                    out.append((m, i, m))
                    smelled[i] = smelled.get(i, 0) + 1
        for i, n in smelled.items():
            mem = self.bed_memory.setdefault(
                i, {"centre": [round(float(x), 3) for x in sim.beds[i].centre],
                    "left": 0, "fed": 0})
            mem["centre"] = [round(float(x), 3) for x in sim.beds[i].centre]
            mem["left"] = len(sim.beds[i].mussels)
        for i, mem in self.bed_memory.items():
            if i not in smelled and mem["left"] > 0:
                out.append((np.array(mem["centre"], float), i, None))
        return out

    def _est_steps(self, pos, arrive_r=0.10):
        """Planned steps to a point: distance to its arrival ring over
        stride, plus the steps turning toward it costs. Least wins."""
        to = np.asarray(pos, float) - self.p
        dist = float(np.hypot(to[0], to[2]))
        want_a = float(np.arctan2(to[2], to[0]))
        swing = abs((want_a - self.a + np.pi) % (2 * np.pi) - np.pi)
        ring = max(0.0, dist - arrive_r)
        return ring / self.stride() + swing / self.turn_per_step(), dist

    def _start_trip(self, sim, kind, pos, bed_idx, est, arrive_r=0.10):
        ring = max(0.0, float(np.hypot(*(np.asarray(pos, float)
                                         - self.p)[[0, 2]])) - arrive_r)
        self.trip = {
            "kind": kind, "bed": bed_idx, "t0": round(sim.time, 2),
            "est_steps": round(float(est), 2),
            "ideal_steps": round(ring / self.stride(), 2),
            "steps": 0.0, "growth0": round(float(self.growth), 3),
            "stride0": round(float(self.stride()), 4)}

    def _finish_trip(self, sim, arrived):
        if self.trip is None:
            return
        trip = self.trip
        self.trip = None
        trip["t1"] = round(sim.time, 2)
        trip["steps"] = round(float(trip["steps"]), 2)
        trip["arrived"] = bool(arrived)
        # efficiency only means something for a completed trip; an
        # interrupted plan (hunger re-planned mid-route) has no ratio
        trip["efficiency"] = (round(trip["ideal_steps"] / trip["steps"], 3)
                              if arrived and trip["steps"] > 0 else None)
        # solving power is earned by solving: completed trips award
        # skill points, efficiency-weighted. The child inherits the
        # total, so power compounds across generations.
        award = 0
        if arrived and trip["efficiency"] is not None:
            eff = trip["efficiency"]
            if trip["kind"] == "food":
                award = int(round(12 + 14 * eff * eff
                                  + min(6.0, trip["ideal_steps"] / 8.0)))
            elif trip["kind"] == "home":
                award = int(round(6 + 10 * eff * eff))
            elif trip["kind"] == "explore":
                award = 8
        self.skill_points += award
        trip["skill_award"] = award
        trip["skill_points"] = self.skill_points
        trip["generation"] = self.generation
        self.trips.append(trip)
        sim.receipt("starfish_trip", **trip)

    def _explore_point(self):
        """A new patch of sand: the sampled point farthest from every
        patch already tried (coverage search for unknown food)."""
        best, best_score = None, -1.0
        for _ in range(10):
            cand = np.array([self.rng.uniform(-2.0, 2.0), FLOOR + 0.04,
                             self.rng.uniform(-1.25, 0.75)])
            score = min(float(np.linalg.norm(cand - v)) for v in self.visited)
            if score > best_score:
                best, best_score = cand, score
        self.visited.append(best)
        return best

    def _decide(self, sim):
        """Willed choice, no dice: hungry -> least steps to food;
        hungry and no known food -> explore; full -> home to bed;
        home -> rest."""
        cands = self._candidates(sim)
        # a growing body always wants the next mussel; once full-grown,
        # hunger alone decides
        wants_food = (self.hunger >= self.HUNGRY_AT
                      or self.growth_target < 1.0)
        if wants_food and cands:
            scored = []
            for pos, bi, live in cands:
                est, _ = self._est_steps(pos)
                scored.append((est, pos, bi, live))
            scored.sort(key=lambda s: s[0])
            est, pos, bi, live = scored[0]
            self.target = np.array(pos, float)
            self.target_mussel = live
            self.target_bed = bi
            self.mode = "crawl"
            self.choice = "least steps to food"
            self.choice_why = (f"bed {bi + 1}, {est:.1f} steps planned "
                               f"of {len(cands)} known mussels")
            self._start_trip(sim, "food", pos, bi, est)
            sim.receipt("starfish_choice", generation=self.generation,
                        chose=self.choice,
                        why=self.choice_why, bed=bi,
                        est_steps=round(float(est), 2),
                        candidates=len(cands))
        elif wants_food:
            self.target = self._explore_point()
            self.target_mussel = None
            self.target_bed = None
            self.mode = "explore"
            self.choice = "explore for food"
            self.choice_why = "no mussels smelled or remembered"
            est, _ = self._est_steps(self.target, arrive_r=0.05)
            self._start_trip(sim, "explore", self.target, None, est,
                             arrive_r=0.05)
            sim.receipt("starfish_choice", generation=self.generation,
                        chose=self.choice,
                        why=self.choice_why, est_steps=round(float(est), 2))
        elif not self.in_bed():
            self.target = np.array([self.BED[0], FLOOR + 0.04, self.BED[2]])
            self.target_mussel = None
            self.target_bed = None
            self.mode = "return"
            self.choice = "home to bed"
            self.choice_why = "full, crawling home to rest"
            est, _ = self._est_steps(self.target, arrive_r=0.05)
            self._start_trip(sim, "home", self.target, None, est,
                             arrive_r=0.05)
            sim.receipt("starfish_choice", generation=self.generation,
                        chose=self.choice,
                        why=self.choice_why, est_steps=round(float(est), 2))
        else:
            self.mode = "rest"
            self.rest_t = 2.0
            self.choice = "rest in bed"
            self.choice_why = "home, digesting and growing"

    def _begin_eat(self, sim):
        self._finish_trip(sim, arrived=True)
        self.mode = "eat"
        self.eat_t = 0.0
        self.choice = "eating"
        self.choice_why = "stomach everted over the mussel"
        sim.receipt("stomach_everted", generation=self.generation,
                    pos=[round(float(x), 2) for x in self.target_mussel],
                    bed=self.target_bed)
        sim.events.append({"t": round(sim.time, 2), "event": "eat_start",
                           "pos": [round(float(x), 2)
                                   for x in self.target_mussel]})

    def _finish_eat(self, sim):
        # the mussel is digested: it disappears from the bed, and
        # feeding grows his arms.
        bed = sim.bed_of(self.target_mussel)
        bed_idx = sim.beds.index(bed) if bed is not None else self.target_bed
        if bed is not None:
            bed.eat(self.target_mussel)
        self.eaten += 1
        self.hunger = max(0.0, self.hunger - self.FEED_RELIEF)
        self.growth_target = min(1.0, self.growth_target
                                 + self.GROWTH_PER_FEED)
        if bed_idx is not None:
            mem = self.bed_memory.setdefault(
                bed_idx,
                {"centre": [round(float(x), 3) for x in sim.beds[bed_idx].centre],
                 "left": 0, "fed": 0})
            mem["fed"] += 1
            mem["left"] = len(sim.beds[bed_idx].mussels)
        sim.receipt("mussel_eaten", generation=self.generation,
                    pos=[round(float(x), 2) for x in self.target_mussel],
                    bed=bed_idx,
                    bed_centre=([round(float(x), 3)
                                 for x in sim.beds[bed_idx].centre]
                                if bed_idx is not None else None),
                    eaten=self.eaten,
                    growth=round(float(self.growth_target), 3),
                    size=round(float(self.size), 3),
                    life_remaining=round(float(self.life_remaining), 4))
        sim.events.append({"t": round(sim.time, 2), "event": "mussel_eaten",
                           "generation": self.generation,
                           "pos": [round(float(x), 2)
                                   for x in self.target_mussel],
                           "growth": round(float(self.growth_target), 3)})
        self.target_mussel = None
        self.target_bed = None
        # eating kills them: the mussel that spends the last of the
        # life ends it. The child inherits what this life solved.
        if self.life_remaining <= 0.0:
            self._begin_death(sim, "eating")
            return
        self.mode = "rest"
        self.rest_t = self.DIGEST_TIME
        self.choice = "digesting"
        self.choice_why = "fed, arms growing"

    def step(self, dt, sim):
        # arms grow only because he fed: growth eases toward the
        # target feeding set, and never moves without a feeding.
        if self.growth < self.growth_target:
            self.growth = min(self.growth_target,
                              self.growth + self.GROW_RATE * dt)
        self.coverage_mask |= 1 << coverage_cell(self.p)
        if self.mode == "dying":
            # the death reads for two seconds, then ReefSim commits
            # the lineage transfer and the child replaces him — one
            # starfish at any given time, never two, never none.
            self.dying_t -= dt
            self.phase += dt * 0.15
            if self.dying_t <= 0:
                self.dead_ready = True
            return
        # lifespan by size: age always, wear faster the bigger he is.
        self.age_s += dt
        self.wear += dt * (0.5 + 0.5 * self.size) / self.WEAR_BASE_S
        if self.life_remaining <= 0.0:
            self._begin_death(sim, "wear")
            return
        if self.mode != "eat":
            self.hunger = min(1.0, self.hunger + self.HUNGER_RATE * dt)
        self._sense_light()
        if self.mode == "eat":
            self.eat_t += dt
            self.phase += dt * 0.3
            if self.eat_t >= self.EAT_TIME:
                self._finish_eat(sim)
            return
        if self.mode == "rest":
            self.phase += dt * 0.3
            self.rest_t -= dt
            if self.rest_t <= 0:
                self._decide(sim)
            return
        # crawl / return / explore: will in motion.
        # Smell can change the plan mid-trip: exploring (or heading
        # home) and food comes into smell while hungry -> re-plan.
        if self.mode in ("explore", "return") and (
                self.hunger >= self.HUNGRY_AT or self.growth_target < 1.0):
            if self._candidates(sim):
                self._finish_trip(sim, arrived=False)
                self._decide(sim)
                return
        # Heading to a remembered bed: once its mussels are smelled,
        # pick the least-steps live one and go straight for it.
        if self.mode == "crawl" and self.target_mussel is None \
                and self.target_bed is not None:
            live = [(self._est_steps(m)[0], m)
                    for m in sim.beds[self.target_bed].mussels
                    if float(np.linalg.norm(m - self.p)) <= self.SMELL_R]
            if live:
                live.sort(key=lambda s: s[0])
                self.target_mussel = live[0][1]
                self.target = np.array(live[0][1], float)
        if self.target_mussel is not None:
            if float(np.linalg.norm(self.target_mussel - self.p)) < 0.10:
                self._begin_eat(sim)
                return
        to = self.target - self.p
        dist = float(np.hypot(to[0], to[2]))
        if dist < 0.05:
            # arrived where he meant to go
            if self.mode == "return":
                self._finish_trip(sim, arrived=True)
                self.mode = "rest"
                self.rest_t = 2.0
                self.choice = "rest in bed"
                self.choice_why = "home, digesting and growing"
                sim.receipt("starfish_rest", generation=self.generation,
                            pos=[round(float(x), 2) for x in self.p])
            elif self.mode == "explore":
                self._finish_trip(sim, arrived=True)
                self._decide(sim)
            else:
                # reached a remembered bed and found no live mussel:
                # memory corrected, plan again
                if self.target_bed is not None \
                        and self.target_bed in self.bed_memory:
                    self.bed_memory[self.target_bed]["left"] = \
                        len(sim.beds[self.target_bed].mussels)
                self._finish_trip(sim, arrived=True)
                self._decide(sim)
            return
        # steer: heading eases toward the target; a young cube sways
        # (uncoordinated tube feet) and wastes steps, a grown star
        # holds his line — and so does a child cube carrying his
        # parent's solving power (mastery, not just arms). Sway eases
        # off as he closes on the target.
        want_a = float(np.arctan2(to[2], to[0]))
        swing = (want_a - self.a + np.pi) % (2 * np.pi) - np.pi
        turn_rate = 1.2 + 2.4 * self.mastery
        gain = 2.0 + 6.0 * self.mastery
        self.a += float(np.clip(swing * gain, -turn_rate, turn_rate)) * dt
        sway = (self.SWAY_MAX * (1.0 - self.mastery)
                * float(np.clip(dist / 0.15, 0.15, 1.0))
                * np.sin(2 * np.pi * self.steps_total / 6.0))
        move_a = self.a + sway
        step_len = self.speed() * dt
        self.p = self.p + step_len * np.array([np.cos(move_a), 0.0,
                                               np.sin(move_a)])
        self.p[1] = FLOOR + 0.04
        self.p = np.clip(self.p, [-2.1, FLOOR, -1.35], [2.1, FLOOR + 0.1, 0.85])
        steps = step_len / self.stride()
        self.steps_total += steps
        if self.trip is not None:
            self.trip["steps"] += steps
        self.phase += steps * (2 * np.pi / 5)

    def restore(self, life_path):
        """Replay THIS generation's own events from the reef's record:
        eaten, growth, beds fed at, skill earned, wear checkpointed.
        Inherited power already applied from the lineage payload is
        kept and built on, never double-counted. Legacy records with
        no generation field belong to generation 1. A fresh (or
        missing) file leaves the cube as he is."""
        if not life_path or not os.path.exists(life_path):
            return False
        eaten = 0
        growth = 0.0
        found = False
        try:
            with open(life_path, encoding="utf-8") as fh:
                for line in fh:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        r = json.loads(line)
                    except ValueError:
                        continue
                    gen = r.get("generation")
                    if gen is None:
                        gen = 1          # pre-lineage records
                    if int(gen) != self.generation:
                        continue
                    ev = r.get("event")
                    if ev == "mussel_eaten":
                        found = True
                        eaten += 1
                        if r.get("growth") is not None:
                            growth = max(growth, float(r["growth"]))
                        bi = r.get("bed")
                        if bi is not None and r.get("bed_centre") is not None:
                            mem = self.bed_memory.setdefault(
                                int(bi), {"centre": r["bed_centre"],
                                          "left": 0, "fed": 0})
                            mem["fed"] += 1
                    elif ev == "starfish_trip":
                        found = True
                        if r.get("skill_points") is not None:
                            self.skill_points = max(
                                self.skill_points, int(r["skill_points"]))
                    elif ev == "starfish_checkpoint":
                        found = True
                        self.age_s = max(self.age_s,
                                         float(r.get("age_s", 0.0)))
                        self.wear = max(self.wear,
                                        float(r.get("wear", 0.0)))
                        if r.get("skill_points") is not None:
                            self.skill_points = max(
                                self.skill_points, int(r["skill_points"]))
                        if r.get("coverage_mask") is not None:
                            self.coverage_mask |= int(r["coverage_mask"])
        except OSError:
            return False
        if not found:
            return False
        self.eaten = eaten
        self.growth = self.growth_target = min(1.0, growth)
        if eaten:
            self.hunger = 0.5
        return True


# ---------------------------------------------------------------------------
# Carlos the crab: coded spectator on the starfish bed area
# (Gary, 2026-12-04)
# ---------------------------------------------------------------------------
class Crab:
    """Carlos the crab, coded spectator on the starfish bed area.

    The sand along the bottom is his home ground: a burrow in front of
    the starfish's bed, a territory around it. He walks SIDEWAYS like
    a real crab — body front-facing, sidling, legs scuttling, claws
    up, eye stalks leaning into his travel — and he is drawn in front,
    dominant, exactly as before.

    But he has NO actions (Gary, 2026-12-04): no decisions, no
    foraging, no retreat, no appetite, no memory learning, and he
    writes no receipts or events. His movement is a deterministic
    coded sidle patrol — back and forth along the front of the bed,
    past his burrow, a short coded pause at each end — the same
    patrol every run, whatever the neighbours do. He never touches
    the mussels, the starfish ignores him, and nothing startles him
    home any more: he just watches the reef go by.

    state() compatibility: mode is always "spectator", choice always
    "spectate", appetite always 0.0. foraged / retreats / spots_known
    are legacy counts only — restored from an old record if one is
    there, zero on a fresh one, and they never increase.
    """

    # his burrow, front-left of the bed and CLEAR of the bed patch:
    # 0.38 m from the bed centre (patch radius 0.30), so the sand pit
    # does not overlap him at home, and near enough to the bed that
    # bed-centred shots hold him fully in frame — at (-1.15, 0.90) he
    # sat at the frame's left edge, partly cut (Gary, 2026-12-04).
    HOME = np.array([-1.02, FLOOR, 0.92])
    TERR_X = (-1.30, -0.15)                 # his ground: the bed area
    TERR_Z = (0.25, 0.90)
    SIDLE = 0.08          # m/s, patrol pace
    PAUSE_TIME = 2.5      # coded pause at each end of the patrol
    # the coded patrol: (x, z) waypoints along the front of the bed,
    # past the burrow, all inside his territory. He sidles east along
    # them, pauses, sidles back west, pauses, and repeats — forever,
    # deterministically. No rng, no sensing, no choice.
    PATROL = ((-1.20, 0.84), (-0.98, 0.88), (-0.72, 0.87),
              (-0.50, 0.82))

    def __init__(self, rng=None):
        # rng is accepted for the old constructor signature and never
        # used: the patrol is coded, not rolled.
        self.rng = rng
        self.p = np.array([self.HOME[0], FLOOR + 0.03, 0.88])
        self.mode = "spectator"
        self.choice = "spectate"
        self.choice_why = "coded spectator patrol near the burrow"
        self.appetite = 0.0       # legacy field, always zero now
        self.phase = 0.0          # leg scuttle cycle, from distance
        self.lean = 0             # eye-stalk lean toward travel, -1/0/+1
        self.foraged = 0          # legacy counts: restored, never grow
        self.retreats = 0
        self.spots_known = 0
        self._patrol_i = 2        # first coded target: east past the bed
        self._patrol_dir = 1
        self._pause_t = 0.0
        self.target = self._waypoint()

    def _waypoint(self):
        x, z = self.PATROL[self._patrol_i]
        return np.array([x, FLOOR + 0.03, z])

    def restore(self, life_path):
        """Legacy counts only, from an old record's crab_forage /
        crab_retreat receipts. Restoring never resurrects an action:
        no memory is rebuilt, no spot is remembered, mode/choice/
        appetite/position/phase are untouched, and the counts can
        never increase afterwards. Returns True if any legacy count
        was found."""
        if not life_path:
            return False
        foraged = 0
        retreats = 0
        spots = set()
        try:
            with open(life_path, encoding="utf-8") as fh:
                for line in fh:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        r = json.loads(line)
                    except ValueError:
                        continue
                    event = r.get("event")
                    if event == "crab_forage":
                        foraged += 1
                        if r.get("pos"):
                            spots.add((round(float(r["pos"][0]), 2),
                                       round(float(r["pos"][2]), 2)))
                    elif event == "crab_retreat":
                        retreats += 1
        except (FileNotFoundError, TypeError):
            return False
        self.foraged = foraged
        self.retreats = retreats
        self.spots_known = len(spots)
        return bool(foraged or retreats)

    def step(self, dt, sim=None):
        """One coded patrol step. `sim` is accepted for the old call
        signature and deliberately never read: nothing in the reef
        changes what Carlos does, and he writes nothing back — no
        receipts, no events, no decisions."""
        if dt <= 0:
            return
        if self._pause_t > 0.0:
            # coded pause at the end of the patrol, watching: legs
            # still (phase is distance-driven), eye stalks level.
            self._pause_t -= dt
            self.lean = 0
            return
        target = self._waypoint()
        self.target = target
        d = target - self.p
        d[1] = 0.0
        dist = float(np.linalg.norm(d))
        if dist <= 1e-9:
            self._advance_patrol()
            return
        step = min(dist, self.SIDLE * dt)
        self.p = self.p + d / dist * step
        # territory is a hard coded bound, whatever happens outside
        self.p[0] = min(max(float(self.p[0]), self.TERR_X[0]),
                        self.TERR_X[1])
        self.p[2] = min(max(float(self.p[2]), self.TERR_Z[0]),
                        self.TERR_Z[1])
        self.p[1] = FLOOR + 0.03
        self.phase += step / 0.03 * np.pi   # legs cycle with distance
        self.lean = int(np.sign(d[0])) if abs(d[0]) > 0.3 * dist else 0
        if step >= dist:
            self._advance_patrol()

    def _advance_patrol(self):
        """Next coded waypoint, ping-ponging at the ends with a pause.
        Pure index arithmetic — the patrol order never changes."""
        nxt = self._patrol_i + self._patrol_dir
        if nxt < 0 or nxt >= len(self.PATROL):
            self._patrol_dir = -self._patrol_dir
            nxt = self._patrol_i + self._patrol_dir
            self._pause_t = self.PAUSE_TIME
            self.lean = 0
        self._patrol_i = nxt
        self.target = self._waypoint()


# ---------------------------------------------------------------------------
# the minnows' memory bank unit: ONE bank, ONE store, for the whole
# school as a unit. The minnows are collective to it — they all read
# from it, they all write to it, they all learn from it together. When
# one minnow learns something (a food spot, a safe hiding place, a
# threat), it goes into the bank, and ANY minnow in the school can draw
# on it. The bank belongs to the school, not to any single minnow: no
# minnow has a memory of its own. Nothing else reads this bank — the
# clownfish, Gill and the starfish each keep their own memories.
#
# The bank is learned as a unit: it replays only the minnows' own events
# from the reef's record file (minnow_nibble / minnow_safe /
# minnow_threat), so what the school learned survives a restart, and it
# keeps learning live as the minnows nibble, hide and get startled.
# ---------------------------------------------------------------------------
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


# ---------------------------------------------------------------------------
# Gill, the Moorish idol (Zanclus cornutus) — ONE solitary fish.
#
# Look: a tall, thin disc, NOT a torpedo — body 0.45 m tall, 0.35 m long,
# bold VERTICAL black and white bands, bright yellow on the dorsal fin
# and the tail, a VERY LONG white filament trailing from the front of the
# dorsal fin (the signature — a ribbon, ~0.38 m), a small tubular snout
# at the front, one large dark eye.
#
# Movement: graceful, slow and smooth. He glides, turns slowly, hovers.
# No darts, no bursts — cruise 0.18 m/s, and he eases into every turn.
# Solitary: Moorish idols do not school, and Gill is a leader, alone.
#
# Behaviour: swims gracefully around the reef, visits the anemone, grazes
# algae/sponge bits off the coral and the rocks, nibbles the same small
# morsels as the minnows (a nibble, not a hunt). Slow, deliberate choices
# every 6 s: cruise, visit the anemone, graze, rest — the starfish's
# pace, not the minnows' darting.
#
# Memory: Gill's OWN individual memory (IdolMemory) — his graze spots and
# his rest spots, learned by him alone. He does NOT read the minnows'
# bank, and nobody reads his. He replays only his own events from the
# reef's record file, so what he learned survives a restart.
# ---------------------------------------------------------------------------
class IdolMemory:
    """Gill's own individual memory: the graze spots he found good and the
    spots he rested at, learned by him alone."""

    def __init__(self, life_path=None):
        self.graze = {}     # rounded pos -> times grazed there
        self.rests = {}     # rounded pos -> times rested there
        self.life_path = life_path
        if life_path is not None:
            self.replay()

    @staticmethod
    def _key(pos):
        return tuple(round(float(x), 1) for x in pos)

    def note_graze(self, pos):
        key = self._key(pos)
        self.graze[key] = self.graze.get(key, 0) + 1

    def note_rest(self, pos):
        key = self._key(pos)
        self.rests[key] = self.rests.get(key, 0) + 1

    def favorite_graze(self):
        if not self.graze:
            return None
        key = max(self.graze, key=lambda k: self.graze[k])
        return np.array(key, float)

    def favorite_rest(self):
        if not self.rests:
            return None
        key = max(self.rests, key=lambda k: self.rests[k])
        return np.array(key, float)

    def replay(self):
        """Rebuild Gill's memory from the reef's record: only HIS events."""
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
                    if ev == "idol_graze":
                        self.note_graze(pos)
                    elif ev == "idol_rest":
                        self.note_rest(pos)
        except (FileNotFoundError, TypeError):
            pass


class MoorishIdol:
    BODY_LEN = 0.35           # nose to tail: a disc, taller than it is long
    BODY_HEIGHT = 0.45        # top of the dorsal fin to the belly
    FILAMENT_LEN = 0.38       # the trailing white ribbon off the dorsal fin
    CRUISE = 0.18             # m/s: a slow, graceful glide
    MAX_SPEED = 0.35
    DECIDE_EVERY = 6.0        # seconds between slow, deliberate choices
    ANEMONE_SPOT = np.array([0.45, 0.10, 0.50])   # near the anemone, above its rock
    GRAZE_SPOTS = [           # algae/sponge bits, on the coral and the rocks
        np.array([-2.00, -0.60, 0.80]),
        np.array([1.90, -0.55, 0.70]),
        np.array([0.90, -0.70, 0.42]),
        np.array([-0.90, -0.65, -0.90]),
    ]

    def __init__(self, rng, pos, life_path=None):
        self.rng = rng
        self.p = np.asarray(pos, float)
        self.a = 2.6                    # heading, in the x-z plane (facing the anemone)
        self.th = 0.0
        self.v = 0.0                    # scalar speed along the heading
        self.mode = "cruise"            # cruise | to_anemone | graze | rest
        self.target = None
        self.mode_t = rng.uniform(4.0, 8.0)
        self.rest_t = 0.0
        self.hover_y = None
        self.graze_t = 0.0
        self.nibble_t = 0.0
        self.filament_phase = 0.0
        self.choice = "nothing yet"
        self.choice_why = ""
        self.memory = IdolMemory(life_path)
        self.nibbles = 0
        self.grazes = 0
        self.visits = 0

    # --- vision: full eye view like the clownfish, 100 degrees wide. ---
    def _sees_morsel(self, sim):
        m = sim.sim.morsel
        if m is None:
            return None
        to = m["pos"] - self.p
        d = float(np.linalg.norm(to))
        if d > 5.0:
            return None
        fwd = np.array([np.cos(self.a), np.sin(self.a)])
        side = np.array([-np.sin(self.a), np.cos(self.a)])
        horiz = np.array([to[0], to[2]])
        b = float(np.degrees(np.arctan2(horiz @ side, horiz @ fwd)))
        if abs(b) > 50.0:
            return None
        return {"target": "morsel", "dist": d, "bearing": round(b, 1)}

    def _target_speed(self):
        """How fast he means to go, by mode: a slow glide to graze, a
        little quicker to the anemone, a cruise in between."""
        return {"cruise": self.CRUISE, "to_anemone": 0.22,
                "graze": 0.12}.get(self.mode, self.CRUISE)

    def _decide(self, sim):
        # slow, deliberate choices, weighted by his own memory: graze where
        # HE found food before, rest where HE rested before. Nothing is
        # forced, and nothing comes from any other creature's memory.
        seen = self._sees_morsel(sim)
        if seen is not None and self.rng.random() < 0.6:
            self.choice = "graze the morsel"
            self.choice_why = f"saw a morsel {seen['dist']:.1f}m away"
            self.target = sim.sim.morsel["pos"].copy()
            self.mode = "graze"
        else:
            options = []
            options.append(("graze", 0.35))
            options.append(("anemone", 0.25))
            options.append(("cruise", 0.25))
            options.append(("rest", 0.15))
            total = sum(w for _, w in options)
            r = self.rng.random() * total
            pick = options[-1][0]
            for name, w in options:
                r -= w
                if r <= 0:
                    pick = name
                    break
            if pick == "graze":
                fav = self.memory.favorite_graze()
                if fav is not None:
                    self.target = fav
                    self.choice_why = "back to a graze spot I found good"
                else:
                    self.target = self.GRAZE_SPOTS[self.rng.integers(len(self.GRAZE_SPOTS))].copy()
                    self.choice_why = "a new patch of algae on the coral"
                self.choice = "graze"
                self.mode = "graze"
            elif pick == "anemone":
                self.choice = "visit the anemone"
                self.choice_why = "gliding over to the anemone"
                self.target = self.ANEMONE_SPOT.copy()
                self.mode = "to_anemone"
            elif pick == "rest":
                fav = self.memory.favorite_rest()
                self.target = fav if fav is not None else self.p.copy()
                self.choice = "rest"
                self.choice_why = "hovering a while"
                self.mode = "rest"
                self.rest_t = self.rng.uniform(4.0, 8.0)
                self.hover_y = float(self.p[1])
            else:
                self.choice = "cruise"
                self.choice_why = "gliding through the middle water"
                self.target = self.p + np.array(
                    [self.rng.uniform(-0.8, 0.8), self.rng.uniform(-0.2, 0.3),
                     self.rng.uniform(-0.6, 0.6)])
                self.target = np.clip(self.target,
                                      lc.LiveFish.BOX_MIN + 0.15,
                                      lc.LiveFish.BOX_MAX - 0.15)
                self.mode = "cruise"
        sim.receipt("idol_choice", chose=self.choice, why=self.choice_why)
        # the trip allowance: he gets time to actually ARRIVE. A graze
        # spot can be 2 m away and he glides to it at 0.12 m/s — a flat
        # 6 s would cut every trip short before he got there, and he would
        # never graze at all. So the timer is the trip time at the speed
        # he will actually go, plus a margin (capped at 30 s); resting
        # and hovering keep the plain 6 s.
        if self.target is not None and self.mode in ("cruise", "to_anemone", "graze"):
            d = float(np.linalg.norm(self.target - self.p))
            self.mode_t = min(30.0, d / max(self._target_speed(), 0.05) + 5.0)
        else:
            self.mode_t = self.DECIDE_EVERY

    def step(self, dt, sim):
        # the filament sways gently, always — even when he hovers.
        self.filament_phase += dt * 1.5
        self.mode_t -= dt
        self.nibble_t -= dt
        if self.mode == "rest":
            # hover: a gentle bob where he is, going nowhere in a hurry.
            self.rest_t -= dt
            self.v += (0.0 - self.v) * min(1.0, 1.5 * dt)
            if self.hover_y is not None:
                self.p[1] = self.hover_y + 0.02 * np.sin(sim.time * 0.7)
            if self.rest_t <= 0 or self.mode_t <= 0:
                self.memory.note_rest(self.p)
                sim.receipt("idol_rest", pos=[round(float(x), 2) for x in self.p])
                self._decide(sim)
            return
        if self.mode_t <= 0:
            self._decide(sim)
        if self.mode == "graze" and self.graze_t > 0:
            # draped over the graze spot, nibbling: slow, unhurried.
            self.graze_t -= dt
            self.v += (0.0 - self.v) * min(1.0, 1.5 * dt)
            m = sim.sim.morsel
            if m is not None and self.nibble_t <= 0:
                if float(np.linalg.norm(m["pos"] - self.p)) < 0.12:
                    self.nibble_t = 3.0
                    self.nibbles += 1
                    self.memory.note_graze(m["pos"])
                    sim.receipt("idol_nibble",
                                pos=[round(float(x), 2) for x in m["pos"]])
            if self.graze_t <= 0:
                self._decide(sim)
            return
        # steer towards the target, slowly: he turns like a glider, never
        # like a dart. The turn rate is capped low on purpose.
        if self.target is not None:
            to = self.target - self.p
            d = float(np.linalg.norm(to))
            if d < 0.12:
                if self.mode == "to_anemone":
                    self.mode = "rest"
                    self.rest_t = self.rng.uniform(4.0, 8.0)
                    self.hover_y = float(self.p[1])
                    self.visits += 1
                    sim.receipt("idol_anemone",
                                pos=[round(float(x), 2) for x in self.p])
                    sim.events.append({"t": round(sim.time, 2), "event": "idol_anemone",
                                       "pos": [round(float(x), 2) for x in self.p]})
                    return
                if self.mode == "graze":
                    # arrived at the graze spot: settle over it and nibble.
                    self.graze_t = 3.0
                    self.mode_t = max(self.mode_t, 4.0)   # don't cut the graze short
                    self.grazes += 1
                    self.memory.note_graze(self.target)
                    sim.receipt("idol_graze",
                                pos=[round(float(x), 2) for x in self.target])
                    sim.events.append({"t": round(sim.time, 2), "event": "idol_graze",
                                       "pos": [round(float(x), 2) for x in self.target]})
                    return
                self._decide(sim)
                return
            want_a = float(np.arctan2(to[2], to[0]))
            want_th = float(np.arcsin(np.clip(to[1] / d, -0.5, 0.5)))
        else:
            want_a, want_th = self.a, 0.0
        # near a wall: turn home, gently, like the clownfish does.
        out = (np.maximum(lc.LiveFish.SOFT_MIN - self.p, 0)
               + np.maximum(self.p - lc.LiveFish.SOFT_MAX, 0))
        pull = float(np.clip(np.linalg.norm(out) / 0.4, 0, 1))
        if pull > 0:
            to_home = lc.LiveFish.HOME - self.p
            d = max(float(np.linalg.norm(to_home)), 1e-6)
            home_a = float(np.arctan2(to_home[2], to_home[0]))
            want_a = want_a + ((home_a - want_a + np.pi) % (2 * np.pi) - np.pi) * pull
            want_th = want_th * (1 - pull) + float(np.arcsin(np.clip(to_home[1] / d, -0.5, 0.5))) * pull
        swing = (want_a - self.a + np.pi) % (2 * np.pi) - np.pi
        self.a += float(np.clip(swing * 0.9, -0.9, 0.9)) * dt
        self.th += (want_th - self.th) * 0.5 * dt
        self.th = float(np.clip(self.th, -0.5, 0.5))
        target_speed = self._target_speed()
        self.v += (target_speed - self.v) * min(1.0, 1.2 * dt)
        self.v = float(np.clip(self.v, 0.0, self.MAX_SPEED))
        direction = np.array([np.cos(self.a) * np.cos(self.th), np.sin(self.th),
                              np.sin(self.a) * np.cos(self.th)])
        self.p = self.p + self.v * dt * direction
        clamped = np.clip(self.p, lc.LiveFish.BOX_MIN, lc.LiveFish.BOX_MAX)
        if not np.array_equal(clamped, self.p):
            self.p = clamped
            self.v *= 0.5


# ---------------------------------------------------------------------------
# the reef sim: one LiveSim (clownfish) + starfish + minnow school + mussels
#   + Gill the Moorish idol
# ---------------------------------------------------------------------------
class ReefSim:
    def __init__(self, seed=7, life_path=None, counts=None,
                 clownfish_life_path=None, lineage_path=None):
        # lineage_path None -> derived beside the reef record (the
        # forever file); "" -> in-memory chain only (probes).
        self.rng = np.random.default_rng(seed)
        self.seed = seed
        self.counts = {**DEFAULT_COUNTS,
                       **(counts if counts is not None else load_counts())}
        for k, (lo, hi) in COUNT_LIMITS.items():
            self.counts[k] = max(lo, min(hi, int(self.counts[k])))
        # the clownfish sim, with the clownfish's OWN individual memory:
        # its own FishLife, its own file (clownfish-life.jsonl). Nothing
        # else reads it or writes to it — it is not shared, not merged.
        # The engine's LiveSim wires Room.life to it, so the clownfish's
        # own receipts (morsel_spawn, choice, fish_mode) land there, and
        # its choices read only it (food_spot, favorite_rest,
        # hunt_success_rate — all from its own file).
        self.sim = lc.LiveSim(seed=seed, life_path=(
            CLOWNFISH_LIFE if clownfish_life_path is None else clownfish_life_path))
        # the reef's RECORD: one append-only log of everything that
        # happened (all creatures' events, in one file, for the record).
        # A record, not a choice memory — no creature draws its choices
        # from it.
        self.life = ReefLife(life_path)
        lc.SIM = self.sim
        self.events = []            # timed reef events, for window-picking
        self._last_dart_record = -99.0
        # mussel beds: two on the sand, one on the anemone rock
        self.beds = self._make_beds()
        for i, bed in enumerate(self.beds):
            self.life.record(self.life.base + 0.0, 0.0, "mussel_bed",
                             bed=i, pos=[round(float(x), 2) for x in bed.centre],
                             n=len(bed))
        # the starfish: ONE at any given time (Gary, 2026-12-04).
        # The lineage chain says which generation lives now and what
        # solving power it inherited; the reef record replays this
        # individual's own eating/trips/checkpoints. Counts 0 means
        # he is simply not in the room and the lineage file is not
        # created or touched.
        self.lineage = None
        self.starfish = None
        self._starfish_checkpoint_t = 60.0
        self._closed = False
        if self.counts["starfish"] >= 1:
            path = (default_lineage_path(life_path)
                    if lineage_path is None else lineage_path)
            self.lineage = LineageChain(path)
            if not self.lineage.records:
                self.lineage.genesis()
            self.starfish = Starfish(
                self.rng, generation=self.lineage.current_generation,
                inherited=self.lineage.current_payload)
            restored = self.starfish.restore(life_path)
            self.life.record(
                self.life.base + 0.0, 0.0, "starfish_born",
                generation=self.starfish.generation,
                bed=[round(float(x), 2) for x in Starfish.BED],
                growth=round(float(self.starfish.growth), 3),
                eaten=self.starfish.eaten,
                skill_points=self.starfish.skill_points,
                lineage_head=self.lineage.head_hash[:12],
                restored=bool(restored))
        # Gill, the Moorish idol: one solitary fish, middle/upper water.
        self.idol = (MoorishIdol(self.rng, [0.80, 0.35, -0.10], life_path)
                     if self.counts["idol"] >= 1 else None)
        self.school = MinnowSchool(self.rng, n=self.counts["minnows"],
                                   life_path=life_path)
        # Carlos the crab, coded spectator on the starfish bed area
        # (Gary, 2026-12-04): no actions, no memory — restore() only
        # recovers his legacy counts from an old record, if any.
        self.crab = Crab(self.rng) if self.counts["crab"] >= 1 else None
        if self.crab is not None:
            restored = self.crab.restore(life_path)
            self.life.record(self.life.base + 0.0, 0.0, "crab_born",
                             home=[round(float(x), 2) for x in Crab.HOME],
                             mode=self.crab.mode,
                             spots_known=self.crab.spots_known,
                             restored=bool(restored))
        self._register_room()

    @property
    def time(self):
        return self.sim.time

    def receipt(self, event, **kw):
        # into the reef's RECORD (the one log file) — not into any
        # creature's memory. The clownfish's own receipts go through its
        # room to its own FishLife; reef events come here.
        self.life.record(self.life.base + self.time, self.time, event, **kw)

    def _make_beds(self):
        sizes = _mussel_bed_sizes(self.counts["mussels"])
        return [
            MusselBed(MUSSEL_BED_CENTRES[0], sizes[0], self.rng),
            MusselBed(MUSSEL_BED_CENTRES[1], sizes[1], self.rng),
            MusselBed(MUSSEL_BED_CENTRES[2], sizes[2], self.rng,
                      y=FLOOR + 0.10),
        ]

    def _starfish_checkpoint(self):
        sf = self.starfish
        if sf is None or sf.mode == "dying":
            return
        self.receipt("starfish_checkpoint", generation=sf.generation,
                     eaten=sf.eaten, age_s=round(float(sf.age_s), 2),
                     wear=round(float(sf.wear), 6),
                     skill_points=sf.skill_points,
                     coverage_mask=sf.coverage_mask)

    def _transfer_lineage(self):
        """Death -> child, atomically: pack the parent's solving
        power into 14 binary bytes, commit it to the hash chain
        (fsynced) BEFORE the child exists, then replace the parent
        with the child cube in the bed and renew the mussels. One
        starfish at any given time — never two, never none."""
        parent = self.starfish
        payload = parent.payload_for_child(self)
        record = self.lineage.transfer(parent.generation,
                                       parent.death_cause,
                                       parent.age_s, payload)
        self.receipt("starfish_death", generation=parent.generation,
                     cause=parent.death_cause, eaten=parent.eaten,
                     age_s=round(float(parent.age_s), 2),
                     size=round(float(parent.size), 3),
                     skill_points=parent.skill_points,
                     payload_bytes=len(payload),
                     lineage_head=record["hash"][:12])
        self.events.append({"t": round(self.time, 2),
                            "event": "starfish_death",
                            "generation": parent.generation,
                            "cause": parent.death_cause})
        child = Starfish(self.rng, generation=parent.generation + 1,
                         inherited=unpack_lineage_payload(payload))
        # the reef renews for the new generation: beds restock, and
        # beds the child knows from the parent read as full again
        self.beds = self._make_beds()
        for i, mem in child.bed_memory.items():
            if i < len(self.beds):
                mem["left"] = len(self.beds[i])
        self.starfish = child
        self.receipt("mussels_renewed", generation=child.generation,
                     n=self.mussels_left())
        self.receipt("starfish_child_born", generation=child.generation,
                     parent_generation=parent.generation,
                     skill_points=child.skill_points,
                     skill=round(float(child.skill), 4),
                     beds_known=sorted(child.bed_memory.keys()),
                     payload_bytes=len(payload),
                     lineage_head=record["hash"][:12])
        self.events.append({"t": round(self.time, 2),
                            "event": "starfish_child_born",
                            "generation": child.generation})
        room = self.sim.room
        if "starfish_001" in room.objects:
            room.objects["starfish_001"]["position"] = \
                [round(float(x), 3) for x in child.p]
            room.objects["starfish_001"]["tags"] = [
                "starfish", "entity", "crawl", "live", child.mode,
                f"generation-{child.generation}"]

    def note_dart(self):
        # one dart record per 2 s at most: seven fish burst often, the life
        # file should not drown in them
        if self.time - self._last_dart_record >= 2.0:
            self._last_dart_record = self.time
            self.events.append({"t": round(self.time, 2), "event": "minnow_dart"})

    def _register_room(self):
        room = self.sim.room
        if self.starfish is not None:
            room.objects["starfish_001"] = room._entity(
                "starfish_001", "starfish", list(self.starfish.p), [0.0, 0.0, 0.0],
                ["starfish", "entity", "crawl", "live"], [0.25, 0.06, 0.25])
            room.objects["starfish_bed"] = room._entity(
                "starfish_bed", "starfish bed",
                [float(Starfish.BED[0]), FLOOR + 0.02, float(Starfish.BED[2])],
                [0.0, 0.0, 0.0], ["starfish", "bed", "home", "static"],
                [Starfish.BED_R * 2, 0.03, Starfish.BED_R * 2])
        if self.idol is not None:
            room.objects["idol_001"] = room._entity(
                "idol_001", "moorish idol", list(self.idol.p), [0.0, 0.0, 0.0],
                ["fish", "entity", "swim", "solitary", "live"], [0.20, 0.25, 0.10])
        if self.crab is not None:
            room.objects["crab_001"] = room._entity(
                "crab_001", "carlos the crab", list(self.crab.p),
                [0.0, 0.0, 0.0], ["crab", "entity", "sidle", "live"],
                [0.22, 0.08, 0.14])
        for f in self.school.fish:
            room.objects[f"minnow_{f.idx + 1:03d}"] = room._entity(
                f"minnow_{f.idx + 1:03d}", "minnow", list(f.p), [0.0, 0.0, 0.0],
                ["fish", "entity", "swim", "school", "live"], [0.16, 0.06, 0.06])
        for i, bed in enumerate(self.beds):
            room.objects[f"mussel_bed_{i + 1:03d}"] = room._entity(
                f"mussel_bed_{i + 1:03d}", "mussel bed", list(bed.centre),
                [0.0, 0.0, 0.0], ["mussel", "food", "static"],
                [0.2, 0.05, 0.15])

    def nearest_mussel_bed(self, pos):
        best, best_d = None, float("inf")
        for bed in self.beds:
            m, d = bed.nearest(pos)
            if m is not None and d < best_d:
                best, best_d = m, d
        return best, best_d

    def bed_of(self, mussel):
        for bed in self.beds:
            if any(np.array_equal(m, mussel) for m in bed.mussels):
                return bed
        return None

    def mussels_left(self):
        return sum(len(b) for b in self.beds)

    def step(self, dt=STEP):
        self.sim.step(dt)
        if self.starfish is not None:
            self.starfish.step(dt, self)
            if self.starfish.dead_ready:
                self._transfer_lineage()
            self._starfish_checkpoint_t -= dt
            if self._starfish_checkpoint_t <= 0:
                self._starfish_checkpoint_t = 60.0
                self._starfish_checkpoint()
        if self.idol is not None:
            self.idol.step(dt, self)
        self.school.step(dt, self)
        if self.crab is not None:
            self.crab.step(dt, self)
        room = self.sim.room
        if self.starfish is not None:
            room.objects["starfish_001"]["position"] = [round(float(x), 3) for x in self.starfish.p]
            room.objects["starfish_001"]["tags"] = [
                "starfish", "entity", "crawl", "live", self.starfish.mode,
                f"generation-{self.starfish.generation}"]
        if self.idol is not None:
            o = room.objects["idol_001"]
            o["position"] = [round(float(x), 3) for x in self.idol.p]
            o["tags"] = ["fish", "entity", "swim", "solitary", "live", self.idol.mode]
        if self.crab is not None:
            o = room.objects["crab_001"]
            o["position"] = [round(float(x), 3) for x in self.crab.p]
            o["tags"] = ["crab", "entity", "sidle", "live", self.crab.mode]
        live_ids = {f"minnow_{f.idx + 1:03d}" for f in self.school.fish}
        for key in [k for k in room.objects
                    if k.startswith("minnow_") and k not in live_ids]:
            del room.objects[key]
        for f in self.school.fish:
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
        # this individual's wear/skill checkpoint, so a restart
        # resumes the same life; then the clownfish's own life and
        # the reef's record.
        self._starfish_checkpoint()
        self.sim.close()
        self.life.checkpoint(self.time)
        self.life.close()

    def state(self):
        rms, mx = self.school.spread()
        sf = self.starfish
        idol = self.idol
        return {
            "time": round(self.time, 2),
            "starfish": None if sf is None else {
                "pos": [round(float(x), 3) for x in sf.p],
                "mode": sf.mode,
                "choice": sf.choice,
                "choice_why": sf.choice_why,
                "eat_progress": round(sf.eat_progress(), 2),
                "generation": sf.generation,
                "age_s": round(float(sf.age_s), 2),
                "eaten": sf.eaten,
                "size": round(float(sf.size), 3),
                "wear": round(float(sf.wear), 4),
                "life_remaining": round(float(sf.life_remaining), 4),
                "skill_points": sf.skill_points,
                "skill": round(float(sf.skill), 4),
                "inherited_skill_points": sf.inherited_skill_points,
                "parent_eaten": sf.parent_eaten,
                "parent_trips": sf.parent_trips,
                "parent_efficiency": round(float(sf.parent_efficiency), 3),
                "lineage_deaths": (self.lineage.deaths
                                   if self.lineage else 0),
                "lineage_head": (self.lineage.head_hash[:12]
                                 if self.lineage else None),
                "growth": round(float(sf.growth), 3),
                "growth_target": round(float(sf.growth_target), 3),
                "hunger": round(float(sf.hunger), 3),
                "in_bed": bool(sf.in_bed()),
                "steps_total": round(float(sf.steps_total), 1),
                "trips": len(sf.trips),
                "beds_known": sorted(sf.bed_memory.keys()),
                "regrowing_arm": sf.regrowing,
                "regrow_pct": sf.regrow_pct(),
                "light_level": round(sf.light["level"], 2),
                "brightest_arm": sf.light["brightest_arm"]},
            "idol": None if idol is None else {
                "pos": [round(float(x), 3) for x in idol.p],
                "mode": idol.mode,
                "choice": idol.choice,
                "choice_why": idol.choice_why,
                "speed": round(float(idol.v), 3),
                "nibbles": idol.nibbles,
                "grazes": idol.grazes,
                "anemone_visits": idol.visits,
                "graze_spots_learned": len(idol.memory.graze),
                "rest_spots_learned": len(idol.memory.rests)},
            "crab": None if self.crab is None else {
                "pos": [round(float(x), 3) for x in self.crab.p],
                "mode": self.crab.mode,
                "choice": self.crab.choice,
                "choice_why": self.crab.choice_why,
                "appetite": round(float(self.crab.appetite), 3),
                "foraged": self.crab.foraged,
                "retreats": self.crab.retreats,
                "spots_known": self.crab.spots_known},
            "mussels_left": self.mussels_left(),
            "mussels_total": self.counts["mussels"],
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


# ---------------------------------------------------------------------------
# drawing the reef creatures into the grid
# ---------------------------------------------------------------------------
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


def _put_force(chars, ink, zbuf, c, r, glyph_ch, color, z, record=None):
    """Like _put but paints over sand/relief glyphs too: the cube is a
    solid block sitting in front of the sand, so its faces must be
    solid — holes where a sand letter sits break the cube read. The
    reef z-buffer still applies, so nearer reef creatures win."""
    rows = chars.shape[0]
    if not (0 <= c < lc.COLS and 0 <= r < rows):
        return
    if z >= zbuf[r, c]:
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


def _occlude_front(chars, ink, zbuf, cells, z):
    """Make a painted creature sit IN FRONT, solid and unobstructed
    (Gary, 2026-12-04: "still obstructed not infront like we had it —
    go back to this one", his reference frame: Carlos and the cube
    solid on the bed, nothing crossing either body).

    `cells` is the creature's painted silhouette. Every cell one step
    outside that silhouette (the margin) is cleared of whatever glyph
    was there — bed rim, sand speckle, plankton, mussels, minnows,
    clownfish letters — and the z-buffer is stamped at the creature's
    depth, so the background stops AT the silhouette instead of
    showing through the glyph gaps or crossing the body. The creature
    is drawn last (front layer), so nothing paints back into the
    margin afterwards."""
    rows = chars.shape[0]
    for c, r in cells:
        for dr in (-1, 0, 1):
            for dc in (-1, 0, 1):
                nc, nr = c + dc, r + dr
                if (nc, nr) in cells:
                    continue
                if not (0 <= nc < lc.COLS and 0 <= nr < rows):
                    continue
                chars[nr, nc] = 0
                ink[nr, nc] = 0
                if zbuf[nr, nc] > z:
                    zbuf[nr, nc] = z


def _draw_mussels(chars, ink, zbuf, proj, reef):
    for bed in reef.beds:
        for m in bed.mussels:
            sx, sy, _ = proj.project(m[None])
            c, r = int(sx[0] // lc.CW), int(sy[0] // lc.CH)
            z = float(m[2])
            _put(chars, ink, zbuf, c, r, "(", MUSSEL_INK, z)
            _put(chars, ink, zbuf, c + 1, r, ")", MUSSEL_INK, z)
            _put(chars, ink, zbuf, c, r - 1, "_", MUSSEL_RIM, z)


def _draw_starfish_bed(chars, ink, zbuf, proj, reef):
    """His bed: a pale patch of sand along the bottom, rimmed, so home
    reads at a glance. Drawn under everything, only over background
    cells — rocks and arms are never painted over.

    The z is pushed FAR back (+2.0), not just a touch: the patch is
    ground, so every creature must paint over it. With only +0.05 the
    floor points' own z (0.28..0.88) still beat Carlos at his burrow
    (z 0.82), so rim/speck cells already in the z-buffer punched pale
    holes through his shell and legs — the sand pit obstructing him
    (Gary, 2026-12-04). Ground never wins against a creature."""
    cx, cz = float(Starfish.BED[0]), float(Starfish.BED[2])
    # rim: a ring on the sand plane
    for k in range(160):
        ang = k / 160.0 * 2 * np.pi
        pt = np.array([cx + Starfish.BED_R * np.cos(ang), FLOOR + 0.01,
                       cz + Starfish.BED_R * np.sin(ang)])
        sx, sy, _ = proj.project(pt[None])
        c, r = int(sx[0] // lc.CW), int(sy[0] // lc.CH)
        _put(chars, ink, zbuf, c, r, ":", BED_RIM, float(pt[2]) + 2.0)
    # inside: sparse pale specks, a swept patch of sand
    for gx in np.arange(-0.26, 0.27, 0.055):
        for gz in np.arange(-0.26, 0.27, 0.055):
            if gx * gx + gz * gz > (Starfish.BED_R * 0.92) ** 2:
                continue
            pt = np.array([cx + gx, FLOOR + 0.01, cz + gz])
            sx, sy, _ = proj.project(pt[None])
            c, r = int(sx[0] // lc.CW), int(sy[0] // lc.CH)
            _put(chars, ink, zbuf, c, r, ".", BED_SAND, float(pt[2]) + 2.0)


def _draw_starfish(chars, ink, zbuf, proj, reef, record=None):
    sf = reef.starfish
    sx, sy, _ = proj.project(sf.p[None])
    cx, cy = float(sx[0]), float(sy[0])
    z = float(sf.p[2])
    # five arms growing out of the cube: real 3D points from the
    # centre, projected through the same camera as everything else
    # (the camera's orbit mixes world x and z, so screen-space trig
    # would point the arms the wrong way). Length is growth x ARM_LEN:
    # a new cube has no arms at all, each feeding lengthens all five.
    # Young arms are pale, maturing to orange as he grows. Each arm is
    # a CONTINUOUS line that TAPERS — three cells tall at the base,
    # two in the middle, one at the tip — and curves gently, so it
    # reads as a plump starfish arm, not a straight spider leg. No
    # eyespots: invisible at this scale, and dark dots at the arm tips
    # read like eyes on feet, which is creepy.
    # dying: arms retract and the colour fades over the two seconds
    # before the child replaces him — the death reads on screen.
    fade = sf.death_progress()
    length = float(sf.growth) * Starfish.ARM_LEN * (1.0 - 0.7 * fade)
    if length >= 0.012:
        ink_base = STAR_PALE * (1.0 - sf.growth) + STAR_ORANGE * sf.growth
        ink_base = ink_base * (1.0 - 0.55 * fade) \
            + STAR_PALE * (0.55 * fade)
        for i in range(5):
            ang = sf.a + i * (2 * np.pi / 5)
            lifted = sf.arm_lifted(i)
            direction = np.array([np.cos(ang), 0.0, np.sin(ang)])
            tip = sf.p + direction * length
            tip[1] = FLOOR + 0.04 + (0.03 if lifted else 0.0)
            tx, ty, _ = proj.project(tip[None])
            n = max(4, int(np.hypot(tx[0] - cx, ty[0] - cy) / 9))
            for k in range(n + 1):
                frac = k / n
                # a gentle curve, so the arm reads as plump, not straight
                bend = 0.25 * frac * frac
                a2 = ang + bend
                d2 = np.array([np.cos(a2), 0.0, np.sin(a2)])
                pt = sf.p + d2 * (length * frac)
                pt[1] = FLOOR + 0.04 + (0.03 if lifted else 0.0)
                ax, ay, _ = proj.project(pt[None])
                ac, ar = int(ax[0] // lc.CW), int(ay[0] // lc.CH)
                col = ink_base * (1.0 - 0.25 * frac)
                # taper: three cells tall at the base, two in the
                # middle, one at the tip (young stubs stay slim)
                if frac < 0.33 and sf.growth > 0.35:
                    rows = (-1, 0, 1)
                elif frac < 0.66:
                    rows = (0, 1)
                else:
                    rows = (0,)
                for dr in rows:
                    _put_force(chars, ink, zbuf, ac, ar + dr, "*", col,
                               z, record=record)
            # tube feet: one pale dot under each DOWN arm, gripping
            if not lifted:
                pt = sf.p + direction * (length * 0.65)
                pt[1] = FLOOR + 0.02
                fx, fy, _ = proj.project(pt[None])
                fc, fr = int(fx[0] // lc.CW), int(fy[0] // lc.CH)
                _put_force(chars, ink, zbuf, fc, fr + 1, ".",
                           TUBE_FOOT, z, record=record)
    # the everted stomach: a small warm patch over the mussel.
    if sf.mode == "eat" and sf.target_mussel is not None:
        mx, my, _ = proj.project(np.asarray(sf.target_mussel, float)[None])
        mc, mr = int(mx[0] // lc.CW), int(my[0] // lc.CH)
        for dc, dr in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)):
            _put_force(chars, ink, zbuf, mc + dc, mr + dr, "~",
                       STOMACH, z - 0.015, record=record)
    # the cube: his body, at every stage. A 3/4-view block in screen
    # space (like the old disc): lit top face, orange front, deep
    # side. Drawn last, over the arm bases — the arms grow OUT of it.
    # The body widens with SIZE (lifespan is size: past full arms he
    # keeps growing broader until eating ends the life), and shrinks
    # back as he dies.
    cc, cr = int(cx // lc.CW), int(cy // lc.CH)
    pad = 1 if sf.size >= 0.6 and fade < 0.5 else 0
    deep = STAR_DEEP * (1.0 - 0.55 * fade) + STAR_PALE * (0.55 * fade)
    pale = STAR_PALE * (1.0 - 0.35 * fade)
    front = STAR_ORANGE * (1.0 - 0.55 * fade) + STAR_PALE * (0.55 * fade)
    for dr in (-2, -1, 0, 1):                   # right face, in shade
        _put_force(chars, ink, zbuf, cc + 3 + pad, cr + dr, "%", deep,
                   z - 0.01, record=record)
    for dc in range(-2 - pad, 4 + pad):         # top face, lit
        _put_force(chars, ink, zbuf, cc + dc, cr - 2, "=", pale,
                   z - 0.02, record=record)
    for dc in range(-3 - pad, 3 + pad):         # front face
        for dr in (-1, 0, 1, 2):
            _put_force(chars, ink, zbuf, cc + dc, cr + dr, "#",
                       front, z - 0.03, record=record)


def _draw_crab(chars, ink, zbuf, proj, reef, record=None):
    """Carlos, front-facing, sidling: broad brick-red shell, two claws
    up (left bigger), eye stalks leaning into his travel, three legs a
    side scuttling. Screen-space like the cube, so he reads as a crab
    from any camera. His burrow ring is drawn under him on the sand."""
    crab = reef.crab
    hx, hz = float(Crab.HOME[0]), float(Crab.HOME[2])
    # the burrow ring is a ground marking too: z pushed back (+1.5, in
    # front of the bed patch's +2.0, behind Carlos himself) so ring
    # cells never punch holes through his shell or legs
    for k in range(60):
        ang = k / 60.0 * 2 * np.pi
        pt = np.array([hx + 0.13 * np.cos(ang), FLOOR + 0.01,
                       hz + 0.13 * np.sin(ang)])
        sx, sy, _ = proj.project(pt[None])
        _put(chars, ink, zbuf, int(sx[0] // lc.CW), int(sy[0] // lc.CH),
             ":", BED_RIM, float(pt[2]) + 1.5)
    sx, sy, _ = proj.project(crab.p[None])
    cc, cr = int(sx[0] // lc.CW), int(sy[0] // lc.CH)
    z = float(crab.p[2])
    bob = -1 if np.sin(crab.phase) > 0.3 else 0  # claws bob as he sidles
    # Carlos dominance look (Gary's chosen look): he is drawn in the
    # front layer (see draw_reef) with every body cell recorded, then
    # _occlude_front clears the margin around his silhouette, so
    # plankton, sand speckle and the bed rim stop at his body instead
    # of showing through the glyph gaps. The bed and burrow ring stay
    # pushed back in z, so the sand pit cannot cross him.
    # legs: three a side, tips alternating with the scuttle phase;
    # force-painted like the shell so they read solid over the sand
    for side in (-1, 1):
        glyph = "/" if side < 0 else "\\"
        for i in range(3):
            base_c = cc + side * (3 + i)
            lift = 1 if np.sin(crab.phase + i * 2.1
                               + (0 if side < 0 else np.pi)) > 0 else 0
            _put_force(chars, ink, zbuf, base_c + side, cr + 2 - lift,
                       glyph, CRAB_SHELL, z + 0.01, record=record)
            _put_force(chars, ink, zbuf, base_c + 2 * side, cr + 3 - lift,
                       glyph, CRAB_SHELL, z + 0.01, record=record)
    # shell: broad and flat, 11 wide, with the dark under-shell row
    for dc in range(-4, 5):
        _put_force(chars, ink, zbuf, cc + dc, cr - 1, "#", CRAB_LIGHT, z, record=record)
    for dc in range(-5, 6):
        _put_force(chars, ink, zbuf, cc + dc, cr, "#", CRAB_SHELL, z, record=record)
    for dc in range(-4, 5):
        _put_force(chars, ink, zbuf, cc + dc, cr + 1, "#", CRAB_DARK, z, record=record)
    for dc in range(-4, 5):
        _put_force(chars, ink, zbuf, cc + dc, cr + 2, "#", CRAB_DARK, z, record=record)
    # claws up either side, left bigger, pincer notch on the outside
    for dc, dr, glyph in [(-9, -3, "("), (-8, -3, "#"), (-7, -3, "#"),
                          (-9, -2, "("), (-8, -2, "#"), (-7, -2, "#"),
                          (-6, -2, "#"), (-9, -1, "("), (-8, -1, "#"),
                          (-7, -1, "#")]:
        _put_force(chars, ink, zbuf, cc + dc, cr + dr + bob,
                   glyph, CRAB_CLAW, z - 0.01, record=record)
    for dc, dr, glyph in [(7, -3, "#"), (8, -3, "#"), (9, -3, ")"),
                          (6, -2, "#"), (7, -2, "#"), (8, -2, "#"),
                          (9, -2, ")"), (8, -1, "#"), (9, -1, ")")]:
        _put_force(chars, ink, zbuf, cc + dc, cr + dr + bob,
                   glyph, CRAB_CLAW, z - 0.01, record=record)
    # eye stalks, leaning into his travel
    for dc in (-1, 1):
        _put_force(chars, ink, zbuf, cc + dc + crab.lean, cr - 3,
                   "|", CRAB_LIGHT, z - 0.02, record=record)
        _put_force(chars, ink, zbuf, cc + dc + crab.lean, cr - 4,
                   "@", CRAB_EYE, z - 0.02, record=record)


def _draw_idol(chars, ink, zbuf, proj, reef):
    """Gill, the Moorish idol: a tall disc with VERTICAL black and white
    bands, a yellow dorsal fin and tail, a long white filament trailing
    off the front of the dorsal fin, a small snout and one large dark eye.

    The disc is a vertical ellipse in screen space: the body axis runs
    tail -> nose (projected from the heading), the height runs top ->
    belly. Bands run across the body (tail to nose), so they read as the
    idol's vertical stripes from any camera angle."""
    idol = reef.idol
    if idol is None:
        return
    fwd = np.array([np.cos(idol.a), 0.0, np.sin(idol.a)])
    up = np.array([0.0, 1.0, 0.0])
    side = np.array([-np.sin(idol.a), 0.0, np.cos(idol.a)])
    nose = idol.p + fwd * (MoorishIdol.BODY_LEN / 2)
    tail = idol.p - fwd * (MoorishIdol.BODY_LEN / 2)
    top = idol.p + up * (MoorishIdol.BODY_HEIGHT / 2)
    bottom = idol.p - up * (MoorishIdol.BODY_HEIGHT / 2)
    sx, sy, _ = proj.project(np.array([idol.p, nose, tail, top, bottom]))
    ccx, ccy = float(sx[0]), float(sy[0])
    nx, ny = float(sx[1]), float(sy[1])
    tx, ty = float(sx[2]), float(sy[2])
    ex = np.array([nx - tx, ny - ty])
    half_len = float(np.linalg.norm(ex)) / 2.0
    if half_len < 1.0:
        return
    ex = ex / (2.0 * half_len)
    half_h = abs(float(sy[3]) - float(sy[4])) / 2.0
    if half_h < 1.0:
        return
    z = float(idol.p[2])
    facing_right = nx > tx
    # the eye cell: inside the disc, so the body loop must leave it blank
    # for the eye (a painted body cell is not background, and _put will
    # not paint over it).
    eye_px = ccx + ex[0] * 0.62 * half_len
    eye_py = ccy + ex[1] * 0.62 * half_len - 0.30 * half_h
    eye_cell = (int(eye_px // lc.CW), int(eye_py // lc.CH))
    # --- the disc: a tall vertical ellipse of cells, with VERTICAL bands
    # (alternate black and white columns across the body, tail to nose).
    # u runs -1 (tail) to +1 (nose) along the body axis; v runs -1 (top)
    # to +1 (belly). Five bands: white, black, white, black, white.
    c_lo = max(0, int((ccx - half_len) // lc.CW) - 1)
    c_hi = min(lc.COLS - 1, int((ccx + half_len) // lc.CW) + 1)
    r_lo = max(0, int((ccy - half_h) // lc.CH) - 1)
    r_hi = min(chars.shape[0] - 1, int((ccy + half_h) // lc.CH) + 1)
    for r in range(r_lo, r_hi + 1):
        for c in range(c_lo, c_hi + 1):
            if (c, r) == eye_cell:
                continue
            px, py = (c + 0.5) * lc.CW, (r + 0.5) * lc.CH
            d = np.array([px - ccx, py - ccy])
            u = float(d @ ex) / half_len
            v = float(d[1]) / half_h
            if u * u + v * v > 1.0:
                continue
            band = min(4, max(0, int((u + 1.0) / 2.0 * 5)))
            col = IDOL_WHITE if band % 2 == 0 else IDOL_BLACK
            _put(chars, ink, zbuf, c, r, "#", col, z)
    # --- the eye: one large dark cell, just in front of the black eye
    # band, upper third — prominent, on white so it reads. ---
    _put(chars, ink, zbuf, eye_cell[0], eye_cell[1], "@", IDOL_BLACK, z - 0.01)
    # --- the snout: a small tubular mouth at the front. ---
    snx, sny = nx + ex[0] * 5, ny + ex[1] * 5
    _put(chars, ink, zbuf, int(snx // lc.CW), int(sny // lc.CH),
         ">" if facing_right else "<", IDOL_WHITE, z - 0.01)
    # --- the dorsal fin: yellow, along the top edge, taller at the front
    # (the front of the dorsal fin is where the filament attaches). ---
    for u in np.linspace(-0.85, 0.85, 8):
        v_top = -np.sqrt(max(0.0, 1.0 - u * u))
        lift = 0.10 + (0.14 * (u - 0.4) / 0.6 if u > 0.4 else 0.0)
        fx = ccx + ex[0] * u * half_len
        fy = ccy + ex[1] * u * half_len + (v_top - lift) * half_h
        _put(chars, ink, zbuf, int(fx // lc.CW), int(fy // lc.CH), "*",
             IDOL_YELLOW, z - 0.01)
    # --- the tail: a yellow fan at the rear. ---
    for v in (-0.30, 0.0, 0.30):
        fx = ccx - ex[0] * 1.10 * half_len
        fy = ccy - ex[1] * 1.10 * half_len + v * half_h
        _put(chars, ink, zbuf, int(fx // lc.CW), int(fy // lc.CH),
             "<" if facing_right else ">", IDOL_YELLOW, z - 0.01)
    fx = ccx - ex[0] * 1.28 * half_len
    fy = ccy - ex[1] * 1.28 * half_len
    _put(chars, ink, zbuf, int(fx // lc.CW), int(fy // lc.CH),
         "<" if facing_right else ">", IDOL_YELLOW, z - 0.01)
    # --- the filament: the signature. A thin white ribbon off the front
    # of the dorsal fin, trailing up and behind, swaying gently. 21 points
    # over 0.38 m, so the cells land about one cell apart and the ribbon
    # reads as a continuous line, not a dashed one. ---
    base = idol.p + fwd * 0.10 + up * (MoorishIdol.BODY_HEIGHT / 2 - 0.02)
    fil_pts = []
    for k in range(21):
        s = k / 20.0
        pt = (base + (-fwd) * (MoorishIdol.FILAMENT_LEN * s)
              + up * (0.10 * s)
              + side * (0.05 * np.sin(idol.filament_phase + s * 4.0)))
        fil_pts.append(pt)
    fsx, fsy, _ = proj.project(np.array(fil_pts))
    prev = None
    for i in range(21):
        c, r = int(fsx[i] // lc.CW), int(fsy[i] // lc.CH)
        if prev is not None:
            dx, dy = fsx[i] - prev[0], fsy[i] - prev[1]
            if abs(dy) > abs(dx) * 1.5:
                g = "|"
            elif abs(dx) > abs(dy) * 1.5:
                g = "-"
            else:
                g = "/" if dx * dy < 0 else "\\"
        else:
            g = "|"
        _put(chars, ink, zbuf, c, r, g, IDOL_WHITE, z - 0.02)
        prev = (fsx[i], fsy[i])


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
    """Draw mussels, starfish, Gill and the minnow school into the grid,
    plus a reef status line under the clownfish's own HUD lines."""
    proj = ReefProjector(rows)
    zbuf = np.full((rows, lc.COLS), 99.0)
    if reef.starfish is not None:
        _draw_starfish_bed(chars, ink, zbuf, proj, reef)
    _draw_mussels(chars, ink, zbuf, proj, reef)
    if reef.idol is not None:
        _draw_idol(chars, ink, zbuf, proj, reef)
    _draw_minnows(chars, ink, zbuf, proj, reef)
    # eaten plankton: the glow is gone where a minnow ate it, until the
    # mote regrows (reef's own draw pass; engine files untouched).
    # This runs BEFORE the front layer: an arm cell is "*", a mote
    # glyph, and clearing eaten motes afterwards could punch a hole
    # in the starfish.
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
    # FRONT LAYER — the starfish and Carlos, solid and IN FRONT, like
    # Gary's reference frame (2026-12-04: "still obstructed not
    # infront like we had it — go back to this one"). They draw LAST,
    # farther of the two first, every body cell force-painted and
    # recorded, then the margin around each silhouette is cleared so
    # bed rim, sand speckle, plankton, mussels and minnows stop at
    # the body instead of crossing it. Before this, the starfish had
    # no occlusion treatment at all, his arms only painted over
    # background glyphs (holes wherever a sand/rock/minnow glyph
    # sat), and the minnows drew after both creatures, painting over
    # the arm "*" and leg "/" glyphs (both count as background).
    # the front layer ignores the z-buffer the rest of the reef left:
    # a nearer minnow or mussel stamp must not stop an arm or a leg
    # cell painting — in front means in front. The two creatures
    # still order against each other (farther first) on a clean buffer.
    zbuf[:] = 99.0
    front = []
    if reef.crab is not None:
        front.append((float(reef.crab.p[2]), _draw_crab))
    if reef.starfish is not None:
        front.append((float(reef.starfish.p[2]), _draw_starfish))
    for z, draw in sorted(front, key=lambda item: -item[0]):
        cells = set()
        draw(chars, ink, zbuf, proj, reef, record=cells)
        _occlude_front(chars, ink, zbuf, cells, z)
    st = reef.state()
    sf = st["starfish"]
    idol = st["idol"]
    sf_mode = sf["mode"] if sf is not None else "-"
    idol_mode = idol["mode"] if idol is not None else "-"
    if idol_mode == "to_anemone":
        idol_mode = "anemone"
    # short, so it fits the 90-column grid instead of running off the edge:
    # segments only for creatures present, squeezed if everything is in.
    # The lineage read (generation, arms, life, solving power) is the
    # game, so it squeezes last.
    parts = [f"starfish {sf_mode}"]
    if sf is not None:
        parts[0] += (f" g{sf['generation']} arms{round(100 * sf['growth'])}"
                     f" life{round(100 * sf['life_remaining'])}"
                     f" pow{sf['skill_points']}")
    parts.append(f"mussels {st['mussels_left']}/{st['mussels_total']}")
    parts.append(f"minnows {st['school']['mode']} "
                 f"{st['school']['spread_rms']:.2f}m")
    if idol is not None:
        parts.append(f"idol {idol_mode}")
    if st["crab"] is not None:
        parts.append(f"crab {st['crab']['mode']}")
    line = "reef: " + " | ".join(parts)
    if len(line) > lc.COLS:
        line = line.replace(f"/{st['mussels_total']}", "")
    if len(line) > lc.COLS:
        line = line.replace(f"minnows {st['school']['mode']} ", "minnows ")
    if len(line) > lc.COLS and idol is not None:
        line = line.replace(f" | idol {idol_mode}", "")
    if len(line) > lc.COLS and st["crab"] is not None:
        line = line.replace(f" | crab {st['crab']['mode']}", "")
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
# CLI: add or subtract creatures from the command line.
#
#   python3 reef.py minnows            show how many minnows there are
#   python3 reef.py minnows add 3      add 3 minnows to the school
#   python3 reef.py minnows +3         the same, short form
#   python3 reef.py minnows remove 2   take 2 minnows out of the school
#   python3 reef.py minnows -2         the same, short form
#   python3 reef.py minnows 10         set the school to 10 minnows
#   python3 reef.py minnows set 10     the same, explicit
#
# The same commands work for starfish, idol (Gill), mussels and
# clownfish — `python3 reef.py idol add 1`, `python3 reef.py mussels -4`,
# `python3 reef.py starfish 0`. Counts live in reef-counts.json, so the
# next sim run uses what Gary set. The clownfish is the one exception:
# it is the heart of the room (the engine's camera and the whole reef
# are built around it), so it cannot be removed — `clownfish remove 1`
# says so and leaves the count at 1. A plain `python3 reef.py` with no
# creature command prints the counts and the commands.
# ---------------------------------------------------------------------------
_CLI_CREATURES = ("minnows", "starfish", "idol", "mussels", "clownfish",
                  "crab")
_CLI_ALIASES = {"minnow": "minnows", "gill": "idol", "moorish": "idol",
                "star": "starfish", "mussel": "mussels", "carlos": "crab"}


def _cli_parse_op(rest):
    """The words after the creature name -> ("show"|"add"|"remove"|"set", n).
    Raises ValueError on anything that is not one of the forms above."""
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
        raise ValueError(f"don't know what {rest[0]!r} means — try add, remove, set, or a number")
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
        raise ValueError(f"don't know what {verb!r} means — try add, remove or set")
    raise ValueError("too many words — <creature> [add|remove|set] [n]")


def _cli_apply(counts, creature, op, n):
    """Apply one op to the counts dict. Returns (new_count, message)."""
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
        return cur, ("the clownfish can't be removed — it is the heart of "
                     "the room (the engine's camera and the whole reef are "
                     "built around it). count stays 1.")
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
    """Build a fresh sim from the new counts and show it really reflects
    them — the counts are real, not just numbers in a file."""
    sim = ReefSim(seed=7, life_path=None, clownfish_life_path=None,
                  counts=counts, lineage_path="")
    st = sim.state()
    sim.close()
    return ("sim now: "
            f"{st['school']['n']} minnows, "
            f"{'starfish' if st['starfish'] else 'no starfish'}, "
            f"{'Gill' if st['idol'] else 'no idol'}, "
            f"{st['mussels_left']} mussels, "
            f"{'Carlos' if st['crab'] else 'no crab'}, "
            f"{'clownfish' if st['counts']['clownfish'] else 'no clownfish'}")


_CLI_HELP = """usage: python3 reef.py [creature] [add|remove|set] [n]
       python3 reef.py live [--camera minnows|idol|starfish|crab|full|clownfish] [--hours N]

creatures: minnows, starfish, idol (Gill), mussels, clownfish, crab (Carlos)
  python3 reef.py minnows          show how many minnows there are
  python3 reef.py minnows add 3    add 3 minnows (also: minnows +3)
  python3 reef.py minnows remove 2 take 2 minnows out (also: minnows -2)
  python3 reef.py minnows 10       set the school to 10 (also: minnows set 10)
  python3 reef.py carlos           show Carlos the crab (also: crab)
  python3 reef.py counts           show all the counts
  python3 reef.py reset            back to the defaults (7/1/1/14/1/1)

lineage: the starfish lineage record (one starfish at a time, eating
  kills them, solving power passes to the child in 14 binary bytes
  bound into a SHA-256 hash chain — the lineage lives forever)
  python3 reef.py lineage            generations, skill, head hash
  python3 reef.py lineage verify     replay and check the hash chain
  python3 reef.py lineage --file PATH  inspect a specific record

live: the reef fullscreen in this terminal, like the clownfish's live run
  python3 reef.py live                 the clownfish's camera, 24h
  python3 reef.py live --camera minnows   follow the minnow school
  python3 reef.py live --camera idol      follow Gill
  python3 reef.py live --camera full      the whole reef, pulled back
  python3 reef.py live --hours 2 --seed 7

counts live in reef-counts.json, so the next sim run uses what you set.
the clownfish can't be removed — it is the heart of the room."""


_LIVE_CAMERAS = {
    # the camera the live terminal follows. "clownfish" is the engine's own
    # camera, following the clownfish; the others track one creature (or
    # pull back on the whole room) through the set_camera override.
    "clownfish": None,
    "minnows": lambda sim: {"target": lambda: sim.school.centre(), "zoom": 1.0},
    "idol": lambda sim: {"target": lambda: sim.idol.p, "zoom": 1.2},
    "starfish": lambda sim: {"target": lambda: sim.starfish.p, "zoom": 2.0},
    "crab": lambda sim: {"target": lambda: (sim.crab.p if sim.crab
                                            else Crab.HOME), "zoom": 1.6},
    "full": lambda sim: {"target": [0.0, -0.5, 0.0], "zoom": 0.45},
}


def _live(rest):
    """Run the reef LIVE, fullscreen in this terminal — the same shape as
    the clownfish's `live_clownfish.py live`: the terminal player eats the
    (chars, ink) grid from reef_grid(), 30 fps, until Ctrl+C or --hours.
    --camera picks what the camera follows: clownfish (the default, the
    engine's own camera), minnows (the school — how Gary reviews them),
    idol (Gill), starfish, or full (the whole reef, pulled back)."""
    hours = 24.0
    seed = None
    camera = "clownfish"
    code = True
    life_path = os.path.join(HERE, "reef-life.jsonl")
    i = 0
    while i < len(rest):
        tok = rest[i]
        if tok == "--hours" and i + 1 < len(rest):
            hours = float(rest[i + 1])
            i += 2
        elif tok == "--seed" and i + 1 < len(rest):
            seed = int(rest[i + 1])
            i += 2
        elif tok == "--camera" and i + 1 < len(rest):
            camera = rest[i + 1].lower()
            i += 2
        elif tok == "--no-code":
            code = False
            i += 1
        elif tok == "--life" and i + 1 < len(rest):
            life_path = rest[i + 1]
            i += 2
        else:
            print(f"reef.py live: don't know {tok!r} — try --hours, --seed, "
                  "--camera, --no-code, --life")
            return 2
    if camera not in _LIVE_CAMERAS:
        print("reef.py live: no camera " + repr(camera) + " — try: "
              + ", ".join(_LIVE_CAMERAS))
        return 2
    sim = ReefSim(seed=seed, life_path=life_path)
    if camera != "clownfish":
        missing = {"idol": sim.idol is None,
                   "starfish": sim.starfish is None}.get(camera, False)
        if missing:
            print(f"reef.py live: no {camera} in the room (counts say 0) — "
                  "following the clownfish instead")
        else:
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


def _lineage_cli(rest):
    """Inspect the starfish lineage: the playable record. Generations,
    inherited solving power, the head hash, chain verification."""
    verify_only = False
    path = default_lineage_path(os.path.join(HERE, "reef-life.jsonl"))
    i = 0
    while i < len(rest):
        tok = rest[i].lower()
        if tok == "verify":
            verify_only = True
            i += 1
        elif tok == "--file" and i + 1 < len(rest):
            path = rest[i + 1]
            i += 2
        else:
            print(f"reef.py lineage: don't know {rest[i]!r} — try "
                  "verify or --file PATH")
            return 2
    if not os.path.exists(path):
        print(f"no lineage record yet at {path} — generation 1 has "
              "not been born (run the reef with a starfish)")
        return 0
    try:
        chain = LineageChain(path)
    except ValueError as exc:
        print(f"lineage BROKEN: {exc}")
        print(f"  file: {path}")
        return 1
    ok, msg = chain.verify()
    if verify_only:
        print(f"lineage {'OK' if ok else 'BROKEN'}: {msg}")
        print(f"  file: {path}")
        print(f"  head: {chain.head_hash}")
        return 0 if ok else 1
    cur = chain.current_payload or {}
    print(f"starfish lineage ({path}):")
    print(f"  generation now living: {chain.current_generation} "
          f"({chain.deaths} deaths, {len(chain.records)} records)")
    print(f"  inherited solving power: {cur.get('skill_points', 0)} "
          f"skill points in a {LINEAGE_PAYLOAD_BYTES}-byte binary payload")
    print(f"  parent ate {cur.get('parent_eaten', 0)} mussels, "
          f"{cur.get('parent_trips', 0)} trips, mean efficiency "
          f"{cur.get('parent_efficiency', 0.0):.3f}")
    print(f"  beds known: "
          f"{[i + 1 for i in range(3) if cur.get('bed_known_mask', 0) & (1 << i)]}"
          f"  ground covered: "
          f"{bin(cur.get('coverage_mask', 0)).count('1')}/16 cells")
    print(f"  chain: {'OK' if ok else 'BROKEN'} ({msg})")
    print(f"  head hash: {chain.head_hash}")
    for rec in chain.records[-5:]:
        if rec["type"] == "genesis":
            print("    g1 born (genesis)")
        else:
            print(f"    g{rec['parent_generation']} died "
                  f"({rec['cause']}, {rec['lifetime_s']:.0f}s) -> "
                  f"g{rec['child_generation']} born, "
                  f"hash {rec['hash'][:12]}")
    return 0 if ok else 1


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
    if first == "lineage":
        return _lineage_cli(args[1:])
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
        print(f"no creature called {args[0]!r} — try: "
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
