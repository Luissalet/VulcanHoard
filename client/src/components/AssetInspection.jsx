import React, { useEffect, useRef, useState } from "react";
import { api } from "../api.js";
import { useApp } from "../App.jsx";
import { bytes, num } from "../format.js";
import { tr } from "./animationI18n.js";

/** Rule labels for the destination profile checks (ids come from vulcan/asset_targets.py). */
export const RULE_LABEL = {
  accepted_formats: "Formato aceptado",
  max_triangles: tr("Presupuesto de triángulos", "Triangle budget"),
  max_file_bytes: tr("Tamaño máximo del archivo", "Maximum file size"),
  max_textures: tr("Número de texturas", "Number of textures"),
  max_texture_px: tr("Lado máximo de textura", "Maximum texture side"),
  require_uvs_if_textured: "UV si lleva texturas",
  max_bodies: "Cuerpos (piezas sueltas)",
  require_watertight: "Malla cerrada (estanca)",
  max_extent_mm: tr("Volumen de impresión", "Print volume"),
  units: "Unidades",
  min_wall_mm: tr("Pared mínima", "Minimum wall"),
};
const STATUS = { pass: ["chip-ok", "cumple"], fail: ["chip-danger", "defecto"], not_evaluated: ["chip-warn", tr("sin evaluar", "not evaluated")] };
const PREP_STATUS = {
  unchanged: ["chip-ok", tr("Sin cambios: ya cumple", "No changes: it already passes")],
  prepared: ["chip-ok", tr("Variante preparada y verificada", "Variant prepared and verified")],
  rejected: ["chip-warn", tr("Rechazada: perdería atributos", "Rejected: it would lose attributes")],
  failed: ["chip-danger", tr("Fallida (explicada)", "Failed (explained)")],
};
const PREP_CHIP = { unchanged: tr("sin cambios", "no changes"), prepared: "preparada", rejected: "rechazada", failed: "fallida" };
const OP_LABEL = { simplify: "Simplificar (LOD)", resize_textures: "Reducir texturas", scale: tr("Cambiar de unidad", "Change unit"), export: "Exportar" };
const NUMBER_RULES = [
  ["max_triangles", tr("Triángulos máx.", "Max. triangles")],
  ["max_file_bytes", tr("Bytes máx.", "Max. bytes")],
  ["max_textures", tr("Texturas máx.", "Max. textures")],
  ["max_texture_px", tr("Textura máx. (px)", "Max. texture (px)")],
  ["max_bodies", tr("Cuerpos máx.", "Max. bodies")],
  ["max_deviation_mm", tr("Desviación tolerada (mm)", "Tolerated deviation (mm)")],
];
const COMPARE = [
  ["file.format", "Formato"],
  ["file.total_bytes", "Bytes", bytes],
  ["geometry.triangles", tr("Triángulos", "Triangles"), num],
  ["geometry.bodies", "Cuerpos", num],
  ["geometry.open_edges", "Aristas abiertas", num],
  ["units.effective", "Unidad"],
  ["attributes.uvs", "UV"],
  ["attributes.textures", "Texturas"],
  ["attributes.texture_max_px", tr("Textura máx. (px)", "Max. texture (px)")],
];

const xyz = (v) => (Array.isArray(v) ? v.map((n) => Number(n).toFixed(2)).join(", ") : "");
const hasOverlay = (o) => !!o && ((o.loops?.length || 0) + (o.bodies?.length || 0) + (o.points?.length || 0) > 0);

