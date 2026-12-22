import React, { useEffect, useRef, useState } from "react";
import { api } from "../api.js";
import { useApp } from "../App.jsx";
import { manualSteps, profileText, tr } from "./animationI18n.js";

/** Rule labels of the animated destination profiles (ids come from vulcan/asset_animation.py). */
const RULE = {
  accepted_formats: tr("Formato aceptado", "Accepted format"),
  max_bones: tr("Huesos máximos", "Maximum bones"),
  max_influences: tr("Influencias por vértice", "Influences per vertex"),
  require_normalized_weights: tr("Pesos normalizados", "Normalized weights"),
  require_named_clips: tr("Clips con nombre", "Named clips"),
  required_clips: tr("Clips obligatorios", "Required clips"),
  loop_continuity: tr("Bucle cerrado", "Closed loop"),
  forbid_nonuniform_bone_scale: tr("Sin escala no uniforme en huesos", "No non-uniform bone scale"),
  forbid_empty_channels: tr("Sin canales vacíos", "No empty channels"),
  forbid_unused_bones: tr("Sin huesos sin influencia", "No unused bones"),
  target_fps: tr("Fotogramas por segundo", "Frames per second"),
  max_triangles: tr("Triángulos", "Triangles"),
  max_textures: tr("Texturas", "Textures"),
  max_texture_px: tr("Lado máximo de textura", "Maximum texture dimension"),
  max_morph_targets: tr("Morph targets máximos", "Maximum morph targets"),
  forbid_empty_morph_targets: tr("Sin morph targets vacíos", "No empty morph targets"),
  max_root_drift_mm: tr("Raíz en el sitio (bucles)", "Root in place (loops)"),
};
const OP = { rename_clips: "Renombrar clips", drop_empty_channels: tr("Quitar canales vacíos", "Remove empty channels"), drop_unused_bones: tr("Quitar huesos sin influencia", "Remove bones with no influence"),
  limit_influences: tr("Limitar influencias", "Limit influences"), normalize_weights: tr("Normalizar pesos", "Normalise weights"), resample: tr("Remuestrear", "Resample"), trim: tr("Recortar", "Trim"), "trim+resample": tr("Recortar y remuestrear", "Trim and resample"),
  close_loop: tr("Cerrar bucle", "Close loop"), root_in_place: tr("Raíz en el sitio", "Root in place"), drop_empty_morph_targets: tr("Quitar morph targets vacíos", "Remove empty morph targets"), retarget: tr("Pasar a otro esqueleto", "Transfer to another rig") };
const STATUS = { pass: ["chip-ok", tr("cumple", "pass")], fail: ["chip-danger", tr("defecto", "fail")],
  not_evaluated: ["chip-warn", tr("sin evaluar", "not evaluated")] };
const PREP = { prepared: ["chip-ok", tr("Variante preparada y verificada", "Variant prepared and verified")], unchanged: ["chip-ok", tr("Sin cambios", "No changes")], rejected: ["chip-warn", tr("Rechazada (explicada)", "Rejected (explained)")], failed: ["chip-danger", tr("Fallida (explicada)", "Failed (explained)")] };
const EXPORT = { exported: ["chip-ok", tr("FBX escrito y releído: coincide", "FBX written and read back: it matches")], partial: ["chip-warn", "FBX escrito: coincide salvo lo indicado"],
  mismatch: ["chip-danger", tr("FBX escrito pero NO coincide al releerlo", "FBX written, but it does NOT match when read back")], failed: ["chip-danger", tr("No se pudo escribir el FBX", "The FBX could not be written")] };

function show(value) {
  if (value === null || value === undefined) return "—";
  if (value === true) return tr("sí", "yes");
  if (value === false) return "no";
  if (typeof value === "number") return Number.isInteger(value) ? String(value) : value.toFixed(3);
  if (Array.isArray(value)) return value.length ? value.map(show).join(", ") : tr("ninguno", "none");
  if (typeof value === "object") return Object.entries(value).map(([k, v]) => `${k}: ${show(v)}`).join(", ");
  return String(value);
}

const FIT = { tableLayout: "fixed", wordBreak: "break-word" }; // tables that wrap inside the panel instead of overflowing it

function Checks({ checks }) {
  return (
    <table className="w-full text-[length:var(--hoard-f1)]" style={FIT}>
      <thead><tr className="help text-left"><th>{tr("Regla", "Rule")}</th><th>{tr("Medido", "Measured")}</th><th>{tr("Límite", "Limit")}</th><th>{tr("Estado", "Status")}</th></tr></thead>
      <tbody>{checks.map((c, i) => (
        <tr key={i} data-anim-check={c.rule}>
          <td>{RULE[c.rule] || c.rule}</td><td className="num">{show(c.observed)}</td><td className="num">{show(c.limit)}</td>
          <td><span className={`chip ${STATUS[c.status][0]}`}>{STATUS[c.status][1]}</span>{c.note && <span className="help"> {tr(c.note_es ?? c.note, c.note)}</span>}</td>
        </tr>))}</tbody>
    </table>
  );
}

