import React, { useEffect, useState } from "react";
import { api } from "../api.js";
import { folder, num } from "../format.js";
import { useApp } from "../App.jsx";
import { tr } from "./animationI18n.js";
import { isGeometry } from "./usePieceChanges.js";

const signed = (value, digits = 1) => `${value > 0 ? "+" : value < 0 ? "−" : ""}${num(Math.abs(value), digits)}`;
const AXES = ["x", "y", "z"];
const NAMES = { x: () => tr("Ancho", "Width"), y: () => tr("Fondo", "Depth"), z: () => tr("Alto", "Height") };

/** Before, after and the difference, in millimetres and grams. */
export function Balance({ view }) {
  if (!view?.before) return null;
  const rows = AXES.map((axis, i) => [NAMES[axis](), view.before.bbox_mm[i], view.after.bbox_mm[i], "mm"]);
  rows.push([tr("Volumen", "Volume"), view.before.volume_mm3 / 1000, view.after.volume_mm3 / 1000, "cm³"]);
  rows.push([tr("Peso", "Weight"), view.before.weight.grams, view.after.weight.grams, "g"]);
  return <div className="balance num" data-balance>
    <span /><span>{tr("Ahora", "Now")}</span><span>{tr("Después", "After")}</span><span />
    {rows.flatMap(([name, a, b, unit]) => { const change = Math.round((b - a) * 100) / 100; return [<span key={name}>{name}</span>, <span key={`${name}a`}>{num(a, 1)}</span>,
      <span key={`${name}b`}>{num(b, 1)} {unit}</span>, change ? <b key={`${name}c`}>{signed(change)}</b> : <span key={`${name}c`} />]; })}
  </div>;
}

const plain = (value) => value == null || value === "" ? tr("vacío", "empty") : Array.isArray(value) ? value.join(", ") || tr("nada", "none") : typeof value === "object" ? "" : String(value);

function Grams({ of }) {
  if (!of || of.error) return null;
  return <span className="num help">{Math.abs(of.weight_change_g || 0) >= 0.05 ? `${signed(of.weight_change_g)} g` : tr("mismo peso", "same weight")}</span>;
}

/** One change of a proposal: what it does, why, what it weighs and what to do with it. */
function Proposed({ change, of, store }) {
  const waits = change.status === "pending", current = store.current === change.id;
  const values = change.op === "set" && !change.path.startsWith("edits/") && change.path !== "recipe";
  const state = { kept: tr("Conservado", "Kept"), discarded: tr("Descartado", "Discarded"), stale: tr("Ya no encaja", "No longer fits") }[change.status];
  return <li className="cambio" aria-current={current ? "true" : undefined} data-change={change.id} onMouseEnter={() => waits && isGeometry(change) && !current && store.select(change.id, { quiet: true })}>
    <div className="cambio-cab">
      <button type="button" className="cambio-ver" onClick={() => store.select(change.id)}>{change.label || change.path}</button>
      {state ? <span className="h-ins">{state}</span> : <Grams of={of} />}
    </div>
    {values && <p><span className="antes">{plain(change.before)}</span> <span className="despues">{plain(change.after)}</span></p>}
    {change.reason && <p>{change.reason}</p>}
    {of?.error && <p style={{ color: "var(--danger-ink)" }}>{of.error}</p>}
    <div className="cambio-pie">
      {waits || change.status === "stale" ? <>
        {waits && <button type="button" className="h-btn h-btn-s" disabled={store.busy} onClick={() => store.decide({ keep: [change.id] })}>{tr("Conservar", "Keep")}{current && <kbd className="h-tecl">A</kbd>}</button>}
        <button type="button" className="h-btn h-btn-0 h-btn-s" disabled={store.busy} onClick={() => store.decide({ discard: [change.id] })}>{tr("Descartar", "Discard")}{current && <kbd className="h-tecl">X</kbd>}</button>
      </> : <button type="button" className="h-btn h-btn-0 h-btn-s" disabled={store.busy} onClick={() => store.undo(change.id)}>{tr("Deshacer", "Undo")}</button>}
    </div>
  </li>;
}

