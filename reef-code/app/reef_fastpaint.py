"""Compiled native glyph-paint hot path for the reef glass window.

install(lc) monkeypatches lc.draw_arms, lc.stroke, lc.line_glyph and
lc.swimmer (same-instant state cache: grid/fish/panel each ask for
the swimmer at the same t, and state() recomputes vision every time)
with exact-equivalent implementations backed by native/reef_paint.c
(ctypes).  The engine files are never edited; the patch lives entirely
on the module object handed in, and uninstall(lc) puts the originals
back.

Exactness strategy: every step whose floating point must match NumPy
bit-for-bit stays in NumPy, using the original expressions -- the arm
resample to 90 points, the caller's project(), the far-first argsort,
the sin() broken-rim table, tipness/ease.  The C code does the heavy
per-cell work (arm disc scan, stroke raster, line_glyph) in double
precision, same operation order, built with -ffp-contract=off.
Verified: patched grid chars are identical to the original and ink
matches to float noise (see the build report); in practice ink is
bit-identical too.

Fallback is clean and total: if the .so is missing or for the wrong
machine, install() tries one build via native/build_native.sh (so a
copied folder self-builds on the Mac mini), and if that fails it
leaves lc untouched and returns {"installed": False, ...}.  Per call,
any input the native path does not recognise (odd dtype/shape,
non-finite values, ...) is handed to the original function unchanged.

Cadence: templates and the broken-rim table are cached; the C side
keeps grow-only thread-local scratch, so a warm frame allocates only
the small resample/project arrays the original also allocated (far
fewer).  Nothing here assumes a frame rate.

Env knobs (for testing): REEF_FASTPAINT_LIB=path overrides the .so
location, REEF_FASTPAINT_NO_BUILD=1 forbids the auto-build,
REEF_FASTPAINT_STRICT=1 raises instead of per-call fallback.
"""
import ctypes
import math
import time
import os
import subprocess

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
NATIVE_DIR = os.path.join(HERE, "native")
DEFAULT_LIB = os.path.join(NATIVE_DIR, "reef_paint.so")
BUILD_SCRIPT = os.path.join(NATIVE_DIR, "build_native.sh")

# glyph_id of the four line glyphs, in line_glyph's select order
_GLYPH_IDS = tuple(ord(c) - 32 for c in ("|", "-", "/", "\\"))
_K = 90  # draw_arms resamples every arm to this many points

_templates = {}   # (nodes, thick_len) -> resample/tipness template
_broken = {}      # narms -> (narms, _K) uint8 broken-rim table


def _template(nodes, thick_len):
    key = (nodes, thick_len)
    tpl = _templates.get(key)
    if tpl is None:
        fine = np.linspace(0, nodes - 1, _K)
        lo = np.clip(fine.astype(int), 0, nodes - 2)
        w = fine - lo
        u = fine / fine[-1]
        x = np.clip((u - 0.30) / 0.62, 0.0, 1.0)   # ease(), as in lc
        tip = (3 - 2 * x) * x * x
        tpl = {
            "fine": fine, "lo": lo,
            "w3": w[None, :, None], "omw3": (1 - w)[None, :, None],
            "w1": w[None, :], "omw1": (1 - w)[None, :],
            "tip": np.ascontiguousarray(tip),
            "tip2": np.ascontiguousarray(tip ** 2),
            "thick_x": np.arange(thick_len),
        }
        _templates[key] = tpl
    return tpl


def _broken_table(narms):
    tab = _broken.get(narms)
    if tab is None:
        jj = np.arange(_K)[None, :]
        ii = np.arange(narms)[:, None]
        tab = np.ascontiguousarray(
            (np.sin(jj * 0.9 + ii * 2.1) > -0.86).astype(np.uint8))
        _broken[narms] = tab
    return tab


def _load_lib(path):
    lib = ctypes.CDLL(path)
    if lib.reef_paint_version() != 1:
        raise OSError("reef_paint version mismatch")
    vp, lg, db = ctypes.c_void_p, ctypes.c_long, ctypes.c_double
    lib.reef_paint_version.restype = ctypes.c_int
    lib.reef_line_glyph.argtypes = [vp, vp, vp, lg, db, db,
                                    lg, lg, lg, lg]
    lib.reef_line_glyph.restype = ctypes.c_int
    lib.reef_stroke.argtypes = [vp, vp, vp, vp, lg, lg, db, db,
                                vp, lg, vp, lg, lg, db,
                                lg, lg, lg, lg]
    lib.reef_stroke.restype = ctypes.c_int
    lib.reef_draw_arms.argtypes = [vp, vp, vp, vp, lg, lg, db, db,
                                   vp, vp, vp, vp, vp, vp, vp, vp, vp,
                                   vp, vp, vp, lg, vp, vp, vp,
                                   lg, lg, lg, lg, lg, lg]
    lib.reef_draw_arms.restype = ctypes.c_int
    # v2 whole-grid stages (60 fps).  An older .so without them still
    # loads; install() then patches only the v1 primitives.
    try:
        if lib.reef_paint_version2() != 2:
            raise OSError("reef_paint v2 mismatch")
    except AttributeError:
        lib._reef_v2 = False
        return lib
    lib._reef_v2 = True
    sigs = {
        "reef_water": [vp, vp, vp, lg, lg, db, db, db, vp, lg, vp, lg,
                       vp, vp, lg, lg, lg],
        "reef_sand": [vp, vp, vp, lg, lg, vp, db, db, lg, db, db, db,
                      vp, lg, lg],
        "reef_coral": [vp, vp, vp, vp, lg, lg, db, db, vp, lg, vp, lg,
                       db, db, db, vp, db, db, db, db, db, lg, lg, lg,
                       lg, lg, lg, lg],
        "reef_scatter_fish": [vp, vp, vp, vp, vp, lg, lg, vp, vp, vp,
                              vp, vp, vp, vp, vp, vp, lg, vp, lg,
                              lg, lg, lg, vp, vp, vp, vp, vp, vp, lg,
                              lg, lg, lg, lg],
        "reef_outline": [vp, vp, vp, lg, lg, vp, lg, lg,
                         lg, lg, lg, lg, lg],
        "reef_draw_arms2": [vp, vp, vp, vp, lg, lg, vp, vp, lg, lg, vp,
                            lg, vp, vp, vp, vp, vp, vp, lg, vp, vp, vp,
                            lg, lg, lg, lg],
        "reef_motes": [vp, vp, vp, vp, lg, lg, vp, db, db, vp, lg, vp,
                       vp, vp, vp, lg, db, db, vp, lg, lg, lg, lg],
        "reef_shafts": [vp, vp, vp, lg, lg, db, db, db, db, db, db, db,
                        db, db, db, vp, lg, vp, lg],
        "reef_depth": [vp, vp, vp, lg, lg, db, db, db, db, vp],
        "reef_minnows": [vp, vp, vp, lg, lg, vp, vp, lg, vp, vp, vp, vp,
                         db, db, db, db, lg, lg, lg, lg],
    }
    for name, args in sigs.items():
        fn = getattr(lib, name)
        fn.argtypes = args
        fn.restype = ctypes.c_int
    # v3 60 fps sim/paint helpers (optional; older .so still loads)
    lib._reef_v3 = hasattr(lib, "reef_steer_acc")
    if lib._reef_v3:
        lib.reef_steer_acc.argtypes = [vp, vp, lg, lg, vp, vp]
        lib.reef_steer_acc.restype = ctypes.c_int
        lib.reef_steer_integrate.argtypes = [vp, vp, vp, vp, vp, vp, vp, vp]
        lib.reef_steer_integrate.restype = ctypes.c_double
        lib.reef_vision_bearings.argtypes = [vp, vp, lg, vp]
        lib.reef_vision_bearings.restype = ctypes.c_int
        lib.reef_arms_geom.argtypes = [vp, vp, vp, lg, lg, db, vp, vp,
                                       vp, vp, vp]
        lib.reef_arms_geom.restype = ctypes.c_int
        lib.reef_coral2.argtypes = [vp, vp, vp, vp, lg, lg, db, db,
                                    vp, lg, vp, vp, lg, vp,
                                    db, db, db, vp, db, db, db, db, db,
                                    lg, lg, lg, lg, lg, lg, lg]
        lib.reef_coral2.restype = ctypes.c_int
    if hasattr(lib, "reef_anemone_step"):
        lib.reef_anemone_step.argtypes = (
            [vp] * 16 + [lg, lg, lg, vp, db, db, vp, db, vp, vp])
        lib.reef_anemone_step.restype = ctypes.c_int
        lib._reef_anemone = True
    else:
        lib._reef_anemone = False
    return lib


_ptr_cache = {}


