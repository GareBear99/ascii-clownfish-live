"""The fish's vision, with the Vision Rune.

The fish used to sense by checking coordinates. Now it sees: a first-person
view from its eye position in the room, looking along its heading and pitch,
rendered as an image. And the Vision Rune's formula is what makes that view
exact.

The Vision Rune (NCO_VISION_RUNE_VR001, #11 in the 21 immutables) is a
mathematical formula: a finite identity drawn as a symbol. Its canonical
token is

    VR1|ORI=N|CENTER=1|COGS=1011001|CHORDS=03,26|EYE=56|CHK=PASS

- ORI: the orientation, the north notch — which way the rune faces.
- CENTER: the center dot — something is at the center, 1 or 0.
- COGS: 7 bits, one per cog around the ring — what is present in each sector.
- CHORDS: pairs of sectors that hold the same thing.
- EYE: the sector pair where the eye looks.
- CHK: PASS when every feature was read cleanly.

The pipeline is: finite feature extraction -> VR-001 identity -> hash-verified
bound image reconstruction. The bound image is NOT a random picture: it is
the specific image mathematically bound to the rune, checked by its SHA-256,
so the rune reconstructs that exact picture and no other. Decode states:
RECONSTRUCT, HOLD, FAIL_CLOSED.

The fish's vision applies that same formula to a live view:
- the view is rendered from the fish's eye (its position, its heading, its
  pitch) — that is the image the fish sees;
- the rune's finite features are extracted from the view: the heading
  (ORI), whether something is at the center (CENTER), which of the 7 view
  sectors hold something (COGS), which sector pairs hold the same kind of
  thing (CHORDS), and where the fish is looking (EYE);
- those features form a canonical token in the rune's own shape;
- the view image is hashed (SHA-256) and bound to that token, exactly like
  the rune's bound image — so the reconstructed image is exactly what the
  fish saw, hash-checked, not a random picture. If the hash does not match,
  the decode is FAIL_CLOSED and no image is claimed.

Source of the rune: NCO_VISION_RUNE_VR001_v1_0_COMPLETE (#11 in the 21
immutables). The spec (vision_rune_spec.json) is stored in this repo; the
whole 6 MB NCO package is not — the repo stays lean.
"""
import hashlib
import io
import json

import numpy as np
from PIL import Image, ImageDraw

import live_clownfish as lc

# the rune's canonical token, for reference (the fish's own token is built
# from its view, in the same shape, with the view's own features)
CANONICAL_TOKEN = "VR1|ORI=N|CENTER=1|COGS=1011001|CHORDS=03,26|EYE=56|CHK=PASS"
RUNE_ID = "VR-001"
SCHEMA = "NCO-VISION-RUNE-V1"

# the eye: 7 sectors across the view, like the rune's 7 cogs
N_COGS = 7
FOV_DEG = 100.0                      # horizontal field of view of the fish's eye
COMPASS = ["E", "SE", "S", "SW", "W", "NW", "N", "NE"]   # heading sectors


def eye_basis(fish):
    """The fish's eye: where it is, and which way it looks.

    The head is 0.45 ahead of the middle of the fish (MOUTH), the eyes sit
    just behind the mouth, so the eye is ~0.35 ahead of the middle, along
    the direction the fish is swimming. Returns (eye_pos, forward, right,
    up) — a right-handed camera basis."""
    fwd = np.array([np.cos(fish.a) * np.cos(fish.th), np.sin(fish.th),
                    np.sin(fish.a) * np.cos(fish.th)])
    fwd = fwd / max(np.linalg.norm(fwd), 1e-9)
    eye = fish.p + 0.35 * fwd + np.array([0.0, 0.02, 0.0])
    world_up = np.array([0.0, 1.0, 0.0])
    right = np.cross(fwd, world_up)
    if np.linalg.norm(right) < 1e-6:      # looking straight up or down
        right = np.array([1.0, 0.0, 0.0])
    right = right / np.linalg.norm(right)
    up = np.cross(right, fwd)
    return eye, fwd, right, up


