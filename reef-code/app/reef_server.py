"""The Reef Code sidecar: the existing reef simulation, unchanged,
served into a glass window (Electron shell, or any browser for testing).

The window is a window. This process imports reef-build/reef.py
read-only, runs it in the minnow profile (clownfish + minnows, no sand
patch, no Carlos, no starfish, no Gill), and streams the engine's own
(chars, ink) grid frames to the glass UI over localhost SSE. It never
writes reef-counts.json and never touches reef-build life files; the
family's life files live in this window's data dir.

Run:
    python3 app/reef_server.py [--port 0] [--camera minnows]
                               [--data-dir DIR] [--seed 7]
                               [--timescale 1] [--no-code] [--zoom 1]
    --jellyfish   reserved: her toggle is the coming build

Speed architecture (Gary, 2026-12-04): triple atomic buffer SPSC
everything — clownfish is one unit, minnows are one (collective
bank), starfish is one (lineage); each unit has one triple-buffer
snapshot channel + one bounded SPSC tick ring (reef_spsc.py).
Frames publish into a triple buffer (latest complete frame wins,
slow clients coalesce, nothing queues or leaks); commands travel a
bounded SPSC ring and are applied by the sim producer between
steps. Glyph paint uses the compiled native hot path when built
(reef_fastpaint.py), exact-equivalent, Python fallback otherwise.

Endpoints (127.0.0.1 only):
    GET  /          the glass UI
    GET  /frames    SSE stream of grid frames (base64 chars + ink)
    GET  /state     sim state JSON
    GET  /health    {"ok": true, ...}
    POST /command   {"action": "camera"|"code"|"pause"|"minnows"|
                     "zoom"|"jellyfish"|"shutdown", ...}
"""
import argparse
import base64
import gc
import json
import os
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from reef_spsc import SPSCRing, TripleBuffer, UnitChannels
try:
    import reef_fastpaint
    _FASTPAINT_IMPORT_ERROR = None
except Exception as _exc:  # accelerator, never a requirement
    reef_fastpaint = None
    _FASTPAINT_IMPORT_ERROR = "%s: %s" % (type(_exc).__name__, _exc)
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
STATIC = os.path.join(HERE, "static")

# the minnow build: who is in the room. No sand patch (the bed draws
# only with a starfish), no Carlos, no starfish, no Gill, no mussels.
MINNOW_PROFILE = {"clownfish": 1, "minnows": 7, "starfish": 0,
                  "crab": 0, "idol": 0, "mussels": 0}
CAMERAS = ("clownfish", "minnows", "full")
# zoom is a view-only multiplier over each camera's base zoom
# (clownfish/minnows 1.0, full 0.45); the sim never sees it.
ZOOM_MIN, ZOOM_MAX, ZOOM_STEP = 0.4, 3.0, 1.25
CAMERA_BASE_ZOOM = {"clownfish": 1.0, "minnows": 1.0, "full": 0.45}


def _find_reef_dir(explicit=None):
    cands = [explicit, os.environ.get("REEF_DIR"),
             os.path.join(HERE, "..", "..", "reef-build"),
             os.path.expanduser("~/workspace/reef-build"),
             os.path.join(HERE, "reef")]  # bundled layout (packaging)
    for c in cands:
        if c and os.path.isfile(os.path.join(c, "reef.py")):
            return os.path.abspath(c)
    raise SystemExit("reef.py not found; pass --reef-dir or set REEF_DIR")


