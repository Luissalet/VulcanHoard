import React, { useEffect, useState } from "react";
import { api } from "../api.js";
import { useApp } from "../App.jsx";
import { Empty, ErrorList, PageHeader, Progress, Switch } from "../components/ui.jsx";
import { PHASE_LABEL, THUMB_MODES, bytes, duration, num, when, folder, jobFolder } from "../format.js";
import { useCopilotContext, useCopilotRefresh } from "../copilot.js";
import { Fold } from "../components/PartSheet.jsx";
import { tr } from "../components/animationI18n.js";
import SlicerButton from "../components/SlicerButton.jsx";

const splitGlobs = (text) => text.split(/[\n,]/).map((s) => s.trim()).filter(Boolean);

export default function Carpetas() {
  const { status, act } = useApp();
  const [roots, setRoots] = useState(null);
  const [form, setForm] = useState({ path: "", name: "", include: "", exclude: "", watch: false, thumbnails: "all", skip_small_bytes: "" });
  const [errorsOpen, setErrorsOpen] = useState({});
  const [jobsOpen, setJobsOpen] = useState(false);
  const jobs = (roots || []).filter((r) => jobFolder(r.name));   // one folder for each job of the studio: together, under one row

  const load = () => api.roots().then((r) => setRoots(r.roots)).catch(() => {});
  useCopilotContext({ editor: { kind: "root", fields: form, dirty_fields: Object.keys(form).filter((key) => form[key] !== "" && form[key] !== false) } }, "root:new");
  useCopilotRefresh(load);
  useEffect(() => {
    load();
  }, [status]); // status polls every few seconds → progress bars follow

  const submit = async (e) => {
    e.preventDefault();
    const body = { path: form.path.trim(), name: form.name.trim(), watch: form.watch, thumbnails: form.thumbnails };
    if (form.include.trim()) body.include = splitGlobs(form.include);
    if (form.exclude.trim()) body.exclude = splitGlobs(form.exclude);
    if (form.skip_small_bytes !== "") body.skip_small_bytes = Number(form.skip_small_bytes) || 0;
    const created = await act(() => api.addRoot(body), tr("Carpeta añadida: el escaneo ha empezado.", "Folder added: the scan has started."));
    if (created) {
      setForm({ path: "", name: "", include: "", exclude: "", watch: false, thumbnails: "all", skip_small_bytes: "" });
      load();
    }
  };
  const patch = (id, changes, message) => act(() => api.updateRoot(id, changes), message).then(load);
  const remove = (r) => {
    if (!window.confirm(tr(`¿Quitar «${r.name}» de la biblioteca? Los archivos no se tocan; solo se borran los datos y las fichas de sus modelos.`, `Remove "${r.name}" from the library? The files are not touched; only the data and the listings of its models are deleted.`))) return;
    act(() => api.removeRoot(r.id), tr("Carpeta eliminada.", "Folder removed.")).then(load);
  };
  const stats = Object.fromEntries((status?.roots || []).map((r) => [r.id, r]));

  return (
    <div>
      <PageHeader title={tr("Carpetas", "Folders")} />
      <form data-copilot-editor="root:new" className="panel" onSubmit={submit}>
        <div className="fila-form">
          <label className="ancho"><span className="label">{tr("Ruta de la carpeta", "Path of the folder")}</span>
            <input data-copilot-field="path" id="path" className="field" placeholder={tr("C:\\Users\\...\\Modelos 3D", "C:\\Users\\...\\3D models")} value={form.path} onChange={(e) => setForm({ ...form, path: e.target.value })} required /></label>
          <label><span className="label">{tr("Nombre", "Name")}</span>
            <input data-copilot-field="name" id="name" className="field" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></label>
          <button type="submit" className="btn btn-primary" disabled={!form.path.trim()}>{tr("Añadir", "Add")}</button>
        </div>
        <Fold title={tr("Qué leer", "What to read")}>
          <div className="fila-form">
            <label><span className="label">{tr("Miniaturas", "Thumbnails")}</span><select id="thumb-mode" className="field" value={form.thumbnails} onChange={(e) => setForm({ ...form, thumbnails: e.target.value })}>
              {THUMB_MODES.map((m) => <option key={m.value} value={m.value}>{m.label}</option>)}</select></label>
            <label className="ancho"><span className="label">{tr("Incluir", "Include")}</span><input id="include" className="field h-mono" placeholder="**/*.stl, **/*.3mf, **/*.obj, **/*.glb, **/*.gltf, **/*.fbx" value={form.include} onChange={(e) => setForm({ ...form, include: e.target.value })} /></label>
            <label className="ancho"><span className="label">{tr("Dejar fuera", "Leave out")}</span><input id="exclude" className="field h-mono" placeholder={tr("**/borradores/**, **/export_*/**", "**/drafts/**, **/export_*/**")} value={form.exclude} onChange={(e) => setForm({ ...form, exclude: e.target.value })} /></label>
            <label><span className="label">{tr("Tamaño mínimo, bytes", "Smallest size, bytes")}</span><input id="skip-small" className="field num" placeholder="0" inputMode="numeric" value={form.skip_small_bytes} onChange={(e) => setForm({ ...form, skip_small_bytes: e.target.value.replace(/[^0-9]/g, "") })} /></label>
            <label className="flex items-center gap-2 self-center pt-4"><input type="checkbox" className="h-cas" checked={form.watch} onChange={(e) => setForm({ ...form, watch: e.target.checked })} /> {tr("Vigilar cambios", "Watch for changes")}</label>
          </div>
        </Fold>
      </form>

      {roots && roots.length === 0 && (
        <Empty title={tr("Todavía no hay carpetas", "No folders yet")} />
      )}
      <div className="space-y-3">
        {[...(roots || []).filter((r) => !jobFolder(r.name)), ...(jobs.length ? [null] : []), ...(jobsOpen ? jobs : [])].map((r) => {
          if (!r) return <button key="jobs" type="button" className="btn" aria-expanded={jobsOpen} onClick={() => setJobsOpen((value) => !value)}>{jobsOpen ? tr("Recoger las carpetas de trabajos", "Fold the folders of jobs") : tr(`Ver ${num(jobs.length)} carpetas de trabajos`, `Show ${num(jobs.length)} folders of jobs`)}</button>;
          const p = r.progress;
          const s = stats[r.id] || {};
          const running = p && !["done", "error", "cancelled"].includes(p.phase);
          return (
            <section key={r.id} className="panel-white">
              <div className="flex flex-wrap items-start gap-3">
                <div className="min-w-0 flex-1 basis-[320px]">
                  <h2 className="text-[length:var(--hoard-f2)] font-semibold">{folder(r.name)}</h2>
                  <div className="help truncate font-mono text-[length:var(--hoard-f1)]">{r.path}</div>
                  <div className="help mt-1 num">
                    {num(s.models ?? 0)}{tr(" modelos, ", " models, ")}{bytes(s.bytes ?? 0)}, {num(s.triangles ?? 0)}{tr(" triángulos", " triangles")}{s.errors ? tr(`, ${s.errors} con error`, `, ${s.errors} with errors`) : ""}{s.skipped ? tr(`, ${s.skipped} sin analizar (demasiado grandes)`, `, ${s.skipped} not analysed (too large)`) : ""}{tr(", último escaneo ", ", last scan ")}{when(r.last_scanned_at)}
                  </div>
                  {r.include.length > 0 && <div className="help mt-1 text-[length:var(--hoard-f1)]" title={r.exclude.length ? tr(`Excluye: ${r.exclude.join(", ")}`, `Leaves out: ${r.exclude.join(", ")}`) : undefined}>{r.include.length > 8 ? tr(`${num(r.include.length)} archivos elegidos`, `${num(r.include.length)} chosen files`) : r.include.join(", ")}{r.exclude.length > 0 ? tr(`, ${r.exclude.length} exclusiones`, `, ${r.exclude.length} left out`) : ""}</div>}
                  {r.skip_small_bytes > 0 && <div className="help text-[length:var(--hoard-f1)]">{tr("se ignoran los archivos menores de ", "files smaller than this are ignored: ")}{bytes(r.skip_small_bytes)}</div>}
                </div>
                <div className="flex flex-wrap items-center gap-3 text-[length:var(--hoard-f1)]">
                  <select className="field w-auto" aria-label={tr("Miniaturas", "Thumbnails")} value={r.thumbnails} onChange={(e) => patch(r.id, { thumbnails: e.target.value }, tr("Política de miniaturas guardada; se aplica en el siguiente escaneo.", "Thumbnail policy saved; it applies from the next scan."))}>
                    {THUMB_MODES.map((m) => <option key={m.value} value={m.value}>{m.label}</option>)}
                  </select>
                  <label className="flex items-center gap-2">{tr("Activa ", "Active ")}<Switch checked={r.enabled} label={tr("Activa", "Active")} onChange={(v) => patch(r.id, { enabled: v }, v ? tr("Carpeta activada.", "Folder turned on.") : tr("Carpeta desactivada.", "Folder turned off."))} /></label>
                  <label className="flex items-center gap-2">{tr("Vigilar ", "Watch ")}<Switch checked={r.watch} label={tr("Vigilar cambios", "Watch for changes")} onChange={(v) => patch(r.id, { watch: v }, v ? tr("Vigilando cambios.", "Watching for changes.") : tr("Ya no se vigila.", "No longer watched."))} /></label>
                  <a className="btn btn-sm" href={`#/galeria?root=${r.id}`}>{tr("Ver modelos", "See the models")}</a>
                  <SlicerButton rootId={r.id} path="" label={tr("Abrir en laminador", "Open in the slicer")} />
                  <button type="button" className="btn btn-sm" disabled={running} onClick={() => act(() => api.rescan(r.id), tr("Escaneo en cola.", "Scan queued.")).then(load)}>{tr("Reescanear", "Scan again")}</button>
                  <button type="button" className="btn btn-sm btn-danger" onClick={() => remove(r)}>{tr("Quitar", "Remove")}</button>
                </div>
              </div>
              {p && (
                <div className="mt-3 text-[length:var(--hoard-f1)]">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className={`chip ${p.phase === "done" ? "chip-ok" : p.phase === "error" ? "chip-danger" : "chip-accent"}`}>{PHASE_LABEL[p.phase] || p.phase}</span>
                    {p.phase === "parsing" && (
                      <span className="num">
                        {p.files_done} / {p.files_total}{tr(" archivos", " files")}{p.rate ? `, ${p.rate >= 10 ? Math.round(p.rate) : p.rate.toFixed(1)} archivos/s` : ""}{p.eta_s != null ? `, quedan ~${duration(p.eta_s)}` : ""}{p.workers > 1 ? `, ${p.workers} procesos` : ""}, {p.current_file}
                      </span>
                    )}
                    {p.phase === "done" && <span className="help num">{p.files_changed}{tr(" leídos, ", " read, ")}{p.files_removed}{tr(" eliminados, ", " removed, ")}{p.thumbs_rendered}{tr(" miniaturas, ", " thumbnails, ")}{p.files_skipped}{tr(" sin analizar, ", " not analysed, ")}{duration(p.finished_at - p.started_at)}{p.rate ? `, ${p.rate.toFixed(1)} archivos/s` : ""}</span>}
                    {p.phase === "error" && <span className="help">{p.message}</span>}
                  </div>
                  {running && <Progress progress={p} />}
                  {p.error_count > 0 && (
                    <div className="mt-2">
                      <button type="button" className="btn-link" onClick={() => setErrorsOpen({ ...errorsOpen, [r.id]: !errorsOpen[r.id] })}>
                        {p.error_count} archivo(s) con error {errorsOpen[r.id] ? "▾" : "▸"}
                      </button>
                      {errorsOpen[r.id] && <ErrorList errors={p.errors} />}
                    </div>
                  )}
                </div>
              )}
            </section>
          );
        })}
      </div>
    </div>
  );
}