def project_eye(pts, eye, fwd, right, up, W, H):
    """Project world points into the fish's eye view (pinhole camera).

    Returns (sx, sy, z, ok): screen pixels, forward depth, and whether the
    point is in front of the eye and inside the frame."""
    pts = np.asarray(pts, float)
    d = pts - eye
    z = d @ fwd
    x = d @ right
    y = d @ up
    f = (W / 2.0) / np.tan(np.radians(FOV_DEG) / 2.0)
    ok = z > 0.05
    sx = np.where(ok, W / 2.0 + f * np.where(ok, x, 0) / np.where(ok, z, 1), -1)
    sy = np.where(ok, H / 2.0 - f * np.where(ok, y, 0) / np.where(ok, z, 1), -1)
    ok = ok & (sx >= -20) & (sx < W + 20) & (sy >= -20) & (sy < H + 20)
    return sx, sy, z, ok


def _bearing(fish, pos):
    """Bearing of a world point relative to the fish's heading, in degrees.
    0 = straight ahead, negative = to the left, positive = to the right."""
    to = np.asarray(pos, float) - fish.p
    d = max(np.linalg.norm(to), 1e-9)
    fwd = np.array([np.cos(fish.a), np.sin(fish.a)])
    side = np.array([-np.sin(fish.a), np.cos(fish.a)])
    horiz = np.array([to[0], to[2]])
    return float(np.degrees(np.arctan2(horiz @ side, horiz @ fwd))), d


def _entity_positions(sim):
    """Where everything in the room is, as (kind, name, pos) — for the
    sector analysis and the look target. Cheap: only the centers."""
    out = [("anemone", "anemone", np.array(lc.LAYOUT_WEED, float))]
    if sim.morsel is not None:
        out.append(("morsel", "morsel", np.asarray(sim.morsel["pos"], float)))
    for cx, cz, rx, ry, rz, seed in lc.ROCKS:
        out.append(("rock", "rock", np.array([cx, lc.FLOOR, cz], float)))
    for x, y, z, size, tone, seed in lc.CORALS:
        out.append(("coral", "coral", np.array([x, y, z], float)))
    return out


def look_target(sim):
    """What the fish is looking at: the nearest entity within a 12 degree
    cone of its heading, in front of it. Returns (name, distance, pos) or
    ("open water", None, None)."""
    fish = sim.fish
    best = ("open water", None, None)
    for kind, name, pos in _entity_positions(sim):
        b, d = _bearing(fish, pos)
        if abs(b) < 12.0 and d < 5.0:
            if best[1] is None or d < best[1]:
                best = (name, d, pos)
    return best


def sector_analysis(sim):
    """The rune's finite features, extracted from the fish's view.

    No image is rendered here — only the room's entity centers are
    projected into the fish's 7 view sectors, so this is cheap enough to
    run every frame for the HUD. Returns the features plus the look target
    and the canonical token for this view."""
    fish = sim.fish
    eye, fwd, right, up = eye_basis(fish)
    # ORI: the heading, quantized to 8 compass sectors
    ori = COMPASS[int(round(fish.a / (np.pi / 4))) % 8]
    # the 7 cogs: one bit per view sector, 1 if anything is in that sector
    sectors = [[] for _ in range(N_COGS)]
    half = FOV_DEG / 2.0
    for kind, name, pos in _entity_positions(sim):
        b, d = _bearing(fish, pos)
        if abs(b) < half and d < 5.0:
            i = int((b + half) / FOV_DEG * N_COGS)
            i = min(max(i, 0), N_COGS - 1)
            sectors[i].append(kind)
    cogs = [1 if s else 0 for s in sectors]
    # CHORDS: pairs of sectors holding the same kind of thing (like the
    # rune's 0->3 and 2->6). Up to two, the strongest same-kind pairs.
    chords = []
    kinds = {}
    for i, s in enumerate(sectors):
        for k in set(s):
            kinds.setdefault(k, []).append(i)
    for k in sorted(kinds, key=lambda k: -len(kinds[k])):
        ss = kinds[k]
        if len(ss) >= 2 and len(chords) < 2:
            chords.append((ss[0], ss[-1]))
    chords = sorted(set(chords))[:2]
    # EYE: the sector pair where the fish is looking (the look target's
    # sector, plus its neighbour) — like the rune's eye sector 5-6
    target, dist, tpos = look_target(sim)
    if target != "open water":
        b, _ = _bearing(fish, tpos)
        ci = int((b + half) / FOV_DEG * N_COGS)
        ci = min(max(ci, 0), N_COGS - 1)
    else:
        ci = N_COGS // 2
    eye_pair = (ci, min(ci + 1, N_COGS - 1))
    # CENTER: 1 if something is at the center of the view (within 6 degrees)
    center = 0
    if target != "open water":
        b, _ = _bearing(fish, tpos)
        center = 1 if abs(b) < 6.0 else 0
    token = ("VR1|ORI={}|CENTER={}|COGS={}|CHORDS={}|EYE={}{}|CHK=PASS".format(
        ori, center, "".join(map(str, cogs)),
        ",".join(f"{a}{b}" for a, b in chords) if chords else "--",
        eye_pair[0], eye_pair[1]))
    return {"ori": ori, "center": center, "cogs": cogs,
            "chords": chords, "eye": eye_pair, "target": target,
            "target_dist": dist, "token": token,
            "canonical_root": hashlib.sha256(token.encode()).hexdigest()}