class ReefGlassSim:
    """The reef sim behind the glass: profile, camera, frames, commands.

    Behaviour is the engine's, untouched. The only display change is
    the reef HUD row: the engine always names starfish/mussels even at
    zero, so in the minnow profile the window rewrites that one row to
    name only who is in the room. reef.py itself is never edited.
    """

    def __init__(self, reef_dir, data_dir, seed=7, camera="minnows",
                 code=True, minnows=7, zoom=1.0):
        sys.path.insert(0, reef_dir)
        import reef as rf
        self.rf = rf
        self.lc = rf.lc
        os.makedirs(data_dir, exist_ok=True)
        counts = dict(MINNOW_PROFILE, minnows=int(minnows))
        self.sim = rf.ReefSim(
            seed=seed,
            life_path=os.path.join(data_dir, "reef-life.jsonl"),
            counts=counts,
            clownfish_life_path=os.path.join(data_dir,
                                             "clownfish-life.jsonl"))
        self.camera = camera
        self.zoom = max(ZOOM_MIN, min(ZOOM_MAX, float(zoom)))
        self.code = bool(code)
        self.paused = False
        self.data_dir = data_dir
        self.viewport = {"fullscreen": False, "width": None,
                         "height": None, "cols": int(self.lc.COLS),
                         "rows": int(self.lc.ROWS_CODE if self.code
                                     else self.lc.ROWS_FULL)}
        self._grid_defaults = {
            "W": self.lc.W, "H": self.lc.H, "COLS": self.lc.COLS,
            "ROWS_CODE": self.lc.ROWS_CODE,
            "ROWS_FULL": self.lc.ROWS_FULL,
            "LAYOUT": dict(self.lc.LAYOUT),
        }
        self._load_settings()
        self.lock = threading.Lock()
        # triple atomic buffer SPSC everything (Gary, 2026-12-04):
        # clownfish one, minnows one, starfish one.
        self.units = UnitChannels(tick_capacity=64)
        self.frames = TripleBuffer("frames")
        self.state_buffer = TripleBuffer("state")
        self.command_ring = SPSCRing("commands", 64, policy="reject")
        self._producer_running = False
        self._frame_seq = 0
        self._speed_write_at = 0.0
        self.speed = {"native_paint": False, "frame_ms": None,
                      "paint_ms": None, "fps": None, "sim_steps": 0}
        if _FASTPAINT_IMPORT_ERROR:
            self.speed["native_info"] = {
                "installed": False,
                "import_error": _FASTPAINT_IMPORT_ERROR}
        if reef_fastpaint is not None:
            try:
                info = reef_fastpaint.install(self.lc, reef_module=self.rf)
                self.speed["native_paint"] = bool(
                    info.get("installed", info.get("native")) if isinstance(info, dict) else info)
                self.speed["native_info"] = info if isinstance(
                    info, dict) else {"installed": bool(info)}
            except Exception as exc:  # fallback: exact Python paint
                self.speed["native_info"] = {"installed": False,
                                             "error": str(exc)}
        try:
            with open(os.path.join(self.data_dir, "native-info.json"),
                      "w") as fh:
                json.dump(self.speed, fh, indent=1, default=str)
        except Exception:
            pass
        self._apply_camera()

    def _apply_camera(self):
        base = CAMERA_BASE_ZOOM[self.camera] * self.zoom
        if self.camera == "minnows":
            self.rf.set_camera(target=lambda: self.sim.school.centre(),
                               zoom=base)
        elif self.camera == "full":
            self.rf.set_camera(target=[0.0, -0.5, 0.0], zoom=base)
        elif self.zoom == 1.0:
            self.rf.set_camera()  # engine's own lazy follow, exact
        else:
            # zoom only: engine camera still follows the clownfish
            # (cam_x/y/z/lead untouched), just closer or farther.
            self.rf.set_camera(target=None, zoom=base)

    def _settings_path(self):
        return os.path.join(self.data_dir, "settings.json")

    def _load_settings(self):
        """Camera/zoom/code persist across launches (Gary polish)."""
        try:
            with open(self._settings_path(), encoding="utf-8") as fh:
                saved = json.load(fh)
        except Exception:
            return
        if saved.get("camera") in CAMERAS:
            self.camera = saved["camera"]
        try:
            self.zoom = max(ZOOM_MIN, min(ZOOM_MAX,
                                          float(saved.get("zoom", self.zoom))))
        except Exception:
            pass
        if isinstance(saved.get("code"), bool):
            self.code = saved["code"]

    def _save_settings(self):
        try:
            tmp = self._settings_path() + ".tmp"
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump({"camera": self.camera, "zoom": self.zoom,
                           "code": self.code}, fh)
            os.replace(tmp, self._settings_path())
        except Exception:
            pass

    def _apply_viewport(self, cmd):
        """Fullscreen fills the display with a wider engine grid.

        Windowed is the original portrait grid exactly. Fullscreen
        asks the engine for enough columns/rows to match the scene
        aspect at native glyph size (12x18 cells), so the reef fills
        width and height with a wider field of view instead of a
        phone column centred in black margins. View only: the sim,
        camera, feeding and memory are untouched. Defaults restore
        exactly on exit.
        """
        lc = self.lc
        fullscreen = bool(cmd.get("fullscreen"))
        if not fullscreen:
            d = self._grid_defaults
            lc.W, lc.H, lc.COLS = d["W"], d["H"], d["COLS"]
            lc.ROWS_CODE = d["ROWS_CODE"]
            lc.ROWS_FULL = d["ROWS_FULL"]
            lc.LAYOUT = dict(d["LAYOUT"])
            self.viewport = {"fullscreen": False, "width": None,
                             "height": None, "cols": int(lc.COLS),
                             "rows": int(lc.ROWS_CODE if self.code
                                         else lc.ROWS_FULL)}
            return
        width = max(640.0, min(5120.0, float(cmd.get("width") or 1920)))
        height = max(400.0, min(2880.0, float(cmd.get("height") or 900)))
        cols = int(round(width / lc.CW))
        rows = int(round(height / lc.CH))
        cols = max(90, min(220, cols))
        rows = max(36, min(80, rows))
        # Projection scale/mid follow the row count so the fish keeps
        # its relative size and centre in the wider, shorter grid.
        scale = 660.0 * rows / 72.0
        mid = rows * lc.CH * 640.0 / 1296.0
        lc.COLS = cols
        lc.W = cols * lc.CW
        lc.H = rows * lc.CH
        lc.ROWS_CODE = rows
        lc.ROWS_FULL = rows
        lc.LAYOUT = dict(self._grid_defaults["LAYOUT"],
                         scale=(scale, scale), mid=(mid, mid))
        self.viewport = {"fullscreen": True, "width": int(width),
                         "height": int(height), "cols": cols,
                         "rows": rows}

    def state(self):
        # While the producer runs it owns the sim; HTTP readers take
        # the latest complete snapshot from the triple buffer instead
        # of locking against the paint. Direct callers (tests, the
        # producer itself) compute fresh.
        if self._producer_running and threading.current_thread() is not getattr(self, "_producer_thread", None):
            seq, snap = self.state_buffer.acquire(0)
            if snap is not None:
                return snap
        return self._state_fresh()

    def _state_fresh(self, st=None):
        if st is None:
            st = self.sim.state()
        else:
            st = dict(st)
        st["camera"] = self.camera
        st["zoom"] = round(self.zoom, 4)
        st["code"] = self.code
        st["paused"] = self.paused
        st["profile"] = "minnow"
        st["app"] = "The Reef Code"
        st["viewport"] = dict(self.viewport)
        st["plankton_by_fed"] = self.sim.school.plankton_by_fed
        st["speed"] = self.speed_stats()
        return st

    def speed_stats(self):
        return {**self.speed,
                "grid_stage_ms": getattr(self.lc, "_reef_stage_ms", {}),
                "frames": self.frames.stats(),
                "commands": self.command_ring.stats(),
                "units": self.units.stats()}

    def publish_units(self, st):
        # one snapshot + one tick per unit: clownfish one, minnows
        # one collective, starfish one. Carlos is a coded spectator
        # with no actions and no channel of his own.
        t = st["time"]
        self.units.publish_unit(
            "clownfish",
            {"mode": st["clownfish_mode"],
             "memories": st["clownfish_memories"], "t": t},
            ("tick", t, st["clownfish_mode"]))
        self.units.publish_unit("minnows", dict(st["school"]),
                                ("tick", t, st["school"]["mode"]))
        self.units.publish_unit("starfish", st["starfish"],
                                ("tick", t, (st["starfish"] or {}).get("mode")))

    def frame(self, t):
        """One glass frame at sim time t: the engine grid + panel + note."""
        lc, rf, sim = self.lc, self.rf, self.sim
        _t0 = time.perf_counter()
        sim.advance_to(t)
        _ta = time.perf_counter()
        chars, ink = rf.reef_grid(sim, t, code=self.code)
        _t1 = time.perf_counter()
        _now = time.monotonic()
        if _now - self._speed_write_at > 5.0:
            self._speed_write_at = _now
            try:
                with open(os.path.join(self.data_dir, "native-info.json"),
                          "w") as fh:
                    json.dump(self.speed_stats(), fh, indent=1,
                              default=str)
            except Exception:
                pass
        st = sim.state()
        self._frame_state = st
        _t2 = time.perf_counter()
        # HUD row 3, minnow profile: name only who is in the room.
        school = st["school"]
        line = (f"reef: clownfish {st['clownfish_mode']} | "
                f"minnows {school['mode']} {school['spread_rms']:.2f}m | "
                f"pings {school['piece_pings']}/{school['piece_needed']}")
        chars[3, :] = 0
        ink[3, :, :] = 0
        for c, ch in enumerate(line[:lc.COLS]):
            chars[3, c] = lc.glyph_id(ch)
            ink[3, c] = rf.REEF_HUD
        _fish = lc.SIM.fish
        note_st = {"hz": _fish.hz, "speed": _fish.speed()}
        panel = None
        if self.code:
            mark = lc.SECTIONS[lc.swimmer(t)["section"]]
            start = next(i for i, s in enumerate(lc.SOURCE)
                         if s.startswith(mark))
            panel = {"start": start + 1,
                     "lines": [s[:74] for s in
                               lc.SOURCE[start:start + 20]]}
        _t3 = time.perf_counter()
        _stages = self.speed.setdefault("stage_ms", {})
        for _name, _ms in (("sim_advance", (_ta - _t0) * 1000),
                           ("grid", (_t1 - _ta) * 1000),
                           ("state", (_t2 - _t1) * 1000),
                           ("panel_note", (_t3 - _t2) * 1000)):
            _prev = _stages.get(_name)
            _stages[_name] = round(_ms if _prev is None
                                   else 0.8 * _prev + 0.2 * _ms, 2)
        return {
            "t": round(float(t), 3),
            "rows": int(chars.shape[0]), "cols": int(chars.shape[1]),
            "chars": base64.b64encode(
                chars.astype("uint8").tobytes()).decode(),
            "ink": base64.b64encode(
                (ink.clip(0, 1) * 255).astype("uint8").tobytes()).decode(),
            "note": (f"tail {note_st['hz']:.1f} Hz   "
                     f"speed {note_st['speed']:.2f}   "
                     f"chars {int((chars > 0).sum())}"),
            "handle": lc.HANDLE,
            "panel": panel,
            "state": self._state_fresh(st),
        }

    def command(self, cmd):
        """Queue a window command on the bounded SPSC ring; the sim
        producer applies it between steps and acks. Without a running
        producer (tests) it applies directly. Returns (status, payload)."""
        if not self._producer_running:
            return self._apply_command(cmd)
        ack = threading.Event()
        holder = {}
        if not self.command_ring.push((cmd, ack, holder)):
            return 503, {"error": "command ring full; try again"}
        if not ack.wait(5.0):
            return 503, {"error": "command not applied in time"}
        return holder["result"]

    def drain_commands(self, limit=16):
        for cmd, ack, holder in self.command_ring.drain(limit):
            try:
                holder["result"] = self._apply_command(cmd)
            except Exception as exc:
                holder["result"] = (500, {"error": str(exc)})
            ack.set()

    def _apply_command(self, cmd):
        action = str(cmd.get("action", "")).lower()
        with self.lock:
            if action == "camera":
                cam = str(cmd.get("camera", "")).lower()
                if cam not in CAMERAS:
                    return 400, {"error": f"no camera {cam!r}",
                                 "cameras": list(CAMERAS)}
                self.camera = cam
                self._apply_camera()
            elif action == "zoom":
                if cmd.get("reset"):
                    self.zoom = 1.0
                elif "set" in cmd:
                    self.zoom = float(cmd["set"])
                elif "delta" in cmd:  # steps of ZOOM_STEP
                    self.zoom *= ZOOM_STEP ** int(cmd["delta"])
                elif "factor" in cmd:
                    self.zoom *= float(cmd["factor"])
                else:
                    return 400, {"error": "zoom needs delta, set, "
                                          "factor, or reset"}
                self.zoom = max(ZOOM_MIN, min(ZOOM_MAX, self.zoom))
                self._apply_camera()
            elif action == "code":
                self.code = bool(cmd.get("on", not self.code))
            elif action == "pause":
                self.paused = bool(cmd.get("on", not self.paused))
            elif action == "minnows":
                # counts control through the school's own add/remove;
                # reef-counts.json is never written by the window.
                school = self.sim.school
                if "set" in cmd:
                    want = max(0, min(30, int(cmd["set"])))
                    delta = want - len(school.fish)
                else:
                    delta = int(cmd.get("delta", 0))
                    want = max(0, min(30, len(school.fish) + delta))
                    delta = want - len(school.fish)
                if delta > 0:
                    school.add_fish(delta)
                    # register room entities for the newcomers exactly
                    # as ReefSim._register_room does at birth -- the
                    # room sync in ReefSim.step indexes them by id
                    # and a missing one killed the producer thread
                    room = self.sim.sim.room
                    for f in school.fish:
                        key = f"minnow_{f.idx + 1:03d}"
                        if key not in room.objects:
                            room.objects[key] = room._entity(
                                key, "minnow", list(f.p),
                                [0.0, 0.0, 0.0],
                                ["fish", "entity", "swim", "school",
                                 "live"], [0.16, 0.06, 0.06])
                elif delta < 0:
                    school.remove_fish(-delta)
                self.sim.counts["minnows"] = len(school.fish)
            elif action == "viewport":
                self._apply_viewport(cmd)
            elif action == "jellyfish":
                # reserved: trading the clownfish out with his
                # jellyfish is the coming build (dual unison toggle).
                return 409, {"error": "jellyfish toggle is the coming "
                                      "build; the window is ready for her"}
            else:
                return 400, {"error": f"unknown action {action!r}"}
            if action in ("camera", "zoom", "code"):
                self._save_settings()
            return 200, {"ok": True, "state": self._state_fresh()}

    def close(self):
        with self.lock:
            self.rf.set_camera()
            self.sim.close()


