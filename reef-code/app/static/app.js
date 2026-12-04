"use strict";
/* The Reef Code renderer: paints the engine's (chars, ink) grid
   on canvas with the same glow recipe as live_clownfish.paint —
   crisp glyphs over near/far blurred copies of themselves. */

const CW = 12, CH = 18;
const scene = document.getElementById("scene");
const ctx = scene.getContext("2d");
const glyphLayer = document.createElement("canvas");
const gtx = glyphLayer.getContext("2d");
const noteEl = document.getElementById("note");
const handleEl = document.getElementById("handle");
const panelEl = document.getElementById("code-panel");
const wrapEl = document.getElementById("scene-wrap");
const statusEl = document.getElementById("status");
const countEl = document.getElementById("minnow-count");
const zoomEl = document.getElementById("btn-zoom-reset");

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
  if (glyphLayer.height !== height || glyphLayer.width !== cols * CW) {
    glyphLayer.width = cols * CW;
    glyphLayer.height = height;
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
  }
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  const fit = Math.min(viewW / (cols * CW), viewH / height);
  const drawW = cols * CW * fit, drawH = height * fit;
  const drawX = (viewW - drawW) / 2, drawY = (viewH - drawH) / 2;
  const chars = b64bytes(frame.chars);
  const ink = b64bytes(frame.ink);
  gtx.clearRect(0, 0, glyphLayer.width, height);
  gtx.font = '20px ui-monospace, "SF Mono", Menlo, Consolas, monospace';
  gtx.textBaseline = "alphabetic";
  let lastFill = "";
  for (let r = 0; r < rows; r++) {
    for (let c = 0; c < cols; c++) {
      const i = r * cols + c;
      const g = chars[i];
      if (!g) continue;
      const fill = `rgb(${ink[i * 3]},${ink[i * 3 + 1]},${ink[i * 3 + 2]})`;
      if (fill !== lastFill) { gtx.fillStyle = fill; lastFill = fill; }
      gtx.fillText(String.fromCharCode(g + 32), c * CW, r * CH + 15);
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

  noteEl.textContent = frame.note;
  handleEl.textContent = frame.handle;
  if (frame.panel) {
    panelEl.classList.remove("hidden");
    panelEl.innerHTML = frame.panel.lines.map((line, j) => {
      const cls = j === 0 ? "first"
        : line.trimStart().startsWith("#") ? "comment" : "code";
      const esc = line.replace(/&/g, "&amp;").replace(/</g, "&lt;");
      return `<span class="ln">${frame.panel.start + j}</span>` +
             `<span class="${cls}">${esc}</span>`;
    }).join("\n");
  } else {
    panelEl.classList.add("hidden");
  }
  const st = frame.state, school = st.school;
  countEl.textContent = `${school.n} minnows`;
  statusEl.textContent =
    `clownfish ${st.clownfish_mode} · minnows ${school.mode} · ` +
    `devoured ${school.devoured} · plankton ${school.plankton_total} · ` +
    `bank ${school.bank.food_spots}/${school.bank.plankton_spots}`;
  document.querySelectorAll("[data-camera]").forEach((b) =>
    b.classList.toggle("active", b.dataset.camera === st.camera));
  document.getElementById("btn-code").classList.toggle("active", st.code);
  document.getElementById("btn-pause").classList.toggle("active", st.paused);
  document.getElementById("btn-pause").textContent =
    st.paused ? "resume" : "pause";
  const zoom = st.zoom || 1;
  zoomEl.textContent = `${Math.round(zoom * 100)}%`;
  zoomEl.classList.toggle("active", zoom !== 1);
  document.getElementById("btn-zoom-in").disabled = zoom >= 3;
  document.getElementById("btn-zoom-out").disabled = zoom <= 0.4;
}

async function command(cmd) {
  try {
    await fetch("/command", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(cmd),
    });
  } catch (e) { statusEl.textContent = "lost the reef sidecar"; }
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
      statusEl.textContent = "full screen was refused by the browser";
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
  else statusEl.textContent = "minimise needs the Reef app window";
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

const source = new EventSource("/frames");
source.onmessage = (ev) => paint(JSON.parse(ev.data));
source.onerror = () => { statusEl.textContent = "reconnecting to the reef…"; };
