"use strict";
const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("reefGlass", {
  close: () => ipcRenderer.send("window:close"),
  minimize: () => ipcRenderer.send("window:minimize"),
  fullscreen: () => ipcRenderer.send("window:fullscreen"),
  onFullscreenChanged: (fn) =>
    ipcRenderer.on("window:fullscreen-changed",
                   (_event, on) => fn(Boolean(on))),
});