def _ptr(arr):
    # int address; the c_void_p argtypes convert it.  Cached by
    # identity (the cache holds a reference, so ids cannot be
    # reused under it): arr.ctypes.data costs ~2 us a call and the
    # sim wrappers ask for ~100 pointers a step.
    hit = _ptr_cache.get(id(arr))
    if hit is not None and hit[0] is arr:
        return hit[1]
    ptr = arr.ctypes.data
    if len(_ptr_cache) > 512:
        _ptr_cache.clear()
    _ptr_cache[id(arr)] = (arr, ptr)
    return ptr


def _grid_ok(chars, ink, cols, extra=()):
    """The shapes/dtypes the engine actually paints into."""
    if not isinstance(chars, np.ndarray) or chars.dtype != np.int64:
        return False
    if chars.ndim != 2 or chars.shape[1] != cols:
        return False
    if not (chars.flags.c_contiguous and chars.flags.writeable):
        return False
    rows = chars.shape[0]
    if not isinstance(ink, np.ndarray) or ink.dtype != np.float64:
        return False
    if ink.shape != (rows, cols, 3):
        return False
    if not (ink.flags.c_contiguous and ink.flags.writeable):
        return False
    for arr in extra:
        if arr is None:
            continue
        if not isinstance(arr, np.ndarray) or arr.dtype != np.float64:
            return False
        if arr.shape != (rows, cols):
            return False
        if not (arr.flags.c_contiguous and arr.flags.writeable):
            return False
    return True


def _make_wrappers(lc, lib, originals, strict):
    orig_draw_arms, orig_stroke, orig_line_glyph = originals

    def draw_arms(chars, ink, zbuf, arms, project, dmap=None):
        try:
            line, thick, depth, glow = arms
            cols = int(lc.COLS)
            if not _grid_ok(chars, ink, cols, (zbuf, dmap)):
                raise ValueError("grid buffers")
            if not (isinstance(line, np.ndarray)
                    and isinstance(thick, np.ndarray)
                    and isinstance(depth, np.ndarray)
                    and isinstance(glow, np.ndarray)):
                raise ValueError("arm arrays")
            if line.ndim != 3 or line.shape[2] != 3:
                raise ValueError("line shape")
            narms, nodes = line.shape[0], line.shape[1]
            if narms < 1 or nodes < 2 or thick.ndim != 1 or len(thick) < 1:
                raise ValueError("arm sizes")
            if depth.shape != (narms,) or glow.shape != (narms, nodes):
                raise ValueError("depth/glow shape")
            if line.dtype != np.float64 or glow.dtype != np.float64:
                raise ValueError("arm dtypes")
            tpl = _template(nodes, len(thick))
            lo = tpl["lo"]
            # the original resample, expression for expression
            line2 = line[:, lo] * tpl["omw3"] + line[:, lo + 1] * tpl["w3"]
            glow2 = glow[:, lo] * tpl["omw1"] + glow[:, lo + 1] * tpl["w1"]
            thick2 = np.interp(tpl["fine"], tpl["thick_x"], thick)
            sx, sy, shrink = project(line2.reshape(-1, 3))
            for a in (sx, sy, shrink):
                if not (isinstance(a, np.ndarray)
                        and a.dtype == np.float64
                        and a.shape == (narms * _K,)
                        and a.flags.c_contiguous):
                    raise ValueError("project output")
            depth_c = np.ascontiguousarray(depth, dtype=np.float64)
            thick_c = np.ascontiguousarray(thick2, dtype=np.float64)
            if not (np.isfinite(sx).all() and np.isfinite(sy).all()
                    and np.isfinite(shrink).all()
                    and np.isfinite(glow2).all()
                    and np.isfinite(depth_c).all()
                    and np.isfinite(thick_c).all()
                    and np.isfinite(line2[:, :, 2]).all()):
                raise ValueError("non-finite")
            if not (np.all(thick_c > 0) and np.all(shrink > 0)):
                raise ValueError("non-positive radius")
            order = np.argsort(-line2[:, :, 2].mean(1))
            stem = np.ascontiguousarray(lc.STEM, dtype=np.float64)
            tip_col = np.ascontiguousarray(lc.TIP, dtype=np.float64)
            glow_ink = np.ascontiguousarray(lc.GLOW_INK, dtype=np.float64)
            fill_g = np.ascontiguousarray(lc.FILL_G, dtype=np.int64)
            if stem.shape != (3,) or tip_col.shape != (3,) \
                    or glow_ink.shape != (3,) or fill_g.ndim != 1 \
                    or len(fill_g) < 1:
                raise ValueError("paint constants")
            # locals, not temporaries: a _ptr() of a temporary array
            # would dangle.  (glow2 in particular can come out
            # non-contiguous from the broadcast resample.)
            line2_c = np.ascontiguousarray(line2)
            glow2_c = np.ascontiguousarray(glow2)
            order_c = np.ascontiguousarray(order, dtype=np.int64)
            rc = lib.reef_draw_arms(
                _ptr(chars), _ptr(ink), _ptr(zbuf),
                _ptr(dmap) if dmap is not None else None,
                chars.shape[0], cols, float(lc.CW), float(lc.CH),
                _ptr(line2_c), _ptr(glow2_c),
                _ptr(sx), _ptr(sy), _ptr(shrink), _ptr(thick_c),
                _ptr(depth_c), _ptr(tpl["tip"]), _ptr(tpl["tip2"]),
                _ptr(order_c),
                _ptr(_broken_table(narms)),
                _ptr(fill_g), len(fill_g),
                _ptr(stem), _ptr(tip_col), _ptr(glow_ink),
                narms, _K, *_GLYPH_IDS)
            if rc != 0:
                raise ValueError("native rc %d" % rc)
        except Exception:
            if strict:
                raise
            return orig_draw_arms(chars, ink, zbuf, arms, project,
                                  dmap=dmap)

    def stroke(chars, ink, own, pts, col, rows, glyph=None, z=0.0,
               dmap=None):
        try:
            cols = int(lc.COLS)
            if not _grid_ok(chars, ink, cols, (dmap,)):
                raise ValueError("grid buffers")
            if not (isinstance(own, np.ndarray)
                    and own.dtype == np.int64
                    and own.shape == chars.shape
                    and own.flags.c_contiguous
                    and own.flags.writeable):
                raise ValueError("own buffer")
            rows = int(rows)
            if rows < 0 or rows > chars.shape[0]:
                raise ValueError("rows")
            pts_a = np.asarray(pts, float)
            if pts_a.ndim != 2 or pts_a.shape[1] != 2:
                raise ValueError("pts shape")
            if len(pts_a) < 2:
                return None  # the original's zip() is empty: no-op
            col_a = np.asarray(col, float)
            if col_a.shape == (3,):
                col_c = np.ascontiguousarray(col_a)
            elif col_a.shape in ((), (1,)):
                col_c = np.full(3, float(col_a.ravel()[0]))
            else:
                raise ValueError("col shape")
            if glyph is None:
                fixed = -1
            elif isinstance(glyph, str) and len(glyph) == 1:
                fixed = ord(glyph) - 32
            else:
                raise ValueError("glyph")
            cw, ch = float(lc.CW), float(lc.CH)
            if len(pts_a) <= 64:
                # coral calls stroke() ~186x a frame with 2 points:
                # plain Python beats several tiny NumPy calls here
                px = py = None
                for x, y in pts_a.tolist():
                    if not (x == x and y == y
                            and abs(x) <= 1e9 and abs(y) <= 1e9):
                        raise ValueError("non-finite/range")
                    if px is not None and max(abs(x - px) / cw,
                                              abs(y - py) / ch) * 1.6 \
                            > 20_000_000:
                        # a segment the original would rasterise into
                        # a huge array stays with the original
                        raise ValueError("segment too long")
                    px, py = x, y
                for v in col_c.tolist():
                    if v != v or v in (float("inf"), float("-inf")):
                        raise ValueError("non-finite col")
            else:
                if not (np.isfinite(pts_a).all()
                        and np.isfinite(col_c).all()):
                    raise ValueError("non-finite")
                if np.abs(pts_a).max() > 1e9:
                    raise ValueError("pts range")
                span = np.max(np.abs(np.diff(pts_a, axis=0))
                              / np.array([cw, ch]))
                if span * 1.6 > 20_000_000:
                    raise ValueError("segment too long")
            pts_c = np.ascontiguousarray(pts_a)
            rc = lib.reef_stroke(
                _ptr(chars), _ptr(ink), _ptr(own),
                _ptr(dmap) if dmap is not None else None,
                rows, cols, cw, ch,
                _ptr(pts_c), len(pts_c),
                _ptr(col_c), fixed, int(lc.BACK), float(z),
                *_GLYPH_IDS)
            if rc != 0:
                raise ValueError("native rc %d" % rc)
        except Exception:
            if strict:
                raise
            return orig_stroke(chars, ink, own, pts, col, rows,
                               glyph=glyph, z=z, dmap=dmap)

    def line_glyph(dx, dy):
        try:
            cw, ch = float(lc.CW), float(lc.CH)
            if isinstance(dx, np.ndarray) or isinstance(dy, np.ndarray):
                dx_a = np.asarray(dx)
                dy_a = np.asarray(dy)
                if dx_a.shape != dy_a.shape:
                    raise ValueError("shape mismatch")
                if dx_a.dtype not in (np.float64, np.int64, np.int32):
                    raise ValueError("dtype")
                if dy_a.dtype not in (np.float64, np.int64, np.int32):
                    raise ValueError("dtype")
                dx_c = np.ascontiguousarray(dx_a, dtype=np.float64)
                dy_c = np.ascontiguousarray(dy_a, dtype=np.float64)
                out = np.empty(dx_c.shape, dtype=np.int64)
                if out.size:
                    rc = lib.reef_line_glyph(
                        _ptr(dx_c), _ptr(dy_c), _ptr(out), out.size,
                        cw, ch, *_GLYPH_IDS)
                    if rc != 0:
                        raise ValueError("native rc %d" % rc)
                return out
            # scalar: the original's np.select on scalars, in Python
            x, y = dx / cw, dy / ch
            if abs(y) > 2.0 * abs(x):
                gid = _GLYPH_IDS[0]
            elif abs(x) > 2.0 * abs(y):
                gid = _GLYPH_IDS[1]
            elif x * y < 0:
                gid = _GLYPH_IDS[2]
            else:
                gid = _GLYPH_IDS[3]
            return np.array(gid, dtype=np.int64)
        except Exception:
            if strict:
                raise
            return orig_line_glyph(dx, dy)

    return draw_arms, stroke, line_glyph

