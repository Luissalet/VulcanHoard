import React, { Suspense, createContext, lazy, useCallback, useContext, useEffect, useMemo, useState, useRef } from "react";
import { api } from "./api.js";
import { Toast } from "./components/ui.jsx";
import { tr } from "./components/animationI18n.js";
import { bytes, dims, folder, num } from "./format.js";
import { switchTheme } from "./theme.js";
import Galeria from "./pages/Galeria.jsx";
import Modelo from "./pages/Modelo.jsx";
import Colecciones from "./pages/Colecciones.jsx";
import Carpetas from "./pages/Carpetas.jsx";
import Fichas from "./pages/Fichas.jsx";
import Organizar from "./pages/Organizar.jsx";
import Estadisticas from "./pages/Estadisticas.jsx";
import Espacial from "./pages/Espacial.jsx";
import Disenar from "./pages/Disenar.jsx";
import Codigo from "./pages/Codigo.jsx";
import Etiquetas from "./pages/Etiquetas.jsx";
import Animar from "./pages/Animar.jsx";
import Ajustes from "./pages/Ajustes.jsx";
import { installCopilotAdapter } from "./copilot.js";

const Mesa = lazy(() => import("./pages/Mesa.jsx")); // three.js loads only when the 3D table opens
const Habitacion = lazy(() => import("./pages/Habitacion.jsx"));

const PAGES = [
  { path: "galeria", label: tr("Galería", "Gallery"), icon: "M4 5h6v6H4zM14 5h6v6h-6zM4 15h6v6H4zM14 15h6v6h-6z", component: Galeria },
  { path: "colecciones", label: tr("Colecciones", "Collections"), icon: "M3 7a2 2 0 012-2h4l2 2h8a2 2 0 012 2v9a2 2 0 01-2 2H5a2 2 0 01-2-2z", component: Colecciones },
  { path: "fichas", label: tr("Fichas", "Listings"), icon: "M7 3h7l4 4v14a1 1 0 01-1 1H7a1 1 0 01-1-1V4a1 1 0 011-1zM13 3v5h5M9 12h6M9 16h6M9 8h1", component: Fichas },
  { path: "organizar", label: tr("Organizar", "Organize"), icon: "M3 7a2 2 0 012-2h4l2 2h8a2 2 0 012 2v2M3 13h10m0 0l-3-3m3 3l-3 3M3 19h6", component: Organizar },
  { path: "carpetas", label: tr("Carpetas", "Folders"), icon: "M4 20V10m5 10V6m5 14v-9m5 9V4M3 20h18", component: Carpetas },
  { path: "estadisticas", label: tr("Estadísticas", "Statistics"), icon: "M4 20V10m5 10V4m5 16v-8m5 8V7", component: Estadisticas },
  { path: "disenar", label: tr("Diseñar", "Design"), icon: "M4 20h16M6 16l9-9 3 3-9 9H6zM14 8l3 3", component: Disenar },
  { path: "codigo", label: tr("Código", "Code"), icon: "M8 8l-4 4 4 4M16 8l4 4-4 4M14 5l-4 14", component: Codigo },
  { path: "etiquetas", label: tr("Etiquetas", "Labels"), icon: "M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h2v2h-2zM18 14h2v2h-2zM14 18h2v2h-2zM18 18h2v2h-2z", component: Etiquetas },
  { path: "habitacion", label: tr("Habitación", "Room"), icon: "M3 21V8l9-5 9 5v13H3zM9 21v-8h6v8M3 8l9 5 9-5", component: Habitacion },
  { path: "mesa", label: tr("Mesa 3D", "3D Table"), icon: "M3 9l9-5 9 5-9 5zM3 9v6l9 5 9-5V9M12 14v6", component: Mesa },
  { path: "animar", label: tr("Animaciones", "Animations"), icon: "M12 4a2 2 0 100 4 2 2 0 000-4zM12 8v5m0 0l-4 6m4-6l4 6M7 10l5 1 5-1", component: Animar },
  { path: "espacial", label: tr("Espacial", "Spatial Analysis"), icon: "M12 21s-7-6.2-7-11a7 7 0 1114 0c0 4.8-7 11-7 11zM12 12a2.5 2.5 0 100-5 2.5 2.5 0 000 5z", component: Espacial },
  { path: "ajustes", label: tr("Ajustes", "Settings"), icon: "M12 15a3 3 0 100-6 3 3 0 000 6zM19.4 15a1.7 1.7 0 00.3 1.8l.1.1a2 2 0 11-2.8 2.8l-.1-.1a1.7 1.7 0 00-1.8-.3 1.7 1.7 0 00-1 1.5V21a2 2 0 11-4 0v-.1a1.7 1.7 0 00-1.1-1.5 1.7 1.7 0 00-1.8.3l-.1.1a2 2 0 11-2.8-2.8l.1-.1a1.7 1.7 0 00.3-1.8 1.7 1.7 0 00-1.5-1H3a2 2 0 110-4h.1a1.7 1.7 0 001.5-1.1 1.7 1.7 0 00-.3-1.8l-.1-.1a2 2 0 112.8-2.8l.1.1a1.7 1.7 0 001.8.3H9a1.7 1.7 0 001-1.5V3a2 2 0 114 0v.1a1.7 1.7 0 001 1.5 1.7 1.7 0 001.8-.3l.1-.1a2 2 0 112.8 2.8l-.1.1a1.7 1.7 0 00-.3 1.8V9a1.7 1.7 0 001.5 1H21a2 2 0 110 4h-.1a1.7 1.7 0 00-1.5 1z", component: Ajustes },
];

