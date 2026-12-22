/* The bar the tables of the studio share: where you are and one click to any other. */
(() => {
  const here = document.currentScript.dataset.studioModule;
  const english = navigator.language.toLowerCase().startsWith("en");
  const theme = () => { try { return localStorage.getItem("vulcan.theme"); } catch { return null; } };
  const apply = () => { const kept = theme(); document.documentElement.dataset.theme = kept === "light" || kept === "dark" ? kept : matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark"; };
  apply();
  addEventListener("storage", (event) => { if (event.key === "vulcan.theme") apply(); });
  const TABLES = [["library", "Biblioteca", "Library"], ["heron/piezas", "Piezas", "Parts"], ["gepetto", "Figuras", "Figures"], ["daedalus", "Generar", "Generate"], ["plato", "Siluetas", "Silhouettes"], ["heron", "CAD", "CAD"], ["gulliver", "Mapas", "Maps"], ["print", "Imprimir", "Print"], ["estudio", "Estudio", "Studio"]];
  const build = () => {
    if (document.querySelector(".fusion-bar")) return;
    const bar = document.createElement("header");
    bar.className = "fusion-bar h-barra h-arriba";
    bar.innerHTML = '<i class="h-canal"></i><a class="marca" href="/library/"><b>Vulcan</b></a><nav></nav><span class="h-crece"></span><button type="button" class="h-btn h-btn-0 h-btn-i"><svg class="h-ic" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3a9 9 0 1 0 0 18zM12 3a9 9 0 0 1 0 18"/></svg></button>';
    const nav = bar.querySelector("nav");
    nav.setAttribute("aria-label", english ? "Studio tables" : "Mesas del estudio");
    const inside = TABLES.map(([key]) => key).filter((key) => location.pathname.startsWith(`/${key}/`)).sort((a, b) => b.length - a.length)[0] || here;
    for (const [key, es, en] of TABLES) {
      const link = document.createElement("a");
      link.textContent = english ? en : es;
      link.href = key === "estudio" ? "/estudio" : `/${key}/`;
      if (key === inside) link.setAttribute("aria-current", "true");
      nav.append(link);
    }
    const light = bar.querySelector("button");
    light.setAttribute("aria-label", english ? "Switch between light and dark" : "Cambiar entre claro y oscuro");
    light.onclick = () => { try { localStorage.setItem("vulcan.theme", document.documentElement.dataset.theme === "light" ? "dark" : "light"); } catch { /* private window */ } apply(); };
    document.body.prepend(bar);
    const on = nav.querySelector("[aria-current]");
    if (on) nav.scrollLeft = on.offsetLeft - nav.offsetLeft - 40;   // on a phone the bar is longer than the screen
  };
  if (document.body) build(); else addEventListener("DOMContentLoaded", build);
})();