/** One clip as a block whose fields wrap: it fits any panel width without horizontal scrolling. */
function ClipRow({ clip, options, setClip, toggle, suggested }) {
  const key = clip.name || String(clip.index);
  const trim = options.trims[key] || ["", ""];
  const root = clip.root_motion;
  const travels = root && root.node !== null && root.horizontal_mm > 1;
  return (
    <div className="rounded-[var(--hoard-r2)] border p-2" style={{ borderColor: "var(--line)" }} data-anim-clip-row={key}>
      <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1 text-[length:var(--hoard-f1)]">
        <b className="text-[length:var(--hoard-f2)]">{clip.name || <span className="help">{tr("(sin nombre)", "(unnamed)")}</span>}</b>
        <span className="num">{clip.duration_s.toFixed(3)} s</span>
        <span className="num">{clip.key_rate_fps} fps</span>
        <span>{clip.channels} {tr("canales", "channels")}{clip.empty_channels ? `, ${clip.empty_channels} ${tr("vacíos", "empty")}` : ""}</span>
        <span>{clip.loop_expected ? `${tr("bucle", "loop")}: ${clip.loop_error_deg.toFixed(3)}°, ${clip.loop_error_mm.toFixed(3)} mm${clip.loop_worst_bone ? ` (${clip.loop_worst_bone})` : ""}` : <span className="help">{tr("no es bucle", "no loop")}</span>}</span>
        {travels && <span data-anim-root-travel>{tr("raíz", "root")} {root.bone}: {tr("avanza", "travels")} {root.horizontal_mm.toFixed(1)} mm ({root.speed_mps.toFixed(3)} m/s)</span>}
      </div>
      <div className="mt-2 flex flex-wrap items-center gap-2 text-[length:var(--hoard-f1)]">
        <input className="field" style={{ width: "min(160px, 100%)" }} aria-label={tr(`Nuevo nombre de ${key}`, `New name for ${key}`)} placeholder={clip.name || `clip_${clip.index}`}
               value={options.renames[key] || ""} onChange={(e) => setClip("renames", key, e.target.value)} />
        <span className="inline-flex items-center gap-1" data-anim-trim>{tr("Recortar", "Trim")}
          <input className="field num" style={{ width: 64 }} aria-label={tr(`Inicio de ${key}`, `Start of ${key}`)} placeholder="0" value={trim[0]} onChange={(e) => setClip("trims", key, [e.target.value, trim[1]])} />
          –
          <input className="field num" style={{ width: 64 }} aria-label={tr(`Fin de ${key}`, `End of ${key}`)} placeholder={clip.end_s.toFixed(2)} value={trim[1]} onChange={(e) => setClip("trims", key, [trim[0], e.target.value])} />
          s</span>
        <label className="inline-flex items-center gap-1"><input type="checkbox" className="h-cas" checked={options.close.includes(key)} onChange={() => toggle("close", key)} data-anim-close={key} />{tr("Cerrar bucle", "Close loop")}{suggested.close.includes(key) ? tr(" (sugerido)", " (suggested)") : ""}</label>
        {travels && <label className="inline-flex items-center gap-1"><input type="checkbox" className="h-cas" checked={options.inPlace.includes(key)} onChange={() => toggle("inPlace", key)} data-anim-in-place={key} />{tr("En el sitio", "In place")}{suggested.inPlace.includes(key) ? tr(" (sugerido)", " (suggested)") : ""}</label>}
      </div>
    </div>
  );
}

function MorphTable({ morph }) {
  if (!morph || !morph.meshes?.length) return null;
  return (
    <div className="text-[length:var(--hoard-f1)]" data-anim-morph>
      <b>Morph targets</b>
      {morph.meshes.map((m) => (
        <table key={m.mesh} className="mt-1 w-full" style={FIT}>
          <thead><tr className="help text-left"><th>{m.name || `${tr("malla", "mesh")} ${m.mesh}`}</th><th>{tr("Desplazamiento máx.", "Max. displacement")}</th><th>{tr("Lo mueven", "Animated by")}</th><th>{tr("Estado", "Status")}</th></tr></thead>
          <tbody>{m.rows.map((r) => (
            <tr key={r.index} data-anim-morph-row={r.name}><td>{r.name}</td><td className="num">{r.max_displacement_mm.toFixed(3)} mm</td>
              <td>{r.animated_in.length ? r.animated_in.join(", ") : <span className="help">{tr("ningún clip", "no clips")}</span>}</td>
              <td>{r.empty ? <span className="chip chip-warn">{tr("vacío", "empty")}</span> : <span className="chip chip-ok">{tr("mueve", "moves")}</span>}</td></tr>))}</tbody>
        </table>))}
    </div>
  );
}

