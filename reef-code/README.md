# The Reef Code

The clownfish and his school of minnows in a complete-glass terminal
window, like Lucid / Warp: one unified glass section — titlebar,
scene, code panel and controls all glass, the fish painted in letters
over it. **Black glass is the default**; the theme button (or the `t`
key) switches to the bright glass theme, and your choice is remembered.

Windowed, the app is phone-sized. Fullscreen — the green button, the
`f` key — it fills the whole screen: the engine widens its glyph grid
to the display, so there is no phone column sitting in black margins.
It is a clean app window of its own, not a browser tab.

This is the minnow build: one clownfish, seven minnows, one shared
memory bank, collective feeding. Nothing else is in the room yet — a
starfish is coming soon, and the jellyfish toggle in the controls is
reserved for her coming build.

## Download the desktop app

The original Electron desktop build is on the
[Releases page](https://github.com/GareBear99/ascii-clownfish-live/releases):
macOS DMG (Intel x64 and Apple Silicon arm64), Windows x64 zip, and
Linux x64 AppImage. Each download bundles its own Python sidecar and
reef engine — no Python or Node install needed. The builds are
unsigned, so macOS/Windows may warn on first launch
(right-click → Open on macOS).

## Run it from source (all systems)

You need Python 3 with numpy + Pillow, and Node.js for the app shell.

```sh
# from the repo root
cd reef-code/electron
npm install
npm start
```

That opens The Reef Code as its own window. The shell starts the
Python sidecar (`../app/reef_server.py`), which runs the repo's
`reef.py` unchanged and streams its frames into the glass. Life files
and settings live in the app's user-data folder, so the fish remember
between launches.

No Node? The sidecar alone runs anywhere Python does:

```sh
python3 reef-code/app/reef_server.py --camera clownfish
# open the printed http://127.0.0.1:<port>/ address
```

That is the same glass UI in a browser tab — handy for testing, but
the app window is the real thing.

On a Mac, `sh reef-code/setup-reef-code-mac.sh` puts a
**The Reef Code.app** launcher with its icon on your Desktop.

## Controls

- Camera: clownfish / minnows / full (`1` / `2` / `3`)
- Zoom: `−` / `100%` / `+`, 40%–300% in ×1.25 steps; click the
  percent or press `0` to reset (`+` / `−` keys too). Zoomed out, the
  glow shrinks with the fish so the letters stay crisp.
- Theme: black glass / bright glass (`t`), remembered.
- Code panel on/off (`c`), pause (space), fullscreen (`f` or the
  green button), minnows `−` / `+`.
- Camera, zoom, code panel and theme persist across launches.

## Speed

Triple atomic buffer SPSC everything: the clownfish is one unit, the
minnow school is one unit (one collective memory bank). Each unit has
a 3-slot triple-buffer snapshot channel and a bounded SPSC tick ring;
frames publish into a triple buffer and the window always takes the
latest complete frame — slow frames coalesce, nothing queues up,
nothing tears, nothing leaks. Commands ride a bounded ring to the sim.
Glyph painting has a compiled native hot path
(`app/native/reef_paint.c`, built on first run where a C compiler is
available) with an exact Python fallback.

Measured on the build machine, same seed: grid paint median
155.6 ms in Python → 94.6 ms native (about 6 → 11 frames a second,
paint only), and the native picture is bit-identical — same letters,
same ink. Glyph painting is still the wall; the fish body geometry is
the next native target.

## Honest packaging limits

This release ships the app as source: the Electron shell plus the
Python sidecar. There are no signed installers yet (no .dmg / .exe /
AppImage download) — `electron/package.json` carries the
electron-builder configuration for them, and a shipping build bundles
the sidecar per OS with PyInstaller. Until then: `npm install &&
npm start`, or the sidecar alone. The native paint library builds
itself on first run if a C compiler is present; without one, the exact
Python paint runs instead, just slower.
