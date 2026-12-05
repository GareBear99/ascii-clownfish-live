# The Reef Code — native featherweight shell

One native binary. No Electron, no Node, no Python sidecar, no browser.

- Sim + glyph paint in C (`src/reef_*.c`), ported from the verified
  web port (`docs/reef.js` in the clownfish repo), which mirrors the
  Python engine: clownfish with his own memory, minnow school with
  ONE collective bank, anemone, lazy camera, morsel feeding
  (whole school pings to devour; non-nibblers graze plankton;
  fed minnows never touch plankton).
- GL glyph-atlas draw, one dynamic vertex buffer, dirty-cell
  tracking, scale-aware glow (crisp zoomed out).
- Adaptive cadence: 60 fps watched, 4 fps hidden/paused-idle,
  backlog dropped — latest frame wins.
- Black glass default, bright glass option (`t`), phone-sized
  windowed (540×1006), fullscreen fills (green dot / `f`),
  zoom − 100% + (40–300%), cameras clownfish/minnows/full
  (`1/2/3`), code panel (`c`), pause (space), minnows −/+,
  jellyfish · coming. Settings + life/bank persist in the
  data dir (`settings.txt`, `reef-native-life.txt`).

## Build

macOS (Intel x64 / arm64):

    ./build-mac.sh            # builds TheReefCode + "The Reef Code.app"
    ./build-mac.sh x86_64     # force Intel

Linux (X11/GL):

    make                      # ./the-reef-code

Windows path: same C core + shell; platform file to add is a
Win32/WGL window (main_win.c) mirroring main_linux.c — core,
atlas, layout and controls are already platform-free.

## Run / bench

    ./the-reef-code [--data-dir DIR] [--seed 7]
    ./the-reef-code --bench 180 preview/native-bench.ppm

Bench is headless: steps + paints N×60 frames, prints fps,
ms/frame, feeding/bank state, and writes a PPM screenshot.
