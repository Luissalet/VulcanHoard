import React, { useEffect, useRef, useState } from "react";
import { api } from "../api.js";
import { cadAcknowledgedFields, cadDraftValues, cadParamChanges, cadVariantRequest } from "../cad-params.js";
import { useDraft } from "../useDraft.js";
import { useCopilotContext, useCopilotRefresh } from "../copilot.js";
import CadFitPanel from "./CadFitPanel.jsx";
import { cadUsageText } from "../cad-intent.js";
import { useApp } from "../App.jsx";
import { tr } from "./animationI18n.js";
import { Balance } from "./PieceChanges.jsx";
import { Fold } from "./PartSheet.jsx";

const measure = (value) => value == null ? tr("sin medir", "not measured") : Array.isArray(value) ? `${value.join(" × ")} mm` : `${value} mm³`;
const warningText = (warning) => warning === "the part does not match the requested measures: see verification.items" ? tr("La pieza no coincide con los objetivos guardados; revisa la tabla de verificación.", "The part does not match the saved targets; see the check table.") : warning;
const measureName = (name) => ({ bbox_x_mm: tr("Eje X (mm)", "X axis (mm)"), bbox_y_mm: tr("Eje Y (mm)", "Y axis (mm)"), bbox_z_mm: tr("Eje Z (mm)", "Z axis (mm)"), volume_mm3: tr("Volumen (mm³)", "Volume (mm³)") })[name] || name;
const expression = (info, param) => param.expression ?? (typeof info.spec?.params?.[param.name] === "string" ? info.spec.params[param.name] : null);

/** One measure of the recipe: its name, its value and a slider between its limits. */
function Measure({ id, param, value, onChange, note }) {
  const low = param.min ?? Math.min(0, (param.value ?? 0) / 2), high = param.max ?? Math.max(10, (param.value ?? 0) * 2);
  const step = high - low > 40 ? 0.5 : 0.1;
  const said = param.name.replaceAll("_", " ");
  return <div className="medida" title={note || undefined}>
    <label htmlFor={`cad-${id}-${param.name}`}>{said.charAt(0).toUpperCase() + said.slice(1)}{param.description && <small className="help">{param.description}</small>}</label>
    <span><input id={`cad-${id}-${param.name}`} className="field num" inputMode="decimal" data-copilot-field={param.name} value={value} onChange={(event) => onChange(event.target.value)} /> <small className="help">{param.unit || "mm"}</small></span>
    <input type="range" className="h-des" aria-label={said} min={low} max={high} step={step} value={Number(value) || 0} onChange={(event) => onChange(String(Number(event.target.value)))} />
  </div>;
}