const AppContext = createContext(null);
export const useApp = () => useContext(AppContext);

function useHashRoute() {
  const read = () => {
    const [pathPart, qs] = window.location.hash.replace(/^#\/?/, "").split("?");
    const parts = pathPart.split("/");
    return { page: parts[0] || "galeria", param: parts[1] || null, query: new URLSearchParams(qs || "") };
  };
  const [route, setRoute] = useState(read);
  useEffect(() => {
    const onChange = () => setRoute(read());
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);
  return route;
}

function scanLine(status) {
  const running = Object.values(status.worker.progress || {}).find((p) => p.phase === "parsing");
  if (!running) return "";
  const rate = running.rate ? `, ${running.rate >= 10 ? Math.round(running.rate) : running.rate.toFixed(1)}/s` : "";
  return `${running.files_done} ${tr("de", "of")} ${running.files_total}${rate}`;
}

export function Icon({ d, size = 16 }) {
  return (
    <svg className="h-ic" style={{ width: size, height: size }} viewBox="0 0 24 24" strokeWidth="1.9" aria-hidden="true">
      <path d={d} />
    </svg>
  );
}

// The other tables of the studio. Opened from the library they turn on by themselves.
const MODULES = [
  { id: "library", label: tr("Biblioteca", "Library") },
  { id: "heron/piezas", label: tr("Piezas", "Parts") },
  { id: "gepetto", label: tr("Figuras", "Figures") },
  { id: "daedalus", label: tr("Generar", "Generate") },
  { id: "plato", label: tr("Siluetas", "Silhouettes") },
  { id: "heron", label: tr("CAD", "CAD") },
  { id: "gulliver", label: tr("Mapas", "Maps") },
  { id: "print", label: tr("Imprimir", "Print") },
];

/** Which modules of the studio are on; null when the library runs on its own. */
function useModules() {
  const [modules, setModules] = useState(null);
  useEffect(() => {
    if (!window.studioFetch) return;
    window.studioFetch("/api/modules").then((r) => r.json()).then((data) => setModules(data.modules)).catch(() => {});
  }, []);
  return modules;
}

const GROUPS = [
  { title: tr("Piezas", "Parts"), pages: ["galeria", "colecciones", "mesa", "carpetas"] },
  { title: tr("Hacer", "Make"), pages: ["disenar", "codigo", "habitacion", "animar", "espacial"] },
  { title: tr("Tienda", "Shop"), pages: ["fichas", "organizar"] },
  { title: tr("Biblioteca", "Library"), pages: ["estadisticas", "ajustes"] },
];

/** What Ctrl K offers here besides what the family brings: every page of the library and the module tables. */
function useGestures(refresh) {
  useEffect(() => {
    const go = (hash) => { window.location.hash = hash; };
    const pages = PAGES.map((page) => ({ id: `page-${page.path}`, title: page.label, group: tr("Ir a", "Go to"), icon: "open",
      when: (things) => !things.length, run: () => go(`#/${page.path}`) }));
    const modules = window.studioFetch ? MODULES.slice(1).map((module) => ({ id: `module-${module.id.replace("/", "-")}`, title: module.label, group: tr("Ir a", "Go to"), icon: "open",
      when: (things) => !things.length, run: () => window.location.assign(`/${module.id}/`) })) : [];
    const one = (things) => things.length === 1 && things[0].app === "vulcan" && things[0].kind === "model";
    window.hoardGestures = Object.assign(window.hoardGestures || {}, {
      ctrlK: true,
      open: (thing) => { if (thing.app === "vulcan" && thing.kind === "model") { go(`#/modelo/${thing.id}`); return true; } return false; },
      actions: [
        { id: "drill", title: { es: tr("Hacer un agujero", "Make a hole"), en: "Drill a hole" }, icon: "down", keywords: "taladrar perforar tornillo cortar cut", when: one, run: ([x]) => go(`#/modelo/${x.id}?hacer=agujero`) },
        { id: "edit", title: { es: tr("Cortar, añadir o escalar", "Cut, add or scale"), en: "Cut, add or scale" }, icon: "plus", keywords: "modificar recortar reforzar trim", when: one, run: ([x]) => go(`#/modelo/${x.id}?hacer=cambio`) },
        { id: "slice", title: { es: tr("Abrir en el laminador", "Open in the slicer"), en: "Open in the slicer" }, icon: "open", keywords: "imprimir print slicer", when: (things) => things.length > 0 && things.every((x) => x.app === "vulcan" && x.kind === "model"),
          run: async (things) => { try { await api.openInSlicer({ model_ids: things.map((x) => Number(x.id)) }); } catch (error) { window.hoardGestures.toast?.(error.message); } } },
        { id: "queue-print", title: { es: tr("Poner en la cola de impresión", "Put in the print queue"), en: "Add to the print queue" }, icon: "plus", keywords: "imprimir print cama bed", when: (things) => Boolean(window.studioFetch) && things.length > 0 && things.every((x) => x.app === "vulcan" && x.kind === "model"),
          run: async (things) => { let added = 0, error = ""; for (const x of things) { const answer = await window.studioFetch("/print/api/print/items", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ uri: x.uri || `hoard://vulcan/model/${x.id}` }) }).then((r) => r.json()).catch((e) => ({ error: e.message })); if (answer.ok) added += 1; else error = answer.error || tr("No se ha podido", "It could not be done"); }
            window.hoardGestures.toast?.(error || (added > 1 ? tr(`${added} piezas en la cola`, `${added} pieces queued`) : tr("En la cola", "Queued")), { actions: [{ title: tr("Ver", "See"), run: () => window.location.assign("/print/") }] }); } },
        { id: "light", title: { es: tr("Hacer una copia más ligera", "Make a lighter copy"), en: "Make a lighter copy" }, icon: "copy", keywords: "simplificar triangulos lod", when: one,
          run: async ([x]) => { const made = await api.simplify(Number(x.id), { ratio: 0.3 }).catch((error) => ({ error })); window.hoardGestures.toast?.(made.error ? made.error.message : tr("Copia guardada", "Copy saved"), made.id ? { actions: [{ title: tr("Abrir", "Open"), run: () => go(`#/modelo/${made.id}`) }] } : undefined); if (made.id) refresh(); } },
        ...pages, ...modules,
      ],
    });
    let timer = 0;
    window.hoardGestures.provide?.("vulcan-parts", search);
    async function search(text) {
      clearTimeout(timer);
      if (text.trim().length < 2) return [];
      const found = await api.models({ q: text, limit: 8, group: "copies" }).catch(() => ({ models: [] }));
      return found.models.map((model) => ({ group: tr("Piezas", "Parts"), title: model.title || model.name, detail: model.job_title || folder(model.collection), icon: "mesh", always: true, after: dims(model), run: () => go(`#/modelo/${model.id}`) }));
    }
    const ready = () => window.hoardGestures.provide?.("vulcan-parts", search);
    document.addEventListener("hoard-gestures", ready);
    return () => document.removeEventListener("hoard-gestures", ready);
  }, [refresh]);
}

