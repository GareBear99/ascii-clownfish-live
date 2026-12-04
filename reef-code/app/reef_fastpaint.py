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
    return lib


def _ptr(arr):
    # int address; the c_void_p argtypes convert it.  (data_as() costs
    # ~5 us a pointer on this VM, which would dominate stroke().)
    return arr.ctypes.data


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


def install(lc, build_if_missing=True):
    """Patch lc's paint primitives with the native versions.

    Returns a dict: {"installed": True, "patched": [...], "lib": path}
    or {"installed": False, "fallback": True, "reason": ...} with lc
    left exactly as it was.  Safe to call twice.
    """
    state = getattr(lc, "_reef_fastpaint", None)
    if state is not None:
        return {"installed": True, "already": True,
                "patched": ["draw_arms", "stroke", "line_glyph", "swimmer_cache"],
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
        # Exact same-instant cache: swimmer(t) advances the sim to t
        # then recomputes state+vision. Repeated calls at the same t
        # with the sim already there return the identical state, so
        # cache that one instant (keyed by sim identity + time) and
        # hand back a shallow copy. Any advance misses and recomputes.
        sim = getattr(lc, "SIM", None)
        key = (id(sim), float(t))
        hit = cache.get("key") == key and sim is not None \
            and abs(getattr(sim, "time", -1) - float(t)) < 1e-9
        if hit:
            return dict(cache["state"])
        state = orig_swimmer(t)
        cache.clear()
        cache["key"] = (id(sim), float(t))
        cache["state"] = state
        return dict(state)

    wrappers = wrappers + (swimmer,)
    lc.draw_arms, lc.stroke, lc.line_glyph, lc.swimmer = wrappers
    lc._reef_fastpaint = {"lib": lib, "lib_path": lib_path,
                          "originals": originals, "wrappers": wrappers}
    return {"installed": True,
            "patched": ["draw_arms", "stroke", "line_glyph", "swimmer_cache"],
            "lib": lib_path}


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
    del lc._reef_fastpaint
    return True