# ---------------------------------------------------------------------------
# v2 whole-grid native paint (60 fps): lc.grid + minnow draw in C.
# Templates (rock points, coral shapes, profile, colours) are cached
# once; per frame Python does only camera scalars, HUD strings and a
# handful of C calls.  Any surprise falls back to the original grid.
# ---------------------------------------------------------------------------

def _cam_bundle(lc, swing, tilt, centre, scale, mid_y):
    return np.array([swing, tilt, centre[0], centre[1], centre[2],
                     scale, mid_y, float(lc.W), float(lc.CAM_D),
                     float(lc.PIVOT[0]), float(lc.PIVOT[1]),
                     float(lc.PIVOT[2]), float(lc.CW), float(lc.CH),
                     math.cos(swing), math.sin(swing),
                     math.cos(tilt), math.sin(tilt)], dtype=np.float64)


def _view_scalar(lc, swing, tilt, pt):
    if swing == 0.0 and tilt == 0.0:
        return (float(pt[0]), float(pt[1]), float(pt[2]))
    x = pt[0] - lc.PIVOT[0]
    y = pt[1] - lc.PIVOT[1]
    z = pt[2] - lc.PIVOT[2]
    cs, ss = math.cos(swing), math.sin(swing)
    x1 = cs * x + ss * z
    z1 = -ss * x + cs * z
    ct, st_ = math.cos(tilt), math.sin(tilt)
    y2 = ct * y - st_ * z1
    z2 = st_ * y + ct * z1
    return (x1 + lc.PIVOT[0], y2 + lc.PIVOT[1], z2 + lc.PIVOT[2])


_rand_cache = {}


def _rand_ok(t, rows, cols):
    # outline mask: default_rng(int(t*3)) -- same bucket, same mask;
    # at 60 fps the bucket changes every 20 frames
    key = (int(t * 3), rows, cols)
    hit = _rand_cache.get("key") == key
    if hit:
        return _rand_cache["arr"]
    arr = np.ascontiguousarray(
        (np.random.default_rng(key[0]).random((rows, cols))
         > 0.12).astype(np.uint8))
    _rand_cache.clear()
    _rand_cache["key"] = key
    _rand_cache["arr"] = arr
    return arr


