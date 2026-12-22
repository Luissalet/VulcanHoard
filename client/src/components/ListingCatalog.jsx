import React, { useEffect, useRef, useState } from "react";
import { api } from "../api.js";
import { tr } from "./animationI18n.js";
import { useCopilotContext, useCopilotRefresh } from "../copilot.js";

export default function ListingCatalog() {
  const [open, setOpen] = useState(false);
  const [folder, setFolder] = useState("");
  const [snapshot, setSnapshot] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [receipt, setReceipt] = useState("");
  const generation = useRef(0);
  const invalidate = () => { generation.current++; setSnapshot(null); setBusy(false); setError(""); setReceipt(""); };
  useEffect(() => () => { generation.current++; }, []);
  useCopilotRefresh(invalidate);
  useCopilotContext({ editor: { kind: "listing_catalog", fields: { folder }, dirty_fields: folder ? ["folder"] : [] } }, "listing_catalog", !open);

  const prepare = async (event) => {
    event.preventDefault();
    const ticket = ++generation.current;
    setBusy(true); setError(""); setReceipt(""); setSnapshot(null);
    try {
      const text = await api.catalogText(folder.trim());
      const data = JSON.parse(text); // Preview only; exports keep the native HTTP text.
      if (ticket === generation.current) setSnapshot({ text, data, folder: folder.trim() });
    } catch (failure) { if (ticket === generation.current) setError(failure.message); }
    finally { if (ticket === generation.current) setBusy(false); }
  };
  const copy = async () => {
    const ticket = generation.current;
    try {
      await navigator.clipboard.writeText(snapshot.text);
      if (ticket === generation.current) { setError(""); setReceipt(tr("JSON copiado", "JSON copied")); }
    } catch (failure) { if (ticket === generation.current) setError(tr("No se pudo copiar: ", "Could not copy: ") + failure.message); }
  };
  const download = () => {
    const url = URL.createObjectURL(new Blob([snapshot.text], { type: "application/json;charset=utf-8" }));
    const anchor = document.createElement("a");
    anchor.href = url; anchor.download = "vulcan-catalogo.json"; anchor.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    setReceipt(tr("Descargado: vulcan-catalogo.json", "Downloaded: vulcan-catalogo.json"));
  };

  return <div className="contents">
    <button type="button" className="btn btn-sm" aria-expanded={open} aria-controls="listing-catalog" onClick={() => { invalidate(); setOpen((value) => !value); }}>{tr("Catálogo en JSON", "JSON catalogue")}</button>
    {open && <section id="listing-catalog" data-copilot-editor="listing_catalog" className="panel-white" style={{ order: 9, flex: "1 1 100%" }}>
      <form onSubmit={prepare} className="flex flex-wrap items-end gap-2">
        <label className="min-w-0 flex-1"><span className="label">{tr("Carpeta", "Folder")}</span><input data-copilot-field="folder" className="field" value={folder} maxLength={2000} placeholder={tr("Todas", "All")} onChange={(event) => { invalidate(); setFolder(event.target.value); }} /></label>
        <button type="submit" className="btn" disabled={busy}>{busy ? tr("Preparando", "Preparing") : error && !snapshot ? tr("Reintentar", "Try again") : tr("Preparar catálogo", "Prepare catalogue")}</button>
      </form>
      {error && <p className="mt-3 text-[length:var(--hoard-f2)]" role="alert" style={{ color: "var(--danger-ink)" }}>{error}</p>}
      {snapshot && <div className="mt-4">
        <p className="help num">{snapshot.data.count} {snapshot.data.count === 1 ? tr("entrada", "entry") : tr("entradas", "entries")}</p>
        
        <div className="mt-3 flex flex-wrap gap-2"><button type="button" className="btn btn-sm" onClick={copy}>{tr("Copiar JSON", "Copy JSON")}</button><button type="button" className="btn btn-sm" onClick={download}>{tr("Descargar JSON", "Download JSON")}</button></div>
        {receipt && <p className="help mt-2" role="status">{receipt}</p>}
        {snapshot.data.listings.length ? <>
          <ul className="mt-2 divide-y" style={{ borderColor: "var(--line)" }}>{snapshot.data.listings.slice(0, 20).map((item) => <li key={item.ref} className="min-w-0 py-3">
            <div className="flex flex-wrap items-start justify-between gap-2"><strong className="break-words text-[length:var(--hoard-f2)]">{item.title || tr("Sin título", "Untitled")}</strong><span className="chip">{item.kind === "folder" ? tr("Carpeta", "Folder") : tr("Pieza", "Part")}</span></div>
            <p className="help break-all">{item.ref}</p><p className="help break-words">{item.root}, {item.folder}</p>
            <p className="help">{item.status || ""}{item.price == null ? "" : `, ${item.price}`}</p>
          </li>)}</ul></> : <p className="help mt-3">{tr("Ninguna ficha escrita en esta carpeta", "No written listings in this folder")}</p>}
      </div>}
    </section>}
  </div>;
}