/** Where the defects are: open-edge loops, bodies, thin-wall samples (mm) and the colours a 3MF declares. */
function Locations({ report, onOverlay }) {
  const loc = report.locations;
  const colours = report.measurements?.["attributes.colors_3mf"]?.value;
  const wall = report.measurements?.["geometry.wall_thickness"]?.value;
  const bodies = loc?.bodies || [];
  const any = loc && (loc.open_loops?.length || bodies.length > 1 || loc.thin_regions?.length);
  if (!any && !colours && !wall) return null;
  return (
    <div className="rounded-[var(--hoard-r2)] border p-2 text-[length:var(--hoard-f1)]" style={{ borderColor: "var(--line)" }} data-asset-locations>
      <div className="flex flex-wrap items-center gap-2">
        <div className="help text-[length:var(--hoard-f0)]">{tr("Dónde están (coordenadas en mm)", "Where they are (coordinates in mm)")}</div>
        {hasOverlay(loc?.overlay) && onOverlay && <button type="button" className="btn btn-sm" onClick={() => onOverlay(loc.overlay)} data-asset-overlay>{tr("Marcar en el visor", "Mark in the viewer")}</button>}
      </div>
      {wall && <p className="mt-1" data-asset-wall>{tr("Pared (estimación por muestreo, no una cota): mín ", "Wall (a sampled estimate, not a bound): min ")}{wall.min_mm} mm, p5 {wall.p5_mm}{tr(" mm, mediana ", " mm, median ")}{wall.median_mm} mm, {num(wall.samples)}{tr(" rayos hacia dentro.", " rays inwards.")}</p>}
      {loc?.thin_regions?.length > 0 && (
        <div className="mt-1"><b>{tr("Zonas más finas muestreadas", "Thinnest sampled areas")}</b>
          <ul className="list-disc pl-5">{loc.thin_regions.map((t) => <li key={t.face}>{t.thickness_mm}{tr(" mm en (", " mm at (")}{xyz(t.centroid_mm)}), cara {t.face}</li>)}</ul>
        </div>
      )}
      {loc?.open_loops?.length > 0 && (
        <div className="mt-1"><b>{tr("Bucles de aristas abiertas (", "Loops of open edges (")}{loc.open_loops_total})</b>
          <ul className="list-disc pl-5">{loc.open_loops.slice(0, 12).map((l) => <li key={l.id} data-loop={l.id}><b>{l.id}</b> {num(l.edges)}{tr(" aristas, ", " edges, ")}{l.length_mm}{tr(" mm, centro (", " mm, centre (")}{xyz(l.centroid_mm)}), caja ({xyz(l.bbox_mm.min)}) → ({xyz(l.bbox_mm.max)})</li>)}</ul>
          {loc.open_loops_total > 12 && <p className="help">… y {loc.open_loops_total - 12}{tr(" más (ver el informe completo por API/MCP).", " more (the full report is in the API and MCP).")}</p>}
        </div>
      )}
      {bodies.length > 1 && (
        <div className="mt-1"><b>{tr("Cuerpos (", "Bodies (")}{loc.bodies_total})</b>
          <ul className="list-disc pl-5">{bodies.slice(0, 12).map((b) => <li key={b.id} data-body={b.id}><b>{b.id}</b> {num(b.triangles)}{tr(" triángulos, ", " triangles, ")}{b.closed ? `cerrado, ${num(Math.round(b.volume_mm3))} mm³${b.inverted ? " (invertido)" : ""}` : "abierto"}{tr(", caja (", ", box (")}{xyz(b.bbox_mm.min)}) → ({xyz(b.bbox_mm.max)})</li>)}</ul>
        </div>
      )}
      {colours && (
        <div className="mt-1" data-asset-colours><b>{tr("Colores y texturas declarados en el 3MF", "Colours and textures declared in the 3MF")}</b>
          <div className="flex flex-wrap items-center gap-1">
            {colours.colours.map((c) => <span key={c} title={c} style={{ background: c.slice(0, 7), width: 14, height: 14, display: "inline-block", border: "1px solid var(--line)" }} />)}
            <span className="help">{colours.colours_total} color(es) de grupo, {colours.base_materials.length} material(es) base{colours.base_materials.length ? `: ${colours.base_materials.map((b) => b.name || b.color).join(", ")}` : ""}, {colours.textures.length} textura(s), {num(colours.triangles_with_property)}/{num(colours.triangles)}{tr(" triángulos con propiedad", " triangles with a property")}</span>
          </div>
        </div>
      )}
    </div>
  );
}

