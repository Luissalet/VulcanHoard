import React, { useEffect, useState } from "react";
import { api } from "../api.js";
import { tr } from "./animationI18n.js";
import { useApp } from "../App.jsx";

const SEVERITY = { error: "Error", warning: tr("Aviso", "Warning"), info: "Info", hint: tr("Pista", "Hint") };
const EVENT = "vulcan-gltf-report";

/** Badge text and chip class for a validation summary ({state, errors, warnings}). */
export function gltfBadge(summary) {
  const s = summary || {};
  if (s.state === "valid") return { text: tr("glTF válido", "Valid glTF"), cls: "chip-ok" };
  if (s.state === "warnings") return { text: `${s.warnings} ${s.warnings === 1 ? tr("aviso", "warning") : tr("avisos", "warnings")}`, cls: "chip-warn" };
  if (s.state === "errors") return { text: `${s.errors} ${s.errors === 1 ? "error" : tr("errores", "errors")}`, cls: "chip-danger" };
  if (s.state === "not_installed") return { text: tr("validador no instalado", "validator not installed"), cls: "chip-warn" };
  if (s.state === "error") return { text: tr("no se pudo validar", "validation failed"), cls: "chip-warn" };
  return { text: tr("glTF sin validar", "glTF not validated"), cls: "" };
}

/** Last saved report of a model (never runs the validator); follows the panel's "Validar" button through a window event. */
export function useGltfReport(modelId) {
  const [report, setReport] = useState(null);
  useEffect(() => {
    let alive = true;
    setReport(null);
    api.gltfReport(modelId).then((r) => alive && setReport(r)).catch(() => alive && setReport(null));
    const on = (e) => { if (e.detail?.id === modelId) setReport(e.detail.report); };
    window.addEventListener(EVENT, on);
    return () => { alive = false; window.removeEventListener(EVENT, on); };
  }, [modelId]);
  return [report, (r) => { setReport(r); window.dispatchEvent(new CustomEvent(EVENT, { detail: { id: modelId, report: r } })); }];
}

/** Small chip for the header of the model sheet. */
export function GltfChip({ model }) {
  const [report] = useGltfReport(model.id);
  const badge = gltfBadge(report?.summary);
  if (!report?.summary || report.summary.state === "none" || (!badge.cls.includes("danger") && !badge.cls.includes("ok") && model.format !== "glb")) return null;
  return (
    <a href={`#/modelo/${model.id}`} className={`chip ${badge.cls}`} data-gltf-chip={report?.summary?.state || "none"} title={tr("Validación glTF oficial de Khronos", "Official Khronos glTF validation")}>{badge.text}</a>
  );
}

function Messages({ messages, truncated }) {
  const order = ["error", "warning", "info", "hint"];
  const sorted = [...messages].sort((a, b) => order.indexOf(a.severity) - order.indexOf(b.severity));
  return (
    <div className="mt-3" data-gltf-messages>
      <ul className="text-[length:var(--hoard-f1)]" style={{ listStyle: "none", padding: 0 }}>
        {sorted.map((m, i) => (
          <li key={i} className="mb-1">
            <span className={`chip ${m.severity === "error" ? "chip-danger" : m.severity === "warning" ? "chip-warn" : ""}`}>{SEVERITY[m.severity] || m.severity}</span>{" "}
            <code>{m.code}</code> — {m.message}{m.pointer ? <>, <code>{m.pointer}</code></> : null}
          </li>
        ))}
      </ul>
      {truncated && <p className="help text-[length:var(--hoard-f1)]">{tr("Hay más mensajes de los que se muestran (el validador corta la lista).", "There are more messages than shown (the validator cuts the list).")}</p>}
    </div>
  );
}

function Facts({ info, report }) {
  const rows = [
    ["glTF", info.version], ["Generador", info.generator], ["Mallas", info.meshes], ["Materiales", info.materials], ["Texturas", info.textures],
    [tr("Animaciones", "Animations"), info.animations], [tr("Triángulos", "Triangles"), info.triangles], [tr("Vértices", "Vertices"), info.vertices],
    [tr("Extensiones usadas", "Extensions used"), (info.extensions_used || []).join(", ") || tr("ninguna", "none")], [tr("Extensiones requeridas", "Extensions required"), (info.extensions_required || []).join(", ") || tr("ninguna", "none")],
  ].filter(([, v]) => v !== null && v !== undefined && v !== "");
  return (
    <dl className="mt-3 grid grid-cols-2 gap-x-4 gap-y-1 text-[length:var(--hoard-f1)]" data-gltf-info>
      {rows.map(([k, v]) => (<React.Fragment key={k}><dt className="help">{k}</dt><dd>{String(v)}</dd></React.Fragment>))}
      <dt className="help">{tr("Validador", "Validator")}</dt><dd>Khronos glTF-Validator {report.validator_version || ""}</dd>
    </dl>
  );
}

/** glTF validation card of a model or variant: badge, "Validar" button and the readable report. */
export default function GltfValidationPanel({ model }) {
  const { act } = useApp();
  const [report, setReport] = useGltfReport(model.id);
  const [busy, setBusy] = useState(false);
  const run = async (force) => {
    setBusy(true);
    const r = await act(() => api.gltfValidate(model.id, force), tr("Validación terminada.", "Validation finished."));
    setBusy(false);
    if (r) setReport({ ...r, validated: r.status === "done" });
  };
  const summary = report?.summary;
  const badge = gltfBadge(summary);
  const done = report?.status === "done";
  const viaExport = report?.source === "web_glb";
  return (
    <section className="panel-white mt-4" id="gltf-panel" data-gltf-panel>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-[length:var(--hoard-f2)] font-semibold">Validación glTF (Khronos)</h2>
        <span className={`chip ${badge.cls}`} data-gltf-badge={summary?.state || "none"}>{badge.text}</span>
      </div>
      
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <button type="button" className="btn btn-sm btn-primary" disabled={busy} onClick={() => run(false)} data-gltf-validate>{done ? "Volver a validar" : "Validar"}</button>
        {done && <button type="button" className="btn btn-sm" disabled={busy} onClick={() => run(true)}>{tr("Forzar", "Force")}</button>}
        {busy && <span className="help">{tr("Validando", "Validating")}</span>}
      </div>
      {summary?.state === "not_installed" && <p className="help mt-2" style={{ color: "var(--danger-ink)" }}>{summary.message || tr("Hace falta Node.js y «npm install» en la carpeta de la app.", "It needs Node.js and \"npm install\" in the folder of the app.")}</p>}
      {summary?.state === "error" && <p className="help mt-2" style={{ color: "var(--danger-ink)" }}>{summary.message || report?.message}</p>}
      {done && (
        <div data-gltf-report>
          <p className="help mt-2 text-[length:var(--hoard-f1)]">
            {report.errors}{tr(" errores, ", " errors, ")}{report.warnings}{tr(" avisos, ", " warnings, ")}{report.infos}{tr(" informaciones, ", " notes, ")}{report.hints}{tr(" pistas", " hints")}{report.cached ? tr(", informe guardado", ", saved report") : ""}
            {viaExport ? `, exportado desde ${String(report.exported_from || model.format).toUpperCase()}` : ""}
          </p>
          {report.messages?.length > 0 ? <Messages messages={report.messages} truncated={report.truncated} /> : <p className="help mt-2 text-[length:var(--hoard-f1)]">{tr("Sin mensajes: el archivo cumple la especificación.", "No messages: the file meets the specification.")}</p>}
          {report.info && <Facts info={report.info} report={report} />}
        </div>
      )}
    </section>
  );
}