def _make_grid(lc, lib, orig_grid, strict):
    """Native lc.grid, or None if the engine geometry moved."""
    try:
        if len(lc.PROFILE_S) != 11 or len(lc.DOT) != 150 \
                or len(lc.MOTE) != 46 or lc.ARMS > 256:
            return None
        tpl = {
            "dot": np.ascontiguousarray(lc.DOT, dtype=np.float64),
            "mote": np.ascontiguousarray(lc.MOTE, dtype=np.float64),
            "dot_ink": np.ascontiguousarray(lc.rgb(64, 84, 112)),
            "mote_ink_water": np.ascontiguousarray(lc.rgb(70, 118, 160)),
            "sand_rgb": np.ascontiguousarray(lc.rgb(168, 140, 98)),
            "dust_rgb": np.ascontiguousarray(lc.rgb(46, 84, 108)),
            "mote_ink": np.ascontiguousarray(lc.MOTE_INK, dtype=np.float64),
            "colors": np.ascontiguousarray(np.concatenate([
                lc.ORANGE, lc.DEEP, lc.FACE, lc.WHITE, lc.DARK, lc.RIM,
                lc.LIGHT]).astype(np.float64)),
            "prof_s": np.ascontiguousarray(lc.PROFILE_S, dtype=np.float64),
            "prof_h": np.ascontiguousarray(lc.PROFILE_H, dtype=np.float64),
            "prof_slope": np.ascontiguousarray(
                np.gradient(lc.PROFILE_H, lc.PROFILE_S), dtype=np.float64),
            "consts": np.array([lc.TAIL_ROOT, lc.SWIM_HZ, lc.PECT_HZ],
                               dtype=np.float64),
            "ramp_g": np.ascontiguousarray(lc.RAMP_G, dtype=np.int64),
            "rock_g": np.ascontiguousarray(lc.ROCK_G, dtype=np.int64),
            "soft_g": np.ascontiguousarray(lc.SOFT_G, dtype=np.int64),
            "fill_g": np.ascontiguousarray(lc.FILL_G, dtype=np.int64),
            "stem": np.ascontiguousarray(lc.STEM, dtype=np.float64),
            "tip_col": np.ascontiguousarray(lc.TIP, dtype=np.float64),
            "glow_ink": np.ascontiguousarray(lc.GLOW_INK, dtype=np.float64),
            "beams": np.ascontiguousarray(lc.BEAMS, dtype=np.float64),
            "corals": [],
        }
        rock = lc.ROCK_POINTS
        tpl["rock_p"] = np.ascontiguousarray(rock[0], dtype=np.float64)
        tpl["rock_q"] = np.ascontiguousarray(rock[1], dtype=np.float64)
        tpl["rock_col"] = np.ascontiguousarray(rock[2], dtype=np.float64)
        tpl["rock_lum"] = np.ascontiguousarray(rock[3], dtype=np.float64)
        tpl["rock_kind"] = np.ascontiguousarray(rock[4], dtype=np.int64)
        tpl["rock_ray"] = np.ascontiguousarray(rock[5].astype(np.uint8))
        for (x, y, z, size, tone, seed) in lc.CORALS:
            twigs, buds = lc.coral_shape(seed)
            twigs_a = np.ascontiguousarray(twigs, dtype=np.float64)
            buds_a = np.ascontiguousarray(
                np.asarray(buds, dtype=np.float64).reshape(-1, 3))
            twig_lean = np.ascontiguousarray(np.stack([
                np.maximum(twigs_a[:, 1], 0.0) ** 1.5,
                np.maximum(twigs_a[:, 3], 0.0) ** 1.5], axis=1))
            bud_lean = np.ascontiguousarray(
                np.maximum(buds_a[:, 1], 0.0) ** 1.5)
            tpl["corals"].append((
                x, y, z, size, np.asarray(tone, dtype=np.float64), seed,
                twigs_a, buds_a, twig_lean, bud_lean))
        arm_tpl = _template(lc.NODES, 34)
        tpl["tip"] = arm_tpl["tip"]
        tpl["tip2"] = arm_tpl["tip2"]
        # Anemone.arms() geometry template: thick is static; spline
        # coefficients/i0/f exactly as the NumPy original computes.
        uu = np.linspace(0, 1, 34)
        cap = np.sqrt(np.clip(1 - ((uu - 0.90) / 0.10) ** 2, 0, 1))
        tpl["arm_thick"] = np.ascontiguousarray(np.where(
            uu > 0.90, (lc.ARM_R + 0.006) * cap + 0.004,
            lc.ARM_R + 0.008 - 0.014 * uu
            + 0.012 * np.exp(-((uu - 0.86) / 0.08) ** 2)))
        fine = np.linspace(0, lc.NODES - 1, 34)
        i0 = np.clip(fine.astype(int), 0, lc.NODES - 2)
        f = fine - i0
        tpl["arm_i0"] = np.ascontiguousarray(i0, dtype=np.int64)
        tpl["arm_coef"] = np.ascontiguousarray(np.stack([
            2 * f ** 3 - 3 * f ** 2 + 1, f ** 3 - 2 * f ** 2 + f,
            -2 * f ** 3 + 3 * f ** 2, f ** 3 - f ** 2, f]))
        tpl["arm_line"] = np.empty((lc.ARMS, 34, 3))
        tpl["arm_glow"] = np.empty((lc.ARMS, 34))
        tpl["arm_depth"] = np.empty(lc.ARMS)
    except Exception:
        if strict:
            raise
        return None

    gid = lc.glyph_id
    rock_cache = {}

    def culled_rocks(cam, rows, cols):
        # Rocks are static world geometry: cache the subset that can
        # land on-grid for this camera bucket (exact projection,
        # generous margin -- culled points are off-grid by >50px).
        key = (round(cam[2] * 4), round(cam[3] * 4),
               round(cam[5] / 25), round(cam[0] * 20),
               round(cam[1] * 20), rows, cols)
        hit = rock_cache.get("key") == key
        if hit:
            return rock_cache["rocks"]
        pts = tpl["rock_p"]
        if cam[0] == 0.0 and cam[1] == 0.0:
            v = pts
        else:
            d = pts - np.array([cam[9], cam[10], cam[11]])
            cs, ss, ct, st_ = cam[14], cam[15], cam[16], cam[17]
            x1 = cs * d[:, 0] + ss * d[:, 2]
            z1 = -ss * d[:, 0] + cs * d[:, 2]
            y2 = ct * d[:, 1] - st_ * z1
            z2 = st_ * d[:, 1] + ct * z1
            v = np.stack([x1 + cam[9], y2 + cam[10], z2 + cam[11]], 1)
        sh = cam[5] * cam[8] / (cam[8] + v[:, 2])
        sx = cam[7] / 2 + sh * (v[:, 0] - cam[2])
        sy = cam[6] - sh * (v[:, 1] - cam[3])
        # ray endpoints q can land a cell away; margin covers it
        keep = (sx > -80) & (sx < cols * cam[12] + 80) & (sy > -80) \
            & (sy < rows * cam[13] + 80)
        rocks = tuple(np.ascontiguousarray(tpl[name][keep])
                      for name in ("rock_p", "rock_q", "rock_col",
                                   "rock_lum", "rock_kind", "rock_ray"))
        rock_cache.clear()
        rock_cache["key"] = key
        rock_cache["rocks"] = rocks
        return rocks

    hud_inks = [(120 / 255, 132 / 255, 150 / 255),
                (110 / 255, 180 / 255, 190 / 255),
                (220 / 255, 180 / 255, 90 / 255)]

    def grid(t, rows):
        try:
            return _grid_native(t, rows)
        except Exception:
            if strict:
                raise
            return orig_grid(t, rows)

    stage_ms = {}
    lc._reef_stage_ms = stage_ms

    def _grid_native(t, rows):
        _marks = [time.perf_counter()]

        def mark(name):
            now = time.perf_counter()
            ms = (now - _marks[0]) * 1000
            prev = stage_ms.get(name)
            stage_ms[name] = round(ms if prev is None
                                   else 0.8 * prev + 0.2 * ms, 2)
            _marks[0] = now
        look = lc.LAYOUT
        which = 0 if rows == lc.ROWS_CODE else 1
        scale, mid_y = look["scale"][which], look["mid"][which]
        cols = int(lc.COLS)
        chars = np.zeros((rows, cols), dtype=np.int64)
        ink = np.zeros((rows, cols, 3), dtype=np.float64)
        owner = np.zeros((rows, cols), dtype=np.int64)
        dmap = np.full((rows, cols), 99.0)
        zbuf = np.full((rows, cols), 99.0)
        st = lc.swimmer(t)
        mark("swimmer")
        cam_x = st["cam_x"]
        cam_y = 0.62 * st["cam_y"] - 0.10
        lead = 0.11 * st["lead"]
        scale = scale * st["zoom"]
        swing = tilt = 0.0
        if lc.FX["orbit"]:
            swing = lc.ORBIT * (cam_x - lc.PIVOT[0])
            tilt = -lc.TILT * (cam_y - 0.15)
            aim = (cam_x + lead, cam_y, st["cam_z"])
            centre = _view_scalar(lc, swing, tilt, aim)
        else:
            centre = (cam_x + lead, cam_y, 0.0)
        near = _view_scalar(lc, swing, tilt,
                            (cam_x, cam_y, st["cam_z"]))[2]
        scale = float(np.float64(scale)
                      * ((np.float64(lc.CAM_D + near) / lc.CAM_D) ** 0.85))
        cam = _cam_bundle(lc, swing, tilt, centre, scale, mid_y)
        camp = _ptr(cam)

        def project_scalar(pts):
            pts = np.atleast_2d(np.asarray(pts, float))
            sx = np.empty(len(pts)); sy = np.empty(len(pts))
            sh = np.empty(len(pts))
            for i, pt in enumerate(pts):
                v = _view_scalar(lc, swing, tilt, pt)
                s = scale * lc.CAM_D / (lc.CAM_D + v[2])
                sh[i] = s
                sx[i] = lc.W / 2 + s * (v[0] - centre[0])
                sy[i] = mid_y - s * (v[1] - centre[1])
            return sx, sy, sh

        rc = lib.reef_water(
            _ptr(chars), _ptr(ink), _ptr(dmap), rows, cols, float(t),
            cam_x * scale / lc.CW, cam_y * scale / lc.CH,
            _ptr(tpl["dot"]), len(tpl["dot"]),
            _ptr(tpl["mote"]), len(tpl["mote"]),
            _ptr(tpl["dot_ink"]), _ptr(tpl["mote_ink_water"]),
            gid("."), gid("*"), gid("+"))
        if rc:
            raise ValueError("water rc")
        mark("water")
        # fish pose + SWIM update, exactly as fish()/fish_pose()
        wag = 0.05 * (0.4 + st["e"]) * np.sin(st["phi"] + 0.8)
        yaw = float(np.pi - st["a"] + wag)
        pitch = float(-st["th"])
        place = st["place"]
        swim = np.array([
            min(0.5 + 1.25 * st["e"], 2.0),
            float(np.clip(0.11 * st["spin"], -0.2, 0.2)),
            st["phi"], st["hz"], float(t),
            float(np.clip(1.6 * st["slowing"], 0, 0.7)),
            float(t), 1.0 if lc.FX["glint"] else 0.0], dtype=np.float64)
        pose = np.array([place[0], place[1], place[2], yaw, pitch, 0.0],
                        dtype=np.float64)
        rc = lib.reef_sand(
            _ptr(chars), _ptr(ink), _ptr(dmap), rows, cols, camp,
            float(cam_x), float(t), 1 if lc.FX["shafts"] else 0,
            float(lc.W2), float(lc.W3), float(lc.FLOOR),
            _ptr(tpl["sand_rgb"]), gid("~"), gid("."))
        if rc:
            raise ValueError("sand rc")
        mark("sand")
        for (x, y, z, size, tone, seed, twigs, buds,
             twig_lean, bud_lean) in tpl["corals"]:
            bx, by, shrink = project_scalar([[x, y, z]])
            if not (-300 < bx[0] < lc.W + 300):
                continue
            col = np.ascontiguousarray(
                tone * np.clip(0.75 - 0.12 * z, 0.3, 0.7), dtype=np.float64)
            if getattr(lib, "_reef_v3", False):
                rc = lib.reef_coral2(
                    _ptr(chars), _ptr(ink), _ptr(owner), _ptr(dmap),
                    rows, cols, float(lc.CW), float(lc.CH),
                    _ptr(twigs), len(twigs), _ptr(twig_lean),
                    _ptr(buds), len(buds), _ptr(bud_lean),
                    float(bx[0]), float(by[0]), float(size * shrink[0]),
                    _ptr(col), float(seed), float(t), 1.0, float(z),
                    float(lc.W1), int(lc.BACK), gid("o"), gid("*"),
                    *_GLYPH_IDS)
            else:
                rc = lib.reef_coral(
                    _ptr(chars), _ptr(ink), _ptr(owner), _ptr(dmap),
                    rows, cols, float(lc.CW), float(lc.CH),
                    _ptr(twigs), len(twigs), _ptr(buds), len(buds),
                    float(bx[0]), float(by[0]), float(size * shrink[0]),
                    _ptr(col), float(seed), float(t), 1.0, float(z),
                    float(lc.W1), int(lc.BACK), gid("o"), gid("*"),
                    *_GLYPH_IDS)
            if rc:
                raise ValueError("coral rc")
        mark("coral")
        # all rock points go to native scatter: the per-cell winner
        # check discards off-grid points in C across the work-
        # stealing chunks, cheaper and steadier than the old Python
        # camera-bucket culling (numpy over 40k points on cache
        # misses, a spike source on the loaded mini)
        rocks = (tpl["rock_p"], tpl["rock_q"], tpl["rock_col"],
                 tpl["rock_lum"], tpl["rock_kind"], tpl["rock_ray"])
        rc = lib.reef_scatter_fish(
            _ptr(chars), _ptr(ink), _ptr(owner), _ptr(zbuf), _ptr(dmap),
            rows, cols, camp, _ptr(swim), _ptr(pose), _ptr(tpl["consts"]),
            _ptr(tpl["colors"]), _ptr(tpl["prof_s"]), _ptr(tpl["prof_h"]),
            _ptr(tpl["prof_slope"]),
            _ptr(tpl["ramp_g"]), len(tpl["ramp_g"]),
            _ptr(tpl["rock_g"]), len(tpl["rock_g"]),
            int(lc.FISH), int(lc.FIN), int(lc.BACK),
            _ptr(rocks[0]), _ptr(rocks[1]), _ptr(rocks[2]),
            _ptr(rocks[3]), _ptr(rocks[4]),
            _ptr(rocks[5]), len(rocks[0]),
            *_GLYPH_IDS)
        if rc:
            raise ValueError("scatter rc")
        mark("scatter")
        rand_ok = _rand_ok(t, rows, cols)
        rc = lib.reef_outline(
            _ptr(chars), _ptr(ink), _ptr(owner), rows, cols,
            _ptr(rand_ok), int(lc.FISH), int(lc.FIN),
            gid("-"), gid("_"), gid("("), gid("/"), gid("\\"))
        if rc:
            raise ValueError("outline rc")
        mark("outline")
        anem = lc.SIM.anemone
        if getattr(lib, "_reef_v3", False) \
                and anem.x.shape == (lc.ARMS, lc.NODES, 3):
            rc = lib.reef_arms_geom(
                _ptr(np.ascontiguousarray(anem.x)),
                _ptr(np.ascontiguousarray(anem.glow)),
                _ptr(np.ascontiguousarray(anem.back)),
                lc.ARMS, lc.NODES, 1.0 if lc.FX["touch"] else 0.0,
                _ptr(tpl["arm_coef"]), _ptr(tpl["arm_i0"]),
                _ptr(tpl["arm_line"]), _ptr(tpl["arm_glow"]),
                _ptr(tpl["arm_depth"]))
            if rc:
                raise ValueError("arms geom rc")
            line_c, thick_c = tpl["arm_line"], tpl["arm_thick"]
            depth_c, glow_c = tpl["arm_depth"], tpl["arm_glow"]
        else:
            line, thick, depth, glow = anem.arms()
            line_c = np.ascontiguousarray(line, dtype=np.float64)
            thick_c = np.ascontiguousarray(thick, dtype=np.float64)
            depth_c = np.ascontiguousarray(depth, dtype=np.float64)
            glow_c = np.ascontiguousarray(glow, dtype=np.float64)
        mark("arms_geom")
        rc = lib.reef_draw_arms2(
            _ptr(chars), _ptr(ink), _ptr(zbuf), _ptr(dmap), rows, cols,
            camp, _ptr(line_c), line_c.shape[0], line_c.shape[1],
            _ptr(thick_c), len(thick_c), _ptr(depth_c), _ptr(glow_c),
            _ptr(tpl["tip"]), _ptr(tpl["tip2"]),
            _ptr(_broken_table(line_c.shape[0])),
            _ptr(tpl["fill_g"]), len(tpl["fill_g"]),
            _ptr(tpl["stem"]), _ptr(tpl["tip_col"]), _ptr(tpl["glow_ink"]),
            *_GLYPH_IDS)
        if rc:
            raise ValueError("arms rc")
        mark("arms")
        anemone = lc.SIM.anemone
        if lc.FX["plankton"]:
            off = np.ascontiguousarray(anemone.off, dtype=np.float64)
            lit = np.ascontiguousarray(anemone.lit, dtype=np.float64)
            wake = np.ascontiguousarray(anemone.wake, dtype=np.float64)
            born = np.ascontiguousarray(anemone.born, dtype=np.float64)
            motes = np.ascontiguousarray(lc.MOTES, dtype=np.float64)
            rc = lib.reef_motes(
                _ptr(chars), _ptr(ink), _ptr(zbuf), _ptr(dmap),
                rows, cols, camp, float(t), float(lc.W2),
                _ptr(motes), len(motes), _ptr(off), _ptr(lit),
                _ptr(wake), _ptr(born), len(wake),
                float(anemone.now), float(lc.WAKE_LIFE),
                _ptr(tpl["mote_ink"]),
                gid("*"), gid("+"), gid("."), gid("-"))
            if rc:
                raise ValueError("motes rc")
        mark("motes")
        if lc.FX["shafts"]:
            rc = lib.reef_shafts(
                _ptr(chars), _ptr(ink), _ptr(dmap), rows, cols,
                float(lc.CW), float(lc.CH), float(lc.W), float(t),
                float(scale), float(cam_x + lead + 1.6 * swing),
                float(mid_y), float(lc.W1), float(lc.W2), float(lc.W3),
                _ptr(tpl["beams"]), len(tpl["beams"]),
                _ptr(tpl["dust_rgb"]), gid("/"))
            if rc:
                raise ValueError("shafts rc")
        mark("shafts")
        if lc.FX["prey"]:
            lc.draw_prey(chars, ink, zbuf, t, project_scalar, dmap=dmap)
        if lc.FX["depth"]:
            rc = lib.reef_depth(
                _ptr(chars), _ptr(ink), _ptr(dmap), rows, cols,
                float(lc.DEPTH_NEAR), float(lc.DEPTH_FAR),
                float(lc.DEPTH_DARK), float(lc.DEPTH_BLUR),
                _ptr(tpl["soft_g"]))
            if rc:
                raise ValueError("depth rc")
        mark("prey_depth")
        fav = st["fav_rest"]
        fav_txt = (f"{fav[0]:.1f}, {fav[1]:.1f}, {fav[2]:.1f}"
                   if fav is not None else "none yet")
        sees_dist = st.get("sees_dist")
        sees_txt = "%.1fm" % sees_dist if sees_dist is not None else ""
        lines = [
            "memories %s  |  age %s  |  favourite rest %s"
            % (st["memories"], lc.fmt_age(st["age"]), fav_txt),
            "sees %s %s  |  cogs %s"
            % (st.get("sees", "-"), sees_txt, st.get("cogs", "-------")),
            "chose %s" % st.get("choice", "nothing yet")
            + (" - %s" % st.get("choice_why", "")
               if st.get("choice_why") else ""),
        ]
        for r, line_txt in enumerate(lines):
            ink_r = hud_inks[r]
            for c, ch in enumerate(line_txt[:cols]):
                chars[r, c] = ord(ch) - 32
                ink[r, c] = ink_r
        return chars, ink

    return grid


