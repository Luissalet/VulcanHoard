import React, { useEffect, useMemo, useRef, useState } from "react";
import { api } from "../api.js";
import { useApp } from "../App.jsx";
import { Empty, PageHeader } from "../components/ui.jsx";
import { splitTags } from "../format.js";
import { useDraft } from "../useDraft.js";
import { useCopilotContext, useCopilotRefresh } from "../copilot.js";
import ListingCatalog from "../components/ListingCatalog.jsx";
import SlicerButton from "../components/SlicerButton.jsx";
import FamilyRelated from "../components/FamilyRelated.jsx";
import { tr } from "../components/animationI18n.js";
import { focusArrival } from "../family.js";

const STATUS_LABEL = { none: "Sin ficha", draft: "Borrador", checked: "Revisada", approved: "Aprobada" };
const STATUS_CLASS = { none: "chip", draft: "chip chip-accent", checked: "chip", approved: "chip chip-ok" };

function StatusChip({ status }) {
  return <span className={STATUS_CLASS[status] || "chip"}>{STATUS_LABEL[status] || status}</span>;
}

function Editor({ root, listing, onSaved, family = false }) {
  const { act } = useApp();
  const header = useRef(null);
  const [relatedCount, setRelatedCount] = useState(0);
  const titleForArrival = listing.title || root.name;
  useEffect(() => family ? focusArrival(header.current, true) : undefined, [family]);
  const draft = useDraft(listing.id, { title: listing.title || "", description: listing.description || "", tags: listing.tags || [] });
  const { title, description } = draft.fields;
  const [tagsText, setTagsText] = useState((listing.tags || []).join(", "));
  const tags = useMemo(() => splitTags(tagsText), [tagsText]);

  useEffect(() => {
    if (!draft.dirty.includes("tags")) setTagsText((listing.tags || []).join(", "));
    draft.receive({ title: listing.title || "", description: listing.description || "", tags: listing.tags || [] });
  }, [listing]);
  useCopilotContext({ listing_id: listing.id, editor: { kind: "folder_listing", fields: draft.fields, dirty_fields: draft.dirty } }, `folder_listing:${listing.id}`);

  const save = async (status) => {
    const sent = draft.patch();
    const saved = await act(() => api.saveFolderListing(root.id, listing.rel_path, { ...sent, status }), "Ficha guardada.");
    if (saved) { draft.acknowledge(sent, saved); onSaved(saved); }
  };
  const check = () => act(() => api.checkFolderListing(root.id, listing.rel_path), "Ficha revisada.").then(onSaved);

  return (
    <section data-copilot-editor={`folder_listing:${listing.id}`} className="panel-white mt-3">
      {family && <p className="sr-only" role="status">{tr("Abierto desde la familia: ", "Opened from the family: ")}{titleForArrival}</p>}
      <div ref={header} tabIndex={-1} aria-label={titleForArrival} className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div className="min-w-0">
          <div className="truncate text-[13px] font-semibold">{listing.rel_path || "(carpeta raíz)"}</div>
          <div className="help text-[11px]">{root.name}</div>
        </div>
        <StatusChip status={listing.status} />
        <button type="button" className="btn btn-sm" aria-controls="related-family" onClick={() => focusArrival(document.getElementById("related-family"))}>
          {tr("Relacionado", "Related")}{relatedCount > 0 && " (" + relatedCount + ")"}
        </button>
      </div>
      {listing.issues && listing.issues.length > 0 && (
        <ul className="mb-3 space-y-1 rounded-md border p-2 text-[12px]" style={{ borderColor: "var(--danger-line)", background: "var(--danger-bg)", color: "var(--danger-ink)" }}>
          {listing.issues.map((issue, i) => <li key={i}>{issue}</li>)}
        </ul>
      )}
      <label className="mb-2 block text-[12px] font-semibold">Título (máx. 120)</label>
      <input data-copilot-field="title" className="field mb-3" value={title} maxLength={120} onChange={(e) => draft.edit({ title: e.target.value })} />
      <label className="mb-2 block text-[12px] font-semibold">Descripción en inglés (mín. 200 caracteres) — {description.length} car.</label>
      <textarea data-copilot-field="description" className="field mb-3 min-h-[140px]" value={description} onChange={(e) => draft.edit({ description: e.target.value })} />
      <label className="mb-2 block text-[12px] font-semibold">Etiquetas, separadas por comas — {tags.length}/20</label>
      <textarea data-copilot-field="tags" className="field mb-3 min-h-[70px]" value={tagsText} onChange={(e) => { setTagsText(e.target.value); draft.edit({ tags: splitTags(e.target.value) }); }} placeholder="etiqueta1, etiqueta2, …" />
      <div className="flex flex-wrap gap-2">
        <button type="button" className="btn btn-sm" onClick={() => save("draft")}>Guardar borrador</button>
        <button type="button" className="btn btn-sm" onClick={check}>Revisar</button>
        <button type="button" className="btn btn-sm btn-primary" onClick={() => save("approved")}>Guardar y aprobar</button>
      </div>
      <FamilyRelated uri={listing.ref || "hoard://vulcan/folder/" + listing.id} title={listing.title}
        privateItem={!["checked", "approved"].includes(listing.status) || draft.dirty.length > 0} onCount={setRelatedCount} />
    </section>
  );
}

