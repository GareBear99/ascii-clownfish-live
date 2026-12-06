"use strict";
/* The Reef Code renderer: paints the engine's (chars, ink) grid
   on canvas with the same glow recipe as live_clownfish.paint —
   crisp glyphs over near/far blurred copies of themselves. */

const CW = 12, CH = 18;
const scene = document.getElementById("scene");
/* willReadFrequently:false keeps both canvases on the GPU path (we
   never read pixels back). desynchronized only on the offscreen
   glyph layer: it is never presented, so it cannot tear. The scene
   canvas stays compositor-synced — paints already land on rAF, and
   desync there could present a half-composited glow/crisp stack. */
const ctx = scene.getContext("2d", { willReadFrequently: false });
const glyphLayer = document.createElement("canvas");
const gtx = glyphLayer.getContext("2d",
  { willReadFrequently: false, desynchronized: true });
const noteEl = document.getElementById("note");
const handleEl = document.getElementById("handle");
const panelEl = document.getElementById("code-panel");
const wrapEl = document.getElementById("scene-wrap");
const statusEl = document.getElementById("status");
const countEl = document.getElementById("minnow-count");
const zoomEl = document.getElementById("btn-zoom-reset");
const codeBtn = document.getElementById("btn-code");
const pauseBtn = document.getElementById("btn-pause");
const zoomInBtn = document.getElementById("btn-zoom-in");
const zoomOutBtn = document.getElementById("btn-zoom-out");
const cameraBtns = [...document.querySelectorAll("[data-camera]")];

/* DOM writes only on change: textContent/classList writes force
   style/layout work even when the value is identical, so every
   per-frame write goes through these caches. ALL writers of an
   element must use them (statusEl included) or the cache goes
   stale and a later identical frame would skip restoring it. */
const textCache = new WeakMap();
function setText(el, value) {
  if (textCache.get(el) !== value) {
    textCache.set(el, value);
    el.textContent = value;
  }
}
const activeCache = new WeakMap();
function setActive(el, on) {
  on = Boolean(on);
  if (activeCache.get(el) !== on) {
    activeCache.set(el, on);
    el.classList.toggle("active", on);
  }
}

/* Dirty-cell state: previous frame's chars/ink bytes + dims. */
let prevChars = null, prevInk = null, prevRows = 0, prevCols = 0;
/* Panel/button state caches. prevCamera starts as a sentinel object
   so the first frame always syncs the buttons. */
let prevPanelStart = null, prevPanelLines = null, prevPanelShown = null;
let prevCamera = {};

function b64bytes(s) {
  const bin = atob(s);
  const out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
  return out;
}

