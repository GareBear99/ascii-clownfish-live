# The Reef Code — web version

Play it here: **https://garebear99.github.io/ascii-clownfish-live/**

The same living reef as the app window, running entirely in the browser:
one clownfish, his school of minnows, plankton and wake, black glass.
No server, no sidecar — `index.html`, `style.css` and `reef.js` are the
whole thing, served as static files by GitHub Pages from this folder.

The clownfish chooses (hunt or ignore, rest or pass by) from what he sees
and what he remembers. The minnows school together, share one memory bank,
devour a food piece only when the whole school has pinged a nibble on it,
and graze plankton when they missed the piece. Memory lives in your
browser's local storage, so they pick up where they left off.

Opens fullscreened, filling the tab, code panel off by default.
Controls: cameras (clownfish / minnows / full, keys `1` `2` `3`), zoom
40–300% (`+` `-` `0`), code panel (`c`, off by default), pause (space), minnow count,
black / bright glass (`t`), fullscreen (`f` or the green dot). The
jellyfish toggle is in the window, waiting for her coming build.

The fps counter counts actual paints — what it says is what your
browser is actually painting. Rendering is featherweight like the
native shell: one WebGL glyph-atlas draw per frame, exact 1:1 cells
in fullscreen, no blur filters over the live canvas. Add
`?renderer=canvas` for the Canvas2D fallback.

Quality adapts to the device: four tiers (full / balanced / low /
potato, named in the status line) trade grid size, point density,
glow, resolution and paint rate against measured frame time, so a
phone or a low-end laptop stays smooth instead of clunking. The
tier is remembered between visits; `?quality=0..3` pins one.
