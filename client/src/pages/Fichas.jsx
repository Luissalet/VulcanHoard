import React, { useEffect, useMemo, useRef, useState } from "react";
import { api } from "../api.js";
import { useApp } from "../App.jsx";
import { Empty, PageHeader } from "../components/ui.jsx";
import { splitTags, folder } from "../format.js";
import { useDraft } from "../useDraft.js";
import { useCopilotContext, useCopilotRefresh } from "../copilot.js";
import ListingCatalog from "../components/ListingCatalog.jsx";
import SlicerButton from "../components/SlicerButton.jsx";
import FamilyRelated from "../components/FamilyRelated.jsx";
import { tr } from "../components/animationI18n.js";
import { focusArrival } from "../family.js";

const STATUS_LABEL = { none: tr("Sin ficha", "No listing"), draft: tr("Borrador", "Draft"), checked: tr("Revisada", "Checked"), approved: tr("Aprobada", "Approved") };
const STATUS_CLASS = { none: "h-ins", draft: "h-ins h-ins-on", checked: "h-ins", approved: "h-ins h-ins-ok" };

function StatusChip({ status }) {
  return <span className={STATUS_CLASS[status] || "h-ins"}>{STATUS_LABEL[status] || status}</span>;
}
const folderName = (row, root) => row.rel_path || folder(root?.name) || tr("Carpeta raíz", "Root folder");

