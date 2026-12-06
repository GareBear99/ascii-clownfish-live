"""The ASCII clownfish, LIVE.

The fish and anemone are procedural 3D models projected onto a character grid
(from ASCII Lab's clownfish.py). The fish is a free entity here, not a
recording: it steers itself, wanders, visits the anemone, chooses whether to
hunt a morsel when one appears, and turns back at the room's edge. Nothing is
forced: it chooses from what it sees (vision) and what it remembers (memory),
and every choice is recorded as a memory. The anemone is a live physics sim
that reacts to the fish. The room holds them as ARC-Room entities and exports
its state as AI-readable JSON. Nothing is precomputed, nothing loops.
"""
import argparse
import os
import subprocess

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HANDLE = '@ascii.lab'

W, H, FPS = 1080, 1920, 30
CW, CH, COLS = 12, 18, 90
ROWS_CODE, ROWS_FULL = 72, 106                       # scene rows with the code panel / without
TAU = 2 * np.pi
FONT_PATHS = ("/System/Library/Fonts/Menlo.ttc", "DejaVuSansMono.ttf", "consola.ttf")
CAM_D = 7.0
LIGHT = np.array([-0.45, 0.75, -0.48])
LIGHT = LIGHT / np.linalg.norm(LIGHT)
RAMP = "$QB%8&0#@oauenjzt[]{}<>rcvx+=1il!;:,"       # heaviest letters first

FISH, FIN, WEED, BACK = 1, 2, 3, 4                   # who owns a cell
# Set an effect to False to see how it contributes to the scene.
FX = dict(touch=True, plankton=True, shafts=True, glint=True, orbit=True, prey=True, depth=True)


def glyph_id(ch):
    return ord(ch) - 32


RAMP_G = np.array([glyph_id(c) for c in RAMP])


# ---- depth: far things go a little darker and softer -------------------------
# The camera looks into the room, so things far from it sit in deeper water:
# they lose a little light and their edges soften. Near things (the fish, the
# anemone) stay sharp and bright. The effect is graded by depth (z): nothing
# closer than DEPTH_NEAR changes at all, and the farthest things lose
# DEPTH_DARK of their light and step down to softer letters.
DEPTH_NEAR, DEPTH_FAR, DEPTH_DARK = 1.0, 3.5, 0.30
# DEPTH_BLUR scales how far the softening reaches: 1.0 is the full blur
# (far cells soften past z=2.25), 0.0 turns the blur off (far cells stay
# sharp — only the darkness still applies), 0.5 softens only the farthest
# band. It is set from the command line (--depth-blur); the default 1.0
# is the look as released.
DEPTH_BLUR = 1.0


def _soft_glyph_table():
    # every letter maps to itself, except the ones far things are drawn with:
    # a heavy letter steps down to a lighter one, a sharp line breaks into
    # dots. The fish is near, so its letters never change.
    table = np.arange(96)
    for a, b in [("|", ":"), ("-", "."), ("/", "."), ("\\", "."), ("_", "."),
                 ("(", ":"), (")", ":"), ("*", "."), ("~", "."), (";", ".")]:
        table[glyph_id(a)] = glyph_id(b)
    # the ramp is heaviest first: a rock steps three letters lighter
    for i, ch in enumerate(RAMP):
        table[glyph_id(ch)] = glyph_id(RAMP[min(i + 3, len(RAMP) - 1)])
    return table


SOFT_G = _soft_glyph_table()


def ease(x):
    x = np.clip(x, 0.0, 1.0)
    return (3 - 2 * x) * x * x


def rgb(*c):
    return np.array(c, float) / 255


def unit(v):
    return v / np.maximum(np.sqrt((v * v).sum(-1, keepdims=True)), 1e-9)


def rot_y(p, a):
    c, s = np.cos(a), np.sin(a)
    x, y, z = np.moveaxis(p, -1, 0)
    return np.stack([c * x + s * z, y, -s * x + c * z], -1)


def rot_x(p, a):
    c, s = np.cos(a), np.sin(a)
    x, y, z = np.moveaxis(p, -1, 0)
    return np.stack([x, c * y - s * z, s * y + c * z], -1)


def rot_z(p, a):
    c, s = np.cos(a), np.sin(a)
    x, y, z = np.moveaxis(p, -1, 0)
    return np.stack([c * x - s * y, s * x + c * y, z], -1)


def line_glyph(dx, dy):
    # which of | _ / \ lies closest to a direction on the screen, judged in cells
    dx, dy = dx / CW, dy / CH
    steep, flat = np.abs(dy) > 2.0 * np.abs(dx), np.abs(dx) > 2.0 * np.abs(dy)
    return np.select([steep, flat, dx * dy < 0], [glyph_id("|"), glyph_id("-"), glyph_id("/")], glyph_id("\\"))


# ---- the fish ----------------------------------------------------------------------
# [body]
ORANGE, DEEP, FACE = rgb(255, 122, 22), rgb(238, 66, 18), rgb(255, 168, 52)
WHITE, DARK, RIM = rgb(250, 248, 240), rgb(84, 62, 112), rgb(205, 222, 255)
PROFILE_S = np.array([0.0, 0.03, 0.08, 0.16, 0.30, 0.45, 0.60, 0.75, 0.88, 0.96, 1.0])
PROFILE_H = np.array([0.0, 0.075, 0.125, 0.175, 0.222, 0.238, 0.218, 0.165, 0.10, 0.078, 0.075])
REF, PECT_HZ = 22.0, 1.3                              # reference period for the ambient clocks (surge, arm beat): same real-time rates as the original, but nothing loops
W1, W2, W3 = 3 * TAU / REF, 4 * TAU / REF, 8 * TAU / REF    # slow ambient clocks (surge, light); the fish itself is free, so the scene never repeats
TAIL_ROOT = 0.53                                     # where the tail fin starts, in the fish's own x
SWIM_HZ = 0.95                                       # hover only: the swimmer sets its own tail beat
SWIM = dict(effort=1.0, turn=0.0, phase=0.0, hz=0.95, t=0.0, brake=0.0)   # the swimmer's state at the frame being drawn


def half_height(s):
    return np.interp(s, PROFILE_S, PROFILE_H)


def half_width(s):
    return half_height(s) * (0.58 - 0.22 * s)


def sway(s, t):
    # the body bends sideways as a wave that runs from head to tail; s may exceed 1 on the tail fin
    # the head swings a little the other way; a turn bends the whole spine into a C
    beat = SWIM["phase"] - TAU * min(SWIM["hz"], 1.0) * (SWIM["t"] - t)   # an earlier t gives the lagging edge of a fin; the lag is a share of a beat, so a fast tail does not tear
    wave = (0.014 + 0.105 * s ** 2) * np.sin(beat - 3.4 * s)
    return SWIM["effort"] * wave + SWIM["turn"] * (s - 0.25) ** 2 * np.sign(s - 0.25)


def stripes(s, v):
    # 0 orange, 1 white, 2 dark border; v is the height on the flank, -1 belly .. 1 back
    bulge = np.exp(-(v / 0.55) ** 2)
    bands = [(0.215 + 0.035 * v * v, 0.335 + 0.02 * v * v),
             (0.515 - 0.055 * bulge, 0.655 - 0.02 * bulge),
             (0.905, 0.985)]
    kind = np.zeros(np.broadcast(s, v).shape, int)
    for a, b in bands:
        kind = np.where((s > a - 0.016) & (s < b + 0.016), 2, kind)
        kind = np.where((s > a) & (s < b), 1, kind)
    return kind


def body(t):
    s, th = np.meshgrid(np.linspace(0.0, 1.0, 280), np.linspace(0, TAU, 120, endpoint=False), indexing="ij")
    s, th = s.ravel(), th.ravel()
    h, w = half_height(s), half_width(s)
    v = np.sin(th)
    p = np.stack([s - 0.45, h * v, w * np.cos(th) + sway(s, t)], -1)
    slope = np.gradient(PROFILE_H, PROFILE_S)
    n = unit(np.stack([-np.interp(s, PROFILE_S, slope) * w, w * v, h * np.cos(th)], -1))
    kind = stripes(s, v)
    base = ORANGE * (1 - 0.5 * ease(v[:, None] * 0.9)) + DEEP * 0.5 * ease(v[:, None] * 0.9)
    base = np.where((s < 0.2)[:, None], base * 0.45 + FACE * 0.55, base)
    col = np.select([(kind == 1)[:, None], (kind == 2)[:, None]], [WHITE, DARK], base)
    return p, n, col, kind


# [fins]
def fin_sheet(root, along, out, a, b, t, s_of):
    # a flat fin: root(a) on the body, growing `out` by b; rays follow `out`
    p = root + out * b[:, None]
    s = s_of(p)
    p[:, 2] += sway(s, t)
    q = p + out * 0.02
    q[:, 2] = p[:, 2]
    return p, q


def fins(t):
    parts = []

    def add(p, q, b, margin=0.74, rim=0.93, flip=1.0):
        col = np.select([(b > rim)[:, None], (b > margin)[:, None]], [RIM, DARK], ORANGE * 0.94 + FACE * 0.06)
        lum = np.select([b > rim, b > margin], [0.9, 0.5], 0.72 + 0.2 * b)
        parts.append((p, q, col, lum))

    # dorsal: a spiny front lobe and a soft rear lobe
    for s0, s1, tall, lean in [(0.25, 0.57, 0.15, 0.45), (0.53, 0.88, 0.125, 0.85)]:
        a, b = [x.ravel() for x in np.meshgrid(np.linspace(0, 1, 110), np.linspace(0, 1, 30), indexing="ij")]
        s = s0 + (s1 - s0) * a
        reach = tall * np.sin(np.pi * a ** 0.8) ** 0.8
        root = np.stack([s - 0.45, half_height(s) * 0.93, 0 * s], -1)
        out = np.stack([lean * reach, reach, 0 * s], -1)
        p = root + out * b[:, None]
        p[:, 2] = sway(p[:, 0] + 0.45, t - 0.16 * b) + 0.05 * b ** 1.5 * np.sin(TAU * 1.1 * t - 8 * a - 3 * (s0 > 0.4))
        q = p + unit(out) * 0.03
        add(p, q, b, margin=0.84, rim=0.96)

    # anal fin, under the rear half
    a, b = [x.ravel() for x in np.meshgrid(np.linspace(0, 1, 80), np.linspace(0, 1, 26), indexing="ij")]
    s = 0.62 + 0.25 * a
    reach = 0.135 * np.sin(np.pi * np.clip(a * 0.9 + 0.1, 0, 1)) ** 0.6
    out = np.stack([0.7 * reach, -reach, 0 * s], -1)
    p = np.stack([s - 0.45, -half_height(s) * 0.93, 0 * s], -1) + out * b[:, None]
    p[:, 2] = sway(p[:, 0] + 0.45, t - 0.18 * b) + 0.045 * b ** 1.5 * np.sin(TAU * 1.1 * t - 7 * a + 1.0)
    add(p, p + unit(out) * 0.03, b, margin=0.72)

    # pelvic fins, a pair under the chest
    for side in (-1, 1):
        a, b = [x.ravel() for x in np.meshgrid(np.linspace(0, 1, 46), np.linspace(0, 1, 26), indexing="ij")]
        s = 0.37 + 0.09 * a
        reach = 0.17 * (0.55 + 0.45 * np.sin(np.pi * a) ** 0.7)
        out = np.stack([0.55 * reach, -reach, side * 0.25 * reach], -1)
        p = np.stack([s - 0.45, -half_height(s) * 0.9, side * 0.04 + 0 * s], -1) + out * b[:, None]
        p[:, 2] += sway(s, t - 0.2 * b) + 0.04 * b ** 2 * np.sin(TAU * 0.8 * t + side + 2 * a)
        p[:, 0] += 0.05 * b ** 2 * np.sin(TAU * 0.8 * t + 1.5 + side)
        add(p, p + unit(out) * 0.03, b, margin=0.78, rim=2.0)

    # [tail] a rounded fan that carries the body wave further
    a, b = [x.ravel() for x in np.meshgrid(np.linspace(-1, 1, 110), np.linspace(0, 1, 46), indexing="ij")]
    phi = 0.95 * a
    r = b * 0.31 * (1 - 0.13 * a * a)
    # the fin is a blade of fixed length: it bends with the wave, it does not stretch with it.
    # Walk out from the root in small steps, each turned by the slope of the wave at that place.
    out = np.linspace(0, 1, 46)
    here = 0.98 + 0.31 * out
    turn = np.clip(np.arctan(np.gradient(sway(here, t - 0.12 * out), here) * (1 + 0.3 * out)), -0.95, 0.95)
    step = out[1] - out[0]
    far = np.concatenate([[0.0], np.cumsum(np.cos(turn[1:]) * step)])
    side = np.concatenate([[0.0], np.cumsum(np.sin(turn[1:]) * step)])
    j = np.arange(len(b)) % 46
    span = 0.31 * (1 - 0.13 * a * a)
    x, y = TAIL_ROOT + span * np.cos(phi) * far[j], 0.075 * a * (1 - b) + r * np.sin(phi)
    p = np.stack([x, y, sway(0.98, t) + span * side[j] + 0.03 * b ** 2 * np.sin(TAU * SWIM_HZ * t - 4.2 + 2.5 * np.abs(a))], -1)
    ray = np.stack([np.cos(phi), np.sin(phi), 0 * phi], -1)
    add(p, p + ray * 0.03, b, margin=0.76, rim=0.94)

    # [pectorals] beat like oars; only the tail pushes. Sides a third of a stroke apart
    for side in (-1, 1):
        a, b = [x.ravel() for x in np.meshgrid(np.linspace(-1, 1, 70), np.linspace(0, 1, 36), indexing="ij")]
        beat = TAU * PECT_HZ * t + (0.0 if side > 0 else 2.2) - 2.1 * b - 0.5 * np.abs(a)   # the tip and the edges lag the root
        stroke = np.sin(beat) + 0.25 * np.sin(2 * beat + 0.6)                   # quick pull, slow return
        tucked = min(SWIM["effort"] - 0.55, 1.0)                              # cruising: fins held closer; braking: thrown open
        open_ = 0.72 - 0.20 * tucked + 0.55 * SWIM["brake"] + (0.48 - 0.14 * tucked) * stroke
        back, outw, up = np.array([0.72, -0.69, 0.0]), np.array([0.0, 0.0, float(side)]), np.array([0.69, 0.72, 0.0])
        axis = back * np.cos(open_)[:, None] + outw * np.sin(open_)[:, None]
        phi = 0.8 * a
        r = b * 0.21 * (1 - 0.12 * a * a)
        hinge = np.array([0.375 - 0.45, -0.07, side * half_width(0.375) * 0.9])
        ray = axis * np.cos(phi)[:, None] + up * np.sin(phi)[:, None]
        p = hinge + ray * r[:, None] - outw * (0.07 * b ** 2 * np.cos(beat))[:, None]     # the blade cups against the water
        add(p, p + ray * 0.03, b, margin=0.74, rim=0.93)

    return [np.concatenate([part[i] for part in parts]) for i in range(4)]