/** The line over the viewer while something waits. */
export function ChangeBar({ work }) {
  const { store, changes, pending, trial, mode, setMode, seen } = work;
  const waiting = changes.filter((c) => c.status === "pending");
  if (!waiting.length && !trial?.view) return null;
  const who = store?.proposals.find((p) => p.agent)?.agent;
  const name = who && !["assistant", "agent"].includes(who) ? who.charAt(0).toUpperCase() + who.slice(1) : "Faustus";
  return <div className="h-aviso" data-change-bar>
    <span className="h-crece">{trial?.view ? tr("Así quedaría", "This is how it would look") : waiting.length === 1 ? tr(`${name} propone un cambio`, `${name} proposes one change`) : tr(`${name} propone ${waiting.length} cambios`, `${name} proposes ${waiting.length} changes`)}
      {!trial?.view && seen?.weight_change_g ? <span className="num">, {signed(seen.weight_change_g)} g</span> : null}</span>
    {(pending.length > 0 || trial?.view) && <div className="h-seg" role="group" aria-label={tr("Qué se ve", "What is shown")}>
      {[["before", tr("Ahora", "Now")], ["change", tr("Cambio", "Change")], ["after", tr("Después", "After")]].map(([key, label]) =>
        <button key={key} type="button" aria-pressed={mode === key} onClick={() => setMode(key)}>{label}</button>)}</div>}
    {!trial?.view && <>
      <button type="button" className="h-btn h-btn-0 h-btn-s" disabled={store.busy} onClick={() => store.decide({ discard: waiting.map((c) => c.id) })}>{waiting.length === 1 ? tr("Descartar", "Discard") : tr("Descartar todo", "Discard all")}</button>
      <button type="button" className="h-btn h-btn-s" disabled={store.busy} onClick={() => store.decide({ keep: waiting.map((c) => c.id) })}>{waiting.length === 1 ? tr("Conservar", "Keep") : tr("Conservar todo", "Keep all")}</button></>}
  </div>;
}

export const Legend = () => <span className="leyenda"><span><i style={{ background: "var(--pone)" }} />{tr("Añade", "Adds")}</span><span><i style={{ background: "var(--quita)" }} />{tr("Quita", "Removes")}</span></span>;

// ---------------------------------------------------------------------------------------------------- changes by hand
const TOOLS = [
  { id: "agujero", name: () => tr("Agujero", "Hole"), pick: true, start: { diameter: 4.2, depth: "", countersink: "" } },
  { id: "bloque", name: () => tr("Bloque", "Block"), pick: true, start: { what: "add", form: "box", a: 20, b: 20, c: 10 } },
  { id: "corte", name: () => tr("Corte plano", "Flat cut"), start: { axis: "z", at: null, keep: "below" } },
  { id: "escala", name: () => tr("Escala", "Scale"), start: { percent: 100 } },
  { id: "pieza", name: () => tr("Otra pieza", "Another part"), pick: true, start: { what: "add", model_id: null, name: "", percent: 100, turn: 0 } },
];
const number = (value) => { const n = Number(String(value).replace(",", ".")); return Number.isFinite(n) ? n : null; };
// The angles that take +Z to a direction, in the order the solid engine applies them (x, then y, then z).
const toward = ([x, y, z]) => [0, Math.acos(Math.max(-1, Math.min(1, z))) * 180 / Math.PI, Math.atan2(y, x) * 180 / Math.PI];

