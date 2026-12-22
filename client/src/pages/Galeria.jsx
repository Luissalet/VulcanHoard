import React, { useEffect, useMemo, useState, useRef, useLayoutEffect } from "react";
import { createPortal } from "react-dom";
import { api } from "../api.js";
import { tr } from "../components/animationI18n.js";
import { useApp } from "../App.jsx";
import ModelCard, { ModelTable } from "../components/ModelCard.jsx";
import { Empty } from "../components/ui.jsx";
import { FORMAT_LABEL, SORT_OPTIONS, day, num, folder, jobFolder } from "../format.js";
import { useCopilotContext, useCopilotRefresh } from "../copilot.js";
import DuplicateGroups from "../components/DuplicateGroups.jsx";

const PAGE = 60;
const KEYS = ["q", "root", "format", "tag", "collection", "album", "watertight", "has_listing", "dupes", "sort", "bbox_min", "bbox_max", "job", "same"];

export function readFilters(query) {
  const out = {};
  for (const key of KEYS) {
    const value = query.get(key);
    if (value !== null && value !== "") out[key] = value;
  }
  return out;
}

export function writeFilters(filters) {
  const qs = new URLSearchParams();
  for (const [key, value] of Object.entries(filters)) if (value !== undefined && value !== "" && value !== null) qs.set(key, value);
  const text = qs.toString();
  window.location.hash = `#/galeria${text ? `?${text}` : ""}`;
}

export function galleryContext(filters, q, range) {
  return { root_id: filters.root, album_id: filters.album, editor: {
    kind: "search", fields: { q, ...range },
    dirty_fields: [q !== (filters.q || "") ? "q" : null,
      ...Object.keys(range).filter((name) => range[name] !== (filters[name] ?? ""))].filter(Boolean),
  } };
}

function FilterGroup({ title, children }) {
  return <><h2>{title}</h2>{children}</>;
}

function Option({ active, onClick, label, count, title }) {
  return (
    <button type="button" className="h-fila" aria-pressed={active} onClick={onClick} title={title}>
      <span className="h-crece">{label}</span>
      {count != null && <small>{typeof count === "number" ? num(count) : count}</small>}
    </button>
  );
}

/** What each job left, under one row: the newest first, by the name of the job and its day. */
function Jobs({ jobs, active, pick }) {
  const [open, setOpen] = useState(Boolean(active));
  const [most, setMost] = useState(40);
  return <>
    <button type="button" className="h-fila" aria-expanded={open} onClick={() => setOpen((value) => !value)}><span className="h-crece">{tr("Trabajos", "Jobs")}</span><small>{num(jobs.length)}</small></button>
    {open && <div className="trabajos">{jobs.slice(0, most).map((job) => <Option key={job.key} active={active === job.key} onClick={() => pick(job.key)} label={job.title} count={day(job.at)} title={`${num(job.n)} ${job.n === 1 ? tr("archivo", "file") : tr("archivos", "files")}`} />)}
      {jobs.length > most && <button type="button" className="h-fila" onClick={() => setMost((value) => value + 200)}><span className="h-crece">{tr("Ver más", "Show more")}</span><small>{num(jobs.length - most)}</small></button>}</div>}
  </>;
}

const VIEW = "vulcan.view";
const keptView = () => { try { return localStorage.getItem(VIEW) === "list" ? "list" : "shelf"; } catch { return "shelf"; } };

const ORDER = "vulcan.sort";
const keptOrder = () => { try { const value = localStorage.getItem(ORDER); return SORT_OPTIONS.some((o) => o.value === value) ? value : "-date"; } catch { return "-date"; } };

/** The last shelves as they were left: back from a part or from a group, the same pieces at the same height. */
const shelves = new Map();
function leave(key, patch) {
  const was = shelves.get(key);
  if (!was && !patch.result) return;
  shelves.delete(key);
  shelves.set(key, { top: 0, ...was, ...patch });
  if (shelves.size > 6) shelves.delete(shelves.keys().next().value);
}
const MOST = 500;   // what one request may bring