# [eyes]
def eyes(t):
    out = []
    for side in (-1, 1):
        u, k = [x.ravel() for x in np.meshgrid(np.linspace(0, 1, 9), np.linspace(0, TAU, 28), indexing="ij")]
        r = 0.041 * u
        s = 0.115 + r * np.cos(k)
        y = 0.05 + r * np.sin(k)
        z = side * (half_width(s) * np.sqrt(np.clip(1 - (y / half_height(s)) ** 2, 0.05, 1)) + 0.03)
        p = np.stack([s - 0.45, y, z + sway(s, t)], -1)
        col = np.where((u < 0.6)[:, None], rgb(58, 34, 30), rgb(255, 190, 96))
        col = np.where(((u > 0.15) & (u < 0.42) & (np.abs(k - 2.2) < 0.45))[:, None], rgb(235, 225, 215), col)
        out.append((p, col, np.where(u < 0.6, 0.62, 0.72)))
    return [np.concatenate([o[i] for o in out]) for i in range(3)]


# The fish is free now: no round of marks, no precomputed lap. LiveFish
# (below, in the [swimmer] section) steers itself every step.
THRUST, DRAG2, DRAG1 = 2.1, 2.2, 0.6
# [prey] LIVE: a morsel appears at a random spot in the room, sinks and wobbles.
# The fish sees it, goes for it flat out and eats it. Then, after a while,
# another one appears somewhere else. No fixed mark, no fixed time.
PREY_BITE, MOUTH = 0.12, 0.45                         # how close the mouth must come; the mouth is this far ahead of the middle of the fish
PREY_INK = np.array([1.0, 0.84, 0.42])
PREY_DRIFT = np.array([-0.020, -0.055, 0.0])          # how a morsel sinks per second
PREY_PAUSE = 0.55                                     # it sees the morsel: for this long it stops beating its tail and turns to face it
PREY_MIN_GAP, PREY_MAX_GAP = 14.0, 30.0               # seconds between one morsel being eaten (or fading) and the next appearing
PREY_LIFE = 25.0                                      # seconds a morsel lasts before it fades uneaten




_m = np.random.default_rng(23)
MOTES = np.concatenate([_m.uniform([-3.0, -1.25, -1.7], [3.1, 1.0, 1.2], (300, 3)),        # everywhere the fish goes
                        _m.uniform([-1.9, -0.85, -1.55], [1.9, -0.10, -0.70], (170, 3))])   # thicker along the pass in front
MOTE_FADE, MOTE_INK = 1.6, np.array([0.50, 0.92, 1.0])
WAKE, WAKE_RATE, WAKE_LIFE = 460, 130.0, 2.6              # sparks in the pool, sparks per second at full speed, seconds they live
GLOW_FADE, GLOW_RUN, GLOW_INK = 0.7, 13.0, np.array([0.80, 1.0, 0.97])     # the arm's own pale tip colour, only brighter   # seconds to fade, nodes per second, colour
STEP, WARM = 1 / 60, 240                              # the clock of the swimmer and of the anemone; steps to settle
PIVOT, ORBIT, TILT = np.array([0.05, -0.55, 0.40]), 0.24, 0.22   # the centre of the scene; radians of swing and of lean per unit of camera travel
SIM = None                                            # the live simulation (LiveSim); created by main()/verify()


def swimmer(t):
    # LIVE: advance the simulation to time t (monotonic) and return the live state.
    # Same keys as the original's precomputed track, so fish()/grid()/frame()
    # work unchanged — but every value is live, and nothing repeats.
    if SIM is None:
        raise RuntimeError("no live simulation: create one with LiveSim() first")
    SIM.advance_to(t)
    return SIM.state()


def fish_pose(t):
    # place, yaw and nose-down pitch of the fish at time t
    st = swimmer(t)
    wag = 0.05 * (0.4 + st["e"]) * np.sin(st["phi"] + 0.8)            # the head answers the tail
    return st["place"], np.pi - st["a"] + wag, -st["th"]


def fish(t):
    place, yaw, pitch = fish_pose(t)
    st = swimmer(t)
    SWIM.update(effort=min(0.5 + 1.25 * st["e"], 2.0), turn=float(np.clip(0.11 * st["spin"], -0.2, 0.2)), phase=st["phi"], hz=st["hz"], t=t,
                brake=float(np.clip(1.6 * st["slowing"], 0, 0.7)))

    # A bent spine is no longer than a straight one. Without this the sideways wave only adds
    # to every length, and in a sprint the tail fin looked stretched. Walk along the wave and
    # give each point the distance it has really covered along the body's axis.
    along = np.linspace(0.0, 1.5, 76)
    slope = np.gradient(sway(along, t), along)
    reach = np.concatenate([[0.0], np.cumsum((along[1] - along[0]) / np.sqrt(1 + slope[1:] ** 2))])

    def posed(p, vec=False):
        if not vec:
            p = p.copy()
            body_end = np.interp(0.98, along, reach) - 0.45
            p[:, 0] = np.where(p[:, 0] > TAIL_ROOT, body_end + p[:, 0] - TAIL_ROOT, np.interp(p[:, 0] + 0.45, along, reach) - 0.45)   # the tail fin has kept its own length
        p = rot_y(rot_z(p, pitch), yaw)
        return p if vec else p + place

    bp, bn, bcol, bkind = body(t)
    normal = np.nan_to_num(posed(bn, True))
    lit = np.clip(normal.dot(LIGHT), 0, 1)
    # [glint] when the fish turns its face to us, a highlight slides over its flank
    facing = ease((-posed(np.array([[-1.0, 0.0, 0.0]]), True)[0, 2] - 0.35) / 0.45) if FX["glint"] else 0.0
    shine = np.clip(normal.dot(unit(LIGHT + np.array([0.0, 0.0, -1.0]))), 0, 1) ** 14 * (0.25 + 0.75 * facing) * (1.0 if FX["glint"] else 0.0)
    shade = 0.42 + 0.58 * lit
    lum = np.where(bkind == 2, 0.42, np.where(bkind == 1, 0.86 + 0.14 * lit, 0.66 + 0.3 * lit))
    tone = bcol * np.where(bkind == 2, 1.0, np.where(bkind == 1, 0.82 + 0.18 * lit, shade))[:, None]
    tone = np.clip(tone + 0.75 * shine[:, None] * (bkind != 2)[:, None], 0, 1)
    lum = np.clip(lum + 0.3 * shine, 0, 1)
    P = [posed(bp)]; Q = [posed(bp)]; C = [tone]; L = [lum]
    K = [np.full(len(bp), FISH)]; R = [np.zeros(len(bp), bool)]

    fp, fq, fcol, flum = fins(t)
    P.append(posed(fp)); Q.append(posed(fq)); C.append(fcol * 0.92); L.append(flum)
    K.append(np.full(len(fp), FIN)); R.append(np.ones(len(fp), bool))

    ep, ecol, elum = eyes(t)
    ep = posed(ep)
    ep[:, 2] -= 0.004
    P.append(ep); Q.append(ep); C.append(ecol); L.append(elum)
    K.append(np.full(len(ep), FISH)); R.append(np.zeros(len(ep), bool))
    return [np.concatenate(x) for x in (P, Q, C, L, K, R)]


# ---- the anemone -------------------------------------------------------------------
# [anemone]
# Every arm is a chain of NODES points rooted on a mound. Each step of the clock:
#   1. water drags a node towards the local current (the surge + the wake of the fish),
#      and the arm bends itself a little, a slow wave from root to tip;
#   2. the arm's own springiness pulls each node back to its rest place relative to its parent,
#      strongly near the root and weakly near the tip, so the tip arrives last;
#   3. no node may be inside the fish: it is pushed out to the fish's skin;
#   4. the links keep their length.
ARMS, NODES = 50, 14
_a = np.random.default_rng(11)
ARM_LON = _a.random(ARMS) * TAU
ARM_LAT = 0.06 + 1.12 * _a.random(ARMS) ** 1.15         # 0 = top of the mound
ARM_LEN = 0.60 + 0.42 * _a.random(ARMS)
ARM_PH = _a.random(ARMS) * TAU                          # not used: kept so the dice below roll the same
ARM_CURL = _a.normal(0, 0.42, (ARMS, 2))
_b = np.random.default_rng(31)
ARM_BEAT = _b.integers(4, 9, (ARMS, 2))                 # each arm also moves by itself: whole waves per loop, so the loop still closes
ARM_PHASE = _b.random((ARMS, 2)) * TAU
ARM_BEND = 2.2                                           # how far an arm curls away from a straight line at rest
ARM_STIFF = (0.20, 2.2, 0.012)                           # how hard a link holds its rest angle: at the root, the fall-off, at the tip
ARM_LIFE = 0.34                                          # how hard an arm bends itself, as a water speed
MOUND = np.array([1.10, 0.36, 0.80])
TIP, STEM = rgb(186, 228, 236), rgb(112, 94, 160)
FILL_G = np.array([glyph_id(c) for c in ".::;;ioo08"])
ARM_R = 0.043                                           # half the thickness of an arm
FISH_C, FISH_R = np.array([0.08, 0.0, 0.0]), np.array([0.60, 0.30, 0.17])   # the fish as an egg, for touching


def current(x, t):
    # the surge: water sloshes sideways as a slow wave that crosses the reef
    push = 0.62 * np.sin(W1 * t - 1.3 * x[..., 0]) + 0.16 * np.sin(W3 * t + 2.0 * x[..., 2])
    return np.stack([push, 0.10 * np.cos(W1 * t - 1.3 * x[..., 0]), 0.08 * np.cos(W2 * t + 3.0 * x[..., 0])], -1)