function OpLine({ op }) {
  return (
    <li><b>{OP[op.op] || op.op}</b>{op.clip !== undefined ? `, ${op.clip}` : ""}{op.duration_s !== undefined ? `, ${op.duration_s.toFixed(3)} s` : ""}{op.fps ? `, ${op.fps} fps` : ""}
      {op.error_deg !== undefined && `, error ${op.error_deg.toFixed(4)}° / ${op.error_mm.toFixed(4)} mm`}
      {op.removed && op.op === "drop_unused_bones" && `, ${op.removed.map((b) => b.bone).join(", ")} (quedan ${op.bones_left})`}
      {op.meshes_split?.length > 0 && tr(`, malla copiada para ${op.meshes_split.map((s) => s.nodes.join(", ")).join("; ")} (pieles con huesos distintos)`, `, mesh copied for ${op.meshes_split.map((s) => s.nodes.join(", ")).join("; ")} (skins with different bones)`)}
      {op.removed && op.op === "drop_empty_morph_targets" && `, ${op.removed.map((r) => r.name).join(", ")}`}
      {op.dropped && `, ${op.dropped.map((d) => `${d.clip}: ${d.bone}.${d.path}`).join(", ")}`}
      {op.renamed && `, ${op.renamed.map((r) => `${r.from ?? tr("(sin nombre)", "(no name)")} → ${r.to}`).join(", ")}`}
      {op.keep && tr(`, ${op.keep} por vértice, peso máximo quitado ${op.max_weight_dropped.toFixed(3)}`, `, ${op.keep} per vertex, largest weight removed ${op.max_weight_dropped.toFixed(3)}`)}
      {op.op === "close_loop" && tr(`, corrección ${op.max_correction_deg.toFixed(3)}° / ${op.max_correction_mm.toFixed(3)} mm, error de bucle después ${op.loop_error_deg_after.toFixed(4)}°`, `, correction ${op.max_correction_deg.toFixed(3)}° / ${op.max_correction_mm.toFixed(3)} mm, loop error after ${op.loop_error_deg_after.toFixed(4)}°`)}
      {op.op === "root_in_place" && `, ${op.bone}: quitados ${op.removed_horizontal_mm.toFixed(1)} mm (${op.velocity_mps.map((v) => v.toFixed(3)).join(", ")} m/s guardados como root_motion)`}</li>
  );
}

/** FBX out through Blender: the written FBX is read back by Blender and compared with the source. */
function FbxExport({ source, preparationId }) {
  const { act } = useApp();
  const [status, setStatus] = useState(null);
  const [receipt, setReceipt] = useState(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => { api.animFbxStatus().then(setStatus).catch(() => setStatus(null)); }, []);
  useEffect(() => setReceipt(null), [preparationId, JSON.stringify(source)]); // eslint-disable-line react-hooks/exhaustive-deps
  const run = async () => {
    setBusy(true);
    const r = await act(() => api.animFbxExport(preparationId ? { preparation_id: preparationId } : source));
    setBusy(false);
    if (r) setReceipt(r);
  };
  const rt = receipt?.roundtrip;
  return (
    <div className="text-[length:var(--hoard-f1)]" data-anim-fbx>
      <div className="flex flex-wrap items-center gap-2">
        <button type="button" className="btn btn-sm" disabled={busy || (status && !status.available)} onClick={run} data-anim-fbx-export>
          {preparationId ? tr("Exportar la variante a FBX", "Export variant to FBX") : tr("Exportar a FBX", "Export to FBX")}</button>
        {busy && <span className="help">{tr("Blender escribe el FBX y lo vuelve a leer para compararlo", "Blender writes and reads back the FBX to compare it")}</span>}
        {status && !status.available && <span className="help">{tr("Blender no está instalado. Indica su ruta con VULCAN_BLENDER.", "Blender is unavailable. Set its path with VULCAN_BLENDER.")}</span>}
        {status?.available && !busy && !receipt && <span className="help">{tr(`Con Blender ${status.version || ""} en segundo plano; el original no se toca.`, `Blender ${status.version || ""} runs in the background and preserves the original file.`)}</span>}
      </div>
      {receipt && (
        <div className="mt-2 grid gap-1" data-anim-fbx-receipt>
          <div className="flex flex-wrap items-center gap-2">
            <span className={`chip ${(EXPORT[receipt.status] || ["chip-warn", receipt.status])[0]}`} data-anim-fbx-status={receipt.status}>{(EXPORT[receipt.status] || [null, receipt.status])[1]}</span>
            {receipt.output && <a className="btn btn-sm" href={api.animFbxExportFileUrl(receipt.id)} download>{tr("Descargar FBX", "Download FBX")}</a>}
            {receipt.reason && <span className="help">{receipt.reason}</span>}
          </div>
          {rt && <p className="help">{tr("Releído por Blender: ", "Read back by Blender: ")}{rt.clips.filter((c) => c.found).length}/{rt.clips.length} clips, {rt.joints - rt.joints_missing.length}/{rt.joints}{tr(" huesos, posición de huesos al empezar y acabar cada clip con un error máximo de ", " bones, bone positions at the start and end of each clip with a maximum error of ")}{rt.max_joint_position_error_mm.toFixed(3)}{tr(" mm (tolerancia ", " mm (tolerance ")}{rt.tolerance_mm} mm)
            {rt.clips_lost_by_fbx?.length ? tr(`, sin toma propia en el FBX: ${rt.clips_lost_by_fbx.join(", ")} (solo mueven morph targets)`, `, without a take of their own in the FBX: ${rt.clips_lost_by_fbx.join(", ")} (they only move morph targets)`) : ""}.</p>}
        </div>
      )}
    </div>
  );
}