export default function Galeria({ query }) {
  const { status, filterSlot } = useApp();
  const filters = useMemo(() => readFilters(query), [query]);
  const [q, setQ] = useState(filters.q || "");
  const [range, setRange] = useState({ bbox_min: filters.bbox_min ?? "", bbox_max: filters.bbox_max ?? "" });
  const [facets, setFacets] = useState(null);
  const [roots, setRoots] = useState([]);
  const sort = filters.sort || (filters.q ? "relevance" : keptOrder());
  const order = (value) => { if (value !== "relevance") try { localStorage.setItem(ORDER, value); } catch { /* private window */ } set({ sort: value }); };
  const key = JSON.stringify(filters);
  const page = useRef(null);
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [offset, setOffset] = useState(0);
  const [view, setView] = useState(keptView);
  const [revision, setRevision] = useState(0);
  const [error, setError] = useState(null);
  const [retry, setRetry] = useState(0);
  useCopilotContext(galleryContext(filters, q, range), "search");
  useCopilotRefresh(() => { setOffset(0); setRevision((value) => value + 1); });

  useEffect(() => setQ(filters.q || ""), [filters.q]);
  useEffect(() => setRange({ bbox_min: filters.bbox_min ?? "", bbox_max: filters.bbox_max ?? "" }), [filters.bbox_min, filters.bbox_max]);
  useEffect(() => {
    api.facets().then(setFacets).catch(() => {});
    api.roots().then((r) => setRoots(r.roots)).catch(() => {});
  }, [status?.counts?.models, status?.worker?.busy, revision]);

  useEffect(() => {
    setOffset(0);
  }, [key]);

  useEffect(() => {
    if (offset > 0 && result?.key !== key) return undefined; // offset left over from the previous filters: the reset above re-runs this
    let cancelled = false;
    setLoading(true);
    setError(null);
    const before = shelves.get(key)?.result;
    const again = offset === 0 ? Math.min(MOST, before?.models.length || 0) : 0;
    const params = { ...filters, sort, group: "shelf", limit: Math.max(PAGE, again), offset };
    if (params.watertight !== undefined) params.watertight = params.watertight === "1" ? "true" : "false";
    if (params.has_listing !== undefined) params.has_listing = params.has_listing === "1" ? "true" : "false";
    if (params.dupes) params.dupes = "true";
    api.models(params)
      .then((r) => {
        if (cancelled) return;
        setResult((prev) => ({ ...r, key, models: offset > 0 && prev?.key === key ? [...prev.models.slice(0, offset), ...r.models] : again === MOST ? [...r.models, ...before.models.slice(MOST)] : r.models }));
      })
      .catch((e) => { if (!cancelled) setError({ key, offset, message: e.message }); })
      .finally(() => !cancelled && setLoading(false));
    return () => {
      cancelled = true;
    };
  }, [key, offset, status?.counts?.models, revision, retry]); // eslint-disable-line react-hooks/exhaustive-deps

  const shown = result?.key === key ? result : shelves.get(key)?.result || null;
  const shownError = error?.key === key ? error.message : null;

  useLayoutEffect(() => {
    const box = page.current?.closest(".pagina");
    if (!box) return undefined;
    box.scrollTop = shelves.get(key)?.top || 0;
    let top = box.scrollTop;
    const keep = () => { top = box.scrollTop; };
    box.addEventListener("scroll", keep, { passive: true });
    return () => { box.removeEventListener("scroll", keep); leave(key, { top }); };
  }, [key]);  // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { if (result) leave(result.key, { result }); }, [result]);

  const more = useRef(null);
  const loaded = shown?.models.length || 0;
  useEffect(() => {                                          // the shelf goes on by itself as its end comes near; the button stays for the keyboard
    if (!more.current || loading || shownError) return undefined;
    const near = new IntersectionObserver((entries) => { if (entries.some((entry) => entry.isIntersecting)) setOffset(loaded); }, { rootMargin: "900px" });
    near.observe(more.current);
    return () => near.disconnect();
  }, [loaded, loading, shownError]);

  const set = (patch) => writeFilters({ ...filters, ...patch });
  const toggle = (key, value) => set({ [key]: filters[key] === String(value) ? undefined : value });
  const submit = (e) => {
    e.preventDefault();
    set({ q: q.trim() || undefined, sort: q.trim() ? "relevance" : undefined });
  };
  const active = Object.keys(filters).filter((k) => k !== "sort" && k !== "q").length;
  const empty = status && status.counts.models === 0;
  const choose = (next) => { setView(next); try { localStorage.setItem(VIEW, next); } catch { /* private window */ } };
  // Letters are searched as they are typed; the address keeps the search.
  useEffect(() => {
    const text = q.trim();
    if (text === (filters.q || "")) return undefined;
    const timer = setTimeout(() => set({ q: text || undefined, sort: text ? "relevance" : undefined }), 260);
    return () => clearTimeout(timer);
  }, [q]); // eslint-disable-line react-hooks/exhaustive-deps
  const largest = Math.max(0, ...(shown?.models || []).filter((m) => m.units_guess === "mm").map((m) => Math.max(...(m.bbox || [0]))));

  const ownRoots = roots.filter((r) => !jobFolder(r.name));
  const about = shown?.about;
  const amount = !shown ? "" : about?.kind === "same" ? tr(`${num(shown.total)} iguales a «${about.title}»`, `${num(shown.total)} equal to “${about.title}”`)
    : `${about ? `${about.title}, ` : ""}${num(shown.total)} ${shown.total === 1 ? tr("pieza", "part") : tr("piezas", "parts")}${shown.files > shown.total ? tr(`, ${num(shown.files)} archivos`, `, ${num(shown.files)} files`) : ""}`;
  const panel = !empty && <div data-copilot-editor="search">
    {active > 0 && <button type="button" className="h-fila" onClick={() => writeFilters({ q: filters.q, sort: filters.sort })}><span className="h-crece">{tr("Quitar filtros", "Clear filters")}</span><small>{active}</small></button>}
    <FilterGroup title={tr("Estado", "State")}>
      <Option active={filters.watertight === "1"} onClick={() => toggle("watertight", "1")} label={tr("Cerradas", "Closed")} />
      <Option active={filters.watertight === "0"} onClick={() => toggle("watertight", "0")} label={tr("Abiertas", "Open mesh")} />
      <Option active={filters.has_listing === "1"} onClick={() => toggle("has_listing", "1")} label={tr("Con ficha", "With a listing")} />
      <Option active={filters.has_listing === "0"} onClick={() => toggle("has_listing", "0")} label={tr("Sin ficha", "No listing")} />
      <Option active={filters.dupes === "1"} onClick={() => toggle("dupes", "1")} label={tr("Repetidas", "Duplicates")} />
    </FilterGroup>
    {(facets?.collections?.length > 0 || facets?.jobs?.length > 0) && <FilterGroup title={tr("Carpetas", "Folders")}>
      {facets.collections.map((c) => <Option key={c.collection} active={filters.collection === c.collection} onClick={() => toggle("collection", c.collection)} label={folder(c.collection)} count={c.n} />)}
      {facets.jobs?.length > 0 && <Jobs jobs={facets.jobs} active={filters.job} pick={(value) => toggle("job", value)} />}
    </FilterGroup>}
    {facets?.tags?.length > 0 && <FilterGroup title={tr("Etiquetas", "Tags")}>
      {facets.tags.map((t) => <Option key={t.tag} active={filters.tag === t.tag} onClick={() => toggle("tag", t.tag)} label={t.tag} count={t.n} />)}
    </FilterGroup>}
    <FilterGroup title={tr("Formato", "Format")}>
      {(facets?.formats || []).map((f) => <Option key={f.format} active={filters.format === f.format} onClick={() => toggle("format", f.format)} label={FORMAT_LABEL[f.format] || f.format} count={f.n} />)}
    </FilterGroup>
    {ownRoots.length > 1 && <FilterGroup title={tr("Carpeta raíz", "Root folder")}>
      {ownRoots.map((r) => <Option key={r.id} active={filters.root === String(r.id)} onClick={() => toggle("root", r.id)} label={folder(r.name)} />)}
    </FilterGroup>}
    <form className="px-2" onSubmit={(event) => { event.preventDefault(); set(range); }}>
      <h2 className="!px-0">{tr("Lado mayor, en mm", "Longest side, in mm")}</h2>
      <div className="grid grid-cols-2 gap-2">
        <input id="bbox-min" className="field" type="number" min="0" step="any" placeholder={tr("Desde", "From")} aria-label={tr("Lado mayor, desde", "Longest side, from")} value={range.bbox_min} onChange={(event) => setRange((old) => ({ ...old, bbox_min: event.target.value }))} />
        <input id="bbox-max" className="field" type="number" min="0" step="any" placeholder={tr("Hasta", "To")} aria-label={tr("Lado mayor, hasta", "Longest side, to")} value={range.bbox_max} onChange={(event) => setRange((old) => ({ ...old, bbox_max: event.target.value }))} />
      </div>
      <button type="submit" className="btn btn-sm">{tr("Filtrar", "Filter")}</button>
    </form>
  </div>;

  return (
    <div ref={page} data-copilot-editor="search">
      {filterSlot && createPortal(panel, filterSlot)}
      <header className="cabecera galeria-cab">
        <form onSubmit={submit} className="flex min-w-0 flex-1 sm:flex-none">
          <input type="search" className="field sm:!w-64" placeholder={tr("Buscar pieza", "Search parts")} value={q} onChange={(e) => setQ(e.target.value)} aria-label={tr("Buscar pieza", "Search parts")} />
        </form>
        <span className={`help num ${about ? "de-que" : "hidden sm:inline"}`}>{amount}</span>
        {(filters.job || filters.same) && <button type="button" className="h-btn" onClick={() => set({ job: undefined, same: undefined })}>{tr("Ver todas", "See all")}</button>}
        <span className="h-crece hidden sm:block" />
        <div className="h-seg" role="group" aria-label={tr("Vista", "View")}>
          <button type="button" aria-pressed={view === "shelf"} onClick={() => choose("shelf")}>{tr("Balda", "Shelf")}</button>
          <button type="button" aria-pressed={view === "list"} onClick={() => choose("list")}>{tr("Lista", "List")}</button>
        </div>
        <select className="field !w-auto" aria-label={tr("Orden", "Order")} value={sort} onChange={(e) => order(e.target.value)}>
          {filters.q && <option value="relevance">{tr("Más parecidas", "Best match")}</option>}
          {SORT_OPTIONS.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
        </select>
        <a className="h-btn hidden sm:inline-flex" href="#/carpetas">{tr("Añadir carpeta", "Add a folder")}</a>
        <a className="h-btn h-btn-1" href="#/codigo">{tr("Modelar", "Model a part")}</a>
      </header>


      {empty ? (
        <div className="cuerpo"><Empty title={tr("Todavía no hay piezas", "No parts yet")} action={<a className="btn btn-primary" href="#/carpetas">{tr("Añadir una carpeta", "Add a folder")}</a>} /></div>
      ) : <>
        {shownError && <div role="alert" className="aviso-red"><span className="h-crece">{shownError}</span><button type="button" className="h-btn h-btn-s" onClick={() => setRetry((value) => value + 1)}>{tr("Reintentar", "Try again")}</button></div>}
        {!shown && !shownError && <p role="status" className="h-carga m-5">{tr("Buscando piezas", "Finding parts")}</p>}
        {shown && shown.models.length === 0 && !loading && (
          <div className="cuerpo"><Empty title={filters.q ? tr(`Ninguna pieza con «${filters.q}»`, `No part matches “${filters.q}”`) : tr("Ninguna pieza con esos filtros", "No part matches those filters")}
            action={<button type="button" className="btn" onClick={() => { setQ(""); writeFilters({}); }}>{tr("Verlas todas", "Show them all")}</button>} /></div>
        )}
        {filters.dupes === "1" && <div className="cuerpo !pb-0"><DuplicateGroups /></div>}
        {shown && shown.models.length > 0 && (view === "list"
          ? <ModelTable models={shown.models} sort={sort} onSort={order} where={Boolean(filters.same)} />
          : <div className="balda">{shown.models.map((m) => <ModelCard key={m.id} model={m} largest={largest} where={Boolean(filters.same)} />)}</div>)}
        {shown && shown.models.length < shown.total && (
          <div className="px-5 pb-20" ref={more}>
            <button type="button" className="btn" disabled={loading} onClick={() => shownError ? setRetry((value) => value + 1) : setOffset(shown.models.length)}>{loading ? tr("Cargando", "Loading") : tr(`Ver ${num(Math.min(PAGE, shown.total - shown.models.length))} más`, `Show ${num(Math.min(PAGE, shown.total - shown.models.length))} more`)}</button>
          </div>
        )}
      </>}
    </div>
  );
}