def _make_minnows(lc, lib, rf, strict):
    """Native minnow school draw + streamlined _put/projector."""
    bg = np.zeros(96, dtype=np.uint8)
    for g in rf._BG:
        if 0 <= g < 96:
            bg[g] = 1
    bg = np.ascontiguousarray(bg)
    soft_g = np.ascontiguousarray(lc.SOFT_G, dtype=np.int64)
    white = np.ascontiguousarray(rf.MINNOW_WHITE, dtype=np.float64)
    black = np.ascontiguousarray(rf.MINNOW_BLACK, dtype=np.float64)
    gid = lc.glyph_id

    def draw_minnows(chars, ink, zbuf, proj, reef):
        try:
            fish = sorted(reef.school.fish, key=lambda f: -f.p[2])
            if not fish:
                return
            arr = np.array([[f.p[0], f.p[1], f.p[2], f.a, f.th]
                            for f in fish], dtype=np.float64)
            cam = _cam_bundle(lc, proj.swing, proj.tilt, proj.centre,
                              proj.scale, proj.mid_y)
            rc = lib.reef_minnows(
                _ptr(chars), _ptr(ink), _ptr(zbuf),
                chars.shape[0], chars.shape[1], _ptr(cam),
                _ptr(arr), len(arr), _ptr(white), _ptr(black),
                _ptr(bg), _ptr(soft_g),
                float(lc.DEPTH_NEAR), float(lc.DEPTH_FAR),
                float(lc.DEPTH_DARK), float(lc.DEPTH_BLUR),
                gid("<"), gid(">"), gid("="), gid("o"))
            if rc:
                raise ValueError("minnows rc")
        except Exception:
            if strict:
                raise
            return _orig_draw_minnows(chars, ink, zbuf, proj, reef)

    _orig_draw_minnows = rf._draw_minnows
    return draw_minnows