/** The edit a form means, or null while something is missing. */
export function editOf(tool, form, spot) {
  if (tool === "agujero") {
    const diameter = number(form.diameter), depth = number(form.depth), head = number(form.countersink);
    if (!spot || !(diameter > 0)) return null;
    return { op: "cut", shape: { type: "drill", at: spot.at, direction: spot.direction, diameter, ...(form.depth !== "" && depth > 0 ? { depth } : {}), ...(form.countersink !== "" && head > diameter ? { countersink: head } : {}) } };
  }
  if (tool === "bloque") {
    const [a, b, c] = [number(form.a), number(form.b), number(form.c)];
    if (!spot || !(a > 0) || !(c > 0) || (form.form === "box" && !(b > 0))) return null;
    // It enters half a tenth so that both solids share material and stay one body.
    const lift = form.what === "add" ? c / 2 - 0.05 : -c / 2 + 0.05;
    const solid = form.form === "box" ? { type: "box", size: [a, b, c] } : { type: "cylinder", diameter: a, height: c };
    return { op: form.what, shape: { type: "translate", offset: spot.at.map((v, i) => v + spot.direction[i] * lift), child: { type: "rotate", angles: toward(spot.direction), child: solid } } };
  }
  if (tool === "corte") return number(form.at) == null || form.at === null || form.at === "" ? null : { op: "trim", shape: { axis: form.axis, at: number(form.at), keep: form.keep } };
  if (tool === "escala") { const percent = number(form.percent); return !(percent > 0) || percent === 100 ? null : { op: "scale", shape: { factor: percent / 100 } }; }
  if (tool === "pieza") {
    const percent = number(form.percent);
    if (!spot || !form.model_id || !(percent > 0)) return null;
    const angles = toward(spot.direction);
    return { op: form.what, label: `${form.name}, ${form.what === "add" ? tr("unida", "joined") : tr("restada", "cut away")}`, shape: { type: "model", model_id: form.model_id, at: spot.at.map((v, i) => v - spot.direction[i] * 0.05),
      angles: [0, angles[1], angles[2] + (number(form.turn) || 0)], ...(percent !== 100 ? { scale: percent / 100 } : {}) } };
  }
  return null;
}

function PickPart({ onPick }) {
  const [text, setText] = useState(""), [found, setFound] = useState([]);
  useEffect(() => {
    const timer = setTimeout(() => api.models({ q: text, limit: 6, group: "copies" }).then((r) => setFound(r.models)).catch(() => {}), 200);
    return () => clearTimeout(timer);
  }, [text]);
  return <div><input type="search" className="field" placeholder={tr("Buscar pieza", "Search parts")} aria-label={tr("Qué pieza", "Which part")} value={text} onChange={(event) => setText(event.target.value)} />
    <div className="mt-1">{found.map((m) => <button key={m.id} type="button" className="h-fila" onClick={() => onPick(m)}><span className="h-crece">{m.title || m.name}</span><small>{m.job_title || folder(m.collection)}</small></button>)}</div></div>;
}

function Number_({ label, value, onChange, unit = "mm", ...rest }) {
  return <label><span className="label">{label}{unit ? `, ${unit}` : ""}</span><input className="field num" inputMode="decimal" value={value ?? ""} onChange={(event) => onChange(event.target.value)} {...rest} /></label>;
}