function paint(frame) {
  const rows = frame.rows;
  const cols = frame.cols || 90;
  const height = rows * CH;
  /* Full glyph redraw on first frame, dims change, or any resize
     (resizing a canvas clears it and resets its context state). */
  let fullRedraw = prevChars === null || prevRows !== rows ||
    prevCols !== cols;
  if (glyphLayer.height !== height || glyphLayer.width !== cols * CW) {
    glyphLayer.width = cols * CW;
    glyphLayer.height = height;
    fullRedraw = true;
  }
  /* Fullscreen asks the engine for a wider grid matching the scene
     aspect, so this uniform fit fills width and height — no phone
     column in black margins (Gary's screenshot, 2026-12-04). */
  const viewW = Math.max(1, wrapEl.clientWidth);
  const viewH = Math.max(1, wrapEl.clientHeight);
  const dpr = Math.min(2, window.devicePixelRatio || 1);
  const backW = Math.round(viewW * dpr), backH = Math.round(viewH * dpr);
  if (scene.width !== backW || scene.height !== backH) {
    scene.width = backW;
    scene.height = backH;
    fullRedraw = true;
  }
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  const fit = Math.min(viewW / (cols * CW), viewH / height);
  const drawW = cols * CW * fit, drawH = height * fit;
  const drawX = (viewW - drawW) / 2, drawY = (viewH - drawH) / 2;
  const chars = b64bytes(frame.chars);
  const ink = b64bytes(frame.ink);
  if (fullRedraw) {
    prevChars = new Uint8Array(rows * cols);
    prevInk = new Uint8Array(rows * cols * 3);
    prevRows = rows;
    prevCols = cols;
    gtx.clearRect(0, 0, glyphLayer.width, height);
  }
  gtx.font = '20px ui-monospace, "SF Mono", Menlo, Consolas, monospace';
  gtx.textBaseline = "alphabetic";
  /* Dirty cells only: a cell repaints iff its char byte or any ink
     byte changed (exact byte compare). Changed cells clear their
     own rect, then fillText if they now hold a glyph. */
  let lastInkKey = -1;
  for (let r = 0; r < rows; r++) {
    const rowBase = r * cols, y = r * CH;
    for (let c = 0; c < cols; c++) {
      const i = rowBase + c, i3 = i * 3;
      const g = chars[i] || 0;
      const ir = ink[i3] || 0, ig = ink[i3 + 1] || 0, ib = ink[i3 + 2] || 0;
      if (!fullRedraw && prevChars[i] === g &&
          prevInk[i3] === ir && prevInk[i3 + 1] === ig &&
          prevInk[i3 + 2] === ib)
        continue;
      prevChars[i] = g;
      prevInk[i3] = ir; prevInk[i3 + 1] = ig; prevInk[i3 + 2] = ib;
      if (!fullRedraw) gtx.clearRect(c * CW, y, CW, CH);
      if (!g) continue;
      const inkKey = (ir << 16) | (ig << 8) | ib;
      if (inkKey !== lastInkKey) {
        gtx.fillStyle = `rgb(${ir},${ig},${ib})`;
        lastInkKey = inkKey;
      }
      gtx.fillText(String.fromCharCode(g + 32), c * CW, y + 15);
    }
  }
  ctx.globalCompositeOperation = "source-over";
  ctx.filter = "none";
  ctx.globalAlpha = 1;
  /* Complete glass: no opaque black scene box. The glyphs and glow
     paint over the unified Lucid/Warp glass section behind them. */
  ctx.clearRect(0, 0, viewW, viewH);
  /* Glow: near + far, like paint()'s GLOW_NEAR/GLOW_FAR — but scale-
     aware. Zoom is engine camera zoom: zoomed out the fish occupies
     fewer glyph cells while a fixed 7px/22px blur stays full size, so
     the halo swamps the glyphs and clarity goes (Gary, 2026-12-04).
     Shrink blur radius and strength with the effective camera scale
     (full camera base is 0.45), and reinforce the crisp pass at low
     zoom to restore stroke density lost to canvas downscaling.
     At effective scale >= 1 the recipe is exactly as before. */
  const st0 = frame.state;
  const eff = (st0.zoom || 1) * (st0.camera === "full" ? 0.45 : 1);
  const gs = Math.min(1, eff * Math.max(.45, fit));
  ctx.globalCompositeOperation = "lighter";
  try {
    ctx.filter = `blur(${(7 * gs).toFixed(2)}px)`;
    ctx.globalAlpha = 0.5 * (0.35 + 0.65 * gs);
    ctx.drawImage(glyphLayer, drawX, drawY, drawW, drawH);
    ctx.filter = `blur(${(22 * gs).toFixed(2)}px)`;
    ctx.globalAlpha = 0.35 * gs;
    ctx.drawImage(glyphLayer, drawX, drawY, drawW, drawH);
  } catch (e) { /* older webview without canvas filter: crisp only */ }
  ctx.filter = "none";
  ctx.globalAlpha = 1;
  ctx.globalCompositeOperation = "source-over";
  ctx.drawImage(glyphLayer, drawX, drawY, drawW, drawH);
  if (gs < 1) {
    ctx.globalAlpha = (1 - gs) * 0.55;
    ctx.drawImage(glyphLayer, drawX, drawY, drawW, drawH);
    ctx.globalAlpha = 1;
  }

  setText(noteEl, frame.note);
  setText(handleEl, frame.handle);
  if (frame.panel) {
    if (prevPanelShown !== true) {
      prevPanelShown = true;
      panelEl.classList.remove("hidden");
    }
    /* innerHTML rebuild (parse + layout) only when start/lines
       actually change; compare elementwise, no join allocation. */
    const lines = frame.panel.lines;
    let panelSame = prevPanelLines !== null &&
      prevPanelStart === frame.panel.start &&
      prevPanelLines.length === lines.length;
    if (panelSame)
      for (let j = 0; j < lines.length; j++)
        if (prevPanelLines[j] !== lines[j]) { panelSame = false; break; }
    if (!panelSame) {
      prevPanelStart = frame.panel.start;
      prevPanelLines = lines.slice();
      panelEl.innerHTML = lines.map((line, j) => {
        const cls = j === 0 ? "first"
          : line.trimStart().startsWith("#") ? "comment" : "code";
        const esc = line.replace(/&/g, "&amp;").replace(/</g, "&lt;");
        return `<span class="ln">${frame.panel.start + j}</span>` +
               `<span class="${cls}">${esc}</span>`;
      }).join("\n");
    }
  } else if (prevPanelShown !== false) {
    prevPanelShown = false;
    panelEl.classList.add("hidden");
  }
  const st = frame.state, school = st.school;
  setText(countEl, `${school.n} minnows`);
  setText(statusEl,
    `clownfish ${st.clownfish_mode} · minnows ${school.mode} · ` +
    `devoured ${school.devoured} · plankton ${school.plankton_total} · ` +
    `bank ${school.bank.food_spots}/${school.bank.plankton_spots}`);
  if (prevCamera !== st.camera) {
    prevCamera = st.camera;
    cameraBtns.forEach((b) =>
      setActive(b, b.dataset.camera === st.camera));
  }
  setActive(codeBtn, st.code);
  setActive(pauseBtn, st.paused);
  setText(pauseBtn, st.paused ? "resume" : "pause");
  const zoom = st.zoom || 1;
  setText(zoomEl, `${Math.round(zoom * 100)}%`);
  setActive(zoomEl, zoom !== 1);
  const zoomInOff = zoom >= 3, zoomOutOff = zoom <= 0.4;
  if (zoomInBtn.disabled !== zoomInOff) zoomInBtn.disabled = zoomInOff;
  if (zoomOutBtn.disabled !== zoomOutOff) zoomOutBtn.disabled = zoomOutOff;
}