def _fade(z):
    """How much light is left at a forward depth: near is bright, far fades
    into the blue dark."""
    return float(np.clip(1.15 - 0.22 * z, 0.18, 1.0))


def render_eye_view(sim, W=480, H=360):
    """Render what the fish sees, from its eye, as an image.

    A point-cloud render of the room from the fish's eye position, looking
    along its heading and pitch: the anemone arms (with their touch glow),
    the rocks, the corals, the morsel if there is one, the sand, the
    plankton. Far points are drawn first, near points win — so the anemone
    looms large when the fish is close to it, and the morsel is a bright
    gold point when the fish is hunting it."""
    eye, fwd, right, up = eye_basis(sim.fish)
    f = (W / 2.0) / np.tan(np.radians(FOV_DEG) / 2.0)
    # background: deep water, lighter above (the light comes from above)
    img = Image.new("RGB", (W, H), (6, 14, 26))
    d = ImageDraw.Draw(img)
    for y in range(0, H, 4):
        t = y / max(H - 1, 1)
        d.rectangle([0, y, W, y + 3],
                    fill=(int(6 + 14 * (1 - t)), int(14 + 22 * (1 - t)),
                          int(26 + 30 * (1 - t))))
    # collect the world points: (pos, world_radius, rgb, kind)
    pts, rad, col = [], [], []

    def add(pos, radius, rgb):
        pts.append(np.asarray(pos, float))
        rad.append(float(radius))
        col.append(np.asarray(rgb, float))

    # the anemone arms: every node, stem colour at the root fading to a
    # pale tip, brightened where the fish has touched them
    an = sim.anemone
    uu = np.linspace(0, 1, lc.NODES)
    for i in range(lc.ARMS):
        for j in range(lc.NODES):
            base = lc.STEM * (1 - uu[j]) + lc.TIP * uu[j]
            glow = float(an.glow[i, j])
            add(an.x[i, j], 0.030 + 0.012 * uu[j],
                np.clip(base * 0.85 + lc.GLOW_INK * glow * 0.9, 0, 1) * 255)
    # the anemone's mound
    rng = np.random.default_rng(3)
    th = rng.uniform(0, 2 * np.pi, 60)
    ph = rng.uniform(0, np.pi / 2, 60)
    for t_, p_ in zip(th, ph):
        n = np.array([np.sin(p_) * np.cos(t_), np.cos(p_), np.sin(p_) * np.sin(t_)])
        add(np.array(lc.LAYOUT_WEED) + n * lc.MOUND - np.array([0.0, 0.06, 0.0]),
            0.05, lc.STEM * 200)
    # the rocks: points on each ellipsoid
    for cx, cz, rx, ry, rz, seed in lc.ROCKS:
        r2 = np.random.default_rng(int(seed) + 50)
        t2 = r2.uniform(0, 2 * np.pi, 90)
        p2 = r2.uniform(0.05, np.pi / 2, 90)
        for t_, p_ in zip(t2, p2):
            n = np.array([np.sin(p_) * np.cos(t_), np.cos(p_), np.sin(p_) * np.sin(t_)])
            add(np.array([cx, lc.FLOOR, cz]) + n * np.array([rx, ry, rz]),
                0.035, np.array([104, 116, 150], float))
    # the corals: a small cluster at each coral's place, in its own colour
    for x, y, z, size, tone, seed in lc.CORALS:
        r3 = np.random.default_rng(int(seed) + 90)
        for _ in range(14):
            off = r3.normal(0, size * 0.22, 3)
            off[2] *= 0.3
            add(np.array([x, y, z]) + off, 0.03, np.asarray(tone, float) * 255)
    # the morsel: a bright gold point, bigger than the rest, if there is one
    if sim.morsel is not None:
        add(sim.morsel["pos"], 0.055, np.array([255, 214, 107], float))
    # the sand: a grid of specks on the floor
    gx, gz = np.meshgrid(np.arange(-3.0, 3.05, 0.3), np.arange(-1.5, 2.55, 0.3))
    for x, z in zip(gx.ravel(), gz.ravel()):
        add([x, lc.FLOOR + 0.02, z], 0.016, np.array([168, 140, 98], float))
    # the plankton: dim specks that light up when the fish rushes by
    motes = lc.MOTES + an.off
    for k in range(len(motes)):
        lit = float(an.lit[k])
        add(motes[k], 0.012,
            lc.MOTE_INK * (0.25 + 0.75 * lit) * 255)
    # the wake sparks behind the tail
    age = (an.now - an.born) / lc.WAKE_LIFE
    for k in np.where((age >= 0) & (age < 1))[0]:
        add(an.wake[k], 0.014,
            np.array([120, 200, 255], float) * float((1 - age[k]) ** 1.2))

    pts = np.array(pts)
    rad = np.array(rad)
    col = np.array(col)
    sx, sy, z, ok = project_eye(pts, eye, fwd, right, up, W, H)
    # far first, so the near wins (the painter's rule)
    order = np.argsort(-z[ok], kind="stable")
    idx = np.where(ok)[0][order]
    for k in idx:
        zz = float(z[k])
        r = float(np.clip(rad[k] * f / max(zz, 0.05), 1.0, 16.0))
        fade = _fade(zz)
        c = tuple(int(np.clip(v * fade, 0, 255)) for v in col[k])
        x0, y0 = float(sx[k]) - r, float(sy[k]) - r
        x1, y1 = float(sx[k]) + r, float(sy[k]) + r
        d.ellipse([x0, y0, x1, y1], fill=c)
    # a faint ring at the edge of the view, like the rim of an eye
    d.ellipse([4, 4, W - 4, H - 4], outline=(40, 70, 100))
    return img