export default function Fichas({ param, query }) {
  const { status, act, notify } = useApp();
  const [rootId, setRootId] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [rows, setRows] = useState(null);
  const [selected, setSelected] = useState(null);
  const [detailError, setDetailError] = useState(null);
  const family = query.get("family") === "1";
  const [progress, setProgress] = useState(null);
  const editorRequest = useRef(0);
  const selectedId = useRef(null);
  selectedId.current = selected?.id;

  const load = () => api.folderListings({ root_id: rootId || undefined, status: statusFilter || undefined }).then((r) => setRows(r.listings));
  useCopilotContext({ root_id: rootId || undefined });
  useCopilotRefresh(async () => {
    await load();
    if (selected) {
      const request = ++editorRequest.current;
      const fresh = await api.folderListing(selected.root_id, selected.rel_path);
      if (request === editorRequest.current) setSelected((current) => current?.id === fresh.id ? fresh : current);
    }
  });
  useEffect(() => {
    if (!param) {
      load().catch((error) => notify(error.message));
      return;
    }
    const request = ++editorRequest.current;
    setDetailError(null);
    api.folderListingById(Number(param)).then((listing) => {
      if (request === editorRequest.current) setSelected(listing);
    }).catch((error) => {
      if (request === editorRequest.current) setDetailError(error);
    });
    return () => { editorRequest.current += 1; };
  }, [param, rootId, statusFilter, status?.counts?.models]);

  useEffect(() => {
    if (!progress || progress.phase !== "running") return undefined;
    const timer = setInterval(() => api.draftProgress().then((p) => { setProgress(p); if (p.phase !== "running") load(); }), 1500);
    return () => clearInterval(timer);
  }, [progress]);

  const open = async (row) => {
    const request = ++editorRequest.current;
    const fresh = await api.folderListing(row.root_id, row.rel_path);
    if (request === editorRequest.current) setSelected(fresh);
  };

  const draftOne = (row) =>
    act(() => api.draftFolderListings({ root_id: row.root_id, path: row.rel_path, limit: 1, overwrite: row.status !== "none" }))
      .then((r) => { if (r) { setProgress(r.progress); notify("Redacción en curso…"); } });

  const draftMissing = () =>
    act(() => api.draftFolderListings({ root_id: rootId || undefined, path: "", limit: 50, overwrite: false }))
      .then((r) => { if (r) { setProgress(r.progress); notify(`Redactando ${r.queued} ficha(s)…`); } });

  const checkAll = () => act(() => api.checkAllFolderListings(rootId || undefined), "Fichas revisadas.").then(load);

  const doExport = (format) => {
    if (!rootId) { notify("Elige una carpeta raíz para exportar."); return; }
    api.exportFolderListings(rootId, format, statusFilter || undefined).then((r) => notify(`Exportado a ${r.path}`));
  };

  const roots = status?.roots || [];
  const selectedRoot = selected && roots.find((r) => r.id === selected.root_id);
  const saveSelection = (listing) => {
    if (listing && selectedId.current === listing.id) void open(listing).catch((error) => notify(error.message));
    if (!param) void load().catch((error) => notify(error.message));
  };
  if (param) return <div>
    <a className="btn-link" href="#/fichas">{tr("Volver a las fichas", "Back to listings")}</a>
    {detailError ? <p role="alert">{detailError.status === 404
      ? tr("Este elemento ya no está", "This item is no longer available")
      : tr("No se pudo cargar la ficha.", "The listing could not be loaded.")}</p>
      : selectedRoot && selected.id === Number(param)
        ? <Editor key={selected.id} root={selectedRoot} listing={selected} family={family} onSaved={saveSelection} />
        : <p className="help">{tr("Cargando…", "Loading…")}</p>}
  </div>;

  return (
    <div>
      <PageHeader title="Fichas" description="Cada carpeta con modelos es un producto: título, descripción en inglés y 20 etiquetas en cults3d.json." />
      <ListingCatalog />
      <div className="panel mb-4 flex flex-wrap items-center gap-2">
        <select className="field w-auto" value={rootId} onChange={(e) => setRootId(e.target.value)} aria-label="Carpeta raíz">
          <option value="">Todas las carpetas raíz</option>
          {roots.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
        </select>
        <select className="field w-auto" value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} aria-label="Estado">
          <option value="">Cualquier estado</option>
          {Object.keys(STATUS_LABEL).map((s) => <option key={s} value={s}>{STATUS_LABEL[s]}</option>)}
        </select>
        <button type="button" className="btn btn-sm" onClick={draftMissing}>Redactar fichas que faltan</button>
        <button type="button" className="btn btn-sm" onClick={checkAll}>Revisar todas</button>
        <button type="button" className="btn btn-sm" onClick={() => doExport("csv")}>Exportar CSV</button>
        <button type="button" className="btn btn-sm" onClick={() => doExport("md")}>Exportar Markdown</button>
        {progress && progress.phase === "running" && (
          <span className="help text-[12px]">Redactando… {progress.done}/{progress.total}</span>
        )}
      </div>

      {rows && rows.length === 0 && <Empty title="Sin carpetas de modelos todavía">Escanea una carpeta en Carpetas para que aparezcan aquí sus fichas.</Empty>}

      {rows && rows.length > 0 && (
        <div className="overflow-x-auto rounded-lg border" style={{ borderColor: "var(--line)" }}>
          <table className="w-full text-[13px]">
            <thead>
              <tr className="text-left" style={{ background: "var(--sidebar)" }}>
                <th className="px-3 py-2">Carpeta</th>
                <th className="px-3 py-2">Título</th>
                <th className="px-3 py-2">Estado</th>
                <th className="px-3 py-2">Incidencias</th>
                <th className="px-3 py-2" />
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr data-hoard-thing={row.id ? `hoard://vulcan/folder/${row.id}` : undefined} data-hoard-type="document" data-hoard-title={row.title || row.rel_path} key={`${row.root_id}-${row.rel_path}`} className="border-t" style={{ borderColor: "var(--line)" }}>
                  <td className="max-w-[240px] truncate px-3 py-2">
                    <a className="btn-link" href={`#/galeria?root=${row.root_id}&collection=${encodeURIComponent(row.rel_path.split("/").pop() || "")}`}>
                      {row.rel_path || "(raíz)"}
                    </a>
                  </td>
                  <td className="max-w-[260px] truncate px-3 py-2">{row.title || "—"}</td>
                  <td className="px-3 py-2"><StatusChip status={row.status} /></td>
                  <td className="px-3 py-2 text-[12px]">{row.issues.length ? `${row.issues.length} incidencia(s)` : "—"}</td>
                  <td className="whitespace-nowrap px-3 py-2 text-right">
                    <button type="button" className="btn btn-sm" onClick={() => void open(row).catch((error) => notify(error.message))}>Editar</button>{" "}
                    <button type="button" className="btn btn-sm" onClick={() => draftOne(row)}>{row.status === "none" ? "Redactar" : "Redactar de nuevo"}</button>{" "}
                    <SlicerButton rootId={row.root_id} path={row.rel_path} label="Laminador" />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {selected && selectedRoot && <Editor key={selected.id} root={selectedRoot} listing={selected} onSaved={saveSelection} />}
    </div>
  );
}
