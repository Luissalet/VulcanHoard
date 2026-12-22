import React, { useEffect, useState } from "react";
import { tr } from "../components/animationI18n.js";
import { Empty, PageHeader } from "../components/ui.jsx";
import { api } from "../api.js";
import { CAD_NODE_NAMES, cadUsageText } from "../cad-intent.js";

const EXAMPLE_NAMES = { plate: tr("Placa con agujeros", "Plate with holes"), l_bracket: tr("Escuadra en L", "L bracket"), stepped_pulley: tr("Polea escalonada", "Stepped pulley") };
const measure = (value) => value == null ? "" : Array.isArray(value) ? `${value.join(" × ")} mm` : `${value} mm³`;
const measureName = (name) => ({ bbox_x_mm: tr("Ancho, mm", "Width, mm"), bbox_y_mm: tr("Fondo, mm", "Depth, mm"), bbox_z_mm: tr("Alto, mm", "Height, mm"), volume_mm3: tr("Volumen, mm³", "Volume, mm³") })[name] || name;

function parse(text) {
  try { return { spec: JSON.parse(text) }; } catch (error) { return { error: tr("La receta no es JSON válido: ", "The recipe is not valid JSON: ") + error.message }; }
}

export default function Disenar() {
  const [examples, setExamples] = useState({});
  const [text, setText] = useState("");
  const [name, setName] = useState("");
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [result, setResult] = useState(null);
  const [intent, setIntent] = useState(null);
  useEffect(() => {
    api.cadSchema().then((schema) => {
      setExamples(schema.examples || {});
      const first = schema.examples?.l_bracket || schema.example;
      if (first) { setText(JSON.stringify(first, null, 2)); setName(first.name || ""); }
    }).catch((failure) => setError(failure.message));
  }, []);
  const load = (key) => { const spec = examples[key]; setText(JSON.stringify(spec, null, 2)); setName(spec.name || ""); setResult(null); setIntent(null); setError(""); };
  const run = async (kind) => {
    const { spec, error: invalid } = parse(text);
    if (invalid) { setError(invalid); return; }
    setBusy(kind); setError("");
    try {
      const [built, map] = await Promise.all([
        api.cadCreateVariant({ spec, name: name.trim() || undefined, save: kind === "save" }),
        api.cadIntent({ spec }),
      ]);
      setResult(built); setIntent(map);
    } catch (failure) { setError(failure.message); setResult(null); setIntent(null); }
    finally { setBusy(""); }
  };
  const verification = result?.verification;
  return (
    <div>
      <PageHeader title={tr("Diseñar con medidas", "Design with measures")}>
        <button type="button" className="btn" disabled={!!busy || !text.trim()} onClick={() => run("check")}>{busy === "check" ? tr("Midiendo", "Measuring") : tr("Comprobar medidas", "Check the sizes")}</button>
        <button type="button" className="btn btn-primary" disabled={!!busy || !text.trim()} onClick={() => run("save")}>{busy === "save" ? tr("Guardando", "Saving") : tr("Guardar en la biblioteca", "Save to the library")}</button>
      </PageHeader>
      <div className="dos-lados mitades">
      <div className="min-w-0">
      <section className="panel-white space-y-3" aria-labelledby="cad-design-examples">
        <h2 id="cad-design-examples" className="text-[length:var(--hoard-f2)] font-semibold">{tr("Empezar desde un ejemplo", "Start from an example")}</h2>
        <div className="flex flex-wrap gap-2">{Object.keys(examples).map((key) => <button key={key} type="button" className="btn btn-sm" onClick={() => load(key)}>{EXAMPLE_NAMES[key] || key}</button>)}</div>
        <label className="block"><span className="label">{tr("Nombre de la pieza", "Name of the part")}</span><input className="field" maxLength={80} value={name} onChange={(event) => setName(event.target.value)} /></label>
        <label className="block"><span className="label">{tr("Receta (JSON)", "Recipe (JSON)")}</span>
          <textarea className="field" spellCheck={false} rows={26} style={{ fontFamily: "ui-monospace, Consolas, monospace", fontSize: 12.5, minHeight: 280 }} value={text} onChange={(event) => { setText(event.target.value); setResult(null); setIntent(null); }} /></label>
        {error && <p role="alert" className="text-[length:var(--hoard-f2)]" style={{ color: "var(--danger-ink)", overflowWrap: "anywhere" }}>{error}</p>}
      </section>
      </div>
      <div className="min-w-0">
      {!result && <Empty title={tr("Sin medir todavía", "Not measured yet")} action={<button type="button" className="btn" disabled={!!busy || !text.trim()} onClick={() => run("check")}>{tr("Comprobar medidas", "Check the sizes")}</button>} />}
      {result && <section className="panel-white space-y-3" aria-labelledby="cad-design-result" role="status">
        <h2 id="cad-design-result" className="text-[length:var(--hoard-f2)] font-semibold">{result.saved ? tr("Guardada en la biblioteca", "Saved to the library") : tr("Medida, sin guardar", "Measured, not saved")}</h2>
        <p className="help">{measure(result.measures?.bbox_mm)}, {measure(result.measures?.volume_mm3)}, {result.measures?.watertight ? tr("cerrada", "watertight") : tr("no cerrada", "not watertight")}, {result.measures?.bodies} {result.measures?.bodies === 1 ? tr("cuerpo", "body") : tr("cuerpos", "bodies")}, {result.measures?.triangles} {tr("triángulos", "triangles")}</p>
        {verification?.items?.length > 0 && <div className="overflow-x-auto" tabIndex={0} role="region" aria-label={tr("Verificación de la receta", "Check of the recipe")}><table style={{ minWidth: 360 }}><thead><tr><th>{tr("Medida", "Size")}</th><th>{tr("Esperada", "Expected")}</th><th>{tr("Real", "Real")}</th><th>{tr("Coincide", "Matches")}</th></tr></thead><tbody>{verification.items.map((item) => <tr key={item.name}><th scope="row">{measureName(item.name)}</th><td>{item.expected}</td><td>{item.actual}</td><td>{item.ok ? tr("Sí", "Yes") : tr("No", "No")}</td></tr>)}</tbody></table></div>}
        {(result.warnings || []).map((warning, index) => <p key={index} className="help" style={{ overflowWrap: "anywhere" }}>{warning}</p>)}
        {result.saved && <a className="btn btn-sm" href={`#/modelo/${result.id}`}>{tr("Ver la pieza", "See the part")}</a>}
      </section>}
      {intent && <section className="panel-white space-y-3" aria-labelledby="cad-design-intent">
        <h2 id="cad-design-intent" className="text-[length:var(--hoard-f2)] font-semibold">{tr("Qué controla cada cota", "What each size controls")}</h2>
        <ul className="space-y-2">{intent.params.map((param) => <li key={param.name} className="text-[length:var(--hoard-f2)]"><span className="font-semibold">{param.name}</span> = {param.value} {param.unit}{param.description ? `, ${param.description}` : ""}<p className="help" style={{ overflowWrap: "anywhere" }}>{cadUsageText(param)}</p></li>)}</ul>
        {intent.features.length > 0 && <div className="overflow-x-auto" tabIndex={0} role="region" aria-label={tr("Operaciones y cotas", "Operations and sizes")}><table style={{ minWidth: 420 }}><thead><tr><th>{tr("Operación", "Operation")}</th><th>{tr("Nodo", "Node")}</th><th>{tr("Cotas", "Sizes")}</th></tr></thead><tbody>{intent.features.map((feature) => <tr key={feature.node}><th scope="row">{feature.label || CAD_NODE_NAMES[feature.type] || feature.type}</th><td style={{ overflowWrap: "anywhere" }}>{feature.node}</td><td>{feature.params.join(", ") || ""}</td></tr>)}</tbody></table></div>}
        {intent.unused.length > 0 && <p className="help">{tr("Sin uso en la receta: ", "Not used in the recipe: ")}{intent.unused.join(", ")}.</p>}
      </section>}
      </div>
      </div>
    </div>
  );
}