/** Drill, add, cut and scale by hand. `spot` is where the person clicked on the part. */
export function Workbench({ work, model, tool, setTool, spot }) {
  const { notify } = useApp();
  const [form, setForm] = useState({});
  const [busy, setBusy] = useState(false);
  const chosen = TOOLS.find((t) => t.id === tool);
  useEffect(() => { setForm(chosen ? { ...chosen.start, ...(tool === "corte" ? { at: Math.round((work.bounds ? (work.bounds.min[2] + work.bounds.max[2]) / 2 : (model.bbox?.[2] || 0) / 2) * 10) / 10 } : {}) } : {}); }, [tool]); // eslint-disable-line react-hooks/exhaustive-deps
  const edit = chosen && Object.keys(form).length ? editOf(tool, form, spot) : null;
  const signature = JSON.stringify(edit);
  useEffect(() => { work.attempt(edit); }, [signature]); // eslint-disable-line react-hooks/exhaustive-deps
  const set = (key) => (value) => setForm((old) => ({ ...old, [key]: value }));
  const close = () => { work.attempt(null); setTool(""); };
  const make = async () => {
    setBusy(true);
    try { await work.make(); setTool(""); notify(tr("Cambio hecho", "Change made")); } catch (error) { notify(error.message); } finally { setBusy(false); }
  };
  const what = <div className="h-seg" role="group" aria-label={tr("Qué hace", "What it does")}>
    <button type="button" aria-pressed={form.what === "add"} onClick={() => set("what")("add")}>{tr("Unir", "Join")}</button><button type="button" aria-pressed={form.what === "cut"} onClick={() => set("what")("cut")}>{tr("Restar", "Cut away")}</button></div>;
  return <section data-workbench>
    <div className="herramientas">{TOOLS.map((t) => <button key={t.id} type="button" className="h-btn" aria-pressed={tool === t.id} onClick={() => (tool === t.id ? close() : setTool(t.id))}>{t.name()}</button>)}</div>
    {chosen && <div className="grid gap-3 pb-3">
      {tool === "agujero" && <div className="trazo"><Number_ label={tr("Diámetro", "Diameter")} value={form.diameter} onChange={set("diameter")} />
        <Number_ label={tr("Fondo", "Depth")} value={form.depth} onChange={set("depth")} placeholder={tr("pasante", "through")} /><Number_ label={tr("Cabeza", "Head")} value={form.countersink} onChange={set("countersink")} placeholder={tr("sin ella", "none")} /></div>}
      {tool === "bloque" && <><div className="flex flex-wrap gap-2">{what}<div className="h-seg" role="group" aria-label={tr("Forma", "Shape")}>
        <button type="button" aria-pressed={form.form === "box"} onClick={() => set("form")("box")}>{tr("Caja", "Box")}</button><button type="button" aria-pressed={form.form === "cylinder"} onClick={() => set("form")("cylinder")}>{tr("Cilindro", "Cylinder")}</button></div></div>
        <div className="trazo">{form.form === "box" ? <><Number_ label={tr("Ancho", "Width")} value={form.a} onChange={set("a")} /><Number_ label={tr("Fondo", "Depth")} value={form.b} onChange={set("b")} /></>
          : <Number_ label={tr("Diámetro", "Diameter")} value={form.a} onChange={set("a")} />}<Number_ label={tr("Alto", "Height")} value={form.c} onChange={set("c")} /></div></>}
      {tool === "corte" && <><div className="flex flex-wrap gap-2"><div className="h-seg" role="group" aria-label={tr("Eje", "Axis")}>{AXES.map((axis) => <button key={axis} type="button" aria-pressed={form.axis === axis}
        onClick={() => { const i = AXES.indexOf(axis), b = work.bounds; setForm((old) => ({ ...old, axis, at: Math.round((b ? (b.min[i] + b.max[i]) / 2 : 0) * 10) / 10 })); }}>{axis.toUpperCase()}</button>)}</div>
        <div className="h-seg" role="group" aria-label={tr("Con qué lado te quedas", "Which side stays")}><button type="button" aria-pressed={form.keep === "below"} onClick={() => set("keep")("below")}>{tr("Queda abajo", "Keep below")}</button>
          <button type="button" aria-pressed={form.keep === "above"} onClick={() => set("keep")("above")}>{tr("Queda arriba", "Keep above")}</button></div></div>
        {work.bounds && <input type="range" className="h-des w-full" aria-label={tr("Altura del corte", "Where to cut")} min={work.bounds.min[AXES.indexOf(form.axis)]} max={work.bounds.max[AXES.indexOf(form.axis)]} step="0.1" value={number(form.at) ?? 0} onChange={(event) => set("at")(Number(event.target.value))} />}
        <div className="trazo"><Number_ label={tr("Corta en", "Cut at")} value={form.at} onChange={set("at")} /></div></>}
      {tool === "escala" && <div className="trazo"><Number_ label={tr("Tamaño", "Size")} unit="%" value={form.percent} onChange={set("percent")} />
        {model.bbox && <Number_ label={tr("O alto", "Or height")} value={num(model.bbox[2] * (number(form.percent) || 0) / 100, 1)} onChange={(value) => { const h = number(value); if (h > 0) set("percent")(Math.round(h / model.bbox[2] * 100000) / 1000); }} />}</div>}
      {tool === "pieza" && <>{form.model_id ? <div className="flex items-center gap-2"><b className="h-crece h-corta font-medium">{form.name}</b><button type="button" className="h-btn h-btn-0 h-btn-s" onClick={() => setForm((old) => ({ ...old, model_id: null }))}>{tr("Otra", "Another")}</button></div>
        : <PickPart onPick={(m) => setForm((old) => ({ ...old, model_id: m.id, name: m.name }))} />}
        {what}<div className="trazo"><Number_ label={tr("Tamaño", "Size")} unit="%" value={form.percent} onChange={set("percent")} /><Number_ label={tr("Giro", "Turn")} unit="°" value={form.turn} onChange={set("turn")} /></div></>}
      {work.trial?.edit && work.trial.error && <p role="alert" style={{ color: "var(--danger-ink)" }}>{work.trial.error}</p>}
      {work.trial?.edit && work.trial.view && <Balance view={work.trial.view} />}
      <div className="flex gap-2"><button type="button" className="h-btn h-btn-1" disabled={!work.trial?.view || work.trial.busy || busy} onClick={make}>{busy ? tr("Haciendo", "Making") : tr("Hacer el cambio", "Make the change")}</button>
        <button type="button" className="h-btn h-btn-0" onClick={close}>{tr("Cancelar", "Cancel")}</button></div>
    </div>}
  </section>;
}