/** Retarget: the clips of this asset onto another rig (other bone names, sizes, rest axes). */
function Retarget({ source, onPreview }) {
  const { act } = useApp();
  const [target, setTarget] = useState("");
  const [mapText, setMapText] = useState("");
  const [clips, setClips] = useState("");
  const [busy, setBusy] = useState(false);
  const [receipt, setReceipt] = useState(null);
  const run = async () => {
    let map = null;
    if (mapText.trim()) {
      try { map = JSON.parse(mapText); } catch (e) { await act(() => Promise.reject(new Error(tr("El mapa de huesos no es JSON válido.", "The bone map is not valid JSON.")))); return; }
    }
    const body = { target_path: target.trim().replace(/^"|"$/g, ""), map, clips: clips.trim() ? clips.split(",").map((c) => c.trim()).filter(Boolean) : null };
    if (source.model_id) body.source_id = source.model_id; else body.source_path = source.path;
    setBusy(true);
    const r = await act(() => api.animRetarget(body));
    setBusy(false);
    if (r) setReceipt(r);
  };
  const op = receipt?.operations?.[0];
  return (
    <details className="mt-3 text-[length:var(--hoard-f1)]" data-anim-retarget>
      <summary>{tr("Pasar las animaciones a otro esqueleto", "Retarget animations to another skeleton")}</summary>
      
      <div className="mt-2 flex flex-wrap items-center gap-2">
        <input className="field" style={{ flex: "1 1 260px" }} placeholder={tr("Ruta del GLB, glTF o FBX con el esqueleto destino", "Path of the GLB, glTF or FBX with the target rig")} value={target} onChange={(e) => setTarget(e.target.value)} aria-label={tr("Esqueleto destino", "Target rig")} data-anim-retarget-target />
        <input className="field" style={{ flex: "1 1 160px" }} placeholder={tr("Clips (todos si vacío): idle, walk", "Clips (all if empty): idle, walk")} value={clips} onChange={(e) => setClips(e.target.value)} aria-label={tr("Clips a pasar", "Clips to transfer")} />
        <button type="button" className="btn btn-sm btn-primary" disabled={busy || !target.trim()} onClick={run} data-anim-retarget-run>{tr("Pasar animaciones", "Transfer animations")}</button>
      </div>
      <textarea className="field mt-2" style={{ minHeight: 60, fontFamily: "ui-monospace, monospace", fontSize: 12 }} placeholder='Mapa opcional {"hueso origen": "hueso destino"}' value={mapText} onChange={(e) => setMapText(e.target.value)} aria-label={tr("Mapa de huesos", "Bone map")} />
      {busy && <p className="help">{tr("Emparejando, escribiendo, midiendo y reproduciendo en three.js", "Matching, writing, measuring and playing in three.js")}</p>}
      {receipt && (
        <div className="mt-2 grid gap-2" data-anim-retarget-receipt>
          <div className="flex flex-wrap items-center gap-2">
            <span className={`chip ${PREP[receipt.status][0]}`} data-anim-retarget-status={receipt.status}>{PREP[receipt.status][1]}</span>
            {receipt.reason && <span className="help">{receipt.reason}</span>}
            {receipt.output && <>
              <button type="button" className="btn btn-sm" onClick={() => onPreview && onPreview(api.animPreparationFileUrl(receipt.id))} data-anim-retarget-preview>{tr("Ver en el visor", "See in the viewer")}</button>
              <a className="btn btn-sm" href={api.animPreparationFileUrl(receipt.id)} download>{tr("Descargar GLB", "Download GLB")}</a></>}
          </div>
          {receipt.fidelity && <p>{tr("Diferencia medida en el archivo escrito entre el giro de cada hueso destino y el de su origen: ", "Difference measured in the written file between the turn of each target bone and its source: ")}<b>{receipt.fidelity.max_rotation_change_error_deg.toFixed(4)}°</b>
            {op?.root && tr(`, desplazamiento de la raíz ${op.root.source} → ${op.root.target} ×${op.root.translation_scale.toFixed(3)}, error ${receipt.fidelity.max_root_travel_error_mm.toFixed(3)} mm`, `, root travel ${op.root.source} → ${op.root.target} ×${op.root.translation_scale.toFixed(3)}, error ${receipt.fidelity.max_root_travel_error_mm.toFixed(3)} mm`)}
            {receipt.reimport?.comparison && <>, three.js: {receipt.reimport.comparison.ok ? <span className="chip chip-ok">{tr("coincide", "matches")}</span> : <span className="chip chip-danger">{tr("no coincide", "does not match")}</span>}</>}</p>}
          {receipt.mapping && (
            <table className="w-full" style={FIT}><thead><tr className="help text-left"><th>{tr("Origen", "Source")}</th><th>{tr("Destino", "Target")}</th><th>{tr("Cómo", "How")}</th><th>{tr("Reposo (dif.)", "Rest (diff.)")}</th></tr></thead>
              <tbody>{receipt.mapping.map((m) => <tr key={m.target}><td>{m.source}</td><td>{m.target}</td><td>{m.how === "map" ? "mapa" : "nombre"}</td>
                <td className="num">{m.rest_direction_difference_deg !== undefined ? `${m.rest_direction_difference_deg.toFixed(2)}°` : ""}</td></tr>)}</tbody></table>)}
          {op && (op.unpaired_source_bones.length > 0 || op.unpaired_target_bones.length > 0) &&
            <p className="help">{tr("Sin pareja: origen ", "Without a match: source ")}{op.unpaired_source_bones.join(", ") || "ninguno"}{tr(", destino ", ", target ")}{op.unpaired_target_bones.join(", ") || "ninguno"}</p>}
        </div>
      )}
    </details>
  );
}