export default function App() {
  const route = useHashRoute();
  const [status, setStatus] = useState(null);
  const [error, setError] = useState(null);
  const [toast, setToast] = useState(null);

  const refresh = useCallback(async () => {
    try {
      setStatus(await api.status());
      setError(null);
    } catch (e) {
      setError(e.message);
    }
  }, []);
  useEffect(() => {
    refresh();
    const timer = setInterval(refresh, 4000);
    return () => clearInterval(timer);
  }, [refresh]);
  useEffect(() => installCopilotAdapter(refresh), [refresh]);

  const notify = useCallback((message) => setToast(message), []);
  const act = useCallback(
    async (fn, okMessage) => {
      try {
        const result = await fn();
        if (okMessage) setToast(okMessage);
        await refresh();
        return result;
      } catch (e) {
        setToast(e.message);
        return null;
      }
    },
    [refresh],
  );
  const value = useMemo(() => ({ status, refresh, notify, act }), [status, refresh, notify, act]);

  const page = PAGES.find((p) => p.path === route.page) || PAGES[0];
  const isPart = route.page === "modelo";
  const Component = isPart ? Modelo : page.component;
  const busy = status?.worker?.busy;
  const modules = useModules();
  const [panel, setPanel] = useState("");
  const [filterSlot, setFilterSlot] = useState(null);
  useGestures(refresh);
  useEffect(() => setPanel(""), [route]);
  const findAnything = () => (window.hoardGestures?.palette ? window.hoardGestures.palette({ things: [] }) : (window.location.hash = "#/galeria"));
  const tables = useRef(null);
  useEffect(() => { const nav = tables.current, on = nav?.querySelector("[aria-current]"); if (on) nav.scrollLeft = on.offsetLeft - nav.offsetLeft - 40; }, [modules]);
  const link = (path) => {
    const item = PAGES.find((p) => p.path === path);
    return <a key={path} href={`#/${path}`} className="h-fila" aria-current={path === page.path && !isPart ? "true" : undefined}><Icon d={item.icon} /><span className="h-crece">{item.label}</span></a>;
  };

  return (
    <AppContext.Provider value={{ ...value, filterSlot }}>
      <div className="h-app" data-sin={isPart ? "lateral inspector" : "inspector"} data-ve={panel || undefined} lang={tr("es", "en")}>
        <header className="h-barra h-arriba">
          <i className="h-canal" /><a href="#/galeria" className="no-underline"><b className="font-semibold">Vulcan</b></a>
          {modules && <nav className="modulos" ref={tables} aria-label={tr("Mesas del estudio", "Studio tables")}>
            {MODULES.map((module) => {
              const on = modules.find((m) => m.id === module.id.split("/")[0])?.enabled;
              return <a key={module.id} href={module.id === "library" ? "#/galeria" : `/${module.id}/`} aria-current={module.id === "library" ? "true" : undefined} data-apagado={on ? undefined : ""}
                title={on ? undefined : tr("Se enciende al abrirla", "Turns on when opened")}>{module.label}</a>;
            })}
            <a className="todos" href="/estudio">{tr("Estudio", "Studio")}</a>
          </nav>}
          <span className="h-crece" />
          <button type="button" className="h-btn buscar" onClick={findAnything} aria-label={tr("Buscar o hacer", "Search or do")}>
            <Icon d="M10.5 18a7.5 7.5 0 100-15 7.5 7.5 0 000 15zM21 21l-5-5" size={14} /><span>{tr("Buscar o hacer", "Search or do")}</span><kbd className="h-tecl">Ctrl K</kbd>
          </button>
          <button type="button" className="h-btn h-btn-0 h-btn-i" onClick={switchTheme} aria-label={tr("Cambiar entre claro y oscuro", "Switch between light and dark")} title={tr("Claro u oscuro", "Light or dark")}>
            <Icon d="M12 3a9 9 0 100 18zM12 3a9 9 0 010 18" /></button>
        </header>
        {!isPart && <aside className="h-lateral h-panel">
          <nav aria-label={tr("Secciones", "Sections")}>
            {GROUPS.map((group) => <div key={group.title}><h2>{group.title}</h2>{group.pages.map(link)}</div>)}
          </nav>
          <div className="lateral-filtros" ref={setFilterSlot} hidden={page.path !== "galeria"} />
        </aside>}
        <main className="h-centro">
          {error && (
            <div className="aviso-red" role="alert">
              <span className="h-crece">{tr("Vulcan no responde", "Vulcan is not answering")}: {error}</span> <button type="button" className="h-btn h-btn-s" onClick={refresh}>{tr("Reintentar", "Retry")}</button>
            </div>
          )}
          <div className="pagina">
            <Suspense fallback={<p className="h-carga m-4">{tr("Abriendo", "Opening")}</p>}>
              <Component param={route.param} query={route.query} />
            </Suspense>
          </div>
        </main>
        <footer className="h-estado h-barra h-abajo">
          {status && <span className="num">{num(status.counts.models)} {status.counts.models === 1 ? tr("pieza", "part") : tr("piezas", "parts")}, {bytes(status.counts.bytes)}</span>}
          {busy && <span className="h-carga">{tr("Leyendo carpetas", "Reading folders")} {scanLine(status)}</span>}
          {status?.counts.duplicates > 0 && <a href="#/galeria?dupes=1">{status.counts.duplicates} {status.counts.duplicates === 1 ? tr("copia repetida", "duplicate") : tr("copias repetidas", "duplicates")}</a>}
          {status?.counts.errors > 0 && <a href="#/carpetas">{status.counts.errors} {tr("sin leer", "unread")}</a>}
          <span className="h-crece" />
          {status?.watching?.length > 0 && <span>{status.watching.length === 1 ? tr("1 carpeta vigilada", "1 folder watched") : `${status.watching.length} ${tr("carpetas vigiladas", "folders watched")}`}</span>}
        </footer>
        <nav className="nav-movil" aria-label={tr("Destinos", "Destinations")}>
          <a href="#/galeria" aria-current={page.path === "galeria" ? "true" : undefined}><Icon d={PAGES[0].icon} size={18} />{tr("Piezas", "Parts")}</a>
          <a href="#/disenar" aria-current={page.path === "disenar" ? "true" : undefined}><Icon d={PAGES.find((p) => p.path === "disenar").icon} size={18} />{tr("Diseñar", "Design")}</a>
          <a href="#/fichas" aria-current={page.path === "fichas" ? "true" : undefined}><Icon d={PAGES.find((p) => p.path === "fichas").icon} size={18} />{tr("Fichas", "Listings")}</a>
          <button type="button" aria-expanded={panel === "lateral"} onClick={() => { if (isPart) window.location.hash = "#/galeria"; setTimeout(() => setPanel((v) => (v === "lateral" ? "" : "lateral")), isPart ? 60 : 0); }}>
            <Icon d="M4 7h16M4 12h16M4 17h16" size={18} />{tr("Más", "More")}</button>
        </nav>
      </div>
      <Toast message={toast} onClose={() => setToast(null)} />
    </AppContext.Provider>
  );
}