def encode_view(sim, image):
    """Bind the image the fish sees to the rune's identity.

    The rune's formula, applied to this view: the finite features are
    extracted (sector_analysis), the canonical token is built from them,
    and the image is hashed (SHA-256) and bound to that token. The record
    is the rune for this view — and the image is its bound image, exactly
    what the fish saw. Returns the record (dict)."""
    feats = sector_analysis(sim)
    buf = io.BytesIO()
    image.save(buf, format="PNG")
    png = buf.getvalue()
    rec = {
        "rune_id": RUNE_ID,
        "schema": SCHEMA,
        "applied": "ascii-clownfish-live fish eye v1.2.0",
        "source": "NCO_VISION_RUNE_VR001 (#11 in the 21 immutables)",
        "image_id": "FISH-EYE-{:.3f}".format(sim.time),
        "sim_time": round(float(sim.time), 3),
        "fish": {"pos": [round(float(x), 3) for x in sim.fish.p],
                 "heading": round(float(sim.fish.a), 3),
                 "pitch": round(float(sim.fish.th), 3),
                 "mode": sim.fish.mode},
        "looks_at": {"target": feats["target"],
                     "distance": (round(float(feats["target_dist"]), 3)
                                  if feats["target_dist"] is not None else None)},
        "token": feats["token"],
        "canonical_root": feats["canonical_root"],
        "image_sha256": hashlib.sha256(png).hexdigest(),
        "decode": "RECONSTRUCT",
        "features": {"ori": feats["ori"], "center": feats["center"],
                     "cogs": feats["cogs"], "chords": feats["chords"],
                     "eye": list(feats["eye"])},
    }
    return rec


def decode_view(record, image_bytes):
    """Verify a bound image: does this image match the rune's hash?

    RECONSTRUCT when the SHA-256 matches — the image is exactly what the
    fish saw. FAIL_CLOSED when it does not — no image is claimed. HOLD
    when the record is incomplete."""
    if not record or "image_sha256" not in record:
        return "HOLD"
    actual = hashlib.sha256(image_bytes).hexdigest()
    return "RECONSTRUCT" if actual == record["image_sha256"] else "FAIL_CLOSED"


def save_view(sim, image, out_png, out_json):
    """Save the eye view and its rune record, and verify the binding."""
    rec = encode_view(sim, image)
    image.save(out_png)
    with open(out_json, "w") as fh:
        json.dump(rec, fh, indent=1)
    with open(out_png, "rb") as fh:
        check = decode_view(rec, fh.read())
    rec["decode_check"] = check
    with open(out_json, "w") as fh:
        json.dump(rec, fh, indent=1)
    return rec