class FrameProducer(threading.Thread):
    """Sim producer: advances the family at wall-clock cadence,
    paints at a variable cadence (target 60 fps, adapting to paint
    cost — never a catch-up queue), and publishes each complete
    frame into the triple buffer. SSE consumers acquire the latest
    frame only; slow clients coalesce instead of piling up. Unit
    snapshots/ticks publish per frame on their SPSC channels."""

    TARGET_FPS = 60.0

    def __init__(self, glass, timescale=1.0):
        super().__init__(daemon=True)
        self.glass = glass
        self.timescale = float(timescale)
        self.stop_flag = False
        self._base_wall = time.monotonic()
        self._base_sim = glass.sim.time
        self._ema_ms = None
        self._frames_done = 0
        self._started_wall = None

    def _target_time(self):
        return self._base_sim + (time.monotonic() - self._base_wall) \
            * self.timescale

    def _produce_frame(self):
        glass = self.glass
        with glass.lock:
            # cap sim advance per frame at 2 steps: when paint
            # falls behind wall time the reef runs in slight
            # slow motion instead of spiralling into catch-up
            # debt (advance 6 steps -> later -> advance more).
            target = self._target_time()
            cap = glass.sim.time + 2.0 * glass.rf.STEP \
                * max(1.0, self.timescale)
            frame = glass.frame(max(min(target, cap),
                                    glass.sim.time))
            if target > cap:
                self._base_wall = time.monotonic()
                self._base_sim = glass.sim.time
            return frame

    def run(self):
        glass = self.glass
        glass._producer_thread = threading.current_thread()
        glass._producer_running = True
        # latency: cyclic GC pauses land mid-frame as 10-50 ms
        # spikes; freeze the startup heap, disable automatic
        # collection, collect gen0 periodically in the wait below
        gc.collect()
        gc.freeze()
        gc.disable()
        try:
            os.nice(-5)
        except Exception:
            pass
        self._started_wall = time.monotonic()
        deadline = time.monotonic()
        try:
            while not self.stop_flag:
                glass.drain_commands()
                if glass.paused:
                    self._base_wall = time.monotonic()
                    self._base_sim = glass.sim.time
                    time.sleep(0.02)
                    continue
                t0 = time.perf_counter()
                try:
                    frame = self._produce_frame()
                except Exception as exc:
                    # a dead producer is a silently frozen reef;
                    # record and keep going instead
                    glass.speed["producer_error"] = repr(exc)
                    time.sleep(0.05)
                    continue
                paint_ms = (time.perf_counter() - t0) * 1000.0
                self._ema_ms = paint_ms if self._ema_ms is None else \
                    0.8 * self._ema_ms + 0.2 * paint_ms
                self._frames_done += 1
                elapsed = max(time.monotonic() - self._started_wall, 1e-9)
                glass.speed.update({
                    "paint_ms": round(self._ema_ms, 2),
                    "frame_ms": round(paint_ms, 2),
                    "fps": round(self._frames_done / elapsed, 2),
                    "sim_steps": int(round(
                        glass.sim.time / glass.rf.STEP))})
                frame["state"]["speed"] = glass.speed_stats()
                _tp = time.perf_counter()
                glass.publish_units(frame["state"])
                glass.state_buffer.publish(frame["state"])
                glass.frames.publish(frame)
                _pub_ms = (time.perf_counter() - _tp) * 1000.0
                self._pub_ema = _pub_ms if getattr(
                    self, "_pub_ema", None) is None else \
                    0.8 * self._pub_ema + 0.2 * _pub_ms
                glass.speed["publish_ms"] = round(self._pub_ema, 2)
                # variable cadence, anchored deadline: aim at
                # TARGET_FPS; sleep overshoot is absorbed by the
                # next wait instead of permanently lowering the
                # rate (the old max(deadline, now) reset lost the
                # overshoot every frame: ~59.4 fps at 10 ms paint).
                # Lag beyond 2 periods drops the backlog (latest
                # wins, no catch-up spiral).  Final 0.4 ms spins:
                # sleep granularity alone can cost ~1 fps.
                deadline += 1.0 / self.TARGET_FPS
                now = time.monotonic()
                if deadline < now - 2.0 / self.TARGET_FPS:
                    deadline = now
                wait = deadline - now
                if self._frames_done % 600 == 0 and wait > 0.002:
                    gc.collect(0)
                if wait > 0.0012:
                    time.sleep(min(wait - 0.0012, 0.05))
                while time.monotonic() < deadline:
                    pass
                _over_ms = (time.monotonic() - deadline) * 1000.0
                self._over_ema = _over_ms if getattr(
                    self, "_over_ema", None) is None else \
                    0.8 * self._over_ema + 0.2 * _over_ms
                glass.speed["pace_overshoot_ms"] = round(
                    self._over_ema, 2)
        finally:
            glass._producer_running = False

    def wait_frame(self, after_seq, timeout=5.0):
        seq, frame = self.glass.frames.wait(after_seq, timeout)
        return seq, frame