async function command(cmd) {
  try {
    await fetch("/command", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(cmd),
    });
  } catch (e) { setText(statusEl, "lost the reef sidecar"); }
}

document.querySelectorAll("[data-camera]").forEach((b) =>
  b.addEventListener("click", () =>
    command({ action: "camera", camera: b.dataset.camera })));
document.getElementById("btn-code").addEventListener("click", () =>
  command({ action: "code" }));
document.getElementById("btn-pause").addEventListener("click", () =>
  command({ action: "pause" }));
document.getElementById("btn-minnow-plus").addEventListener("click", () =>
  command({ action: "minnows", delta: 1 }));
document.getElementById("btn-minnow-minus").addEventListener("click", () =>
  command({ action: "minnows", delta: -1 }));
document.getElementById("btn-zoom-in").addEventListener("click", () =>
  command({ action: "zoom", delta: 1 }));
document.getElementById("btn-zoom-out").addEventListener("click", () =>
  command({ action: "zoom", delta: -1 }));
zoomEl.addEventListener("click", () =>
  command({ action: "zoom", reset: true }));
/* Keyboard: 1/2/3 camera, +/-/0 zoom, space pause, c code, f full. */
document.addEventListener("keydown", (e) => {
  if (e.metaKey || e.ctrlKey || e.altKey) return;
  const k = e.key.toLowerCase();
  if (e.key === "+" || e.key === "=")
    command({ action: "zoom", delta: 1 });
  else if (e.key === "-" || e.key === "_")
    command({ action: "zoom", delta: -1 });
  else if (e.key === "0")
    command({ action: "zoom", reset: true });
  else if (e.key === "1")
    command({ action: "camera", camera: "clownfish" });
  else if (e.key === "2")
    command({ action: "camera", camera: "minnows" });
  else if (e.key === "3")
    command({ action: "camera", camera: "full" });
  else if (e.key === " ") {
    e.preventDefault();
    command({ action: "pause" });
  } else if (k === "c")
    command({ action: "code" });
});

/* Window dots. In Electron the shell owns the native window; in a
   browser (the live mini run) there is no bridge, so the green dot
   must drive the Fullscreen API itself — it used to call a missing
   bridge.maximize() and silently do nothing (Gary, 2026-12-04). */
const bridge = window.reefGlass || {};
if (bridge.fullscreen) document.body.classList.add("electron");
const maxDot = document.getElementById("dot-max");

