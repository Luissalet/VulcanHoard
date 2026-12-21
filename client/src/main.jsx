import React from "react";
import { createRoot } from "react-dom/client";
import App from "./App.jsx";
import { tr } from "./components/animationI18n.js";
import { applyTheme } from "./theme.js";
import "./index.css";

document.documentElement.lang = tr("es", "en");
// Addresses of the studio's home that arrive here with their fragment: a shared project or a table.
if (window.studioFetch && /^#(functions|projects|project-|library$|gepetto|daedalus|plato|heron|gulliver)/.test(location.hash)) location.replace(`/estudio${location.hash}`);
applyTheme();

createRoot(document.getElementById("root")).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
);

// The light on a key follows the pointer (hoard-theme.css).
addEventListener("pointermove", (event) => {
  const key = event.target.closest?.(".h-btn");
  if (key) key.style.setProperty("--x", `${event.clientX - key.getBoundingClientRect().x}px`);
}, { passive: true });

// PWA: register the service worker so the app can be installed on the phone
// home screen. Only over HTTPS (or localhost) and never breaks the app.
if (
  "serviceWorker" in navigator &&
  (location.protocol === "https:" || location.hostname === "localhost" || location.hostname === "127.0.0.1")
) {
  try {
    window.addEventListener("load", () => {
      navigator.serviceWorker.register("/sw.js").catch(() => {});
    });
  } catch {
    // PWA install is optional; never block the app on it.
  }
}