def make_handler(glass, producer, server_ref):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *args):
            pass

        def _send(self, status, body, ctype="application/json"):
            data = body if isinstance(body, bytes) else body.encode()
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            path = self.path.split("?")[0]
            if path in ("/", "/index.html", "/style.css", "/app.js"):
                name = "index.html" if path in ("/", "/index.html") \
                    else path[1:]
                full = os.path.join(STATIC, name)
                if not os.path.isfile(full):
                    return self._send(404, '{"error":"not found"}')
                ctype = {"index.html": "text/html",
                         "style.css": "text/css",
                         "app.js": "text/javascript"}[name]
                with open(full, "rb") as fh:
                    return self._send(200, fh.read(), ctype)
            if path == "/health":
                return self._send(200, json.dumps(
                    {"ok": True, "app": "The Reef Code", "profile": "minnow",
                     "camera": glass.camera,
                     "speed": glass.speed_stats()}))
            if path == "/state":
                return self._send(200, json.dumps(glass.state()))
            if path == "/frames":
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Connection", "keep-alive")
                self.end_headers()
                seq = 0
                try:
                    while not producer.stop_flag:
                        seq, frame = producer.wait_frame(seq)
                        if frame is None:
                            continue
                        payload = f"data: {json.dumps(frame)}\n\n"
                        self.wfile.write(payload.encode())
                        self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError):
                    pass
                return
            return self._send(404, '{"error":"not found"}')

        def do_POST(self):
            if self.path.split("?")[0] != "/command":
                return self._send(404, '{"error":"not found"}')
            length = int(self.headers.get("Content-Length") or 0)
            try:
                cmd = json.loads(self.rfile.read(length) or b"{}")
            except ValueError:
                return self._send(400, '{"error":"bad json"}')
            if str(cmd.get("action", "")).lower() == "shutdown":
                self._send(200, '{"ok":true,"bye":true}')
                threading.Thread(target=server_ref[0].shutdown,
                                 daemon=True).start()
                return
            status, payload = glass.command(cmd)
            return self._send(status, json.dumps(payload))

    return Handler