class Anemone:
    def __init__(self, centre):
        self.centre = np.asarray(centre, float)
        u = np.linspace(0, 1, NODES)[None, :, None]
        normal = np.stack([np.sin(ARM_LAT) * np.cos(ARM_LON), np.cos(ARM_LAT), np.sin(ARM_LAT) * np.sin(ARM_LON)], -1)
        root = self.centre + normal * MOUND
        aim = normal * np.array([1.05, 0.7, 1.0]) + np.array([0.0, 0.42, 0.0])
        aim[:, 1] = np.maximum(aim[:, 1], 0.30)
        aim = unit(aim)
        side = unit(np.cross(aim, np.array([0.0, 0.0, 1.0])))
        fore = np.cross(aim, side)
        length = ARM_LEN[:, None, None]
        bend = side[:, None] * ARM_CURL[:, :1, None] + fore[:, None] * ARM_CURL[:, 1:, None]
        rest = root[:, None] + length * (aim[:, None] * u + ARM_BEND * bend * (u ** 2 - 0.55 * u ** 3))    # a lazy S
        rest[..., 1] += 0.20 * length[..., 0] * u[..., 0] ** 2          # the arms curl up towards the light
        self.rest = rest
        self.side, self.fore, self.u = side[:, None], fore[:, None], u[..., 0]
        self.offset = np.diff(rest, axis=1)                             # node i+1 relative to node i, at rest
        self.link = np.linalg.norm(self.offset, axis=-1)
        self.stiff = (ARM_STIFF[0] * (1 - u[0, 1:, 0]) ** ARM_STIFF[1] + ARM_STIFF[2])[None, :, None]
        self.drag = (1.2 + 4.2 * u[0, :, 0] ** 1.2)[None, :, None]      # the tip feels the water most
        self.back = (root[:, 2] - self.centre[2] + MOUND[2]) / (2 * MOUND[2])
        self.x, self.v, self.n, self.seen = rest.copy(), np.zeros_like(rest), 0, {}
        self.glow = np.zeros(rest.shape[:2])                            # [touch] how brightly each node of each arm shines
        self.lit, self.off = np.zeros(len(MOTES)), np.zeros((len(MOTES), 3))   # [plankton] brightness and drift of each mote
        self.wake, self.born, self.owed, self.dice = np.zeros((WAKE, 3)), np.full(WAKE, -99.0), 0.0, np.random.default_rng(7)

    def step(self, place, yaw, roll, earlier, t):
        # LIVE: one step of the anemone, driven by the live fish's pose right now.
        # place/yaw/roll are the fish's pose this step; earlier is where it was a step ago.
        x, v = self.x, self.v
        touched = np.zeros(x.shape[:2], bool)
        flow = current(x, t)
        near = np.exp(-((x - place) ** 2).sum(-1) / 0.10)
        flow = flow + 0.9 * near[..., None] * (place - earlier) / STEP  # the fish drags water along
        # an arm is a muscle, not a reed: a slow bend runs from its root to its tip, each arm in its own time
        beat = ARM_BEAT[:, None, :] * TAU / REF * t - 5.0 * self.u[..., None] + ARM_PHASE[:, None, :]
        own = np.sin(beat[..., :1]) * self.side + 0.7 * np.sin(beat[..., 1:]) * self.fore
        flow = flow + ARM_LIFE * (self.u ** 0.7)[..., None] * own
        v = v + self.drag * (flow - v) * STEP
        v[:, 0] = 0
        x = x + v * STEP
        for _ in range(2):
            for i in range(1, NODES):
                want = x[:, i - 1] + self.offset[:, i - 1]
                x[:, i] += self.stiff[0, i - 1] * (want - x[:, i])
            # the fish: go to its own frame, where it is an egg; anything inside moves to the shell
            local = rot_z(rot_y(x - place, -yaw), -roll)
            e = (local - FISH_C) / (FISH_R + ARM_R)
            d = np.linalg.norm(e, axis=-1, keepdims=True)
            inside = d < 1
            touched |= inside[..., 0]
            out = np.where(inside, e / np.maximum(d, 1e-6), e) * (FISH_R + ARM_R) + FISH_C
            x = np.where(inside, x + 0.5 * (rot_y(rot_z(out, roll), yaw) + place - x), x)    # half way out per pass: a soft shove
            x[:, 0] = self.rest[:, 0]
            for i in range(1, NODES):
                x[:, i] = x[:, i - 1] + unit(x[:, i] - x[:, i - 1]) * self.link[:, i - 1, None]
        self.v = (x - self.x) / STEP * 0.985
        fast = np.linalg.norm(self.v, axis=-1, keepdims=True)
        self.v *= np.minimum(1.0, 1.1 / np.maximum(fast, 1e-6))          # water does not let an arm whip
        self.v[:, 0] = 0
        self.x = x
        # [touch] an arm the fish has touched lights up where it was touched; the light runs
        # out to the tip and fades. A fish that rushes past wakes the nearest arms too.
        rush = np.clip((np.linalg.norm(place - earlier) / STEP - 0.55) * 3.0, 0, 1) * np.exp(-((x - place) ** 2).sum(-1) / 0.16)
        glow = self.glow * np.exp(-STEP / GLOW_FADE)
        glow[:, 1:] += GLOW_RUN * STEP * (glow[:, :-1] - glow[:, 1:])
        self.glow = np.maximum(glow, np.maximum(touched * 1.0, 0.8 * rush))
        # [plankton] motes that hang in the water flash when the fish rushes by, the faster the brighter;
        # its wake drags them along for a moment, then they drift back and go dark
        speed = np.linalg.norm(place - earlier) / STEP
        gap = ((MOTES + self.off - place) ** 2).sum(-1)
        flash = np.clip((speed - 0.42) * 2.4, 0, 1) * np.exp(-gap / 0.22) + 0.35 * np.exp(-gap / 0.03)
        self.lit = np.maximum(self.lit * np.exp(-STEP / MOTE_FADE), np.clip(flash, 0, 1))
        self.off = self.off * np.exp(-STEP / 2.2) + 0.55 * np.exp(-gap / 0.10)[:, None] * (place - earlier)
        # the faster it goes, the more sparks it sheds behind its tail; they stay where they were born
        self.owed += WAKE_RATE * np.clip((speed - 0.50) / 0.30, 0, 1) * STEP
        heading = unit(place - earlier)
        while self.owed >= 1:
            self.owed -= 1
            k = int(self.dice.integers(WAKE))
            self.wake[k] = place - heading * self.dice.uniform(0.30, 0.85) + self.dice.normal(0, [0.07, 0.20, 0.16])
            self.born[k] = t
        self.wake[:, 1] += 0.04 * STEP
        self.now = t
        self.n += 1

    def update(self, fish, t):
        # LIVE: step the anemone once for this frame, from the live fish's pose.
        place, yaw, roll = fish.pose()
        self.step(place, yaw, roll, fish.prev_p, t)

    def arms(self):
        # the arm geometry right now (line, thickness, depth, glow), for draw_arms
        uu = np.linspace(0, 1, 34)
        cap = np.sqrt(np.clip(1 - ((uu - 0.90) / 0.10) ** 2, 0, 1))      # the rounded end
        thick = np.where(uu > 0.90, (ARM_R + 0.006) * cap + 0.004, ARM_R + 0.008 - 0.014 * uu + 0.012 * np.exp(-((uu - 0.86) / 0.08) ** 2))
        # a smooth curve through the nodes
        fine = np.linspace(0, NODES - 1, 34)
        i0 = np.clip(fine.astype(int), 0, NODES - 2)
        f = (fine - i0)[None, :, None]
        p0, p1 = self.x[:, i0], self.x[:, i0 + 1]
        m0 = (self.x[:, np.clip(i0 + 1, 0, NODES - 1)] - self.x[:, np.clip(i0 - 1, 0, NODES - 1)]) / 2
        m1 = (self.x[:, np.clip(i0 + 2, 0, NODES - 1)] - self.x[:, i0]) / 2
        line = (2 * f ** 3 - 3 * f ** 2 + 1) * p0 + (f ** 3 - 2 * f ** 2 + f) * m0 + (-2 * f ** 3 + 3 * f ** 2) * p1 + (f ** 3 - f ** 2) * m1
        glow = self.glow[:, i0] * (1 - f[..., 0]) + self.glow[:, i0 + 1] * f[..., 0]
        return line, thick, np.clip(1.1 - 0.7 * self.back, 0.30, 1.0), glow * FX["touch"]


# [shafts] slanted beams of sunlight stand in the water and sway; whatever is inside one is brighter
BEAMS = np.array([-2.6, -1.35, -0.2, 0.95, 2.1, 3.2])


def shafts(chars, ink, t, scale, cam_x, mid_y, dmap=None):
    rows = chars.shape[0]
    cx, cy = (np.arange(COLS) + 0.5) * CW, (np.arange(rows) + 0.5) * CH
    lit = np.zeros((rows, COLS))
    for k, x0 in enumerate(BEAMS):
        foot = W / 2 + 0.85 * scale * (x0 + 0.22 * np.sin(W1 * t + 1.7 * k) - cam_x)          # a little parallax: the beams are far
        lean = foot - 0.30 * (cy - mid_y)
        wide = 60 + 22 * np.sin(W2 * t + 2.3 * k)
        lit += (0.65 + 0.35 * np.sin(W3 * t + 1.1 * k)) * np.exp(-((cx[None, :] - lean[:, None]) / wide) ** 2)
    lit *= np.clip(1.15 - 0.55 * cy / (rows * CH), 0.3, 1)[:, None]                             # the light dies with depth
    ink *= (1 + 0.42 * lit)[..., None]
    np.clip(ink, 0, 1, out=ink)
    rr, cc = np.indices(lit.shape)
    dust = (chars == 0) & (lit > 0.30) & ((rr * 2 + cc) % 5 == 0)
    chars[dust] = glyph_id("/")
    ink[dust] = rgb(46, 84, 108) * lit[dust, None]
    if dmap is not None:
        dmap[dust] = 4.0                                        # the dust hangs in deep water


def draw_motes(chars, ink, zbuf, reef, t, project, dmap=None):
    # plankton: a dim speck that becomes a + and then a * as it lights up
    pts = MOTES + reef.off + 0.03 * np.sin(W2 * t + MOTES[:, ::-1] * 9.0)
    age = (reef.now - reef.born) / WAKE_LIFE
    alive = (age >= 0) & (age < 1)
    pts = np.concatenate([pts, reef.wake[alive]])
    glow = np.concatenate([reef.lit, (1 - age[alive]) ** 1.4 * (0.75 + 0.25 * np.sin(40 * age[alive] + np.arange(alive.sum())))])
    sx, sy, _ = project(pts)
    c, r = np.floor(sx / CW).astype(int), np.floor(sy / CH).astype(int)
    rows = chars.shape[0]
    ok = (c >= 0) & (c < COLS) & (r >= 0) & (r < rows)
    ok[ok] &= zbuf[r[ok], c[ok]] >= 99                                # only in open water: a mote never takes a letter from the fish, an arm or a rock
    c, r, lit = c[ok], r[ok], glow[ok]
    order = np.argsort(lit)
    c, r, lit = c[order], r[order], lit[order]
    chars[r, c] = np.select([lit > 0.55, lit > 0.18], [glyph_id("*"), glyph_id("+")], glyph_id("."))
    ink[r, c] = MOTE_INK * (0.16 + 0.84 * lit[:, None]) + 0.5 * np.clip(lit[:, None] - 0.5, 0, 1)   # the hottest go white
    ink[r, c] = np.clip(ink[r, c], 0, 1)
    if dmap is not None:
        dmap[r, c] = pts[ok, 2][order]
    for dc in (-1, 1):                                               # the brightest throw a short ray to each side
        hot = (lit > 0.6) & (c + dc >= 0) & (c + dc < COLS)
        free = hot.copy()
        free[hot] = chars[r[hot], c[hot] + dc] == 0
        chars[r[free], c[free] + dc] = glyph_id("-")
        ink[r[free], c[free] + dc] = MOTE_INK * 0.5 * lit[free, None]
        if dmap is not None:
            dmap[r[free], c[free] + dc] = pts[ok, 2][order][free]


