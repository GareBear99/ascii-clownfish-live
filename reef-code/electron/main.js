"use strict";
/* The Reef Code — Electron shell.
   Transparent frameless window with real glass (macOS vibrancy,
   Windows acrylic, CSS backdrop blur on Linux), loading the glass UI
   served by the Python sidecar, which runs the reef unchanged.
   Packaging: see package.json (electron-builder; mac x64 for Gary's
   Intel mini + arm64, Windows, Linux). The sidecar is bundled per OS
   with PyInstaller as an extraResource in the shipping build; in dev
   it runs from ../app with the system python3. */
const { app, BrowserWindow, ipcMain, screen } = require("electron");
const { spawn } = require("child_process");
const fs = require("fs");
const path = require("path");

app.setName("The Reef Code");

let win = null;
let sidecar = null;

function sidecarArgs() {
  const args = ["--port", "0", "--camera", "clownfish", "--zoom", "1",
    "--data-dir", process.env.REEF_DATA_DIR ||
      path.join(app.getPath("userData"), "reef")];
  const reefDir = process.env.REEF_DIR || (app.isPackaged
    ? path.join(process.resourcesPath, "engine")
    : path.join(__dirname, "..", "engine"));
  if (fs.existsSync(path.join(reefDir, "reef.py")))
    args.push("--reef-dir", reefDir);
  return args;
}

function sidecarCommand() {
  if (app.isPackaged) {
    const py = process.platform === "win32"
      ? path.join(process.resourcesPath, "sidecar", "python", "python.exe")
      : path.join(process.resourcesPath, "sidecar", "python", "bin", "python3");
    return {
      cmd: py,
      args: [path.join(process.resourcesPath, "app", "reef_server.py"),
             ...sidecarArgs()],
    };
  }
  return {
    cmd: process.env.REEF_PYTHON || "python3",
    args: [path.join(__dirname, "..", "app", "reef_server.py"),
           ...sidecarArgs()],
  };
}

function startSidecar() {
  return new Promise((resolve, reject) => {
    const { cmd, args } = sidecarCommand();
    sidecar = spawn(cmd, args, { stdio: ["ignore", "pipe", "pipe"] });
    let buf = "";
    const timer = setTimeout(
      () => reject(new Error("reef sidecar did not start")), 30000);
    sidecar.stdout.on("data", (chunk) => {
      buf += chunk.toString();
      const m = buf.match(/REEF_GLASS_URL (http:\/\/\S+)/);
      if (m) { clearTimeout(timer); resolve(m[1]); }
    });
    sidecar.stderr.on("data", (chunk) =>
      process.stderr.write(`[reef sidecar] ${chunk}`));
    sidecar.on("exit", (code) => {
      if (win && !win.isDestroyed()) win.close();
      if (code) console.error(`reef sidecar exited ${code}`);
    });
  });
}

async function createWindow() {
  const url = await startSidecar();
  /* Always open on Gary's primary display, centred. Without an
     explicit position macOS/Electron can place the phone-sized
     window on a secondary/agent display where Gary cannot see it. */
  const workArea = screen.getPrimaryDisplay().workArea;
  const width = 540;
  const height = 1040;
  win = new BrowserWindow({
    /* Gary's split: windowed stays phone-sized; native fullscreen
       (green dot) fills the screen with the desktop layout. */
    x: workArea.x + Math.max(0, Math.round((workArea.width - width) / 2)),
    y: workArea.y + Math.max(0, Math.round((workArea.height - height) / 2)),
    width,
    height,
    minWidth: 380,
    minHeight: 680,
    useContentSize: true,
    frame: false,
    /* Native macOS traffic lights over the glass: green is the real
       native full-screen button, like Lucid. Custom dots hide in
       Electron and remain only for browser testing. */
    titleBarStyle: "hiddenInset",
    trafficLightPosition: { x: 16, y: 14 },
    fullscreenable: true,
    simpleFullscreen: false,
    transparent: true,
    backgroundColor: "#020304",
    /* BLACK glass (Gary): hud vibrancy is the dark material;
       under-window lifted the tint slate-bright. CSS black tint
       at high alpha does the rest; bright theme is in-app. */
    vibrancy: "hud",                 // macOS dark glass
    backgroundMaterial: "acrylic",    // Windows glass
    title: "The Reef Code",
    icon: path.join(__dirname, "..", "assets", "icon.png"),
    webPreferences: {
      preload: path.join(__dirname, "preload.js"),
      contextIsolation: true,
      nodeIntegration: false,
    },
  });
  win.on("enter-full-screen", sendFullscreenState);
  win.on("leave-full-screen", sendFullscreenState);
  await win.loadURL(url);
  win.show();
  win.focus();
  if (process.platform === "darwin") app.focus({ steal: true });
}

ipcMain.on("window:close", () => win && win.close());
ipcMain.on("window:minimize", () => win && win.minimize());
ipcMain.on("window:fullscreen", () => {
  if (!win || win.isDestroyed()) return;
  win.setFullScreen(!win.isFullScreen());
});

function sendFullscreenState() {
  if (win && !win.isDestroyed())
    win.webContents.send("window:fullscreen-changed",
                         win.isFullScreen());
}

app.whenReady().then(createWindow).catch((err) => {
  console.error(err);
  app.quit();
});
app.on("window-all-closed", () => app.quit());
app.on("before-quit", () => {
  if (sidecar && !sidecar.killed) sidecar.kill();
});