/** Everything that changes the shape of the part, in one place. */
export default function PieceChanges({ work, model, tool, setTool, spot, children }) {
  const { notify } = useApp();
  const { store, changes, each, balance, keptEdits, outputId, source } = work;
  const settled = changes.filter((c) => c.status === "kept" || c.status === "discarded");
  const waiting = changes.filter((c) => c.status === "pending" || c.status === "stale");
  const takeAway = async (edit) => {
    try {
      await work.takeAway(edit.id);
      window.hoardGestures?.toast ? window.hoardGestures.toast(tr("Cambio quitado", "Change taken away"), { actions: [{ title: tr("Deshacer", "Undo"), run: () => api.addEdit(source, edit).then(() => window.dispatchEvent(new Event("vulcan:part"))) }] }) : notify(tr("Cambio quitado", "Change taken away"));
    } catch (error) { notify(error.message); }
  };
  return <div>
    {store?.error && <p role="alert" className="pt-2" style={{ color: "var(--danger-ink)" }}>{store.error === "offline" ? tr("Vulcan no responde. No se ha cambiado nada.", "Vulcan is not answering. Nothing was changed.") : store.error}</p>}
    {work.error && <p role="alert" className="pt-2" style={{ color: "var(--danger-ink)" }}>{work.error}</p>}
    {waiting.length > 0 && <section className="panel" data-proposal>
      {store.proposals.filter((p) => p.request && !/^[a-z]+( [a-z]+)*$/.test(p.request) && !changes.some((c) => c.reason === p.request)).slice(0, 1).map((p) => <p key={p.id} className="mb-1" style={{ color: "var(--ink)" }}>«{p.request}»</p>)}
      {!work.trial && <Balance view={balance} />}
      {work.pending.length > 0 && !work.trial && <Legend />}
      <ul className="m-0 list-none p-0">{waiting.map((c) => <Proposed key={c.id} change={c} of={each[c.id]} store={store} />)}</ul>
    </section>}
    {settled.length > 0 && <details className="plegable"><summary>{tr("Decididos", "Decided")}<small className="help ml-auto">{settled.length}</small></summary>
      <ul className="m-0 list-none p-0">{settled.map((c) => <Proposed key={c.id} change={c} of={each[c.id]} store={store} />)}</ul></details>}
    <section className="panel">
      <h2>{tr("Cambiar la pieza", "Change the part")}</h2>
      <Workbench work={work} model={model} tool={tool} setTool={setTool} spot={spot} />
    </section>
    {keptEdits.length > 0 && <section className="panel" data-kept-edits>
      <h2>{tr("Cambios hechos", "Changes made")}</h2>
      <ul className="m-0 list-none p-0">{keptEdits.map((edit) => <li key={edit.id} className="cambio"><div className="cambio-cab"><span className="h-crece">{edit.label}</span>
        <button type="button" className="h-btn h-btn-0 h-btn-s" onClick={() => takeAway(edit)}>{tr("Quitar", "Take away")}</button></div></li>)}</ul>
      <p className="help pt-2">{model.id === source ? outputId && <a className="btn-link" href={`#/modelo/${outputId}`}>{tr("Ver la pieza con los cambios", "See the part with the changes")}</a>
        : <a className="btn-link" href={`#/modelo/${source}`}>{tr("Ver la pieza original", "See the original part")}</a>}</p>
    </section>}
    {children}
  </div>;
}