def _make_put(lc, rf, force):
    """Streamlined _put/_put_force: same semantics, local variables,
    inlined depth tone (the original allocated arrays per cell)."""
    bg = rf._BG
    soft_g = lc.SOFT_G
    near, far = lc.DEPTH_NEAR, lc.DEPTH_FAR
    dark = lc.DEPTH_DARK

    def put(chars, ink, zbuf, c, r, glyph_ch, color, z, record=None):
        rows = chars.shape[0]
        cols = chars.shape[1]
        if not (0 <= c < cols and 0 <= r < rows):
            return
        if z >= zbuf[r, c]:
            return
        if not force and chars[r, c] not in bg:
            return
        g = ord(glyph_ch) - 32
        soft = (z - near) / (far - near)
        if soft < 0.0:
            soft = 0.0
        elif soft > 1.0:
            soft = 1.0
        f = 1.0 - dark * soft
        if soft > 1.0 - 0.5 * lc.DEPTH_BLUR:
            g = int(soft_g[g])
        chars[r, c] = g
        ink[r, c, 0] = min(1.0, max(0.0, color[0] * f))
        ink[r, c, 1] = min(1.0, max(0.0, color[1] * f))
        ink[r, c, 2] = min(1.0, max(0.0, color[2] * f))
        zbuf[r, c] = z
        if record is not None:
            record.add((c, r))

    return put


def _make_projector_project(lc, rf, orig_project):
    """Scalar fast path for the projector's many single-point calls."""
    def project(self, pts):
        arr = np.atleast_2d(np.asarray(pts, float))
        if len(arr) > 8:
            return orig_project(self, pts)
        sx = np.empty(len(arr)); sy = np.empty(len(arr))
        sh = np.empty(len(arr))
        for i, pt in enumerate(arr):
            v = _view_scalar(lc, self.swing, self.tilt, pt)
            s = self.scale * lc.CAM_D / (lc.CAM_D + v[2])
            sh[i] = s
            sx[i] = lc.W / 2 + s * (v[0] - self.centre[0])
            sy[i] = self.mid_y - s * (v[1] - self.centre[1])
        return sx, sy, sh

    return project



def _make_projector_init(lc, rf, orig_init):
    """ReefProjector.__init__ without a fresh SIM.state() (which
    recomputes vision): the swimmer cache already holds this
    instant's camera state."""
    def __init__(self, rows):
        if lc.SIM is None:
            return orig_init(self, rows)
        st = rf._override_state(lc.swimmer(lc.SIM.time))
        which = 0 if rows == lc.ROWS_CODE else 1
        scale = lc.LAYOUT["scale"][which]
        self.mid_y = lc.LAYOUT["mid"][which]
        cam_x = st["cam_x"]
        cam_y = 0.62 * st["cam_y"] - 0.10
        lead = 0.11 * st["lead"]
        scale = scale * st["zoom"]
        self.swing = lc.ORBIT * (cam_x - lc.PIVOT[0])
        self.tilt = -lc.TILT * (cam_y - 0.15)
        if self.swing or self.tilt:
            self.centre = np.array(_view_scalar(
                lc, self.swing, self.tilt,
                (cam_x + lead, cam_y, st["cam_z"])))
        else:
            self.centre = np.array([cam_x + lead, cam_y, 0.0])
        near = _view_scalar(lc, self.swing, self.tilt,
                            (cam_x, cam_y, st["cam_z"]))[2]
        self.scale = scale * ((lc.CAM_D + near) / lc.CAM_D) ** 0.85

    return __init__


def _make_state_cache(rf, orig_state):
    """Same-instant ReefSim.state() cache: draw_reef and the glass
    frame both ask at the same sim time.  Key includes the counters
    that can change without time advancing (commands, feeding)."""
    cache = {}

    def state(self):
        school = self.school
        key = (id(self), self.time, len(school.fish), school.mode,
               school.devoured, school.plankton_total,
               self.mussels_left(),
               None if self.starfish is None else (
                   self.starfish.generation, self.starfish.eaten,
                   self.starfish.mode),
               None if self.crab is None else self.crab.mode,
               None if self.idol is None else self.idol.mode)
        hit = cache.get("key") == key
        if hit:
            return cache["state"]
        st = orig_state(self)
        cache.clear()
        cache["key"] = key
        cache["state"] = st
        return st

    return state


def _make_anemone_step(lc, lib, orig_step, strict):
    """Native Anemone.step; wake dice stay in Python, same order."""
    cache = {}
    place_a = np.empty(3)
    earlier_a = np.empty(3)
    out = np.empty(4)

    def step(self, place, yaw, roll, earlier, t):
        try:
            tpl = cache.get(id(self))
            if tpl is None:
                if self.x.shape != (lc.ARMS, lc.NODES, 3):
                    raise ValueError("anemone shape moved")
                tpl = {
                    "side": np.ascontiguousarray(
                        self.side[:, 0], dtype=np.float64),
                    "fore": np.ascontiguousarray(
                        self.fore[:, 0], dtype=np.float64),
                    "u": np.ascontiguousarray(
                        self.u[0], dtype=np.float64),
                    "offset": np.ascontiguousarray(
                        self.offset, dtype=np.float64),
                    "link": np.ascontiguousarray(
                        self.link, dtype=np.float64),
                    "stiff": np.ascontiguousarray(
                        self.stiff[0, :, 0], dtype=np.float64),
                    "drag": np.ascontiguousarray(
                        self.drag[0, :, 0], dtype=np.float64),
                    "rest": np.ascontiguousarray(
                        self.rest, dtype=np.float64),
                    "beat": np.ascontiguousarray(
                        lc.ARM_BEAT, dtype=np.float64),
                    "phase": np.ascontiguousarray(
                        lc.ARM_PHASE, dtype=np.float64),
                    "motes": np.ascontiguousarray(
                        lc.MOTES, dtype=np.float64),
                    "k": np.array(
                        [lc.STEP, lc.REF, lc.W1, lc.W2, lc.W3,
                         lc.ARM_LIFE, lc.GLOW_FADE, lc.GLOW_RUN,
                         lc.MOTE_FADE, lc.WAKE_RATE,
                         lc.FISH_C[0], lc.FISH_C[1], lc.FISH_C[2],
                         lc.FISH_R[0] + lc.ARM_R,
                         lc.FISH_R[1] + lc.ARM_R,
                         lc.FISH_R[2] + lc.ARM_R], dtype=np.float64),
                }
                cache.clear()
                cache[id(self)] = tpl
            place_a[0], place_a[1], place_a[2] = place[0], place[1], place[2]
            earlier_a[0], earlier_a[1], earlier_a[2] = \
                earlier[0], earlier[1], earlier[2]
            rc = lib.reef_anemone_step(
                _ptr(self.x), _ptr(self.v), _ptr(self.glow),
                _ptr(self.lit), _ptr(self.off),
                _ptr(tpl["side"]), _ptr(tpl["fore"]), _ptr(tpl["u"]),
                _ptr(tpl["offset"]), _ptr(tpl["link"]),
                _ptr(tpl["stiff"]), _ptr(tpl["drag"]),
                _ptr(tpl["rest"]), _ptr(tpl["beat"]),
                _ptr(tpl["phase"]), _ptr(tpl["motes"]),
                lc.ARMS, lc.NODES, len(lc.MOTES),
                _ptr(place_a), float(yaw), float(roll),
                _ptr(earlier_a), float(t), _ptr(tpl["k"]), _ptr(out))
            if rc:
                raise ValueError("anemone rc %d" % rc)
            self.owed += out[0]
            heading = out[1:4]
            while self.owed >= 1:
                self.owed -= 1
                kk = int(self.dice.integers(lc.WAKE))
                self.wake[kk] = (place - heading
                                 * self.dice.uniform(0.30, 0.85)
                                 + self.dice.normal(
                                     0, [0.07, 0.20, 0.16]))
                self.born[kk] = t
            self.wake[:, 1] += 0.04 * lc.STEP
            self.now = t
            self.n += 1
        except Exception:
            if strict:
                raise
            return orig_step(self, place, yaw, roll, earlier, t)

    return step