let viewportTimer = null;
function sendViewport() {
  clearTimeout(viewportTimer);
  viewportTimer = setTimeout(() => {
    const on = document.body.classList.contains("fullscreen");
    command({ action: "viewport", fullscreen: on,
              width: wrapEl.clientWidth, height: wrapEl.clientHeight });
  }, 60);
}

function setFullscreenUi(on) {
  document.body.classList.toggle("fullscreen", on);
  maxDot.setAttribute("aria-pressed", String(on));
  maxDot.title = on ? "Exit full screen (f)" : "Full screen (f)";
  maxDot.setAttribute("aria-label", maxDot.title);
  requestAnimationFrame(sendViewport);
}

if (window.ResizeObserver)
  new ResizeObserver(() => {
    if (document.body.classList.contains("fullscreen")) sendViewport();
  }).observe(wrapEl);

async function toggleFullscreen() {
  try {
    if (bridge.fullscreen) {
      bridge.fullscreen();
    } else if (document.fullscreenElement) {
      await document.exitFullscreen();
    } else {
      await document.documentElement.requestFullscreen(
        { navigationUI: "hide" });
    }
  } catch (e) {
    /* Some browsers reject the options form; retry plain, then say so. */
    try {
      if (!document.fullscreenElement)
        await document.documentElement.requestFullscreen();
    } catch (e2) {
      setText(statusEl, "full screen was refused by the browser");
    }
  }
}

document.addEventListener("fullscreenchange", () =>
  setFullscreenUi(Boolean(document.fullscreenElement)));
if (bridge.onFullscreenChanged)
  bridge.onFullscreenChanged(setFullscreenUi);

document.getElementById("dot-close").addEventListener("click", () => {
  if (bridge.close) bridge.close();
  else window.close();
});
document.getElementById("dot-min").addEventListener("click", () => {
  if (bridge.minimize) bridge.minimize();
  else setText(statusEl, "minimise needs the Reef app window");
});
maxDot.addEventListener("click", toggleFullscreen);
document.addEventListener("keydown", (e) => {
  if (e.metaKey || e.ctrlKey || e.altKey) return;
  if (e.key === "f" || e.key === "F") toggleFullscreen();
});

/* Theme: BLACK glass default (Gary: "Black" / "glass"); the bright
   glass stays as the selectable BRIGHT theme option ("have that as
   the bright theme option"). Toggle button or t; choice persists. */
const themeBtn = document.getElementById("btn-theme");
function applyTheme(name) {
  const bright = name === "bright";
  document.body.classList.toggle("theme-bright", bright);
  themeBtn.textContent = bright ? "bright" : "black";
  themeBtn.classList.toggle("active", bright);
  themeBtn.setAttribute("aria-pressed", String(bright));
  try { localStorage.setItem("reef-code-theme", bright ? "bright" : "black"); }
  catch (e) { /* private mode: theme just won't persist */ }
}
applyTheme((() => {
  try { return localStorage.getItem("reef-code-theme"); }
  catch (e) { return null; }
})() || "black");
function toggleTheme() {
  applyTheme(document.body.classList.contains("theme-bright")
    ? "black" : "bright");
}
themeBtn.addEventListener("click", toggleTheme);
document.addEventListener("keydown", (e) => {
  if (e.metaKey || e.ctrlKey || e.altKey) return;
  if (e.key === "t" || e.key === "T") toggleTheme();
});

/* SSE coalescing: keep only the latest frame and paint it on the
   next animation frame. If frames arrive faster than paints run,
   intermediates are dropped (counted, no UI), never queued — the
   raw string is held so dropped frames aren't even JSON-parsed. */
let pendingFrameData = null, rafScheduled = false, droppedFrames = 0;
function schedulePaint(data) {
  if (pendingFrameData !== null) droppedFrames++;
  pendingFrameData = data;
  if (!rafScheduled) {
    rafScheduled = true;
    requestAnimationFrame(() => {
      rafScheduled = false;
      const latest = pendingFrameData;
      pendingFrameData = null;
      if (latest !== null) paint(JSON.parse(latest));
    });
  }
}

const source = new EventSource("/frames");
source.onmessage = (ev) => schedulePaint(ev.data);
source.onerror = () => { setText(statusEl, "reconnecting to the reef…"); };