/** Animated asset panel: skeleton, clip and morph report (draft), options and the verified preparation with its receipt,
 * FBX export through Blender and retargeting onto another rig. */
export default function AnimationPanel({ model = null, path = "", onPreview }) {
  const source = model ? { model_id: model.id } : { path };
  const sourceKey = model ? `m${model.id}` : path;
  const { act } = useApp();
  const [profiles, setProfiles] = useState([]);
  const [target, setTarget] = useState("web-animated");
  const [report, setReport] = useState(null);
  const [receipt, setReceipt] = useState(null);
  const [history, setHistory] = useState([]);
  const [busy, setBusy] = useState("");
  const empty = { renames: {}, trims: {}, fps: "", dropEmpty: true, dropBones: false, normalize: true, limit: "", close: [], inPlace: [], dropMorph: false };
  const [options, setOptions] = useState(empty);
  const [rulesText, setRulesText] = useState("");
  const [cloneId, setCloneId] = useState("");
  const request = useRef(0);

  const loadProfiles = () => api.animTargets().then((r) => setProfiles(r.profiles)).catch(() => setProfiles([]));
  const loadHistory = () => api.animPreparations(model?.id).then((r) => setHistory(r.preparations)).catch(() => setHistory([]));
  useEffect(() => { loadProfiles(); }, []);
  useEffect(() => { setReport(null); setReceipt(null); loadHistory(); }, [sourceKey, target]); // eslint-disable-line react-hooks/exhaustive-deps
  const profile = profiles.find((p) => p.id === target);
  const profileLabel = profile && profileText(profile);
  const manual = report ? manualSteps(report) : [];
  const remainingManual = receipt ? manualSteps(receipt) : [];
  useEffect(() => setRulesText(profile ? JSON.stringify(profile.rules, null, 2) : ""), [profile?.id, profiles]); // eslint-disable-line react-hooks/exhaustive-deps
  const suggestedOp = (op) => (report?.suggested || []).find((s) => s.op === op)?.clips?.map(String) || [];
  const suggested = { close: suggestedOp("close_loops"), inPlace: suggestedOp("root_in_place") };

  const inspect = async () => {
    const id = ++request.current;
    setBusy(String(source.path || "").toLowerCase().endsWith(".fbx") || model?.format === "fbx"
      ? tr("Convirtiendo el FBX con Blender y midiendo", "Converting the FBX with Blender and measuring")
      : tr("Midiendo el esqueleto y los clips", "Measuring the skeleton and clips"));
    const r = await act(() => api.animInspect({ target, ...source }));
    if (id !== request.current) return;
    setBusy("");
    if (!r) return;
    setReport(r); setReceipt(null);
    const ops = new Set(r.operations.map((o) => o.op));
    setOptions({ ...empty, fps: ops.has("resample") ? String(r.profile.rules.target_fps) : "", dropEmpty: ops.has("drop_empty_channels"),
      dropBones: ops.has("drop_unused_bones"), normalize: ops.has("normalize_weights"), limit: ops.has("limit_influences") ? String(r.profile.rules.max_influences) : "",
      dropMorph: ops.has("drop_empty_morph_targets") });
  };
  const prepare = async () => {
    const id = ++request.current;
    const renames = Object.fromEntries(Object.entries(options.renames).filter(([, v]) => v && v.trim()));
    const trims = Object.fromEntries(Object.entries(options.trims).filter(([, v]) => v && v[0] !== "" && v[1] !== "").map(([k, v]) => [k, [Number(v[0]), Number(v[1])]]));
    setBusy(tr("Preparando, reimportando con three.js y comparando", "Preparing, importing again with three.js and comparing"));
    const r = await act(() => api.animPrepare({ ...source, target, renames, trims, resample_fps: options.fps ? Number(options.fps) : null,
      drop_empty_channels: options.dropEmpty, drop_unused_bones: options.dropBones, normalize_weights: options.normalize,
      limit_influences: options.limit ? Number(options.limit) : null, close_loops: options.close.length ? options.close : null,
      root_in_place: options.inPlace.length ? options.inPlace : null, drop_empty_morph_targets: options.dropMorph }));
    if (id !== request.current) return;
    setBusy("");
    if (r) { setReceipt(r); loadHistory(); }
  };
  const saveRules = async () => {
    let rules;
    try { rules = JSON.parse(rulesText); } catch (e) { await act(() => Promise.reject(new Error(tr("Las reglas no son JSON válido.", "The rules are not valid JSON.")))); return; }
    const r = await act(() => api.saveAnimTarget({ id: target, rules }), tr("Perfil guardado.", "Profile saved."));
    if (r) { await loadProfiles(); setReport(null); }
  };
  const clone = async () => {
    const id = cloneId.trim().toLowerCase();
    const r = await act(() => api.saveAnimTarget({ id, name: `${profile.name} (${id})`, clone_from: target }), "Perfil clonado.");
    if (r) { await loadProfiles(); setTarget(id); setCloneId(""); }
  };
  const setClip = (kind, key, value) => setOptions((o) => ({ ...o, [kind]: { ...o[kind], [key]: value } }));
  const toggle = (kind, key) => setOptions((o) => ({ ...o, [kind]: o[kind].includes(key) ? o[kind].filter((k) => k !== key) : [...o[kind], key] }));

  return (
    <section className="panel-white mt-4" data-animation-panel style={{ minWidth: 0 }}>
      <h2 className="text-[length:var(--hoard-f2)] font-semibold">{tr("Animaciones para entregar", "Animations for delivery")}</h2>
      <details className="mt-1"><summary className="help cursor-pointer">{tr("Qué mide y qué cambia", "What it measures and changes")}</summary>
      <p className="help mt-1">{tr(
        <>El <b>informe</b> mide el esqueleto (huesos, influencias, pesos), los clips (nombres, duración, fotogramas, si el bucle cierra, cuánto avanza la raíz) y los morph targets frente a un perfil de destino animado, sin cambiar nada. <b>Preparar</b> escribe un GLB nuevo, lo vuelve a medir y lo reproduce en three.js para comparar la pose final de cada clip. Cerrar bucles y dejar clips en el sitio cambian el movimiento: solo se hacen si los marcas. Mide integridad y continuidad, no la calidad artística.</>,
        <>The <b>report</b> checks the skeleton, clips, loops, root motion and morph targets against a delivery profile. <b>Prepare</b> writes a new GLB, checks it again and plays it in three.js to compare each clip's final pose. Select loop closure or in-place motion to apply those changes. The report measures integrity and continuity.</>
      )}</p>
      </details>
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <select className="field" style={{ width: "auto", maxWidth: "100%" }} aria-label={tr("Perfil animado", "Animation profile")} value={target} onChange={(e) => setTarget(e.target.value)} data-anim-target>
          {profiles.map((p) => <option key={p.id} value={p.id}>{profileText(p).name}{p.edited ? tr(" (editado)", " (edited)") : ""}</option>)}
        </select>
        <button type="button" className="btn btn-sm" disabled={!!busy} onClick={inspect} data-anim-inspect>{tr("Inspeccionar animaciones", "Inspect animations")}</button>
        <button type="button" className="btn btn-sm btn-primary" disabled={!!busy || !report} onClick={prepare} data-anim-prepare>{tr("Preparar variante animada", "Prepare animated variant")}</button>
        {busy && <span className="help">{busy}</span>}
      </div>
      {profileLabel?.description && <p className="help mt-1 text-[length:var(--hoard-f1)]">{profileLabel.description}</p>}

      {report && (
        <div className="mt-3 grid gap-3" data-anim-report>
          <div className="flex flex-wrap items-center gap-2 text-[length:var(--hoard-f2)]">
            <span className="chip chip-accent">{tr("Borrador", "Draft")}</span>
            <span className={`chip ${report.summary.compliant ? "chip-ok" : "chip-danger"}`}>{report.summary.compliant ? tr("Cumple lo medido", "Passes measured checks") : `${report.summary.fail} ${tr("defecto(s)", "defect(s)")}`}</span>
            {report.skeleton && <span className="help">{report.skeleton.max_bones} {tr("huesos", "bones")}, {tr("hasta", "up to")} {report.skeleton.max_influences} {tr("influencias", "influences")}, {report.skeleton.skinned_vertices} {tr("vértices con piel", "skinned vertices")}, {report.materials.triangles} {tr("triángulos", "triangles")}, {report.materials.textures} {tr("textura(s)", "texture(s)")}{report.morph?.max_targets ? `, ${report.morph.max_targets} morph target(s)` : ""}</span>}
          </div>
          {report.converted_from && <p className="help text-[length:var(--hoard-f1)]" data-anim-converted>{tr("Leído de un FBX convertido con Blender", "Read from an FBX converted with Blender")} {report.converted_from.blender?.version || ""}{report.converted_from.cached ? tr(" (conversión ya hecha antes)", " (cached conversion)") : ""}: {report.converted_from.from.path}</p>}
          <div className="grid gap-2" data-anim-clips>
            {report.clips.map((c) => <ClipRow key={c.index} clip={c} options={options} setClip={setClip} toggle={toggle} suggested={suggested} />)}
          </div>
          <MorphTable morph={report.morph} />
          <Checks checks={report.checks} />
          {manual.length > 0 && <div className="text-[length:var(--hoard-f1)]" data-anim-manual>
            <b>{tr("A mano en la herramienta de animación", "Manual steps in the animation tool")}</b>
            <ul className="list-disc pl-5">{manual.map((step) => <li key={step}>{step}</li>)}</ul>
          </div>}
          <div className="flex flex-wrap items-center gap-3 text-[length:var(--hoard-f1)]" data-anim-options>
            <b>{tr("Operaciones", "Operations")}</b>
            <label className="inline-flex items-center gap-1"><input type="checkbox" className="h-cas" checked={options.dropEmpty} onChange={(e) => setOptions({ ...options, dropEmpty: e.target.checked })} />{tr("Quitar canales vacíos", "Remove empty channels")}</label>
            <label className="inline-flex items-center gap-1"><input type="checkbox" className="h-cas" checked={options.dropBones} onChange={(e) => setOptions({ ...options, dropBones: e.target.checked })} data-anim-drop-bones />{tr("Quitar huesos sin influencia", "Remove unused bones")}{report.skeleton?.removable_bones?.length ? ` (${report.skeleton.removable_bones.map((b) => b.name).join(", ")})` : ""}</label>
            <label className="inline-flex items-center gap-1"><input type="checkbox" className="h-cas" checked={options.normalize} onChange={(e) => setOptions({ ...options, normalize: e.target.checked })} />{tr("Normalizar pesos", "Normalize weights")}</label>
            {report.morph?.empty?.length > 0 && <label className="inline-flex items-center gap-1"><input type="checkbox" className="h-cas" checked={options.dropMorph} onChange={(e) => setOptions({ ...options, dropMorph: e.target.checked })} data-anim-drop-morph />{tr("Quitar morph targets vacíos", "Remove empty morph targets")} ({report.morph.empty.map((m) => m.name).join(", ")})</label>}
            <label className="inline-flex items-center gap-1">{tr("Influencias máx.", "Max. influences")}<input className="field num" style={{ width: 56 }} value={options.limit} onChange={(e) => setOptions({ ...options, limit: e.target.value })} aria-label={tr("Influencias máximas por vértice", "Maximum influences per vertex")} /></label>
            <label className="inline-flex items-center gap-1">{tr("Remuestrear a", "Resample to")}<input className="field num" style={{ width: 64 }} value={options.fps} onChange={(e) => setOptions({ ...options, fps: e.target.value })} aria-label={RULE.target_fps} data-anim-fps />fps</label>
          </div>
        </div>
      )}

      {receipt && (
        <div className="mt-3 grid gap-2 text-[length:var(--hoard-f1)]" data-anim-receipt>
          <div className="flex flex-wrap items-center gap-2">
            <span className={`chip ${PREP[receipt.status][0]}`} data-anim-status={receipt.status}>{PREP[receipt.status][1]}</span>
            {receipt.reason && <span className="help">{receipt.reason}</span>}
            {receipt.output && <>
              <button type="button" className="btn btn-sm" onClick={() => onPreview && onPreview(api.animPreparationFileUrl(receipt.id))} data-anim-preview>{tr("Ver en el visor", "See in the viewer")}</button>
              <a className="btn btn-sm" href={api.animPreparationFileUrl(receipt.id)} download>{tr("Descargar GLB", "Download GLB")}</a>
              <span className="help">SHA-256 {receipt.output.sha256.slice(0, 12)}…, original {receipt.original_unchanged ? "intacto" : "CAMBIADO"}</span>
            </>}
          </div>
          {receipt.operations.length > 0 && <ul className="list-disc pl-5" data-anim-ops>{receipt.operations.map((op, i) => <OpLine key={i} op={op} />)}</ul>}
          {receipt.after && <><b>{tr("Después (medido de nuevo en el archivo escrito)", "After (measured again in the written file)")}</b><Checks checks={receipt.after.checks} /></>}
          {receipt.reimport?.comparison?.clips && (
            <div data-anim-reimport>
              <b>{tr("Reimportación independiente (", "Independent import (")}{receipt.reimport.consumer})</b>: {receipt.reimport.comparison.ok ? <span className="chip chip-ok">{tr("coincide", "matches")}</span> : <span className="chip chip-danger">{tr("no coincide", "does not match")}</span>}
              <table className="w-full" style={FIT}><thead><tr className="help text-left"><th>Clip</th><th>{tr("Se reproduce", "Plays")}</th><th>Duración (Vulcan / three.js)</th><th>{tr("Pose final: error", "Final pose: error")}</th></tr></thead>
                <tbody>{receipt.reimport.comparison.clips.map((c) => (
                  <tr key={c.clip}><td>{c.clip}</td><td>{show(c.plays)}</td><td className="num">{c.duration_s.toFixed(3)} / {c.three_duration_s?.toFixed(3) ?? ""} s</td>
                    <td className="num">{c.final_pose_error_deg !== undefined ? `${c.final_pose_error_deg.toFixed(5)}°, ${c.final_pose_error_mm.toFixed(5)} mm${c.final_pose_error_weights ? `, pesos ${c.final_pose_error_weights.toFixed(5)}` : ""}` : ""}</td></tr>))}</tbody></table>
            </div>
          )}
          {remainingManual.length > 0 && <p className="help">{tr("Queda a mano", "Remaining manual steps")}: {remainingManual.join(", ")}</p>}
        </div>
      )}

      <div className="mt-3"><FbxExport source={source} preparationId={receipt?.output ? receipt.id : null} /></div>
      <Retarget source={source} onPreview={onPreview} />

      {history.length > 0 && (
        <details className="mt-3 text-[length:var(--hoard-f1)]" data-anim-history>
          <summary>{tr("Preparaciones animadas anteriores (", "Earlier animated preparations (")}{history.length})</summary>
          <ul className="list-disc pl-5">{history.map((h) => (
            <li key={h.id}>{new Date(h.created * 1000).toLocaleString("es-ES")}, {h.profile}, <span className={`chip ${PREP[h.status]?.[0] || ""}`}>{h.status}</span>, {h.operations.map((o) => OP[o] || o).join(", ") || tr("sin operaciones", "no operations")}
              {h.output && <>, <button type="button" className="btn-link" onClick={() => onPreview && onPreview(api.animPreparationFileUrl(h.id))}>{tr("ver", "see")}</button></>}</li>))}</ul>
        </details>
      )}

      {profile && (
        <details className="mt-3 text-[length:var(--hoard-f1)]" data-anim-profile>
          <summary>{tr(`Reglas del perfil «${profileLabel.name}»`, `Rules for ${profileLabel.name}`)}</summary>
          <textarea className="field mt-2" style={{ minHeight: 180, fontFamily: "ui-monospace, monospace", fontSize: 12 }} value={rulesText} onChange={(e) => setRulesText(e.target.value)} aria-label={tr("Reglas del perfil animado (JSON)", "Rules of the animated profile (JSON)")} />
          <div className="mt-2 flex flex-wrap items-center gap-2">
            <button type="button" className="btn btn-sm" onClick={saveRules}>{tr("Guardar reglas", "Save rules")}</button>
            <input className="field" style={{ width: 160 }} placeholder={tr("id del nuevo perfil", "id of the new profile")} value={cloneId} onChange={(e) => setCloneId(e.target.value)} aria-label={tr("Id del perfil clonado", "Id of the cloned profile")} />
            <button type="button" className="btn btn-sm" disabled={!cloneId.trim()} onClick={clone}>{tr("Clonar", "Clone")}</button>
          </div>
        </details>
      )}
    </section>
  );
}