def _make_steer(lc, lib, rf, orig_steer, strict):
    """Native Minnow.steer: C acceleration + integrate, RNG order
    exact (wander normals, then dart uniform only on a dart)."""
    soft_min = np.ascontiguousarray(lc.LiveFish.SOFT_MIN, dtype=np.float64)
    soft_max = np.ascontiguousarray(lc.LiveFish.SOFT_MAX, dtype=np.float64)
    home = np.ascontiguousarray(lc.LiveFish.HOME, dtype=np.float64)
    box_min = np.ascontiguousarray(lc.LiveFish.BOX_MIN, dtype=np.float64)
    box_max = np.ascontiguousarray(lc.LiveFish.BOX_MAX, dtype=np.float64)
    cache = {}
    params = np.zeros(32)
    params[21:24] = soft_min
    params[24:27] = soft_max
    params[27:30] = home
    out = np.empty(4)
    state = np.empty(3)
    iparams = np.zeros(6)
    morsel_buf = np.empty(3)
    mode_code = {"school": 0.0, "food": 1.0, "hide": 2.0}

    def steer(self, dt, school, sim):
        try:
            fish = school.fish
            n = len(fish)
            self_i = -1
            for i, f in enumerate(fish):
                if f is self:
                    self_i = i
                    break
            if self_i < 0 or n == 0:
                raise ValueError("steer self not in school")
            # P/V built once per school step (keyed by sim time +
            # fish identity), rows updated as each fish moves --
            # steer reads neighbours' current p/v, exactly as the
            # sequential Python original does
            key = (id(school), sim.time, n,
                   id(fish[0]), id(fish[-1]))
            if cache.get("key") != key:
                cache.clear()
                cache["key"] = key
                cache["P"] = np.array([f.p for f in fish],
                                      dtype=np.float64)
                cache["V"] = np.array([f.v for f in fish],
                                      dtype=np.float64)
            P, V = cache["P"], cache["V"]
            params[0] = mode_code[school.mode]
            morsel = sim.sim.morsel
            if morsel is not None:
                mp = morsel["pos"]
                params[1] = 1.0
                params[2], params[3], params[4] = mp[0], mp[1], mp[2]
            else:
                params[1] = 0.0
            ft = school.food_target
            if ft is not None:
                params[5] = 1.0
                params[6], params[7], params[8] = ft[0], ft[1], ft[2]
            else:
                params[5] = 0.0
            hs = school.hide_spot
            params[9], params[10], params[11] = hs[0], hs[1], hs[2]
            if self.mote_idx is not None:
                mpos = school.mote_pos(sim, self.mote_idx)
                params[12] = 1.0
                params[13], params[14], params[15] = \
                    mpos[0], mpos[1], mpos[2]
            else:
                params[12] = 0.0
            params[17] = 1.0 if self.idx in school.pings else 0.0
            # wander dice, original order, before any dart uniform
            params[18] = self.rng.normal()
            params[19] = self.rng.normal()
            params[20] = self.rng.normal()
            params[30] = dt
            params[31] = self.dart_t
            dart = lib.reef_steer_acc(_ptr(P), _ptr(V), n, self_i,
                                      _ptr(params), _ptr(out))
            self.dart_t = float(out[3])
            if dart:
                fwd = np.array([np.cos(self.a), 0.0, np.sin(self.a)])
                self.v = self.v + fwd * 1.0
                self.burst_t = 0.45
                self.dart_t = self.rng.uniform(2.5, 7.0)
                sim.note_dart()
            p_arr = np.empty(3)
            p_arr[0], p_arr[1], p_arr[2] = self.p[0], self.p[1], self.p[2]
            v_arr = np.empty(3)
            v_arr[0], v_arr[1], v_arr[2] = self.v[0], self.v[1], self.v[2]
            state[0], state[1], state[2] = self.a, self.th, self.burst_t
            iparams[0] = dt
            iparams[1] = rf.Minnow.CRUISE
            iparams[2] = rf.Minnow.BURST
            iparams[3] = rf.Minnow.MAX_SPEED
            if morsel is not None:
                mp = morsel["pos"]
                morsel_buf[0], morsel_buf[1], morsel_buf[2] = \
                    mp[0], mp[1], mp[2]
                morsel_ptr = _ptr(morsel_buf)
            else:
                morsel_ptr = None
            dist = lib.reef_steer_integrate(
                _ptr(p_arr), _ptr(v_arr), _ptr(state), _ptr(out),
                _ptr(iparams), _ptr(box_min), _ptr(box_max),
                morsel_ptr)
            self.p = p_arr
            self.v = v_arr
            P[self_i] = p_arr
            V[self_i] = v_arr
            self.burst_t = float(state[2])
            # a/th with NumPy trig exactly as the original: C libm
            # atan2/asin differ from NumPy's by 1 ulp ~8% of the
            # time, and the school is chaotic enough to amplify
            # that to a different trajectory within minutes
            sp = float(np.linalg.norm(v_arr))
            if sp > 0.05:
                self.a = float(np.arctan2(v_arr[2], v_arr[0]))
                ratio = v_arr[1] / (sp if sp > 1e-6 else 1e-6)
                ratio = -0.6 if ratio < -0.6 else \
                    0.6 if ratio > 0.6 else ratio
                th = float(np.arcsin(ratio))
                self.th = -0.6 if th < -0.6 else 0.6 if th > 0.6 else th
            if morsel is not None:
                school._track_piece(sim)
                if self.idx not in school.pings and dist < 0.17:
                    school.ping(self, sim)
        except Exception:
            if strict:
                raise
            return orig_steer(self, dt, school, sim)

    return steer


def _make_vision(lc, lib, orig_vision, strict):
    """Native clownfish vision bearings; sector/token logic in
    Python exactly as fish_vision.sector_analysis (eye_basis there
    is computed and discarded, so it is skipped here)."""
    compass = ["E", "SE", "S", "SW", "W", "NW", "N", "NE"]
    kinds = ["anemone"]
    names = ["anemone"]
    static = [np.asarray(lc.LAYOUT_WEED, float)]
    for cx, cz, rx, ry, rz, seed in lc.ROCKS:
        kinds.append("rock"); names.append("rock")
        static.append(np.array([cx, lc.FLOOR, cz], float))
    for x, y, z, size, tone, seed in lc.CORALS:
        kinds.append("coral"); names.append("coral")
        static.append(np.array([x, y, z], float))
    static_arr = np.ascontiguousarray(np.array(static))
    # buffers with/without the morsel slot at index 1
    buf_plain = static_arr.copy()
    buf_morsel = np.empty((len(static) + 1, 3))
    buf_morsel[0] = static_arr[0]
    buf_morsel[2:] = static_arr[1:]
    out_plain = np.empty((len(static), 2))
    out_morsel = np.empty((len(static) + 1, 2))

    def _vision(self):
        try:
            fish = self.fish
            morsel = self.morsel
            if morsel is not None:
                buf_morsel[1] = morsel["pos"]
                ents, out = buf_morsel, out_morsel
                ek = ["anemone", "morsel"] + kinds[1:]
                en = ["anemone", "morsel"] + names[1:]
            else:
                ents, out = buf_plain, out_plain
                ek, en = kinds, names
            fish_arr = np.array([fish.p[0], fish.p[1], fish.p[2], fish.a])
            rc = lib.reef_vision_bearings(_ptr(fish_arr), _ptr(ents),
                                          len(ents), _ptr(out))
            if rc:
                raise ValueError("vision rc")
            ori = compass[int(round(fish.a / (np.pi / 4))) % 8]
            sectors = [[] for _ in range(7)]
            half = 50.0
            for i in range(len(ents)):
                b, d = float(out[i, 0]), float(out[i, 1])
                if abs(b) < half and d < 5.0:
                    si = int((b + half) / 100.0 * 7)
                    si = min(max(si, 0), 6)
                    sectors[si].append(ek[i])
            cogs = [1 if sec else 0 for sec in sectors]
            chords = []
            kind_sectors = {}
            for i, sec in enumerate(sectors):
                for k in set(sec):
                    kind_sectors.setdefault(k, []).append(i)
            for k in sorted(kind_sectors,
                            key=lambda k: -len(kind_sectors[k])):
                ss = kind_sectors[k]
                if len(ss) >= 2 and len(chords) < 2:
                    chords.append((ss[0], ss[-1]))
            chords = sorted(set(chords))[:2]
            target, dist, tb = "open water", None, None
            for i in range(len(ents)):
                b, d = float(out[i, 0]), float(out[i, 1])
                if abs(b) < 12.0 and d < 5.0:
                    if dist is None or d < dist:
                        target, dist, tb = en[i], d, b
            if target != "open water":
                ci = int((tb + half) / 100.0 * 7)
                ci = min(max(ci, 0), 6)
            else:
                ci = 3
            eye_pair = (ci, min(ci + 1, 6))
            center = 1 if (target != "open water"
                           and abs(tb) < 6.0) else 0
            token = ("VR1|ORI={}|CENTER={}|COGS={}|CHORDS={}|EYE={}{}"
                     "|CHK=PASS".format(
                         ori, center, "".join(map(str, cogs)),
                         ",".join(f"{a}{b}" for a, b in chords)
                         if chords else "--",
                         eye_pair[0], eye_pair[1]))
            return {"sees": target,
                    "sees_dist": (round(float(dist), 2)
                                  if dist is not None else None),
                    "cogs": "".join(map(str, cogs)),
                    "vision_token": token}
        except Exception:
            if strict:
                raise
            return orig_vision(self)

    return _vision