export default function CadParameters({ id, onRegenerated, work }) {
  const { notify } = useApp();
  const [info, setInfo] = useState(null);
  const [none, setNone] = useState(false);              // most parts have no recipe: then there is nothing to show
  const [loading, setLoading] = useState(false);
  const [readError, setReadError] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState(null);
  const [renderVersion, setRenderVersion] = useState(0);
  const [variantName, setVariantName] = useState(null);
  const [variantBusy, setVariantBusy] = useState(false);
  const [variantError, setVariantError] = useState("");
  const [variant, setVariant] = useState(null);
  const draft = useDraft(id, {});
  const currentFields = useRef(draft.fields);
  currentFields.current = draft.fields;
  const generation = useRef(0), mounted = useRef(true);
  useEffect(() => { mounted.current = true; return () => { mounted.current = false; generation.current++; }; }, []);
  const read = async () => {
    const request = ++generation.current;
    setLoading(true); setReadError("");
    try {
      const value = await api.cadInfo(id);
      if (!mounted.current || request !== generation.current) return;
      setInfo(value); draft.receive(cadDraftValues(value.params)); setRenderVersion((version) => version + 1);
      setVariantName((name) => name ?? `${value.spec.name || "Pieza"}, variante`.slice(0, 80));
    } catch (failure) { if (mounted.current && request === generation.current) { if (failure.status === 404) setNone(true); else setReadError(failure.message); } }
    finally { if (mounted.current && request === generation.current) setLoading(false); }
  };
  useEffect(() => { void read(); }, [id]); // eslint-disable-line react-hooks/exhaustive-deps
  useCopilotRefresh(() => { if (info) return read(); });
  useCopilotContext({ model_id: id, editor: { kind: "cad-parameters", fields: draft.fields, dirty_fields: draft.dirty } }, `cad:${id}`, true);
  useCopilotContext({ model_id: id, editor: { kind: "cad-variant", fields: { name: variantName ?? "", params: draft.fields }, dirty_fields: [...draft.dirty.map((name) => `params.${name}`), ...(variantName ? ["name"] : [])] } }, `variant:${id}`, true);
  const { changes, error: invalid } = cadParamChanges(info?.params || [], draft.fields);
  const names = Object.keys(changes);
  // The part as it would be with these numbers, over the part as it is.
  const wanted = names.length && !invalid ? JSON.stringify(changes) : "";
  useEffect(() => { work?.attemptParams(wanted ? JSON.parse(wanted) : null); }, [wanted]); // eslint-disable-line react-hooks/exhaustive-deps
  const regenerate = async (event) => {
    event.preventDefault();
    if (!names.length || invalid) return;
    const snapshot = { ...draft.fields };
    const before = Object.fromEntries(info.params.filter((p) => names.includes(p.name)).map((p) => [p.name, p.value]));
    generation.current++; setBusy(true); setError(""); setLoading(false);
    try {
      const value = await api.cadRegenerate(id, changes);
      if (!mounted.current) return;
      setResult(value);
      const saved = cadDraftValues(value.params);
      draft.acknowledge(cadAcknowledgedFields(snapshot, currentFields.current), saved); draft.receive(saved);
      setInfo((previous) => ({ ...previous, params: value.params, spec: value.spec, measures: value.measures, verification: value.verification }));
      setRenderVersion((version) => version + 1);
      await Promise.all([read(), onRegenerated()]);
      const undo = () => api.cadRegenerate(id, before).then(() => Promise.all([read(), onRegenerated()])).catch((failure) => notify(failure.message));
      if (window.hoardGestures?.toast) window.hoardGestures.toast(tr("Pieza cambiada", "Part changed"), { actions: [{ title: tr("Deshacer", "Undo"), run: undo }] }); else notify(tr("Pieza cambiada", "Part changed"));
    } catch (failure) { if (mounted.current) setError(failure.message); }
    finally { if (mounted.current) setBusy(false); }
  };
  const createVariant = async (event) => {
    event.preventDefault();
    const request = cadVariantRequest(info, draft.fields, variantName ?? "");
    if (request.error) { setVariantError(request.error); return; }
    setVariantBusy(true); setVariantError("");
    try {
      const created = await api.cadCreateVariant(request.body);
      if (mounted.current) setVariant(created);
      // A separate piece never acknowledges or refreshes the original draft.
    } catch (failure) { if (mounted.current) setVariantError(failure.message); }
    finally { if (mounted.current) setVariantBusy(false); }
  };
  const verification = info?.verification;
  if (none) return null;
  const trial = work?.trial?.params ? work.trial : null;
  return (
    <section className="panel" aria-labelledby={`cad-title-${id}`}>
      <h2 id={`cad-title-${id}`}>{tr("Medidas de la receta", "Measures of the recipe")}</h2>
      {loading && !info && <p className="h-carga" role="status">{tr("Leyendo la receta", "Reading the recipe")}</p>}
      {readError && <div role="alert"><p style={{ color: "var(--danger-ink)", overflowWrap: "anywhere" }}>{readError}</p><button type="button" className="btn btn-sm mt-2" disabled={loading || busy} onClick={read}>{tr("Reintentar", "Try again")}</button></div>}
      {info && <>
        <form className="grid gap-3 py-2" onSubmit={regenerate} data-copilot-editor={`cad:${id}`}>
          {info.params.map((param) => <Measure key={param.name} id={id} param={param} value={draft.fields[param.name] ?? ""} onChange={(value) => draft.edit({ [param.name]: value })}
            note={[param.used_by && cadUsageText(param), expression(info, param) && `= ${expression(info, param)}`].filter(Boolean).join("\n")} />)}
          {!info.params.length && <p className="help">{tr("La receta no tiene medidas que cambiar.", "The recipe has no measures to change.")}</p>}
          {(invalid || error || trial?.error) && <p role="alert" style={{ color: "var(--danger-ink)", overflowWrap: "anywhere" }}>{invalid || error || trial.error}</p>}
          {trial?.view && <Balance view={trial.view} />}
          {names.length > 0 && <div className="flex flex-wrap gap-2">
            <button type="submit" className="h-btn h-btn-1" disabled={busy || variantBusy || !!invalid || !!trial?.error}>{busy ? tr("Cambiando", "Changing") : tr("Cambiar la pieza", "Change the part")}</button>
            <button type="button" className="h-btn h-btn-0" disabled={busy} onClick={() => draft.edit(cadDraftValues(info.params))}>{tr("Dejarla como estaba", "Leave it as it was")}</button></div>}
          {result && !names.length && (result.warnings || []).map((warning, index) => <p key={index} className="help" style={{ overflowWrap: "anywhere" }}>{warningText(warning)}</p>)}
        </form>
        <Fold title={tr("Guardar como otra pieza", "Save as another part")}>
          <form className="grid gap-3" onSubmit={createVariant} data-copilot-editor={`variant:${id}`}>
            <div><label className="label" htmlFor={`cad-variant-name-${id}`}>{tr("Nombre", "Name")}</label><input id={`cad-variant-name-${id}`} className="field" maxLength={80} data-copilot-field="name" value={variantName ?? ""} onChange={(event) => setVariantName(event.target.value)} /></div>
            {variantError && <p role="alert" style={{ color: "var(--danger-ink)", overflowWrap: "anywhere" }}>{variantError}</p>}
            <div><button type="submit" className="btn" disabled={variantBusy || busy || loading || !!invalid}>{variantBusy ? tr("Guardando", "Saving") : tr("Guardar", "Save")}</button></div>
          </form>
          {variant && <div className="mt-3" role="status" style={{ overflowWrap: "anywhere" }}>
            <a className="btn-link" href={`#/modelo/${variant.id}`}>{variant.name}</a> <span className="help num">{measure(variant.measures?.bbox_mm)}</span>
            {(variant.warnings || []).map((warning, index) => <p className="help" key={index}>{warningText(warning)}</p>)}
          </div>}
        </Fold>
        {info.recipe_sha256 && <Fold title={tr("Ajustar a otra pieza", "Fit to another part")}><CadFitPanel key={`${id}:${info.recipe_sha256}`} info={info}
          canApply={!loading && !busy && !variantBusy && !readError && !draft.dirty.length}
          onApply={overrides => draft.edit(Object.fromEntries(Object.entries(overrides).map(([name, value]) => [name, String(value)])))} /></Fold>}
        <Fold title={tr("Receta y comprobación", "Recipe and check")} note={verification?.checked ? verification.ok ? tr("coincide", "matches") : tr("no coincide", "does not match") : ""}>
          {verification?.note && <p className="help">{verification.note}</p>}
          {verification?.items?.length > 0 && <table className="measure-table"><thead><tr><th>{tr("Medida", "Measure")}</th><th>{tr("Pedida", "Asked")}</th><th>{tr("Real", "Actual")}</th><th /></tr></thead>
            <tbody>{verification.items.map((item) => <tr key={item.name}><th scope="row">{measureName(item.name)}</th><td>{item.expected ?? ""}</td><td>{item.actual ?? ""}</td><td>{item.ok ? tr("sí", "yes") : "no"}</td></tr>)}</tbody></table>}
          <img src={`${info.check_png_url}?v=${renderVersion}`} alt={tr("Vistas de la receta", "Views of the recipe")} className="mt-2 w-full" data-look="content" />
          <ul className="help mt-2 list-none p-0 h-mono" style={{ overflowWrap: "anywhere" }}>{[info.stl_path, info.check_png_path, info.spec_path].map((path) => <li key={path}>{path}</li>)}</ul>
          {info.history?.length > 0 && <table className="measure-table mt-2" aria-label={tr("Medidas anteriores", "Earlier measures")}><thead><tr><th>{tr("Antes", "Before")}</th><th>{tr("Medidas", "Measures")}</th></tr></thead>
            <tbody>{info.history.map((entry, index) => <tr key={index}><th scope="row" style={{ whiteSpace: "normal" }}>{(entry.at || "").slice(0, 16).replace("T", " ")}<br />{Object.entries(entry.params || {}).map(([key, value]) => `${key} ${value}`).join(", ")}</th><td>{measure(entry.bbox_mm)}</td></tr>)}</tbody></table>}
        </Fold>
      </>}
    </section>
  );
}