/** In a model card: the animation panel for a GLB/glTF/FBX that carries clips, a skin or morph targets. */
export function ModelAnimation({ model, onPreview }) {
  const [summary, setSummary] = useState(null);
  const [error, setError] = useState("");
  useEffect(() => {
    let alive = true;
    setSummary(null); setError("");
    api.animSummary(model.id).then((s) => alive && setSummary(s)).catch((e) => alive && setError(e.message));
    return () => { alive = false; };
  }, [model.id, model.sha256]);
  if (error) return <p className="help mt-3 text-[length:var(--hoard-f1)]" data-model-animation-error>{tr("No se pudieron leer las animaciones:", "The animations could not be read:")} {error}</p>;
  if (!summary) return model.format === "fbx" ? <p className="help mt-3 text-[length:var(--hoard-f1)]">{tr("Leyendo el FBX con Blender", "Reading the FBX with Blender")}</p> : null;
  if (!summary.animated) return null;
  return (
    <div data-model-animation>
      <p className="help mt-3 text-[length:var(--hoard-f1)]">{tr("Asset animado:", "Animated asset:")} {summary.clips.length} clip(s){summary.clips.length ? ` (${summary.clips.map((c) => c.name || tr("sin nombre", "no name")).join(", ")})` : ""}, {summary.bones}{tr(" huesos", " bones")}{summary.morph_targets ? `, ${summary.morph_targets} morph target(s)` : ""}{tr(", también en la página ", ", also on the page ")}<a className="btn-link" href="#/animar">{tr("Animaciones", "Animations")}</a>.</p>
      <AnimationPanel model={model} onPreview={onPreview} />
    </div>
  );
}