def install(lc, build_if_missing=True, reef_module=None):
    """Patch lc's paint primitives with the native versions.

    Returns a dict: {"installed": True, "patched": [...], "lib": path}
    or {"installed": False, "fallback": True, "reason": ...} with lc
    left exactly as it was.  Safe to call twice.
    """
    state = getattr(lc, "_reef_fastpaint", None)
    if state is not None:
        # late reef-module patching (server passes rf; tests may not)
        if reef_module is not None and not state.get("reef_patched"):
            _patch_reef(lc, state["lib"], reef_module,
                        bool(os.environ.get("REEF_FASTPAINT_STRICT")), state)
        return {"installed": True, "already": True,
                "patched": state.get("patched", []),
                "lib": state["lib_path"]}
    lib_path = os.environ.get("REEF_FASTPAINT_LIB", DEFAULT_LIB)
    lib = None
    reason = None
    try:
        lib = _load_lib(lib_path)
    except Exception as exc:  # missing, or built for another machine
        reason = "%s: %s" % (type(exc).__name__, exc)
    if lib is None and build_if_missing \
            and not os.environ.get("REEF_FASTPAINT_NO_BUILD") \
            and os.path.isfile(BUILD_SCRIPT) \
            and os.path.abspath(lib_path) == os.path.abspath(DEFAULT_LIB):
        try:
            subprocess.run(["sh", BUILD_SCRIPT], cwd=NATIVE_DIR,
                           check=True, timeout=180,
                           stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT)
            lib = _load_lib(lib_path)
            reason = None
        except Exception as exc:
            reason = "build/load failed: %s: %s" % (type(exc).__name__, exc)
    if lib is None:
        return {"installed": False, "fallback": True,
                "reason": reason, "lib": lib_path}
    originals = (lc.draw_arms, lc.stroke, lc.line_glyph, lc.swimmer)
    strict = bool(os.environ.get("REEF_FASTPAINT_STRICT"))
    wrappers = _make_wrappers(lc, lib, originals[:3], strict)
    orig_swimmer = originals[3]
    cache = {}

    def swimmer(t):
        # Same-instant cache: swimmer(t) advances the sim to t (its
        # clock lands on a STEP boundary at/after t) then recomputes
        # state+vision. Any later call with t at/before that instant
        # and the sim still there returns the identical state, so
        # cache keyed by (sim identity, sim.time after advance).
        # The producer asks at arbitrary wall times -- keying by the
        # requested t never hit and vision ran ~3x per frame.
        sim = getattr(lc, "SIM", None)
        hit = sim is not None and cache.get("sim") is sim \
            and cache.get("time") == sim.time \
            and float(t) <= sim.time + 1e-9
        if hit:
            return dict(cache["state"])
        state = orig_swimmer(t)
        cache.clear()
        cache["sim"] = sim
        cache["time"] = getattr(sim, "time", float(t))
        cache["state"] = state
        return dict(state)

    wrappers = wrappers + (swimmer,)
    lc.draw_arms, lc.stroke, lc.line_glyph, lc.swimmer = wrappers
    patched = ["draw_arms", "stroke", "line_glyph", "swimmer_cache"]
    state = {"lib": lib, "lib_path": lib_path,
             "originals": originals, "wrappers": wrappers,
             "patched": patched}
    if getattr(lib, "_reef_v2", False):
        grid_wrap = _make_grid(lc, lib, lc.grid, strict)
        if grid_wrap is not None:
            state["orig_grid"] = lc.grid
            state["grid_wrap"] = grid_wrap
            lc.grid = grid_wrap
            patched.append("grid_native")
    if getattr(lib, "_reef_anemone", False) \
            and not os.environ.get("REEF_FASTPAINT_NO_ANEMONE"):
        state["orig_anemone_step"] = lc.Anemone.step
        state["anemone_step_wrap"] = _make_anemone_step(
            lc, lib, lc.Anemone.step, strict)
        lc.Anemone.step = state["anemone_step_wrap"]
        patched.append("anemone_native")
    if getattr(lib, "_reef_v3", False) \
            and not os.environ.get("REEF_FASTPAINT_NO_VISION"):
        state["orig_vision"] = lc.LiveSim._vision
        state["vision_wrap"] = _make_vision(
            lc, lib, lc.LiveSim._vision, strict)
        lc.LiveSim._vision = state["vision_wrap"]
        patched.append("vision_native")
    lc._reef_fastpaint = state
    if reef_module is not None:
        _patch_reef(lc, lib, reef_module, strict, state)
    return {"installed": True, "patched": state.get("patched", patched),
            "lib": lib_path}


def _patch_reef(lc, lib, rf, strict, state):
    """Native minnows + streamlined reef cell/projector helpers."""
    if not getattr(lib, "_reef_v2", False):
        return
    try:
        orig = {
            "_draw_minnows": rf._draw_minnows,
            "_put": rf._put,
            "_put_force": rf._put_force,
            "project": rf.ReefProjector.project,
            "projector_init": rf.ReefProjector.__init__,
            "state": rf.ReefSim.state,
        }
        wrap = {
            "_draw_minnows": _make_minnows(lc, lib, rf, strict),
            "_put": _make_put(lc, rf, False),
            "_put_force": _make_put(lc, rf, True),
            "project": _make_projector_project(lc, rf, orig["project"]),
            "projector_init": _make_projector_init(
                lc, rf, orig["projector_init"]),
            "state": _make_state_cache(rf, orig["state"]),
        }
        if getattr(lib, "_reef_v3", False) \
                and not os.environ.get("REEF_FASTPAINT_NO_STEER"):
            orig["steer"] = rf.Minnow.steer
            wrap["steer"] = _make_steer(lc, lib, rf, orig["steer"],
                                        strict)
            rf.Minnow.steer = wrap["steer"]
            state["patched"] = state.get("patched", []) + [
                "minnow_steer_native"]
        rf._draw_minnows = wrap["_draw_minnows"]
        rf._put = wrap["_put"]
        rf._put_force = wrap["_put_force"]
        rf.ReefProjector.project = wrap["project"]
        rf.ReefProjector.__init__ = wrap["projector_init"]
        rf.ReefSim.state = wrap["state"]
        state["reef_module"] = rf
        state["reef_originals"] = orig
        state["reef_wrappers"] = wrap
        state["reef_patched"] = True
        state["patched"] = state.get("patched", []) + [
            "minnows_native", "reef_put", "reef_projector"]
    except Exception:
        if strict:
            raise


def uninstall(lc):
    """Restore the original paint functions.  Returns True if patched."""
    state = getattr(lc, "_reef_fastpaint", None)
    if state is None:
        return False
    orig = state["originals"]
    wrap = state["wrappers"]
    if lc.draw_arms is wrap[0]:
        lc.draw_arms = orig[0]
    if lc.stroke is wrap[1]:
        lc.stroke = orig[1]
    if lc.line_glyph is wrap[2]:
        lc.line_glyph = orig[2]
    if len(wrap) > 3 and lc.swimmer is wrap[3]:
        lc.swimmer = orig[3]
    if "grid_wrap" in state and lc.grid is state["grid_wrap"]:
        lc.grid = state["orig_grid"]
    if "anemone_step_wrap" in state \
            and lc.Anemone.step is state["anemone_step_wrap"]:
        lc.Anemone.step = state["orig_anemone_step"]
    if "vision_wrap" in state \
            and lc.LiveSim._vision is state["vision_wrap"]:
        lc.LiveSim._vision = state["orig_vision"]
    rf = state.get("reef_module")
    if rf is not None:
        ro, rw = state["reef_originals"], state["reef_wrappers"]
        if rf._draw_minnows is rw["_draw_minnows"]:
            rf._draw_minnows = ro["_draw_minnows"]
        if rf._put is rw["_put"]:
            rf._put = ro["_put"]
        if rf._put_force is rw["_put_force"]:
            rf._put_force = ro["_put_force"]
        if rf.ReefProjector.project is rw["project"]:
            rf.ReefProjector.project = ro["project"]
        if rf.ReefProjector.__init__ is rw["projector_init"]:
            rf.ReefProjector.__init__ = ro["projector_init"]
        if rf.ReefSim.state is rw["state"]:
            rf.ReefSim.state = ro["state"]
        if "steer" in rw and rf.Minnow.steer is rw["steer"]:
            rf.Minnow.steer = ro["steer"]
    del lc._reef_fastpaint
    return True