def main(argv=None):
    ap = argparse.ArgumentParser(description="The Reef Code sidecar")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=0)
    ap.add_argument("--reef-dir", default=None)
    ap.add_argument("--data-dir",
                    default=os.path.join(HERE, "..", "data"))
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--camera", default="minnows", choices=CAMERAS)
    ap.add_argument("--minnows", type=int, default=7)
    ap.add_argument("--timescale", type=float, default=1.0)
    ap.add_argument("--no-code", action="store_true")
    ap.add_argument("--zoom", type=float, default=1.0,
                    help="start zoom multiplier (0.4-3.0, 1 = normal)")
    ap.add_argument("--jellyfish", action="store_true",
                    help="reserved: her toggle is the coming build")
    args = ap.parse_args(argv)
    if args.jellyfish:
        print("jellyfish: the coming build — the glass window is ready "
              "for her toggle, she is not in the room yet")
        return 2
    glass = ReefGlassSim(_find_reef_dir(args.reef_dir),
                         os.path.abspath(args.data_dir), seed=args.seed,
                         camera=args.camera, code=not args.no_code,
                         minnows=args.minnows, zoom=args.zoom)
    producer = FrameProducer(glass, timescale=args.timescale)
    server_ref = [None]
    server = ThreadingHTTPServer((args.host, args.port),
                                 make_handler(glass, producer, server_ref))
    server_ref[0] = server
    producer.start()
    host, port = server.server_address[:2]
    # the Electron shell parses this line
    print(f"REEF_GLASS_URL http://{host}:{port}/", flush=True)
    print(f"The Reef Code: minnow build, camera {args.camera}, "
          f"zoom {glass.zoom:g}x, "
          f"data {os.path.abspath(args.data_dir)} (Ctrl+C to stop)",
          flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        producer.stop_flag = True
        glass.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