function Editor({ root, listing, onSaved, onDraft, onClose, family = false }) {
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
    const saved = await act(() => api.saveFolderListing(root.id, listing.rel_path, { ...sent, status }), tr("Ficha guardada", "Listing saved"));
    if (saved) { draft.acknowledge(sent, saved); onSaved(saved); }
  };
  const check = () => act(() => api.checkFolderListing(root.id, listing.rel_path), tr("Ficha revisada", "Listing checked")).then(onSaved);

  return (
    <section data-copilot-editor={`folder_listing:${listing.id}`} className="ficha-texto">
      {family && <p className="sr-only" role="status">{tr("Abierto desde la familia: ", "Opened from the family: ")}{titleForArrival}</p>}
      <div ref={header} tabIndex={-1} aria-label={titleForArrival} className="ficha-cab">
        {onClose && <button type="button" className="h-btn h-btn-0 h-btn-i solo-movil" onClick={onClose} aria-label={tr("Volver a la lista", "Back to the list")}><svg className="h-ic" viewBox="0 0 24 24" aria-hidden="true"><path d="M15 5l-7 7 7 7" /></svg></button>}
        <div className="min-w-0 flex-1"><b className="h-corta block">{folderName(listing, root)}</b><small className="help h-corta block">{folder(root.name)}</small></div>
        <StatusChip status={listing.status} />
      </div>
      {listing.issues && listing.issues.length > 0 && <ul className="incidencias">{listing.issues.map((issue, i) => <li key={i}>{issue}</li>)}</ul>}
      <label><span className="label">{tr("Título", "Title")}<span className="num">{title.length} / 120</span></span>
        <input data-copilot-field="title" className="field" value={title} maxLength={120} onChange={(e) => draft.edit({ title: e.target.value })} /></label>
      <label><span className="label">{tr("Descripción en inglés, desde 200 caracteres", "Description, from 200 characters")}<span className="num">{description.length}</span></span>
        <textarea data-copilot-field="description" className="field" style={{ minHeight: 190 }} value={description} onChange={(e) => draft.edit({ description: e.target.value })} /></label>
      <label><span className="label">{tr("Etiquetas, separadas por comas", "Tags, separated by commas")}<span className="num">{tags.length} / 20</span></span>
        <textarea data-copilot-field="tags" className="field" style={{ minHeight: 66 }} value={tagsText} onChange={(e) => { setTagsText(e.target.value); draft.edit({ tags: splitTags(e.target.value) }); }} /></label>
      <div className="flex flex-wrap gap-2">
        <button type="button" className="btn btn-primary" onClick={() => save("approved")}>{tr("Guardar y aprobar", "Save and approve")}</button>
        <button type="button" className="btn" onClick={() => save("draft")}>{tr("Guardar borrador", "Save draft")}</button>
        <button type="button" className="btn" onClick={check}>{tr("Revisar", "Check")}</button>
        {onDraft && <button type="button" className="btn" onClick={() => onDraft(listing)}>{listing.status === "none" ? tr("Redactar", "Write it") : tr("Redactar de nuevo", "Write it again")}</button>}
      </div>
      <div className="flex flex-wrap gap-2">
        <a className="btn btn-sm" href={`#/galeria?root=${root.id}&collection=${encodeURIComponent((listing.rel_path || "").split("/").pop() || "")}`}>{tr("Ver las piezas", "See the parts")}</a>
        <SlicerButton rootId={root.id} path={listing.rel_path} label={tr("Abrir en el laminador", "Open in the slicer")} />
        <button type="button" className="btn btn-sm" aria-controls="related-family" onClick={() => focusArrival(document.getElementById("related-family"))}>
          {tr("Relacionado", "Related")}{relatedCount > 0 && " (" + relatedCount + ")"}
        </button>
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
      .then((r) => { if (r) { setProgress(r.progress); notify(tr("Redactando la ficha", "Writing the listing")); } });

  const draftMissing = () =>
    act(() => api.draftFolderListings({ root_id: rootId || undefined, path: "", limit: 50, overwrite: false }))
      .then((r) => { if (r) { setProgress(r.progress); notify(tr(`Redactando ${r.queued} fichas`, `Writing ${r.queued} listings`)); } });

  const checkAll = () => act(() => api.checkAllFolderListings(rootId || undefined), tr("Fichas revisadas", "Listings checked")).then(load);

  const doExport = (format) => {
    if (!rootId) { notify(tr("Elige antes una carpeta raíz", "Choose a root folder first")); return; }
    api.exportFolderListings(rootId, format, statusFilter || undefined).then((r) => notify(tr(`Exportado a ${r.path}`, `Exported to ${r.path}`)));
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
        : <p className="help">{tr("Cargando", "Loading")}</p>}
  </div>;

  // On a wide window the first listing is open: the right side always has something to read.
  useEffect(() => {
    if (!selected && rows?.length && window.matchMedia("(min-width: 1000px)").matches) void open(rows[0]).catch(() => {});
  }, [rows]);
  const rootOf = (row) => roots.find((r) => r.id === row.root_id);
  const pick = (row) => void open(row).catch((error) => notify(error.message));

  return (
    <div className="lista-ficha" data-abierta={selected ? "" : undefined}>
      <PageHeader title={tr("Fichas", "Listings")}>
        {progress?.phase === "running" && <span className="help num" role="status">{tr("Redactando", "Writing")} {progress.done} / {progress.total}</span>}
        <select className="field" style={{ width: "auto" }} value={rootId} onChange={(e) => setRootId(e.target.value)} aria-label={tr("Carpeta raíz", "Root folder")}>
          <option value="">{tr("Todas las carpetas", "All folders")}</option>
          {roots.map((r) => <option key={r.id} value={r.id}>{folder(r.name)}</option>)}
        </select>
        <select className="field" style={{ width: "auto" }} value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} aria-label={tr("Estado", "State")}>
          <option value="">{tr("Cualquier estado", "Any state")}</option>
          {Object.keys(STATUS_LABEL).map((k) => <option key={k} value={k}>{STATUS_LABEL[k]}</option>)}
        </select>
        <button type="button" className="btn" onClick={checkAll}>{tr("Revisar todas", "Check all")}</button>
        <button type="button" className="btn btn-primary" onClick={draftMissing}>{tr("Redactar las que faltan", "Write the missing ones")}</button>
      </PageHeader>
      <div className="lista-ficha-cuerpo">
        <div className="lista-ficha-lista">
          {rows && rows.length === 0 && <Empty title={tr("Ninguna ficha", "No listings")} action={<a className="btn" href="#/carpetas">{tr("Añadir una carpeta", "Add a folder")}</a>} />}
          {rows && rows.length > 0 && <table className="h-tabla">
            <thead><tr><th>{tr("Carpeta", "Folder")}</th><th className="hidden md:table-cell">{tr("Título", "Title")}</th><th>{tr("Estado", "State")}</th><th className="h-num hidden md:table-cell">{tr("Incidencias", "Issues")}</th></tr></thead>
            <tbody>{rows.map((row) => (
              <tr key={`${row.root_id}-${row.rel_path}`} tabIndex={0} aria-selected={selected?.root_id === row.root_id && selected?.rel_path === row.rel_path}
                onClick={() => pick(row)} onKeyDown={(e) => { if (e.key === "Enter") pick(row); }}
                data-hoard-thing={`hoard://vulcan/folder/${row.id}`} data-hoard-type="document" data-hoard-title={row.title || folderName(row, rootOf(row))}>
                <td className="h-corta" style={{ maxWidth: 220 }}>{folderName(row, rootOf(row))}</td>
                <td className="h-corta hidden md:table-cell" style={{ maxWidth: 320 }}>{row.title || ""}</td>
                <td><StatusChip status={row.status} /></td>
                <td className="h-num hidden md:table-cell">{row.issues.length || ""}</td>
              </tr>))}</tbody>
          </table>}
          <div className="lista-ficha-pie">
            <ListingCatalog />
            <button type="button" className="btn btn-sm" onClick={() => doExport("csv")}>{tr("Exportar CSV", "Export CSV")}</button>
            <button type="button" className="btn btn-sm" onClick={() => doExport("md")}>{tr("Exportar Markdown", "Export Markdown")}</button>
          </div>
        </div>
        {selected && selectedRoot && <aside className="lista-ficha-detalle"><Editor key={selected.id} root={selectedRoot} listing={selected} onSaved={saveSelection} onDraft={draftOne} onClose={() => setSelected(null)} /></aside>}
      </div>
    </div>
  );
}