def draw_prey(chars, ink, zbuf, t, project, dmap=None):
    # LIVE: the morsel, if one is in the water right now; and the crumbs where
    # one was just eaten. The morsel lives in SIM, not in a precomputed track.
    rows = chars.shape[0]

    def put(v, glyph, tone):
        sx, sy, _ = project(np.asarray(v, float)[None])
        c, r = int(sx[0] // CW), int(sy[0] // CH)
        if 0 <= c < COLS and 0 <= r < rows and zbuf[r, c] > v[2] - 0.05:
            chars[r, c], ink[r, c] = glyph_id(glyph), np.clip(PREY_INK * tone, 0, 1)
            if dmap is not None:
                dmap[r, c] = v[2]
        return c, r

    m = SIM.morsel
    if m is not None:
        tone = np.clip(m["age"] / 0.8, 0, 1) * (0.85 + 0.15 * np.sin(9.0 * t))
        c, r = put(m["pos"], "@", 1.3 * tone)
        flick = int(t * 5) % 2
        glint = 1.0 if SIM.fish.mode == "hunt" else 0.0      # it catches the light: that is what the fish sees
        body = [(-1, 0, "8", 1.0), (1, 0, "8", 1.0), (-2, 0, "~-"[flick], 0.7), (2, 0, "-~"[flick], 0.7), (0, -1, "o", 0.8), (0, 1, "o", 0.6)]
        rays = [(-1, -1, "\\", 1.0), (1, -1, "/", 1.0), (-1, 1, "/", 1.0), (1, 1, "\\", 1.0), (0, -2, "|", 0.9), (0, 2, "|", 0.9), (-3, 0, "-", 0.9), (3, 0, "-", 0.9)]
        for dc, dr, glyph, dim in body + (rays if glint > 0 else []):
            shine = dim * tone * (1 + glint) if (dc, dr, glyph, dim) in body else dim * glint
            if 0 <= c + dc < COLS and 0 <= r + dr < rows and zbuf[r + dr, c + dc] > m["pos"][2] - 0.05:
                chars[r + dr, c + dc], ink[r + dr, c + dc] = glyph_id(glyph), np.clip(PREY_INK * shine + 0.5 * glint, 0, 1)
                if dmap is not None:
                    dmap[r + dr, c + dc] = m["pos"][2]
    if SIM.morsel_eaten is not None:
        since = t - SIM.morsel_eaten["t"]
        if 0 <= since < 0.7:
            for k in range(6):
                way = np.array([np.cos(2.4 * k), np.sin(2.4 * k) - 0.3, 0.4 * np.sin(1.3 * k)])
                put(SIM.morsel_eaten["pos"] + way * 0.16 * since ** 0.6, ".", 0.9 * (1 - since / 0.7))


def draw_arms(chars, ink, zbuf, arms, project, dmap=None):
    # every arm is a soft tube: a bright broken rim, a quiet fill that is lighter on the lit side, a pale tip
    line, thick, depth, glow = arms
    rows = chars.shape[0]
    fine = np.linspace(0, line.shape[1] - 1, 90)
    lo, w = fine.astype(int).clip(0, line.shape[1] - 2), None
    w = (fine - lo)[None, :, None]
    line = line[:, lo] * (1 - w) + line[:, lo + 1] * w
    glow = glow[:, lo] * (1 - w[..., 0]) + glow[:, lo + 1] * w[..., 0]
    thick = np.interp(fine, np.arange(len(thick)), thick)
    u = fine / fine[-1]
    sx, sy, shrink = project(line.reshape(-1, 3))
    sx, sy, shrink = [a.reshape(line.shape[:2]) for a in (sx, sy, shrink)]
    rad = thick[None] * shrink
    cx, cy = (np.arange(COLS) + 0.5) * CW, (np.arange(rows) + 0.5) * CH
    for i in np.argsort(-line[:, :, 2].mean(1)):
        c0, c1 = int((sx[i] - rad[i]).min() // CW), int((sx[i] + rad[i]).max() // CW) + 1
        r0, r1 = int((sy[i] - rad[i]).min() // CH), int((sy[i] + rad[i]).max() // CH) + 1
        c0, c1, r0, r1 = max(c0, 0), min(c1, COLS), max(r0, 0), min(r1, rows)
        if c0 >= c1 or r0 >= r1:
            continue
        ox = cx[None, c0:c1, None] - sx[i][None, None, :]
        oy = cy[r0:r1, None, None] - sy[i][None, None, :]
        d = np.sqrt(ox * ox + oy * oy) / rad[i][None, None, :]
        j = d.argmin(-1)
        d = np.take_along_axis(d, j[..., None], -1)[..., 0]
        ox, oy = np.take_along_axis(ox, j[..., None], -1)[..., 0], np.take_along_axis(oy, j[..., None], -1)[..., 0]
        z = line[i, j, 2]
        hit = (d < 1.0) & (z < zbuf[r0:r1, c0:c1])
        if not hit.any():
            continue
        tipness = ease((u[j] - 0.30) / 0.62)
        tone = (STEM * (1 - tipness[..., None]) + TIP * tipness[..., None]) * depth[i]
        lit = np.clip(0.5 - 0.5 * (ox * 0.8 + oy * 0.6) / np.maximum(rad[i][j], 1), 0, 1)     # the lamp is up and to the left
        rim = d > 0.70
        broken = np.sin(j * 0.9 + i * 2.1) > -0.86
        shine = glow[i][j] * (0.55 + 0.45 * depth[i]) * (0.25 + 0.75 * tipness)      # the light gathers towards the tip
        value = 0.14 + 0.24 * lit + 0.42 * tipness ** 2 + 0.25 * shine
        g = np.where(rim, line_glyph(-oy, ox), FILL_G[np.clip((value * 1.25 * len(FILL_G)).astype(int), 0, len(FILL_G) - 1)])
        col = np.where(rim[..., None], tone * (0.50 + 0.38 * lit[..., None] + 0.22 * tipness[..., None]) * np.where(broken, 1.0, 0.45)[..., None],
                       tone * (0.16 + 0.26 * lit[..., None] + 0.5 * tipness[..., None] ** 2))
        col = np.clip(col + GLOW_INK * shine[..., None] * np.where(rim, 0.62, 0.34)[..., None], 0, 1)
        view = (slice(r0, r1), slice(c0, c1))
        chars[view][hit], ink[view][hit], zbuf[view][hit] = g[hit], col[hit], z[hit]
        if dmap is not None:
            dmap[view][hit] = z[hit]


# ---- water and the bottom ----------------------------------------------------------
_w = np.random.default_rng(5)
DOT, MOTE = _w.random((150, 3)), _w.random((46, 4))


def water(t, chars, ink, rows, deep=1.0, slide=(0.0, 0.0), dmap=None):
    # far specks slide a third as fast as the camera moves, near motes half as fast
    r = ((DOT[:, 1] * rows + 0.18 * t * (0.5 + DOT[:, 2]) + slide[1] * 0.3) % rows).astype(int)
    c = ((DOT[:, 0] * COLS + 0.25 * np.sin(0.4 * t + DOT[:, 2] * 9) - slide[0] * 0.3) % COLS).astype(int)
    chars[r, c] = glyph_id(".")
    ink[r, c] = rgb(64, 84, 112) * (0.5 + 0.5 * DOT[:, 2:3]) * deep
    if dmap is not None:
        dmap[r, c] = 4.0                                        # the far specks hang in deep water
    r = ((MOTE[:, 1] * rows - 0.3 * t * (0.4 + MOTE[:, 2]) + slide[1] * 0.55) % rows).astype(int)
    c = ((MOTE[:, 0] * COLS + 0.8 * np.sin(0.5 * t + MOTE[:, 3] * 20) - slide[0] * 0.55) % COLS).astype(int)
    tw = np.sin(t * (1.0 + 2.0 * MOTE[:, 2]) + MOTE[:, 3] * 40)
    chars[r, c] = np.where(tw > 0.7, glyph_id("*"), glyph_id("+"))
    ink[r, c] = rgb(70, 118, 160) * (0.5 + 0.5 * np.clip(tw + 0.4, 0, 1))[:, None] * deep
    if dmap is not None:
        dmap[r, c] = 1.0                                        # the near motes drift close by


def stroke(chars, ink, own, pts, col, rows, glyph=None, z=0.0, dmap=None):
    # a polyline given in pixels, drawn with the slash that fits each piece
    pts = np.asarray(pts, float)
    for (x0, y0), (x1, y1) in zip(pts[:-1], pts[1:]):
        n = int(max(abs(x1 - x0) / CW, abs(y1 - y0) / CH) * 1.6) + 2
        f = np.linspace(0, 1, n)
        c, r = ((x0 + (x1 - x0) * f) // CW).astype(int), ((y0 + (y1 - y0) * f) // CH).astype(int)
        ok = (c >= 0) & (c < COLS) & (r >= 0) & (r < rows)
        chars[r[ok], c[ok]] = line_glyph(x1 - x0, y1 - y0) if glyph is None else glyph_id(glyph)
        ink[r[ok], c[ok]] = col
        own[r[ok], c[ok]] = BACK
        if dmap is not None:
            dmap[r[ok], c[ok]] = z


_corals = {}


def coral_shape(seed):
    # a branching coral, grown once: every branch forks into two shorter ones.
    # Lengths are in units of the first branch, so the shape never depends on the zoom.
    if seed not in _corals:
        rng = np.random.default_rng(seed)
        twigs, buds = [], []

        def grow(x, y, ang, length, level):
            if level == 0:
                buds.append((x, y, rng.random() < 0.6))
                return
            x1, y1 = x + length * np.sin(ang), y + length * np.cos(ang)
            twigs.append((x, y, x1, y1, level))
            spread = 0.35 + 0.3 * rng.random()
            grow(x1, y1, ang - spread, length * (0.62 + 0.2 * rng.random()), level - 1)
            grow(x1, y1, ang + spread * (0.7 + 0.5 * rng.random()), length * (0.62 + 0.2 * rng.random()), level - 1)
            if rng.random() < 0.3:
                grow(x1, y1, ang + 0.1 * rng.normal(), length * 0.6, level - 1)

        grow(0.0, 0.0, 0.0, 1.0, 5)
        _corals[seed] = (np.array(twigs), np.array(buds))
    return _corals[seed]


def coral(chars, ink, own, rows, x, y, size, col, seed, t=0.0, bend=0.0, z=0.0, dmap=None):
    # draw the grown coral at a place on the screen; it leans a little with the surge, more towards the top
    twigs, buds = coral_shape(seed)
    lean = lambda h: bend * 0.06 * np.sin(W1 * t + 0.7 * seed) * np.clip(h, 0, None) ** 1.5
    for x0, y0, x1, y1, level in twigs:
        stroke(chars, ink, own, [(x + size * (x0 + lean(y0)), y - size * y0), (x + size * (x1 + lean(y1)), y - size * y1)],
               col * (0.55 + 0.1 * (5 - level)), rows, z=z, dmap=dmap)
    for bx, by, round_ in buds:
        c, r = int((x + size * (bx + lean(by))) // CW), int((y - size * by) // CH)
        if 0 <= c < COLS and 0 <= r < rows:
            chars[r, c], ink[r, c], own[r, c] = glyph_id("o" if round_ else "*"), np.minimum(col * 1.5, 1), BACK
            if dmap is not None:
                dmap[r, c] = z


# [relief] the bottom the fish swims around: sand, rocks, corals. All of it stays put; the camera moves.
FLOOR = -1.42
ROCKS = [(0.05, 0.42, 1.50, 0.44, 1.10, 0.5),            # the anemone's own rock
         (2.25, 0.80, 0.95, 0.80, 0.85, 1.0), (-3.3, 1.5, 0.8, 0.5, 0.7, 2.0), (1.2, 2.9, 1.4, 0.9, 0.8, 3.0),
         (-1.2, 3.3, 1.1, 0.65, 0.7, 4.0), (4.6, 1.9, 0.9, 0.6, 0.7, 5.0), (-4.9, 0.4, 0.7, 0.45, 0.6, 6.0)]
CORALS = [(-2.25, FLOOR, 0.85, 0.34, rgb(236, 96, 132), 3), (-2.85, FLOOR, 0.45, 0.24, rgb(240, 150, 90), 8),
          (2.60, FLOOR + 0.72, 1.25, 0.27, rgb(80, 200, 200), 5), (1.0, FLOOR, 2.3, 0.30, rgb(180, 110, 220), 12),
          (-0.9, FLOOR + 0.5, 3.4, 0.30, rgb(236, 96, 132), 21), (4.3, FLOOR, 0.9, 0.25, rgb(240, 150, 90), 30)]


def hash01(a, b):
    return np.modf(np.abs(np.sin(a * 127.1 + b * 311.7) * 43758.5453))[0]


def sand(chars, ink, rows, project, cam_x, t=0.0, dmap=None):
    ix, iz = np.meshgrid(np.arange(-34, 35) + int(cam_x / 0.13), np.arange(-12, 42), indexing="ij")
    ix, iz = ix.ravel(), iz.ravel()
    h = hash01(ix, iz)
    keep = h > 0.52
    x, z = ix * 0.13 + 0.09 * hash01(iz, ix), iz * 0.13 + 0.09 * h
    ripple = np.sin(x * 4.2 + 1.6 * np.sin(z * 2.1)) > 0.72
    keep |= ripple & (hash01(ix + 7, iz) > 0.35)
    pts = np.stack([x, FLOOR + 0.03 * np.sin(x * 1.7 + z), z], -1)[keep]
    sx, sy, _ = project(pts)
    c, r = np.floor(sx / CW).astype(int), np.floor(sy / CH).astype(int)
    ok = (c >= 0) & (c < COLS) & (r >= 0) & (r < rows)
    fade = np.clip(1.0 - (pts[:, 2] + 1.5) / 6.5, 0.15, 1.0)
    if FX["shafts"]:                                                # ripples of light run over the sand
        net = np.sin(pts[:, 0] * 5.0 + 1.3 * np.sin(pts[:, 2] * 3.0 + W3 * t)) * np.sin(pts[:, 2] * 4.0 - W2 * t + pts[:, 0])
        fade = fade * (1 + 1.1 * np.clip(net, 0, 1) ** 2)
    chars[r[ok], c[ok]] = np.where(ripple[keep], glyph_id("~"), glyph_id("."))[ok]
    ink[r[ok], c[ok]] = (rgb(168, 140, 98) * np.where(ripple[keep], 0.56, 0.36)[:, None] * fade[:, None])[ok]
    if dmap is not None:
        dmap[r[ok], c[ok]] = pts[ok, 2]


def rocks():
    parts = []
    for cx, cz, rx, ry, rz, seed in ROCKS:
        th, ph = [v.ravel() for v in np.meshgrid(np.linspace(0.02, 1.57, 46), np.linspace(0, TAU, 110, endpoint=False), indexing="ij")]
        lump = 1 + 0.10 * np.sin(5 * ph + seed) * np.sin(3 * th + seed) + 0.06 * np.sin(11 * ph + 2 * seed)
        n = np.stack([np.sin(th) * np.cos(ph), np.cos(th), np.sin(th) * np.sin(ph)], -1)
        p = np.array([cx, FLOOR, cz]) + n * lump[:, None] * np.array([rx, ry, rz])
        lit = np.clip(unit(n / np.array([rx, ry, rz])).dot(LIGHT), 0, 1)
        far = np.clip(1.0 - (cz + 1.0) / 6.0, 0.35, 1.0)
        parts.append((p, rgb(104, 116, 150) * (0.20 + 0.50 * lit[:, None]) * far, 0.05 + 0.75 * lit ** 1.5))
    p, col, lum = [np.concatenate([part[i] for part in parts]) for i in range(3)]
    return [p, p, col, lum, np.full(len(p), BACK), np.zeros(len(p), bool)]


def foot():
    # the fleshy body of the anemone that the arms grow from, sitting on its rock
    th, ph = [v.ravel() for v in np.meshgrid(np.linspace(0.02, 1.57, 40), np.linspace(0, TAU, 120, endpoint=False), indexing="ij")]
    n = np.stack([np.sin(th) * np.cos(ph), np.cos(th), np.sin(th) * np.sin(ph)], -1)
    p = np.array(LAYOUT_WEED) + n * MOUND * np.array([1.0, 1.0, 1.0]) - np.array([0.0, 0.06, 0.0])
    lit = np.clip(unit(n / MOUND).dot(LIGHT), 0, 1)
    return [p, p, STEM * (0.14 + 0.30 * lit[:, None]), 0.10 + 0.25 * lit, np.full(len(p), BACK), np.zeros(len(p), bool)]


LAYOUT_WEED = (0.05, -1.02, 0.40)
ROCK_POINTS = [np.concatenate([a, b]) for a, b in zip(rocks(), foot())]
ROCK_G = np.array([glyph_id(c) for c in " . .:.:;:=+"])


# ---- from points to letters to pixels ----------------------------------------------
_font = {}


def font(size):
    if size not in _font:
        override = os.environ.get("ASCII_LAB_FONT")
        if override:
            _font[size] = ImageFont.truetype(override, size)
        else:
            for name in FONT_PATHS:
                try:
                    _font[size] = ImageFont.truetype(name, size)
                    break
                except OSError:
                    continue
            else:
                raise OSError("Set ASCII_LAB_FONT to the path of a monospace TTF or TTC font.")
    return _font[size]


def make_atlas():
    out = np.zeros((96, CH, CW), np.float32)
    f = font(20)
    for i in range(95):
        im = Image.new("L", (CW, CH), 0)
        lift = 5 if chr(32 + i) == "_" else 3        # Make room for the underscore below the baseline.
        ImageDraw.Draw(im).text((0, -lift), chr(32 + i), font=f, fill=255)
        out[i] = np.asarray(im, np.float32) / 255
    return out


LAYOUT = dict(scale=(660, 740), weed=LAYOUT_WEED, mid=(640, 960))


def grid(t, rows):
    look = LAYOUT
    which = 0 if rows == ROWS_CODE else 1
    scale, mid_y = look["scale"][which], look["mid"][which]
    chars = np.zeros((rows, COLS), int)
    ink = np.zeros((rows, COLS, 3))
    owner = np.zeros((rows, COLS), int)
    dmap = np.full((rows, COLS), 99.0)      # how deep the water is at each cell: 99 means open water, nothing there
    # [camera] it keeps the fish near the middle, a moment late, leaves room ahead of the nose,
    # and leans in when the fish slows down
    cam_x = cam_y = lead = swing = tilt = 0.0
    aim = np.zeros(3)
    st = swimmer(t)
    cam_x, cam_y, lead = st["cam_x"], 0.62 * st["cam_y"] - 0.10, 0.11 * st["lead"]
    scale = scale * st["zoom"]
    if FX["orbit"]:
        # [orbit] the camera does not slide along a rail: it swings round the anemone on an arc
        # and keeps facing it, and it leans down or up towards it as the fish climbs or sinks
        swing, tilt = ORBIT * (cam_x - PIVOT[0]), -TILT * (cam_y - 0.15)
        aim = np.array([cam_x + lead, cam_y, st["cam_z"]])

    def view(v):
        # the world as the camera sees it: turned about the anemone
        if swing == 0.0 and tilt == 0.0:
            return v
        return rot_x(rot_y(v - PIVOT, swing), tilt) + PIVOT

    centre = view(aim[None])[0] if (swing or tilt) else np.array([cam_x + lead, cam_y, 0.0])
    near = view(np.array([[cam_x, cam_y, st["cam_z"]]]))[0, 2]      # how close the fish has come to the lens
    scale = scale * ((CAM_D + near) / CAM_D) ** 0.85              # pull back by nearly as much, so it does not loom

    def project(v):
        shrink = scale * CAM_D / (CAM_D + v[:, 2])
        return W / 2 + shrink * (v[:, 0] - centre[0]), mid_y - shrink * (v[:, 1] - centre[1]), shrink

    water(t, chars, ink, rows, slide=(cam_x * scale / CW, cam_y * scale / CH), dmap=dmap)
    parts = fish(t)
    sand(chars, ink, rows, lambda v: project(view(v)), cam_x, t, dmap=dmap)
    for x, y, z, size, tone, seed in CORALS:
        bx, by, shrink = project(view(np.array([[x, y, z]])))
        if -300 < bx[0] < W + 300:
            coral(chars, ink, owner, rows, bx[0], by[0], size * shrink[0], tone * np.clip(0.75 - 0.12 * z, 0.3, 0.7), seed, t, bend=1.0, z=z, dmap=dmap)
    parts = [np.concatenate([a, b]) for a, b in zip(parts, ROCK_POINTS)]
    p, q, col, lum, kind, ray = parts
    p, q = view(p), view(q)

    sx, sy, _ = project(p)
    qx, qy, _ = project(q)
    g = np.where(ray, line_glyph(qx - sx, qy - sy), RAMP_G[np.clip(((1 - lum) ** 1.3 * (len(RAMP) - 1)).astype(int), 0, len(RAMP) - 1)])
    g = np.where(kind == BACK, ROCK_G[np.clip((lum * len(ROCK_G)).astype(int), 0, len(ROCK_G) - 1)], g)   # stone is quiet: dots, lighter on top
    c, r = np.floor(sx / CW).astype(int), np.floor(sy / CH).astype(int)
    ok = (c >= 0) & (c < COLS) & (r >= 0) & (r < rows)
    order = np.argsort(-p[ok, 2], kind="stable")       # far first, so the nearest wins
    c, r, g, col, kind, depth = c[ok][order], r[ok][order], g[ok][order], col[ok][order], kind[ok][order], p[ok, 2][order]
    zbuf = np.full((rows, COLS), 99.0)
    chars[r, c], ink[r, c], owner[r, c], zbuf[r, c] = g, col, kind, depth
    dmap[r, c] = depth

    # outline pass: where the fish's flank meets water, draw the edge in its own tone
    solid = np.pad(owner == FISH, 1)
    up, down, left, right = ~solid[:-2, 1:-1], ~solid[2:, 1:-1], ~solid[1:-1, :-2], ~solid[1:-1, 2:]
    here = owner == FISH
    edge = np.full((rows, COLS), -1)
    edge[here & up & (owner != FIN)] = glyph_id("-")
    edge[here & down] = glyph_id("_")
    edge[here & left] = glyph_id("(")
    edge[here & left & up] = glyph_id("/")
    edge[here & left & down] = glyph_id("\\")
    edge[here & right & up] = glyph_id("\\")
    edge[here & right & down] = glyph_id("/")
    above_fin = np.pad(owner == FIN, 1)
    touching = above_fin[:-2, 1:-1] | above_fin[2:, 1:-1] | above_fin[1:-1, :-2] | above_fin[1:-1, 2:]
    m = (edge >= 0) & ~touching & (np.random.default_rng(int(t * 3)).random((rows, COLS)) > 0.12)   # a soft, broken line
    chars[m] = edge[m]
    ink[m] = ink[m] * 0.78 + 0.1
    arms = SIM.anemone.arms()
    draw_arms(chars, ink, zbuf, (view(arms[0]),) + arms[1:], project, dmap=dmap)
    if FX["plankton"]:
        draw_motes(chars, ink, zbuf, SIM.anemone, t, lambda v: project(view(v)), dmap=dmap)
    if FX["shafts"]:
        shafts(chars, ink, t, scale, cam_x + lead + 1.6 * swing, mid_y, dmap=dmap)
    if FX["prey"]:
        draw_prey(chars, ink, zbuf, t, lambda v: project(view(v)), dmap=dmap)
    # [depth] far things sit in deeper water: they lose a little light and
    # their letters soften. Near things (the fish, the anemone) are untouched.
    # The blur is scaled by DEPTH_BLUR (the --depth-blur command line toggle):
    # at 1.0 the far cells soften past z=2.25, at 0.0 nothing softens at all
    # (the darkness still applies), in between only the farthest band softens.
    if FX["depth"]:
        soft = np.clip((dmap - DEPTH_NEAR) / (DEPTH_FAR - DEPTH_NEAR), 0.0, 1.0)
        live = chars > 0
        ink[live] *= (1.0 - DEPTH_DARK * soft[live])[:, None]
        far = live & (soft > 1.0 - 0.5 * DEPTH_BLUR)
        chars[far] = SOFT_G[chars[far]]
    # the memory, as a line at the top: how many memories, how old the fish is,
    # and where its favourite rest spot is. It is part of the grid, so it shows
    # in the terminal and in the rendered frames.
    fav = st["fav_rest"]
    fav_txt = f"{fav[0]:.1f}, {fav[1]:.1f}, {fav[2]:.1f}" if fav is not None else "none yet"
    mem = f"memories {st['memories']}  |  age {fmt_age(st['age'])}  |  favourite rest {fav_txt}"
    for c, ch in enumerate(mem[:COLS]):
        chars[0, c] = glyph_id(ch)
        ink[0, c] = np.array([120, 132, 150]) / 255
    # the vision, as a line under the memory: what the fish is looking at
    # (through its own eyes, by the Vision Rune), and the rune's 7 cogs
    # for this view. It is part of the grid, so it shows in the terminal
    # and in the rendered frames.
    dist = f"{st['sees_dist']:.1f}m" if st.get("sees_dist") is not None else ""
    see = f"sees {st.get('sees', '-')} {dist}  |  cogs {st.get('cogs', '-------')}"
    for c, ch in enumerate(see[:COLS]):
        chars[1, c] = glyph_id(ch)
        ink[1, c] = np.array([110, 180, 190]) / 255
    # the choice, as a line under the vision: the last thing it chose, and
    # why. It is part of the grid, so it shows in the terminal and in the
    # rendered frames.
    chose = f"chose {st.get('choice', 'nothing yet')}" + (
        f" - {st.get('choice_why', '')}" if st.get("choice_why") else "")
    for c, ch in enumerate(chose[:COLS]):
        chars[2, c] = glyph_id(ch)
        ink[2, c] = np.array([220, 180, 90]) / 255
    return chars, ink


GLOW_NEAR, GLOW_FAR, GLOW_RAYS, STREAK = 0.6, 0.5, 0.10, 90
ATLAS = None


def paint(chars, ink):
    global ATLAS
    if ATLAS is None:
        ATLAS = make_atlas()
    rows = chars.shape[0]
    hh = rows * CH
    mask = ATLAS[chars].transpose(0, 2, 1, 3).reshape(hh, W)
    col = np.repeat(np.repeat(ink.astype(np.float32), CH, 0), CW, 1)
    img = mask[..., None] * col
    small = Image.fromarray((np.clip(img, 0, 1) * 255).astype(np.uint8)).resize((W // 4, hh // 4), Image.BOX)
    near = np.asarray(small.filter(ImageFilter.GaussianBlur(2.2)).resize((W, hh), Image.BILINEAR), np.float32)
    far = np.asarray(small.filter(ImageFilter.GaussianBlur(9)).resize((W, hh), Image.BILINEAR), np.float32)
    run = np.cumsum(np.pad(img, ((STREAK, STREAK), (0, 0), (0, 0))), 0)
    rays = (run[2 * STREAK:] - run[:-2 * STREAK]) / (2 * STREAK)
    return np.clip(img * 255 + GLOW_NEAR * near + GLOW_FAR * far + GLOW_RAYS * 255 * rays, 0, 255).astype(np.uint8)


with open(__file__, encoding="utf-8") as source:
    SOURCE = source.read().splitlines()


SECTIONS = ["# [swimmer]", "# [body]", "    # [pectorals]", "# [anemone]"]


def panel(t, rows):
    # the bottom of the frame shows this very file, opened at the part that drives the picture right now
    hh = H - rows * CH
    im = Image.new("RGB", (W, hh), (8, 10, 14))
    d = ImageDraw.Draw(im)
    d.line([(0, 0), (W, 0)], fill=(40, 48, 60))
    mark = SECTIONS[swimmer(t)["section"]]
    start = next(i for i, line in enumerate(SOURCE) if line.startswith(mark))
    for j in range(hh // 30):
        n = start + j
        text = SOURCE[n][:74] if n < len(SOURCE) else ""
        d.text((14, 14 + 30 * j), f"{n + 1:4d}", font=font(21), fill=(70, 80, 96))
        tone = (110, 150, 120) if text.strip().startswith("#") else (176, 186, 204)
        d.text((88, 14 + 30 * j), text, font=font(21), fill=(150, 220, 170) if j == 0 else tone)
    return im


def frame(t, code=True):
    rows = ROWS_CODE if code else ROWS_FULL
    chars, ink = grid(t, rows)
    im = Image.new("RGB", (W, H), (0, 0, 0))
    im.paste(Image.fromarray(paint(chars, ink)), (0, 0))
    d = ImageDraw.Draw(im)
    st = swimmer(t)
    note = f"tail {st['hz']:.1f} Hz   speed {st['speed']:.2f}   chars {int((chars > 0).sum())}"
    d.text((96, 130), note, font=font(20), fill=(120, 132, 150))
    d.text((W - 96 - d.textlength(HANDLE, font=font(20)), 130), HANDLE, font=font(20), fill=(120, 132, 150))
    if code:
        im.paste(panel(t, rows), (0, rows * CH))
    return im


def mp4(path, code, dur):
    ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
                           "-i", "-", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", path], stdin=subprocess.PIPE)
    for i in range(int(dur * FPS)):
        ff.stdin.write(frame(i / FPS, code).tobytes())
    ff.stdin.close()
    if ff.wait():
        raise subprocess.CalledProcessError(ff.returncode, ff.args)



# [swimmer]
# LIVE: the fish is a free entity, not a recording. It has a heading, a speed
# and an effort, and it steers itself. It wanders on a heading that drifts,
# it visits the anemone and rests among the arms, it chooses whether to hunt
# a morsel when one appears — it can ignore it and keep swimming — and it
# turns back when it reaches the room's edge. Nothing repeats, and nothing
# is forced: it chooses from what it sees and what it remembers.
import json
import time


class LiveFish:
    """A free-swimming clownfish. State only: position, heading, pitch, speed,
    effort, tail phase. Every step it steers itself; nothing is precomputed."""

    # the room it lives in: soft bounds (it turns back) and hard bounds (a net)
    SOFT_MIN = np.array([-2.0, -0.8, -1.3])
    SOFT_MAX = np.array([2.0, 0.9, 0.8])
    BOX_MIN = np.array([-2.2, -0.9, -1.4])
    BOX_MAX = np.array([2.2, 1.0, 0.9])
    HOME = np.array([0.05, -0.1, 0.0])
    ANEMONE_REST = np.array([0.16, 0.05, 0.27])   # among the arms, where it rests
    MODES = {"cruise": 0, "to_anemone": 1, "rest": 2, "hunt": 3}

    def __init__(self, rng):
        self.rng = rng
        self.p = np.array([1.05, 0.30, 0.20])
        self.prev_p = self.p.copy()
        self.a = np.pi + 0.5
        self.th = 0.0
        self.v = 0.0
        self.e = 0.0
        self.phi = 0.0
        self.hz = 0.70
        self.spin = 0.0
        self.slowing = 0.0
        self.mode = "cruise"
        self.mode_code = 0
        self.mode_t = rng.uniform(4.0, 9.0)
        self.want = rng.uniform(0.5, 0.8)
        self.cruise_a = self.a
        self.cruise_th = 0.0
        self.stare_t = 0.0
        self._prev_a = self.a
        # v1.3.0 — the fish chooses. Nothing is forced: at each decision
        # moment it picks what to do from what it sees (vision) and what it
        # remembers (memory), and the pick is recorded as a memory.
        self.choice = "nothing yet"  # the last thing it chose
        self.choice_why = ""         # why, in a few words (for the HUD)
        self.ignore_until = 0.0      # until when it will not reconsider a morsel it ignored
        self.last_rest_end = -999.0  # when it last stopped resting (for the rest choice)
        self.last_rest_start = 0.0

    def pose(self):
        # place, yaw and nose-down pitch, as fish_pose() expects them
        wag = 0.05 * (0.4 + self.e) * np.sin(self.phi + 0.8)
        return self.p.copy(), np.pi - self.a + wag, -self.th

    def rest_target(self, sim):
        # where it goes to rest: its favourite spot, if it has one, else the anemone
        fav = sim.life.favorite_rest() if sim.life is not None else None
        return fav if fav is not None else self.ANEMONE_REST

    def speed(self):
        return abs(self.v)

    def _set_mode(self, sim, mode):
        if self.mode == mode:
            return
        old = self.mode
        self.mode = mode
        self.mode_code = self.MODES[mode]
        if mode == "cruise":
            self.mode_t = self.rng.uniform(4.0, 9.0)
            self.want = self.rng.uniform(0.5, 0.8)
            self.cruise_a = self.a + self.rng.uniform(-0.6, 0.6)
            self.cruise_th = self.rng.uniform(-0.2, 0.2)
        elif mode == "to_anemone":
            self.mode_t = 25.0
            self.want = 0.6
        elif mode == "rest":
            self.mode_t = 30.0
            self.want = 0.0
        elif mode == "hunt":
            self.mode_t = 20.0
            self.stare_t = PREY_PAUSE
            self.want = 2.1
        # the memory records where it rests, so the fish can have a favourite spot
        if mode == "rest":
            sim.room.receipt(sim.time, "fish_mode", frm=old, to=mode,
                             pos=[round(float(x), 2) for x in self.p])
        else:
            sim.room.receipt(sim.time, "fish_mode", frm=old, to=mode)

    # --- v1.3.0: choice ------------------------------------------------------------
    # Nothing is forced any more. At each decision moment the fish picks what
    # to do from what it sees (its eye view, through the Vision Rune) and
    # what it remembers (its life). Every pick is recorded as a memory, so
    # its choices shape its future choices — hunting that paid off before
    # makes hunting more likely next time. The weights are the fish's
    # judgement, not a rule: a probability, never a must.
    def _sees_morsel(self, sim):
        # is the morsel in its eye view? The eye sees 100 degrees wide, so
        # a morsel inside that field, within 5 m, is seen — dead center
        # (within 6 degrees) is harder to ignore. This is the morsel's
        # place in its eye view, the same field the Vision Rune's 7 sectors
        # are cut from and the rendered eye image shows. (The HUD's "sees"
        # line is narrower: what it is looking directly at, within 12
        # degrees. Noticing is wider than staring.)
        if sim.morsel is None:
            return None
        to = sim.morsel["pos"] - self.p
        d = float(np.linalg.norm(to))
        if d > 5.0:
            return None
        fwd = np.array([np.cos(self.a), np.sin(self.a)])
        side = np.array([-np.sin(self.a), np.cos(self.a)])
        horiz = np.array([to[0], to[2]])
        b = float(np.degrees(np.arctan2(horiz @ side, horiz @ fwd)))
        if abs(b) > 50.0:
            return None
        sector = min(max(int((b + 50.0) / 100.0 * 7), 0), 6)
        return {"target": "morsel", "dist": d,
                "center": 1 if abs(b) < 6.0 else 0, "sector": sector}

    def _record_choice(self, sim, chose, why, saw=None, remembered=None, p=None):
        # the choice, as a memory: what it chose, what it saw, what it
        # remembered, and how likely the pick was. It is part of its life.
        self.choice = chose
        self.choice_why = why
        sim.choices[chose] = sim.choices.get(chose, 0) + 1
        rec = {"chose": chose, "why": why}
        if saw is not None:
            rec["saw"] = saw
        if remembered is not None:
            rec["remembered"] = remembered
        if p is not None:
            rec["p"] = round(float(p), 2)
        sim.room.receipt(sim.time, "choice", **rec)

    def _decide_morsel(self, sim, rest_factor=1.0):
        # a morsel is in its eye view. Hunt it, or ignore it and keep doing
        # what it was doing? The odds come from memory and vision: food was
        # good here before, it is dead center, hunting paid off before.
        # Never forced: even at its keenest it can still say no.
        seen = self._sees_morsel(sim)
        if seen is None:
            return False
        sim.choices["sightings"] = sim.choices.get("sightings", 0) + 1
        p = 0.50
        remembered = {}
        spot = sim.life.food_spot() if sim.life is not None else None
        if spot is not None and sim.morsel is not None:
            near_food = float(np.linalg.norm(sim.morsel["pos"] - spot)) < 0.5
            remembered["food_here_before"] = bool(near_food)
            if near_food:
                p += 0.20
        if seen["center"]:
            p += 0.10
        sr = sim.life.hunt_success_rate() if sim.life is not None else None
        if sr is not None:
            remembered["hunt_paid_before"] = round(float(sr), 2)
            p += 0.20 * (sr - 0.5)
        p = float(np.clip(p * rest_factor, 0.15, 0.90))
        saw = {"target": "morsel", "dist": (round(float(seen["dist"]), 2)
                                            if seen["dist"] is not None else None)}
        if self.rng.random() < p:
            why = f"saw morsel {saw['dist']}m" + (
                ", food was here before" if remembered.get("food_here_before") else "")
            self._record_choice(sim, "hunt", why, saw=saw,
                                remembered=remembered or None, p=p)
            self._set_mode(sim, "hunt")
            return True
        why = f"ignored morsel {saw['dist']}m, kept swimming"
        self._record_choice(sim, "ignore", why, saw=saw,
                            remembered=remembered or None, p=p)
        self.ignore_until = sim.time + self.rng.uniform(3.0, 8.0)
        return False

    def _decide_cruise(self, sim):
        # what to do next: wander somewhere new, check the place food
        # appeared most recently, or go and visit the anemone. A weighted
        # pick, never a forced turn: the fish can always just keep wandering.
        spot = sim.life.food_spot() if sim.life is not None else None
        options = [("wander", 0.45)]
        if spot is not None:
            options.append(("food_spot", 0.30))
        options.append(("anemone", 0.25))
        total = sum(w for _, w in options)
        r = self.rng.random() * total
        pick = options[-1][0]
        for name, w in options:
            r -= w
            if r <= 0:
                pick = name
                break
        if pick == "wander":
            self._record_choice(sim, "wander", "no place in mind, just swimming")
            self._set_mode(sim, "cruise")
            # _set_mode only resets the timer when the mode changes, and
            # the fish is already cruising: reset it here, or it would
            # decide again on the very next step.
            self.mode_t = self.rng.uniform(4.0, 9.0)
            self.want = self.rng.uniform(0.5, 0.8)
            self.cruise_a = self.a + self.rng.uniform(-0.6, 0.6)
            self.cruise_th = self.rng.uniform(-0.2, 0.2)
        elif pick == "food_spot":
            self._record_choice(sim, "food_spot",
                                "checking where food showed up before")
            self._set_mode(sim, "cruise")
            self.mode_t = self.rng.uniform(4.0, 9.0)
            self.want = self.rng.uniform(0.5, 0.8)
            to = spot - self.p
            d = max(np.linalg.norm(to), 1e-6)
            self.cruise_a = np.arctan2(to[2], to[0])
            self.cruise_th = np.arcsin(np.clip(to[1] / d, -0.6, 0.6))
        else:
            self._record_choice(sim, "anemone", "going to visit the anemone")
            self._set_mode(sim, "to_anemone")

    def _decide_rest(self, sim):
        # it has arrived where it meant to rest. Rest here, or pass by and
        # keep swimming? The odds come from memory: this is the spot it has
        # rested at most, and it has been swimming a while.
        fav = sim.life.favorite_rest() if sim.life is not None else None
        target = self.rest_target(sim)
        p = 0.50
        remembered = {}
        if fav is not None and np.linalg.norm(target - fav) < 0.3:
            remembered["favourite_rest"] = True
            p += 0.20
        if sim.time - self.last_rest_end > 60.0:
            p += 0.10
        p = float(np.clip(p, 0.20, 0.85))
        if self.rng.random() < p:
            why = "resting here" + (", its favourite spot"
                                    if remembered.get("favourite_rest") else "")
            self._record_choice(sim, "rest", why,
                                remembered=remembered or None, p=p)
            self.last_rest_start = sim.time
            self._set_mode(sim, "rest")
            self.rest_t = self.rng.uniform(2.0, 5.0)
            return True
        self._record_choice(sim, "pass", "passed the anemone by, kept swimming",
                            p=p)
        self._decide_cruise(sim)
        return False

    def _give_up(self, sim, why):
        # it chose to stop what it was doing: the hunt is not worth it, or
        # it has had enough. Not a failure — a choice.
        self._record_choice(sim, "give_up", why)
        if self.mode == "hunt":
            sim.room.receipt(sim.time, "choice_outcome", chose="hunt", paid=False)
        self._decide_cruise(sim)

    def step(self, dt, sim):
        rng = self.rng
        # --- the heading it wants drifts, so it wanders instead of circling
        self.cruise_a += 0.45 * np.sqrt(dt) * rng.normal()
        self.cruise_th += -0.30 * self.cruise_th * dt + 0.25 * np.sqrt(dt) * rng.normal()
        self.cruise_th = np.clip(self.cruise_th, -0.45, 0.45)
        # --- what it is doing: it chooses, nothing is forced. Every branch
        # below is a decision moment, not a rule. The fish sees (vision)
        # and remembers (memory), and picks. A pick is recorded as a memory.
        self.mode_t -= dt
        if self.mode == "cruise":
            if (sim.morsel is not None and sim.morsel["age"] > PREY_PAUSE
                    and sim.time >= self.ignore_until):
                self._decide_morsel(sim)
            elif self.mode_t <= 0:
                self._decide_cruise(sim)
        elif self.mode == "to_anemone":
            if (sim.morsel is not None and sim.morsel["age"] > PREY_PAUSE
                    and sim.time >= self.ignore_until):
                # on its way somewhere, and food appears in its eye view:
                # it can change its mind and go for it, or carry on.
                self._decide_morsel(sim, rest_factor=0.8)
            elif np.linalg.norm(self.p - self.rest_target(sim)) < 0.25:
                self._decide_rest(sim)
            elif self.mode_t <= 0:
                self._record_choice(sim, "give_up",
                                    "gave up going to the anemone")
                self._decide_cruise(sim)
        elif self.mode == "rest":
            self.rest_t -= dt
            if (sim.morsel is not None and sim.morsel["age"] > PREY_PAUSE
                    and sim.time >= self.ignore_until):
                # comfortable where it is: leaving early takes more wanting.
                if self._decide_morsel(sim, rest_factor=0.6):
                    self.last_rest_end = sim.time
            elif self.rest_t <= 0 or self.mode_t <= 0:
                self._record_choice(sim, "leave_rest", "rested enough, moving on")
                self.last_rest_end = sim.time
                self._decide_cruise(sim)
        elif self.mode == "hunt":
            if sim.morsel is None:
                # the morsel is gone: eaten (it paid) or faded. The hunt is
                # over either way; the outcome was recorded where it ended.
                self._decide_cruise(sim)
            elif self.mode_t <= 0:
                self._give_up(sim, "had enough of this hunt")
            elif self._sees_morsel(sim) is None and rng.random() < 0.08 * dt:
                # while it hunts, it can still change its mind: if the
                # morsel leaves its eye view, it may give up on the chase.
                self._give_up(sim, "lost sight of the morsel")
        # --- where it wants to go, and how hard it wants to try
        if self.mode == "cruise":
            want_a, want_th, want = self.cruise_a, self.cruise_th, self.want
        elif self.mode == "to_anemone":
            to = self.rest_target(sim) - self.p
            d = max(np.linalg.norm(to), 1e-6)
            want_a = np.arctan2(to[2], to[0])
            want_th = np.arcsin(np.clip(to[1] / d, -0.6, 0.6))
            want = self.want
        elif self.mode == "rest":
            want_a, want_th, want = self.a, self.th, 0.0
        else:  # hunt
            to = sim.morsel["pos"] - self.p
            d = max(np.linalg.norm(to), 1e-6)
            want_a = np.arctan2(to[2], to[0])
            want_th = np.arcsin(np.clip(to[1] / d, -0.6, 0.6))
            if self.stare_t > 0:
                self.stare_t -= dt
                want = 0.05                     # a held breath before the burst
            elif d > 0.5:
                want = 2.1                      # flat out
            else:
                want = 0.9
        # --- near a wall: turn home (the further out, the harder the pull)
        out = np.maximum(self.SOFT_MIN - self.p, 0) + np.maximum(self.p - self.SOFT_MAX, 0)
        pull = np.clip(np.linalg.norm(out) / 0.4, 0, 1)
        if pull > 0:
            to_home = self.HOME - self.p
            d = max(np.linalg.norm(to_home), 1e-6)
            home_a = np.arctan2(to_home[2], to_home[0])
            home_th = np.arcsin(np.clip(to_home[1] / d, -0.6, 0.6))
            want_a = want_a + ((home_a - want_a + np.pi) % TAU - np.pi) * pull
            want_th = want_th * (1 - pull) + home_th * pull
        # --- steer, then the tail pushes and the water slows it down
        swing = (want_a - self.a + np.pi) % TAU - np.pi
        eager = 0.35 if self.mode == "rest" else 0.5 + 2.4 * self.e
        want *= 0.40 + 0.60 * max(np.cos(swing), 0.0) ** 2    # it eases off to make a tight turn
        self._prev_a = self.a
        self.a += np.clip(swing * eager, -1.9, 1.9) * dt
        self.th += (want_th - self.th) * 0.7 * eager * dt
        self.th = np.clip(self.th, -0.6, 0.6)
        self.e += (want - self.e) * (2.2 if want < self.e else 1.1 + 2.2 * max(want - 1.2, 0)) * dt
        self.e = np.clip(self.e, 0, 2.1)
        self.hz = 0.70 + 1.05 * self.e
        self.phi += TAU * self.hz * dt
        push = THRUST * self.e * (0.30 + 0.70 * np.sin(self.phi - 0.9) ** 2)
        v_old = self.v
        self.v += (push - DRAG2 * self.v * abs(self.v) - DRAG1 * self.v) * dt
        self.slowing = np.clip(-(self.v - v_old) / dt, 0, None)
        self.spin = (self.a - self._prev_a) / dt
        self.prev_p = self.p.copy()
        direction = np.array([np.cos(self.a) * np.cos(self.th), np.sin(self.th),
                              np.sin(self.a) * np.cos(self.th)])
        self.p = self.p + self.v * dt * direction
        clamped = np.clip(self.p, self.BOX_MIN, self.BOX_MAX)
        if not np.array_equal(clamped, self.p):
            self.p = clamped
            self.v *= 0.5


class LiveCamera:
    """A lazy camera: it keeps the fish near the middle, a moment late, and
    leans in when the fish slows down. Same time constants as the original."""

    def __init__(self, fish):
        self.x, self.y, self.z = float(fish.p[0]), float(fish.p[1]), float(fish.p[2])
        self.lead = float(np.cos(fish.a))
        self.zoom = 1.34

    def step(self, dt, fish):
        self.x += (fish.p[0] - self.x) * dt / 0.55
        self.y += (fish.p[1] - self.y) * dt / 0.8
        self.z += (fish.p[2] - self.z) * dt / 0.9
        self.lead += (np.cos(fish.a) - self.lead) * dt / 0.9
        target = 1.34 - 0.52 * np.clip(abs(fish.v) / 0.75, 0, 1) - 0.22 * np.clip((abs(fish.v) - 0.58) / 0.28, 0, 1)
        self.zoom += (target - self.zoom) * dt / 1.0


LIFE_FILENAME = "fish-life.jsonl"   # the fish's life, next to this script


def fmt_age(seconds):
    # a friendly age: 45s, 12m, 2h14m, 3d 5h. Round first: the sim clock is
    # 1/60 s steps, so a time can be 119.999... and int() would call it 1m.
    seconds = max(0, int(round(seconds)))
    if seconds < 60:
        return f"{seconds}s"
    if seconds < 3600:
        return f"{seconds // 60}m"
    if seconds < 86400:
        return f"{seconds // 3600}h{seconds % 3600 // 60:02d}m"
    return f"{seconds // 86400}d {seconds % 86400 // 3600}h"


class FishLife:
    """The fish's memory. One JSON record per line, append-only, never deleted
    (LLMBuilder longevity: hot, warm, archive — and the archive lives forever).
    Each record is a receipt — a mode change, a morsel spawn, a morsel eaten,
    a morsel faded — with an absolute life time (lt): the total seconds the
    fish has lived, across runs. The fish reads its own memories to decide:
    it checks the spots where food appeared before, and it rests at the spot
    it has rested at most. A plain file is enough: a record is about 60 bytes,
    so a fish running all day and night makes about 323 MB a year."""

    def __init__(self, path=None):
        self.path = path
        self.base = 0.0      # seconds lived before this run (loaded from the file)
        self.count = 0       # memories in the file, loaded + new
        self.food = {}       # rounded spawn pos -> {"n": times food appeared, "lt": last seen}
        self.rests = {}      # rounded rest pos -> times it rested there
        # v1.3.0 — what it chose, and whether it paid off. Rebuilt from the
        # life file on load, so past choices shape future ones: hunting
        # that paid off before makes hunting more likely next time.
        self.choice_stats = {"hunt": {"n": 0, "paid": 0},
                             "ignore": {"n": 0}, "rest": {"n": 0},
                             "pass": {"n": 0}, "give_up": {"n": 0}}
        self._fh = None
        if path is not None:
            self.load()
            self._fh = open(path, "a", encoding="utf-8")

    def load(self):
        # read the life once: count the memories, find the age, rebuild the
        # food spots and the rest spots. A torn line from a crash is skipped.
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
                    ev = r.get("event")
                    lt = float(r.get("lt", 0.0))
                    if lt > self.base:
                        self.base = lt
                    # a checkpoint is bookkeeping, not a memory: it keeps the age
                    # accurate, but it is not counted and it is not a food/rest spot
                    if ev == "checkpoint":
                        continue
                    self.count += 1
                    if ev == "morsel_spawn" and r.get("pos") is not None:
                        key = tuple(round(float(x), 1) for x in r["pos"])
                        slot = self.food.setdefault(key, {"n": 0, "lt": 0.0})
                        slot["n"] += 1
                        slot["lt"] = max(slot["lt"], lt)
                    elif ev == "fish_mode" and r.get("to") == "rest" and r.get("pos") is not None:
                        key = tuple(round(float(x), 1) for x in r["pos"])
                        self.rests[key] = self.rests.get(key, 0) + 1
                    elif ev == "choice" and r.get("chose") is not None:
                        # a choice it made: count what it picked
                        slot = self.choice_stats.setdefault(
                            r["chose"], {"n": 0, "paid": 0})
                        slot["n"] += 1
                    elif ev == "choice_outcome" and r.get("chose") == "hunt":
                        # whether a hunt it chose paid off (it ate)
                        if r.get("paid"):
                            self.choice_stats["hunt"]["paid"] += 1
        except FileNotFoundError:
            pass   # first run: no life yet, the fish starts fresh

    def record(self, lt, t, event, **kw):
        # append one memory, now, and flush it — so a crash does not wipe it.
        rec = {"lt": round(float(lt), 3), "t": round(float(t), 3), "event": event, **kw}
        if self._fh is not None:
            self._fh.write(json.dumps(rec, separators=(",", ":")) + "\n")
            self._fh.flush()
        self.count += 1
        if event == "morsel_spawn" and kw.get("pos") is not None:
            key = tuple(round(float(x), 1) for x in kw["pos"])
            slot = self.food.setdefault(key, {"n": 0, "lt": 0.0})
            slot["n"] += 1
            slot["lt"] = max(slot["lt"], lt)
        elif event == "fish_mode" and kw.get("to") == "rest" and kw.get("pos") is not None:
            key = tuple(round(float(x), 1) for x in kw["pos"])
            self.rests[key] = self.rests.get(key, 0) + 1
        elif event == "choice" and kw.get("chose") is not None:
            slot = self.choice_stats.setdefault(kw["chose"], {"n": 0, "paid": 0})
            slot["n"] += 1
        elif event == "choice_outcome" and kw.get("chose") == "hunt" and kw.get("paid"):
            self.choice_stats["hunt"]["paid"] += 1

    def age_now(self, sim_time):
        # how long the fish has lived in total: before this run + this run
        return self.base + sim_time

    def checkpoint(self, sim_time):
        # save the age now, so a crash does not lose it: the age is only as
        # fresh as the last memory, and memories can be minutes apart. This is
        # bookkeeping, not a memory, so it does not add to the count.
        if self._fh is None:
            return
        lt = round(float(self.base + sim_time), 3)
        self._fh.write(json.dumps({"lt": lt, "t": round(float(sim_time), 3),
                                   "event": "checkpoint"}, separators=(",", ":")) + "\n")
        self._fh.flush()

    def food_spot(self):
        # the place food appeared most recently — where the fish checks first
        if not self.food:
            return None
        key = max(self.food, key=lambda k: self.food[k]["lt"])
        return np.array(key, float)

    def favorite_rest(self):
        # the place it has rested at most
        if not self.rests:
            return None
        key = max(self.rests, key=lambda k: self.rests[k])
        return np.array(key, float)

    def hunt_success_rate(self):
        # how often a hunt it chose paid off (it ate). None if it has never
        # chosen to hunt yet — then the past says nothing, and the choice
        # rests on vision and memory alone.
        n = self.choice_stats["hunt"]["n"]
        if n == 0:
            return None
        return self.choice_stats["hunt"]["paid"] / n

    def close(self):
        if self._fh is not None:
            self._fh.flush()
            self._fh.close()
            self._fh = None


class Room:
    """The live room, in ARC-Room shape: entities with id, name, position,
    rotation, scale, tags, bounds and visible, plus a receipt log. Exported
    as AI-readable JSON, like ARC-Room's scene export."""

    def __init__(self, life=None):
        self.units = "meters"
        self.grid_size = 1
        self.bounds = [4.4, 1.9, 2.3]          # extents of the swim volume
        self.objects = {}
        self.receipts = []
        self.life = life
        self._register_static()

    def _entity(self, eid, name, pos, rot, tags, half, visible=True):
        pos = [float(x) for x in pos]
        half = [float(x) for x in half]
        return {"id": eid, "name": name, "position": pos,
                "rotation": [float(x) for x in rot], "scale": [1.0, 1.0, 1.0],
                "tags": list(tags), "visible": bool(visible), "locked": False,
                "bounds": {"min": [round(p - h, 3) for p, h in zip(pos, half)],
                           "max": [round(p + h, 3) for p, h in zip(pos, half)]}}

    def _register_static(self):
        self.objects["anemone_001"] = self._entity(
            "anemone_001", "anemone", LAYOUT_WEED, [0.0, 0.0, 0.0],
            ["anemone", "entity", "reef", "live"], [1.2, 1.0, 0.9])
        for i, (cx, cz, rx, ry, rz, seed) in enumerate(ROCKS):
            self.objects[f"rock_{i + 1:03d}"] = self._entity(
                f"rock_{i + 1:03d}", "rock", [cx, FLOOR, cz], [0.0, 0.0, 0.0],
                ["rock", "static"], [rx, ry, rz])
        for i, (x, y, z, size, tone, seed) in enumerate(CORALS):
            self.objects[f"coral_{i + 1:03d}"] = self._entity(
                f"coral_{i + 1:03d}", "coral", [x, y, z], [0.0, 0.0, 0.0],
                ["coral", "static"], [size * 0.5, size * 0.5, 0.1])
        self.objects["clownfish_001"] = self._entity(
            "clownfish_001", "clownfish", [1.05, 0.30, 0.20], [0.0, 0.0, 0.0],
            ["fish", "entity", "swim", "live"], [0.65, 0.30, 0.25])
        self.objects["morsel_001"] = self._entity(
            "morsel_001", "morsel", [0.0, 0.0, 0.0], [0.0, 0.0, 0.0],
            ["prey", "entity"], [0.05, 0.05, 0.05], visible=False)

    def receipt(self, t, event, **kw):
        self.receipts.append({"t": round(float(t), 3), "event": event, **kw})
        del self.receipts[:-100]
        # the memory: the same receipt, kept forever in the life file, with
        # an absolute life time (lt) so it survives restarts
        if self.life is not None:
            self.life.record(self.life.base + t, t, event, **kw)

    def update(self, sim):
        f = sim.fish
        fish = self.objects["clownfish_001"]
        fish["position"] = [round(float(x), 3) for x in f.p]
        fish["rotation"] = [round(float(-f.th), 3), round(float(np.pi - f.a), 3), 0.0]
        half = [0.65, 0.30, 0.25]
        fish["bounds"] = {"min": [round(p - h, 3) for p, h in zip(f.p, half)],
                          "max": [round(p + h, 3) for p, h in zip(f.p, half)]}
        fish["tags"] = ["fish", "entity", "swim", "live", f.mode]
        morsel = self.objects["morsel_001"]
        if sim.morsel is not None:
            morsel["visible"] = True
            morsel["position"] = [round(float(x), 3) for x in sim.morsel["pos"]]
            morsel["bounds"] = {"min": [round(x - 0.05, 3) for x in sim.morsel["pos"]],
                                "max": [round(x + 0.05, 3) for x in sim.morsel["pos"]]}

        else:
            morsel["visible"] = False

    def export(self):
        return {"app": "ASCII Clownfish Live", "version": "1.3.0",
                "room": {"units": self.units, "gridSize": self.grid_size,
                         "bounds": self.bounds},
                "objects": list(self.objects.values()),
                "receipts": list(self.receipts)}


class LiveSim:
    """The live world: a free fish, a live anemone, a lazy camera, a morsel
    that comes and goes, and the room that holds them all. Stepped in real
    time, one 1/60 s step at a time. Nothing is precomputed, nothing loops."""

    def __init__(self, seed=None, life_path=None):
        self.rng = np.random.default_rng(seed)
        self.time = 0.0
        # the fish's life: its memory. A path means it is kept in a file and
        # survives restarts; None means it lives only in memory (for tests).
        self.life = FishLife(life_path)
        self.fish = LiveFish(self.rng)
        self.anemone = Anemone(LAYOUT_WEED)
        self.camera = LiveCamera(self.fish)
        self.room = Room(life=self.life)
        self.morsel = None
        self.morsel_eaten = None
        self.next_morsel_at = 8.0 + self.rng.uniform(0, 10.0)
        self._last_checkpoint = 0.0
        # v1.3.0 — what the fish chose (its choices, counted here for verify;
        # the memories themselves live in the life file)
        self.choices = {"sightings": 0, "hunt": 0, "ignore": 0, "rest": 0,
                        "pass": 0, "give_up": 0, "hunt_paid": 0,
                        "wander": 0, "food_spot": 0, "anemone": 0,
                        "leave_rest": 0}
        # let the arms settle into the surge before the first frame
        place, yaw, roll = self.fish.pose()
        for _ in range(WARM):
            self.anemone.step(place, yaw, roll, self.fish.prev_p, self.time)
        self.room.update(self)

    def _update_morsel(self, dt):
        if self.morsel is None:
            self.next_morsel_at -= dt
            if self.next_morsel_at <= 0:
                pos = np.array([self.rng.uniform(-1.5, 1.5), self.rng.uniform(-0.6, 0.2),
                                self.rng.uniform(-1.1, 0.3)])
                self.morsel = {"pos": pos, "from": pos.copy(), "age": 0.0}
                self.room.receipt(self.time, "morsel_spawn",
                                  pos=[round(float(x), 2) for x in pos])
        else:
            m = self.morsel
            m["age"] += dt
            m["pos"] = m["from"] + PREY_DRIFT * m["age"] + np.array(
                [0.035 * np.sin(2.3 * m["age"]), 0.0, 0.02 * np.sin(1.7 * m["age"] + 1.0)])
            mouth = self.fish.p + MOUTH * np.array(
                [np.cos(self.fish.a) * np.cos(self.fish.th), np.sin(self.fish.th),
                 np.sin(self.fish.a) * np.cos(self.fish.th)])
            if np.linalg.norm(m["pos"] - mouth) < PREY_BITE:
                self.morsel_eaten = {"pos": m["pos"].copy(), "t": self.time}
                self.morsel = None
                self.next_morsel_at = self.rng.uniform(PREY_MIN_GAP, PREY_MAX_GAP)
                self.room.receipt(self.time, "morsel_eaten",
                                  pos=[round(float(x), 2) for x in m["pos"]])
                # the choice paid off: it chose to hunt, and it ate.
                if self.fish.mode == "hunt":
                    self.choices["hunt_paid"] += 1
                    self.room.receipt(self.time, "choice_outcome",
                                      chose="hunt", paid=True)
            elif m["age"] > PREY_LIFE:
                was_hunting = self.fish.mode == "hunt"
                self.morsel = None
                self.next_morsel_at = self.rng.uniform(PREY_MIN_GAP, PREY_MAX_GAP)
                self.room.receipt(self.time, "morsel_faded")
                # it chose to hunt and the morsel faded uneaten: it did not pay.
                if was_hunting:
                    self.room.receipt(self.time, "choice_outcome",
                                      chose="hunt", paid=False)
        if self.morsel_eaten is not None and self.time - self.morsel_eaten["t"] > 0.7:
            self.morsel_eaten = None

    def step(self, dt=STEP):
        self.fish.step(dt, self)
        self._update_morsel(dt)
        place, yaw, roll = self.fish.pose()
        self.anemone.step(place, yaw, roll, self.fish.prev_p, self.time)
        self.camera.step(dt, self.fish)
        self.room.update(self)
        self.time += dt
        # save the age every minute, so a crash loses at most a minute of life
        if self.time - self._last_checkpoint >= 60.0:
            self.life.checkpoint(self.time)
            self._last_checkpoint = self.time

    def close(self):
        # save the age now, then close the life file
        self.life.checkpoint(self.time)
        self.life.close()

    def advance_to(self, t):
        while self.time < t - 1e-9:
            self.step()

    def section(self):
        # which part of the program matters most right now, for the code panel
        f = self.fish
        among = (abs(f.p[0] - 0.05) < 1.3) and (f.p[1] < 0.12) and (f.p[2] > -1.35)
        if among:
            return 3
        if f.e > 0.62:
            return 1
        if abs(f.spin) > 0.7:
            return 0
        return 2

    def state(self):
        # same keys the original's precomputed track returned, so fish(),
        # grid(), frame() and panel() work unchanged — but every value is live
        f, c, m = self.fish, self.camera, self.morsel
        fav = self.life.favorite_rest() if self.life is not None else None
        return {"place": f.p.copy(), "a": f.a, "th": f.th, "v": f.v,
                "speed": f.speed(), "e": f.e, "phi": f.phi, "hz": f.hz,
                "spin": f.spin, "slowing": f.slowing,
                "cam_x": c.x, "cam_y": c.y, "cam_z": c.z,
                "lead": c.lead, "zoom": c.zoom,
                "section": self.section(),
                "prey": m["pos"].copy() if m is not None else f.p.copy(),
                "food": m["age"] if m is not None else -1.0,
                "mark": f.mode_code,
                # the memory, for the HUD: how many memories, how old the fish
                # is in total, and where its favourite rest spot is
                "memories": self.life.count if self.life is not None else 0,
                "age": self.life.age_now(self.time) if self.life is not None else self.time,
                "fav_rest": fav,
                # the vision, for the HUD: what the fish is looking at, and
                # the rune's finite identity for this view (the 7 cogs)
                **self._vision(),
                # the choice, for the HUD: the last thing it chose, and why
                "choice": f.choice, "choice_why": f.choice_why,}

    def _vision(self):
        # what the fish sees right now, through the Vision Rune's formula.
        # Cheap (entity centers only, no image), so it runs every frame.
        # If the vision module is missing, the fish just does not report it.
        try:
            import fish_vision as fv
            feats = fv.sector_analysis(self)
            d = feats["target_dist"]
            return {"sees": feats["target"],
                    "sees_dist": (round(float(d), 2) if d is not None else None),
                    "cogs": "".join(map(str, feats["cogs"])),
                    "vision_token": feats["token"]}
        except Exception:
            return {"sees": "-", "sees_dist": None, "cogs": "-------",
                    "vision_token": ""}


def verify(seconds=70, seed=None, outdir="verify", life_path=None):
    """Headless proof that the fish moves freely: run the sim, sample where
    the fish is every half second, render frames at several times, and check
    that where it is never repeats on a 22-second cycle."""
    global SIM
    SIM = LiveSim(seed=seed, life_path=life_path)
    os.makedirs(outdir, exist_ok=True)
    frame_times = [0.0, 10.0, 22.0, 30.0, 44.0, 60.0]
    positions = []
    next_sample = 0.0
    n_steps = int(round(seconds / STEP))
    t0 = time.monotonic()
    for i in range(n_steps + 1):
        t = i * STEP
        if t >= next_sample - 1e-9:
            f = SIM.fish
            positions.append({"t": round(t, 2), "x": round(float(f.p[0]), 3),
                              "y": round(float(f.p[1]), 3), "z": round(float(f.p[2]), 3),
                              "heading": round(float(f.a), 3), "pitch": round(float(f.th), 3),
                              "speed": round(float(abs(f.v)), 3), "effort": round(float(f.e), 3),
                              "mode": f.mode})
            next_sample += 0.5
        if any(abs(t - ft) < STEP / 2 for ft in frame_times):
            frame(t).save(os.path.join(outdir, f"frame_{t:.0f}.png"))
            with open(os.path.join(outdir, f"room_{t:.0f}.json"), "w") as fh:
                json.dump(SIM.room.export(), fh, indent=1)
            # the vision: what the fish sees from its own eyes at this time,
            # bound to the Vision Rune's identity (token + image hash)
            try:
                import fish_vision as fv
                eye = fv.render_eye_view(SIM)
                rec = fv.save_view(SIM, eye,
                                   os.path.join(outdir, f"eye_{t:.0f}.png"),
                                   os.path.join(outdir, f"vision_{t:.0f}.json"))
                print(f"  eye t={t:.0f}: sees {rec['looks_at']['target']} "
                      f"{rec['looks_at']['distance']} | {rec['token']} | "
                      f"decode {rec['decode_check']}")
            except Exception as e:
                print(f"  eye t={t:.0f}: vision failed ({e})")
        if i < n_steps:
            SIM.step()
    with open(os.path.join(outdir, "positions.json"), "w") as fh:
        json.dump(positions, fh, indent=1)
    # --- the checks
    by_t = {p["t"]: p for p in positions}
    repeat = []
    for t in (0.0, 5.0, 10.0, 15.0, 20.0, 30.0):
        a, b = by_t[t], by_t[t + 22.0]
        d = float(np.linalg.norm([b[k] - a[k] for k in ("x", "y", "z")]))
        repeat.append({"t": t, "t_plus_22": t + 22.0, "distance": round(d, 3)})
    headings = [by_t[t]["heading"] for t in (0.0, 10.0, 30.0, 60.0)]
    def ang_diff(x, y):
        return abs((x - y + np.pi) % TAU - np.pi)
    heading_spread = max(ang_diff(headings[i], headings[j])
                         for i in range(len(headings)) for j in range(i + 1, len(headings)))
    xs = [p["x"] for p in positions]
    ys = [p["y"] for p in positions]
    zs = [p["z"] for p in positions]
    anemone_d = [float(np.linalg.norm([p["x"] - 0.16, p["y"] - 0.05, p["z"] - 0.27]))
                 for p in positions]
    modes = {}
    for p in positions:
        modes[p["mode"]] = modes.get(p["mode"], 0) + 1
    receipts = SIM.room.receipts
    report = {
        "seconds": seconds, "seed": seed, "steps": n_steps,
        "wall_seconds": round(time.monotonic() - t0, 1),
        "samples": len(positions),
        "repeat_22s": repeat,
        "repeat_min_distance": min(r["distance"] for r in repeat),
        "headings_at_0_10_30_60": [round(h, 3) for h in headings],
        "heading_max_spread_rad": round(float(heading_spread), 3),
        "bounds": {"x": [round(min(xs), 3), round(max(xs), 3)],
                   "y": [round(min(ys), 3), round(max(ys), 3)],
                   "z": [round(min(zs), 3), round(max(zs), 3)]},
        "min_distance_to_anemone_rest": round(min(anemone_d), 3),
        "mode_samples": modes,
        "morsel_spawns": sum(1 for r in receipts if r["event"] == "morsel_spawn"),
        "morsel_eaten": sum(1 for r in receipts if r["event"] == "morsel_eaten"),
        "morsel_faded": sum(1 for r in receipts if r["event"] == "morsel_faded"),
        # v1.3.0 — what the fish chose. A fish that hunts every time it
        # sees food is not choosing, it is still forced; a fish that never
        # hunts is not choosing either. A real mix is the proof.
        "choices": dict(SIM.choices),
        "choice_mix_hunt_share": (
            round(SIM.choices["hunt"] / max(SIM.choices["hunt"] + SIM.choices["ignore"], 1), 2)
            if SIM.choices["sightings"] else None),
        "hunt_success_rate": (
            SIM.life.hunt_success_rate() if SIM.life is not None else None),
        "free": bool(min(r["distance"] for r in repeat) > 0.5 and heading_spread > 0.5),
    }
    with open(os.path.join(outdir, "report.json"), "w") as fh:
        json.dump(report, fh, indent=1)
    print(json.dumps(report, indent=1))
    return report


def _depth_options(p):
    # the depth effect's knobs, on the command line: the shadow blur (how
    # much far things soften) and the darkness (how much light they lose).
    # Both default to the released look; the blur is the toggle Gary asked
    # for, the darkness rides along for free on the same pattern.
    p.add_argument("--depth-blur", type=float, default=None,
                   help="Shadow blur strength 0.0-1.0 (default 1.0, full blur; 0 turns the blur off, far things stay sharp)")
    p.add_argument("--no-depth-blur", action="store_true",
                   help="Shorthand for --depth-blur 0: far things stay sharp")
    p.add_argument("--depth-dark", type=float, default=None,
                   help="Depth darkness 0.0-1.0 (default 0.30; 0 turns the darkening off)")


def main():
    parser = argparse.ArgumentParser(description="The ASCII clownfish, live: a free fish in a live room.")
    sub = parser.add_subparsers(dest="cmd", required=True)
    live = sub.add_parser("live", help="Run the live simulation fullscreen in an ANSI terminal")
    live.add_argument("--seed", type=int, default=None, help="Random seed (omit for a different swim every run)")
    live.add_argument("--hours", type=float, default=24.0, help="How long to run (default 24h; Ctrl+C stops it)")
    live.add_argument("--life", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), LIFE_FILENAME),
                      help="Where the fish's life is kept (default: fish-life.jsonl next to this file)")
    _depth_options(live)
    png = sub.add_parser("png", help="Render one frame after running the live sim to a time")
    png.add_argument("time", type=float, help="Sim seconds to run before rendering")
    png.add_argument("output")
    png.add_argument("--seed", type=int, default=None)
    png.add_argument("--no-code", action="store_true", help="Hide the code panel")
    _depth_options(png)
    ver = sub.add_parser("verify", help="Headless check that the fish moves freely")
    ver.add_argument("--seconds", type=float, default=70)
    ver.add_argument("--seed", type=int, default=None)
    ver.add_argument("--out", default="verify")
    ver.add_argument("--life", default=None, help="Life file to use (default: none, the memory lives only in memory)")
    _depth_options(ver)
    vis = sub.add_parser("vision", help="Render what the fish sees from its own eyes at a time")
    vis.add_argument("time", type=float, help="Sim seconds to run before rendering the eye view")
    vis.add_argument("output", help="PNG file for the eye view (a .json rune record is saved next to it)")
    vis.add_argument("--seed", type=int, default=None)
    vis.add_argument("--width", type=int, default=480)
    vis.add_argument("--height", type=int, default=360)
    args = parser.parse_args()
    # the depth knobs from the command line (the vision subcommand has no
    # depth options, so getattr with a default keeps it working unchanged).
    global DEPTH_BLUR, DEPTH_DARK
    blur = getattr(args, "depth_blur", None)
    if getattr(args, "no_depth_blur", False):
        blur = 0.0
    if blur is not None:
        if not 0.0 <= blur <= 1.0:
            parser.error("--depth-blur must be between 0.0 and 1.0")
        DEPTH_BLUR = blur
    dark = getattr(args, "depth_dark", None)
    if dark is not None:
        if not 0.0 <= dark <= 1.0:
            parser.error("--depth-dark must be between 0.0 and 1.0")
        DEPTH_DARK = dark
    global SIM
    if args.cmd == "live":
        SIM = LiveSim(seed=args.seed, life_path=args.life)
        from terminal_player import play_terminal

        try:
            play_terminal(lambda t: grid(t, ROWS_CODE), fps=FPS, duration=args.hours * 3600)
        finally:
            SIM.close()
    elif args.cmd == "png":
        SIM = LiveSim(seed=args.seed)
        frame(args.time, code=not args.no_code).save(args.output)
    elif args.cmd == "vision":
        import fish_vision as fv
        SIM = LiveSim(seed=args.seed)
        SIM.advance_to(args.time)
        eye = fv.render_eye_view(SIM, W=args.width, H=args.height)
        out_json = os.path.splitext(args.output)[0] + ".json"
        rec = fv.save_view(SIM, eye, args.output, out_json)
        print(f"eye view at t={args.time}: sees {rec['looks_at']['target']} "
              f"{rec['looks_at']['distance']} | {rec['token']}")
        print(f"image {args.output} sha256 {rec['image_sha256'][:16]}... "
              f"decode {rec['decode_check']}")
        print(f"rune record: {out_json}")
    else:
        verify(args.seconds, seed=args.seed, outdir=args.out, life_path=args.life)


if __name__ == "__main__":
    main()