function show(value) {
  if (value === null || value === undefined) return "—";
  if (value === true) return "sí";
  if (value === false) return "no";
  if (Array.isArray(value)) return value.map(show).join(" × ");
  if (typeof value === "object") return Object.entries(value).map(([k, v]) => `${k}: ${show(v)}`).join(", ");
  return String(value);
}

function record(measurements, key, format) {
  const r = measurements?.[key];
  if (!r) return "—";
  if (r.status === "not_available") return tr("no disponible en el formato", "not available in this format");
  if (r.status === "not_measured") return tr("no medido", "not measured");
  return format && typeof r.value === "number" ? format(r.value) : show(r.value);
}

/** Destination inspector: draft report (changes nothing) and the preparation operation (new verified file). */
export default function AssetInspectionPanel({ model, onPreview, onOverlay }) {
  const { act } = useApp();
  const [profiles, setProfiles] = useState([]);
  const [target, setTarget] = useState("web-configurator");
  const [report, setReport] = useState(null);
  const [receipt, setReceipt] = useState(null);
  const [history, setHistory] = useState([]);
  const [accept, setAccept] = useState(false);
  const [busy, setBusy] = useState("");
  const [edit, setEdit] = useState(null);
  const [cloneId, setCloneId] = useState("");
  const request = useRef(0);

  const loadProfiles = () => api.assetTargets().then((r) => setProfiles(r.profiles)).catch(() => setProfiles([]));
  const loadHistory = () => api.assetPreparations(model.id).then((r) => setHistory(r.preparations)).catch(() => setHistory([]));
  useEffect(() => { loadProfiles(); }, []);
  useEffect(() => { setReport(null); setReceipt(null); setAccept(false); loadHistory(); }, [model.id, target]); // eslint-disable-line react-hooks/exhaustive-deps
  const profile = profiles.find((p) => p.id === target);
  useEffect(() => setEdit(profile ? { ...profile.rules } : null), [profile?.id, profiles]); // eslint-disable-line react-hooks/exhaustive-deps

  const inspect = async () => {
    const id = ++request.current;
    setBusy("Midiendo");
    const r = await act(() => api.assetInspect(model.id, target));
    if (id !== request.current) return;
    setBusy("");
    if (r) { setReport(r); setReceipt(null); setAccept(false); }
  };
  const prepare = async () => {
    const id = ++request.current;
    setBusy("Preparando y verificando");
    const r = await act(() => api.assetPrepare({ model_id: model.id, target, accept_losses: accept }));
    if (id !== request.current) return;
    setBusy("");
    if (r) { setReceipt(r); loadHistory(); }
  };
  const saveRules = async () => {
    const rules = {};
    for (const [key] of NUMBER_RULES) rules[key] = edit[key] === "" || edit[key] === null ? null : Number(edit[key]);
    rules.require_watertight = !!edit.require_watertight;
    rules.require_uvs_if_textured = !!edit.require_uvs_if_textured;
    const r = await act(() => api.saveAssetTarget(target, { id: target, rules }), "Perfil guardado.");
    if (r) { await loadProfiles(); setReport(null); }
  };
  const clone = async () => {
    const id = cloneId.trim().toLowerCase();
    const r = await act(() => api.createAssetTarget({ id, name: `${profile.name} (${id})`, clone_from: target }), "Perfil clonado.");
    if (r) { await loadProfiles(); setTarget(r.id); setCloneId(""); }
  };
  const remove = async () => {
    const r = await act(() => api.deleteAssetTarget(target), profile?.builtin ? "Perfil restaurado." : "Perfil borrado.");
    if (r) { await loadProfiles(); if (!profile?.builtin) setTarget("web-configurator"); }
  };

  const losses = report?.declared_losses || [];
  return (
    <section className="panel-white mt-4" data-asset-inspection-panel>
      <h2 className="text-[length:var(--hoard-f2)] font-semibold">{tr("Inspector según destino", "Inspector by destination")}</h2>
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <select className="field" style={{ width: "auto" }} aria-label={tr("Perfil de destino", "Destination profile")} value={target} onChange={(e) => setTarget(e.target.value)} data-asset-target>
          {profiles.map((p) => <option key={p.id} value={p.id}>{p.name}{p.edited ? " (editado)" : ""}</option>)}
        </select>
        <button type="button" className="btn btn-sm" disabled={!!busy} onClick={inspect} data-asset-inspect>Inspeccionar (borrador)</button>
        <button type="button" className="btn btn-sm btn-primary" disabled={!!busy || !report || (losses.length > 0 && !accept)} onClick={prepare} data-asset-prepare>{tr("Preparar variante", "Prepare a variant")}</button>
        {busy && <span className="help">{busy}</span>}
      </div>
      {profile?.description && <p className="help mt-1 text-[length:var(--hoard-f1)]">{profile.description}</p>}

      {report && (
        <div className="mt-3 grid gap-3" data-asset-report>
          <div className="flex flex-wrap items-center gap-2 text-[length:var(--hoard-f2)]">
            <span className="chip chip-accent">{tr("Borrador", "Draft")}</span>
            <span className={`chip ${report.summary.compliant ? "chip-ok" : "chip-danger"}`}>{report.summary.compliant ? "Cumple lo medido" : `${report.summary.fail} defecto(s)`}</span>
            {report.summary.not_evaluated > 0 && <span className="chip chip-warn">{report.summary.not_evaluated}{tr(" sin evaluar", " not evaluated")}</span>}
            <span className="help">{report.method}</span>
          </div>
          <table className="w-full text-[length:var(--hoard-f1)]">
            <thead><tr className="help text-left"><th>{tr("Regla", "Rule")}</th><th>{tr("Medido", "Measured")}</th><th>{tr("Límite", "Limit")}</th><th>{tr("Estado", "Status")}</th></tr></thead>
            <tbody>
              {report.checks.map((c) => (
                <tr key={c.rule} title={`Medida: ${c.measurement}${c.reason ? ", " + c.reason : ""}`} data-check={c.rule}>
                  <td>{RULE_LABEL[c.rule] || c.rule}</td>
                  <td className="num">{show(c.observed)}</td>
                  <td className="num">{show(c.limit)}</td>
                  <td><span className={`chip ${STATUS[c.status][0]}`}>{STATUS[c.status][1]}</span>{c.reason && <span className="help"> {c.reason}</span>}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <Locations report={report} onOverlay={onOverlay} />
          {report.defects.length > 0 && (
            <div>
              <div className="help text-[length:var(--hoard-f0)]">{tr("Defectos detectados", "Faults found")}</div>
              <ul className="mt-1 list-disc pl-5 text-[length:var(--hoard-f1)]">{report.defects.map((d) => <li key={d.id}><b>{d.id}</b> {RULE_LABEL[d.rule] || d.rule}: {d.message} <span className="help">({d.measurement})</span></li>)}</ul>
            </div>
          )}
          {report.recommendations.length > 0 && (
            <div>
              <div className="help text-[length:var(--hoard-f0)]">{tr("Recomendaciones", "Recommendations")}</div>
              <ul className="mt-1 list-disc pl-5 text-[length:var(--hoard-f1)]">
                {report.recommendations.map((r) => (
                  <li key={r.id}><b>{r.id}</b>{r.for_defect ? ` → ${r.for_defect}` : ""}, <span className={`chip ${r.automatic ? "chip-accent" : ""}`}>{r.automatic ? tr("automática", "automatic") : "manual"}</span> {r.text}{r.loses.length > 0 && <span style={{ color: "var(--warn-ink)" }}> Pierde: {r.loses.join(", ")}.</span>}</li>
                ))}
              </ul>
            </div>
          )}
          <div className="rounded-[var(--hoard-r2)] border p-2 text-[length:var(--hoard-f1)]" style={{ borderColor: "var(--line)" }}>
            <div className="help text-[length:var(--hoard-f0)]">{tr("Plan de la preparación", "Preparation plan")}</div>
            {report.operations.length === 0 ? <p className="help">{tr("Nada que cambiar", "Nothing to change")}{report.blockers.length ? "" : tr(": ya cumple lo medido", ": what was measured already passes")}.</p> : (
              <ol className="mt-1 list-decimal pl-5">{report.operations.map((op, i) => <li key={i}>{OP_LABEL[op.op] || op.op}{op.target_triangles ? tr(` a ≤ ${num(op.target_triangles)} triángulos`, ` to ≤ ${num(op.target_triangles)} triangles`) : ""}{op.factor ? ` (${op.from} → ${op.to}, ×${op.factor})` : ""}{op.format ? ` ${op.format.toUpperCase()}` : ""}{op.max_px ? tr(` a ${op.max_px} px`, ` to ${op.max_px} px`) : ""}</li>)}</ol>
            )}
            {report.blockers.length > 0 && <ul className="mt-1 list-disc pl-5" style={{ color: "var(--danger-ink)" }}>{report.blockers.map((b) => <li key={b.defect}>{b.defect}: {b.reason}</li>)}</ul>}
            {losses.length > 0 && (
              <label className="mt-2 flex items-start gap-2" style={{ color: "var(--warn-ink)" }}>
                <input type="checkbox" className="h-cas" checked={accept} onChange={(e) => setAccept(e.target.checked)} data-asset-accept />
                <span>{tr("Esta operación perderá: ", "This operation will lose: ")}{losses.map((x) => x.label).join(", ")}{tr(". Acepto la pérdida.", ". I accept the loss.")}</span>
              </label>
            )}
          </div>
        </div>
      )}

      {receipt && (
        <div className="mt-3 rounded-[var(--hoard-r2)] border p-2 text-[length:var(--hoard-f1)]" style={{ borderColor: "var(--line)" }} data-asset-receipt>
          <div className="flex flex-wrap items-center gap-2">
            <span className="chip chip-accent">{tr("Operación", "Operation")}</span>
            <span className={`chip ${PREP_STATUS[receipt.status][0]}`}>{PREP_STATUS[receipt.status][1]}</span>
            <span className="help">{tr("recibo ", "receipt ")}{receipt.id}, {receipt.seconds} s</span>
          </div>
          <p className="mt-1">{receipt.message}</p>
          {receipt.measurements_after && (
            <table className="mt-2 w-full">
              <thead><tr className="help text-left"><th>{tr("Medida", "Measure")}</th><th>{tr("Antes", "Before")}</th><th>Después (reimportado)</th></tr></thead>
              <tbody>{COMPARE.map(([key, label, format]) => <tr key={key}><td>{label}</td><td className="num">{record(receipt.measurements_before, key, format)}</td><td className="num">{record(receipt.measurements_after, key, format)}</td></tr>)}</tbody>
            </table>
          )}
          {receipt.deviation && <p className="help mt-1">{tr("Desviación muestreada (", "Sampled deviation (")}{num(receipt.deviation.samples)}{tr(" puntos): máx. ", " points): max. ")}{receipt.deviation.hausdorff_mm}{tr(" mm, media ", " mm, mean ")}{receipt.deviation.mean_mm} mm, p95 {receipt.deviation.p95_mm} mm{receipt.deviation.tolerance_mm != null ? `, tolerancia ${receipt.deviation.tolerance_mm} mm` : ""}{tr(". Es una estimación por muestreo, no una cota garantizada.", ". It is a sampled estimate, not a guaranteed bound.")}</p>}
          {receipt.observed_losses?.length > 0 && <p className="mt-1" style={{ color: "var(--warn-ink)" }}>Perdido en el resultado: {receipt.observed_losses.map((x) => x.label).join(", ")}.</p>}
          <p className="help mt-1 font-mono text-[length:var(--hoard-f0)]">original {receipt.source_sha256.slice(0, 16)}… {receipt.original_unchanged ? "(intacto)" : ""}{receipt.output_sha256 ? tr(`, variante ${receipt.output_sha256.slice(0, 16)}…`, `, variant ${receipt.output_sha256.slice(0, 16)}…`) : ""}</p>
          <div className="mt-2 flex flex-wrap gap-2">
            {receipt.download_url && <a className="btn btn-sm" href={api.assetPreparationFileUrl(receipt.id)} download>{tr("Descargar (", "Download (")}{bytes(receipt.output_bytes)})</a>}
            {receipt.download_url && receipt.output_path.endsWith(".glb") && onPreview && <button type="button" className="btn btn-sm" onClick={() => onPreview(api.assetPreparationFileUrl(receipt.id) + `?v=${receipt.output_sha256.slice(0, 8)}`)}>{tr("Ver en el visor", "See in the viewer")}</button>}
            {receipt.variant_model_id && <a className="btn btn-sm" href={`#/modelo/${receipt.variant_model_id}`}>{tr("Abrir variante", "Open the variant")}</a>}
          </div>
        </div>
      )}

      {edit && (
        <details className="mt-3 text-[length:var(--hoard-f1)]" data-asset-profile-editor>
          <summary className="cursor-pointer font-semibold">{tr("Editar perfil «", "Edit profile «")}{profile.name}»{profile.builtin ? tr(" (de serie)", " (built in)") : ""}</summary>
          <div className="mt-2 grid grid-cols-2 gap-2 sm:grid-cols-3">
            {NUMBER_RULES.map(([key, label]) => (
              <label key={key} className="grid gap-1">{label}
                <input type="number" className="field" min="0" value={edit[key] ?? ""} onChange={(e) => setEdit({ ...edit, [key]: e.target.value })} placeholder={tr("sin límite", "no limit")} />
              </label>
            ))}
          </div>
          <div className="mt-2 flex flex-wrap gap-4">
            <label className="inline-flex items-center gap-2"><input type="checkbox" className="h-cas" checked={!!edit.require_watertight} onChange={(e) => setEdit({ ...edit, require_watertight: e.target.checked })} />{tr("Exigir malla cerrada", "Require a closed mesh")}</label>
            <label className="inline-flex items-center gap-2"><input type="checkbox" className="h-cas" checked={!!edit.require_uvs_if_textured} onChange={(e) => setEdit({ ...edit, require_uvs_if_textured: e.target.checked })} />{tr("Exigir UV si hay texturas", "Require UVs when there are textures")}</label>
          </div>
          <p className="help mt-1">Formatos: {show(edit.accepted_formats)}{tr(", unidad ", ", unit ")}{edit.units}{tr(", salida ", ", output ")}{profile.output_format.toUpperCase()}{edit.min_wall_mm ? tr(`, pared mínima ${edit.min_wall_mm} mm (estimación por muestreo, p5)`, `, minimum wall ${edit.min_wall_mm} mm (sampled estimate, p5)`) : ""}</p>
          <div className="mt-2 flex flex-wrap items-center gap-2">
            <button type="button" className="btn btn-sm" onClick={saveRules}>{tr("Guardar perfil", "Save profile")}</button>
            <input className="field" style={{ width: 160 }} value={cloneId} onChange={(e) => setCloneId(e.target.value)} placeholder={tr("id-del-clon", "clone-id")} aria-label={tr("Id del clon", "Id of the clone")} />
            <button type="button" className="btn btn-sm" disabled={!/^[a-z0-9][a-z0-9-]{1,47}$/.test(cloneId.trim().toLowerCase())} onClick={clone}>{tr("Clonar", "Clone")}</button>
            {(profile.edited || !profile.builtin) && <button type="button" className="btn btn-sm btn-danger" onClick={remove}>{profile.builtin ? tr("Restaurar valores de serie", "Restore the built-in values") : "Borrar perfil"}</button>}
          </div>
        </details>
      )}

      {history.length > 0 && (
        <div className="mt-3">
          <div className="help text-[length:var(--hoard-f0)]">{tr("Preparaciones de este modelo (", "Preparations of this model (")}{history.length})</div>
          <ul className="mt-1 text-[length:var(--hoard-f1)]">
            {history.slice(0, 6).map((h) => <li key={h.id}><span className={`chip ${PREP_STATUS[h.status]?.[0] || ""}`}>{PREP_CHIP[h.status] || h.status}</span> {h.profile_id}, {new Date(h.created_at * 1000).toLocaleString("es-ES")}, {h.id}</li>)}
          </ul>
        </div>
      )}
    </section>
  );
}
