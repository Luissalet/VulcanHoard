// Dark by default; light when the person chose it here or their system asks for it and they chose nothing.
const KEY = "vulcan.theme";

export function currentTheme() {
  let kept = null;
  try { kept = localStorage.getItem(KEY); } catch { /* private window */ }
  if (kept === "light" || kept === "dark") return kept;
  return matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark";
}

export function applyTheme(theme = currentTheme()) {
  document.documentElement.dataset.theme = theme;
}

export function switchTheme() {
  const next = currentTheme() === "light" ? "dark" : "light";
  try { localStorage.setItem(KEY, next); } catch { /* private window */ }
  applyTheme(next);
  window.dispatchEvent(new Event("vulcan:theme"));
  return next;
}
