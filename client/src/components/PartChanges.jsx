import React, { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../api.js";
import { useApp } from "../App.jsx";
import { num } from "../format.js";
import { tr } from "./animationI18n.js";

// Changes to the shape of a part: what an agent proposes (kept or discarded one by one), the cuts and additions made by
// hand and the list of those already made. The viewer draws whatever is being looked at.

const AXES = ["x", "y", "z"];
const signed = (value) => `${value > 0 ? "+" : value < 0 ? "−" : ""}${num(Math.abs(value), 1)}`;
const number = (value) => { const n = Number(String(value).replace(",", ".")); return Number.isFinite(n) ? n : null; };
// The angles that take +Z to a direction, in the order the solid engine applies them (x, then y, then z).
const toward = ([x, y, z]) => [0, Math.acos(Math.max(-1, Math.min(1, z))) * 180 / Math.PI, Math.atan2(y, x) * 180 / Math.PI];

const TOOLS = [
  { id: "hole", name: tr("Agujero", "Hole"), pick: true, start: { diameter: 4.2, depth: "", countersink: "" } },
  { id: "block", name: tr("Bloque", "Block"), pick: true, start: { what: "add", form: "box", a: 20, b: 20, c: 10 } },
  { id: "flat", name: tr("Corte plano", "Flat cut"), start: { axis: "z", at: "", keep: "below" } },
  { id: "scale", name: tr("Escala", "Scale"), start: { percent: 100 } },
  { id: "part", name: tr("Otra pieza", "Another part"), pick: true, start: { what: "add", model_id: null, name: "", percent: 100, turn: 0 } },
];

/** The edit a form means, or null while something is missing. */
function editOf(tool, form, spot) {
  if (tool === "hole") {
    const diameter = number(form.diameter), depth = number(form.depth), head = number(form.countersink);
    if (!spot || !(diameter > 0)) return null;
    return { op: "cut", shape: { type: "drill", at: spot.at, direction: spot.direction, diameter, ...(form.depth !== "" && depth > 0 ? { depth } : {}), ...(form.countersink !== "" && head > diameter ? { countersink: head } : {}) } };
  }
  if (tool === "block") {
    const [a, b, c] = [number(form.a), number(form.b), number(form.c)];
    if (!spot || !(a > 0) || !(c > 0) || (form.form === "box" && !(b > 0))) return null;
    const lift = form.what === "add" ? c / 2 - 0.05 : -c / 2 + 0.05; // half a tenth in, so both solids stay one body
    const solid = form.form === "box" ? { type: "box", size: [a, b, c] } : { type: "cylinder", diameter: a, height: c };
    return { op: form.what, shape: { type: "translate", offset: spot.at.map((v, i) => v + spot.direction[i] * lift), child: { type: "rotate", angles: toward(spot.direction), child: solid } } };
  }
  if (tool === "flat") return form.at === "" || number(form.at) == null ? null : { op: "trim", shape: { axis: form.axis, at: number(form.at), keep: form.keep } };
  if (tool === "scale") { const percent = number(form.percent); return !(percent > 0) || percent === 100 ? null : { op: "scale", shape: { factor: percent / 100 } }; }
  if (tool === "part") {
    const percent = number(form.percent);
    if (!spot || !form.model_id || !(percent > 0)) return null;
    const angles = toward(spot.direction);
    return { op: form.what, label: `${form.name}, ${form.what === "add" ? tr("unida", "joined") : tr("restada", "cut away")}`, shape: { type: "model", model_id: form.model_id, at: spot.at.map((v, i) => v - spot.direction[i] * 0.05),
      angles: [0, angles[1], angles[2] + (number(form.turn) || 0)], ...(percent !== 100 ? { scale: percent / 100 } : {}) } };
  }
  return null;
}

/** Before, after and the difference, in millimetres and grams. */
function Balance({ view }) {
  if (!view?.before) return null;
  const names = [tr("Ancho", "Width"), tr("Fondo", "Depth"), tr("Alto", "Height")];
  const rows = names.map((name, i) => [name, view.before.bbox_mm[i], view.after.bbox_mm[i], "mm"]);
  rows.push([tr("Volumen", "Volume"), view.before.volume_mm3 / 1000, view.after.volume_mm3 / 1000, "cm³"]);
  rows.push([tr("Peso", "Weight"), view.before.weight.grams, view.after.weight.grams, "g"]);
  return (
    <table className="num w-full text-[12px]" data-balance>
      <thead><tr className="text-right"><th /><th className="text-right">{tr("Ahora", "Now")}</th><th className="text-right">{tr("Después", "After")}</th><th /></tr></thead>
      <tbody>{rows.map(([name, a, b, unit]) => {
        const change = Math.round((b - a) * 10) / 10;
        return <tr key={name} className="text-right"><td className="help text-left">{name}</td><td>{num(a, 1)}</td><td>{num(b, 1)} {unit}</td><td className="font-semibold">{change ? signed(change) : ""}</td></tr>;
      })}</tbody>
    </table>
  );
}

function Field({ label, value, onChange, unit = "mm", ...rest }) {
  return <label className="min-w-0"><span className="label">{label}{unit ? `, ${unit}` : ""}</span><input className="field num" inputMode="decimal" value={value ?? ""} onChange={(e) => onChange(e.target.value)} {...rest} /></label>;
}

function Choice({ label, options, value, onChange }) {
  return <div className="seg flex-wrap" role="group" aria-label={label}>{options.map(([key, text]) => <button key={key} type="button" aria-pressed={value === key} onClick={() => onChange(key)}>{text}</button>)}</div>;
}

function PickPart({ onPick }) {
  const [text, setText] = useState("");
  const [found, setFound] = useState([]);
  useEffect(() => {
    const timer = setTimeout(() => api.models({ q: text, limit: 6, group: "copies" }).then((r) => setFound(r.models)).catch(() => {}), 200);
    return () => clearTimeout(timer);
  }, [text]);
  return (
    <div>
      <input type="search" className="field" placeholder={tr("Buscar pieza", "Search parts")} aria-label={tr("Qué pieza", "Which part")} value={text} onChange={(e) => setText(e.target.value)} />
      <div className="mt-1 rounded-md border" style={{ borderColor: "var(--line)" }}>
        {found.map((m) => <button key={m.id} type="button" className="row row-link w-full border-x-0 border-b-0 bg-transparent text-left" style={{ color: "inherit" }} onClick={() => onPick(m)}>
          <span className="min-w-0 flex-1 truncate text-[13px]">{m.title || m.name}</span><span className="help truncate">{m.collection}</span></button>)}
      </div>
    </div>
  );
}

const plain = (value) => (value == null || value === "" ? tr("vacío", "empty") : Array.isArray(value) ? value.join(", ") || tr("nada", "none") : typeof value === "object" ? "" : String(value));
const isShape = (c) => c.op !== "call" && ["params", "recipe", "edits"].includes((c.path || "").split("/")[0]);
const STATE = { kept: tr("Conservado", "Kept"), discarded: tr("Descartado", "Discarded"), stale: tr("Ya no encaja", "No longer fits") };

export default function PartChanges({ model, spot, setSpot, bounds, onPicking, onShow, onChanged }) {
  const { notify, refresh } = useApp();
  const [kept, setKept] = useState(null);
  const [proposals, setProposals] = useState([]);
  const [seen, setSeen] = useState(null); // what the waiting changes of shape do
  const [trial, setTrial] = useState(null); // {view, error}: a change being tried out by hand
  const [tool, setTool] = useState("");
  const [form, setForm] = useState({});
  const [mode, setMode] = useState("change");
  const [busy, setBusy] = useState(false);
  const source = kept?.model_id || model.id;
  const chosen = TOOLS.find((t) => t.id === tool);

  const readKept = useCallback(() => api.edits(model.id).then(setKept).catch(() => {}), [model.id]);
  useEffect(() => { readKept(); }, [readKept, model.sha256]);
  const last = useRef("");
  const readProposals = useCallback(async () => {
    const list = await api.proposals(`hoard://vulcan/model/${source}`);
    const ids = (list.proposals || []).map((p) => p.id);
    for (const id of last.current.split(",")) if (id && !ids.includes(id)) ids.push(id); // just decided here: still shown, with its undo
    const found = (await Promise.all(ids.map((id) => api.proposal(id).catch(() => null)))).filter(Boolean);
    last.current = ids.join(",");
    setProposals((old) => (JSON.stringify(old) === JSON.stringify(found) ? old : found));
  }, [source]);
  useEffect(() => {
    readProposals().catch(() => {});
    const timer = setInterval(() => { if (!document.hidden) readProposals().catch(() => {}); }, 4000);
    return () => clearInterval(timer);
  }, [readProposals]);

  const changes = proposals.flatMap((p) => (p.changes || []).map((c) => ({ ...c, proposal: p.id })));
  const waiting = changes.filter((c) => c.status === "pending" || c.status === "stale");
  const settled = changes.filter((c) => c.status === "kept" || c.status === "discarded");
  const shapes = waiting.filter((c) => c.status === "pending" && isShape(c)).map((c) => c.id).join();
  useEffect(() => {
    let live = true;
    if (!shapes) { setSeen(null); return undefined; }
    api.partChanges(source).then((value) => live && setSeen(value)).catch((error) => { if (live) { setSeen(null); notify(error.message); } });
    return () => { live = false; };
  }, [shapes, source, model.sha256, notify]);

  // A tool starts with its own numbers and waits for a place on the part.
  useEffect(() => {
    const i = 2;
    setForm(chosen ? { ...chosen.start, ...(tool === "flat" ? { at: Math.round((bounds ? (bounds.min[i] + bounds.max[i]) / 2 : 0) * 10) / 10 } : {}) } : {});
    setTrial(null);
    setSpot(null);
    onPicking(chosen?.pick ? () => setSpot : null);
  }, [tool]); // eslint-disable-line react-hooks/exhaustive-deps

  // Try the change out: the server says what it does; nothing is kept.
  const edit = chosen && Object.keys(form).length ? editOf(tool, form, spot) : null;
  const signature = JSON.stringify(edit);
  useEffect(() => {
    if (!edit) { setTrial(null); return undefined; }
    let live = true;
    const timer = setTimeout(() => api.previewEdits(source, { edits: [edit] })
      .then((view) => live && setTrial({ signature, view, error: "" }))
      .catch((error) => live && setTrial({ signature, view: null, error: error.message })), 200);
    return () => { live = false; clearTimeout(timer); };
  }, [signature, source]); // eslint-disable-line react-hooks/exhaustive-deps

  const view = trial?.view || seen;
  useEffect(() => { onShow(view ? { view: { digest: view.digest, meshes: view.meshes }, mode } : null); }, [view?.digest, mode]); // eslint-disable-line react-hooks/exhaustive-deps

  const settle = async (value) => {
    const before = kept?.output_id || null;
    // The variant goes away with its last change: nothing of it is left to read again.
    if (!value.output_id && model.id !== value.model_id) { await refresh(); window.location.hash = `#/modelo/${value.model_id}`; return; }
    setKept(value);
    onChanged();
    await refresh();
    // The part with its changes is a variant of the original: go to it when it appears, and back when it goes.
    if (value.output_id && value.output_id !== before && model.id === value.model_id) window.location.hash = `#/modelo/${value.output_id}`;
  };
  const run = async (work) => {
    setBusy(true);
    try { await work(); } catch (error) { notify(error.message); } finally { setBusy(false); }
  };
  const make = () => run(async () => {
    const value = await api.addEdit(source, edit);
    setTool("");
    notify(tr("Cambio hecho", "Change made"));
    await settle(value);
  });
  const takeAway = (id) => run(async () => { const value = await api.removeEdit(source, id); notify(tr("Cambio quitado", "Change taken away")); await settle(value); });
  const act = (id, action, body) => run(async () => {
    const out = await api.proposalAct(id, action, body);
    const failed = [...(out.failed || []), ...(out.conflicts || [])];
    if (failed.length) notify(failed[0].error || tr("No se pudo aplicar", "It could not be applied"));
    await readProposals();
    await readKept();
    onChanged();
  });
  const decideAll = (key) => run(async () => {
    for (const p of proposals) {
      const ids = waiting.filter((c) => c.proposal === p.id && c.status === "pending").map((c) => c.id);
      if (ids.length) await api.proposalAct(p.id, "decide", { [key]: ids });
    }
    await readProposals();
    await readKept();
    onChanged();
  });

  const set = (key) => (value) => setForm((old) => ({ ...old, [key]: value }));
  const what = <Choice label={tr("Qué hace", "What it does")} value={form.what} onChange={set("what")} options={[["add", tr("Unir", "Join")], ["cut", tr("Restar", "Cut away")]]} />;
  const modes = <Choice label={tr("Qué se ve", "What is shown")} value={mode} onChange={setMode} options={[["before", tr("Ahora", "Now")], ["change", tr("Cambio", "Change")], ["after", tr("Después", "After")]]} />;
  const edits = kept?.edits || [];

  return (
    <div lang={tr("es", "en")}>
      {(waiting.length > 0 || settled.length > 0) && (
        <section className="panel-white mt-4" data-proposal>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-[16px] font-semibold">{tr("Cambios propuestos", "Proposed changes")}</h2>
            {waiting.filter((c) => c.status === "pending").length > 1 && <span className="flex gap-2">
              <button type="button" className="btn btn-sm btn-primary" disabled={busy} onClick={() => decideAll("keep")}>{tr("Conservar todo", "Keep all")}</button>
              <button type="button" className="btn btn-sm" disabled={busy} onClick={() => decideAll("discard")}>{tr("Descartar todo", "Discard all")}</button></span>}
          </div>
          {seen && !trial && <div className="mt-2 grid gap-2"><div>{modes}</div><Balance view={seen} /></div>}
          <ul className="m-0 mt-2 list-none p-0">{[...waiting, ...settled].map((c) => (
            <li key={`${c.proposal}:${c.id}`} className="row flex-wrap" style={{ paddingLeft: 0, paddingRight: 0 }} data-change={c.id}>
              <div className="min-w-0 flex-1 text-[13px]">
                <div className="font-semibold [overflow-wrap:anywhere]">{c.label || c.path} {STATE[c.status] && <span className="chip">{STATE[c.status]}</span>}</div>
                {c.op === "set" && !isShape(c) && <div className="help [overflow-wrap:anywhere]"><s>{plain(c.before)}</s> → {plain(c.after)}</div>}
                {c.reason && <div className="help [overflow-wrap:anywhere]">{c.reason}</div>}
              </div>
              {c.status === "pending" && <button type="button" className="btn btn-sm btn-primary" disabled={busy} onClick={() => act(c.proposal, "decide", { keep: [c.id] })}>{tr("Conservar", "Keep")}</button>}
              {(c.status === "pending" || c.status === "stale") && <button type="button" className="btn btn-sm" disabled={busy} onClick={() => act(c.proposal, "decide", { discard: [c.id] })}>{tr("Descartar", "Discard")}</button>}
              {(c.status === "kept" || c.status === "discarded") && <button type="button" className="btn btn-sm" disabled={busy} onClick={() => act(c.proposal, "undo", { changes: [c.id] })}>{tr("Deshacer", "Undo")}</button>}
            </li>
          ))}</ul>
        </section>
      )}

      <section className="panel-white mt-4" data-workbench>
        <h2 className="text-[16px] font-semibold">{tr("Cambiar la pieza", "Change the part")}</h2>
        <div className="mt-2 flex flex-wrap gap-2">
          {TOOLS.map((t) => <button key={t.id} type="button" className={`btn btn-sm ${tool === t.id ? "btn-primary" : ""}`} aria-pressed={tool === t.id} onClick={() => setTool(tool === t.id ? "" : t.id)}>{t.name}</button>)}
        </div>
        {chosen && (
          <div className="mt-3 grid gap-3">
            {chosen.pick && <p className="help">{spot ? tr("Punto elegido en el visor. Pulsa otro sitio para moverlo.", "Point chosen in the viewer. Click elsewhere to move it.") : tr("Pulsa en la pieza, en el visor, donde va.", "Click on the part, in the viewer, where it goes.")}</p>}
            {tool === "hole" && <div className="grid grid-cols-3 gap-2"><Field label={tr("Diámetro", "Diameter")} value={form.diameter} onChange={set("diameter")} />
              <Field label={tr("Fondo", "Depth")} value={form.depth} onChange={set("depth")} placeholder={tr("pasante", "through")} /><Field label={tr("Cabeza", "Head")} value={form.countersink} onChange={set("countersink")} placeholder={tr("sin ella", "none")} /></div>}
            {tool === "block" && <><div className="flex flex-wrap gap-2">{what}<Choice label={tr("Forma", "Shape")} value={form.form} onChange={set("form")} options={[["box", tr("Caja", "Box")], ["cylinder", tr("Cilindro", "Cylinder")]]} /></div>
              <div className="grid grid-cols-3 gap-2">{form.form === "box" ? <><Field label={tr("Ancho", "Width")} value={form.a} onChange={set("a")} /><Field label={tr("Fondo", "Depth")} value={form.b} onChange={set("b")} /></>
                : <Field label={tr("Diámetro", "Diameter")} value={form.a} onChange={set("a")} />}<Field label={tr("Alto", "Height")} value={form.c} onChange={set("c")} /></div></>}
            {tool === "flat" && <><div className="flex flex-wrap gap-2">
              <Choice label={tr("Eje", "Axis")} value={form.axis} options={AXES.map((a) => [a, a.toUpperCase()])} onChange={(axis) => { const i = AXES.indexOf(axis); setForm((old) => ({ ...old, axis, at: Math.round((bounds ? (bounds.min[i] + bounds.max[i]) / 2 : 0) * 10) / 10 })); }} />
              <Choice label={tr("Con qué lado te quedas", "Which side stays")} value={form.keep} onChange={set("keep")} options={[["below", tr("Queda abajo", "Keep below")], ["above", tr("Queda arriba", "Keep above")]]} /></div>
              {bounds && <input type="range" className="w-full" style={{ accentColor: "var(--accent)" }} aria-label={tr("Altura del corte", "Where to cut")} min={bounds.min[AXES.indexOf(form.axis)]} max={bounds.max[AXES.indexOf(form.axis)]} step="0.1" value={number(form.at) ?? 0} onChange={(e) => set("at")(Number(e.target.value))} />}
              <div className="grid grid-cols-3 gap-2"><Field label={tr("Corta en", "Cut at")} value={form.at} onChange={set("at")} /></div></>}
            {tool === "scale" && <div className="grid grid-cols-3 gap-2"><Field label={tr("Tamaño", "Size")} unit="%" value={form.percent} onChange={set("percent")} />
              {model.bbox && <Field label={tr("O alto", "Or height")} value={Math.round(model.bbox[2] * (number(form.percent) || 0)) / 100} onChange={(v) => { const h = number(v); if (h > 0) set("percent")(Math.round(h / model.bbox[2] * 100000) / 1000); }} />}</div>}
            {tool === "part" && <>{form.model_id ? <div className="flex items-center gap-2"><b className="min-w-0 flex-1 truncate text-[13px]">{form.name}</b><button type="button" className="btn btn-sm" onClick={() => set("model_id")(null)}>{tr("Otra", "Another")}</button></div>
              : <PickPart onPick={(m) => setForm((old) => ({ ...old, model_id: m.id, name: m.name }))} />}
              <div>{what}</div><div className="grid grid-cols-2 gap-2"><Field label={tr("Tamaño", "Size")} unit="%" value={form.percent} onChange={set("percent")} /><Field label={tr("Giro", "Turn")} unit="°" value={form.turn} onChange={set("turn")} /></div></>}
            {trial?.error && <p role="alert" className="text-[13px]" style={{ color: "var(--danger-ink)" }}>{trial.error}</p>}
            {trial?.view && <><div>{modes}</div><Balance view={trial.view} /></>}
            <div className="flex gap-2">
              <button type="button" className="btn btn-sm btn-primary" disabled={!edit || !trial?.view || trial.signature !== signature || busy} onClick={make}>{busy ? tr("Haciendo…", "Making…") : tr("Hacer el cambio", "Make the change")}</button>
              <button type="button" className="btn btn-sm" onClick={() => setTool("")}>{tr("Cancelar", "Cancel")}</button>
            </div>
          </div>
        )}
        {edits.length > 0 && (
          <div className="mt-4 border-t pt-3" style={{ borderColor: "var(--line)" }} data-kept-edits>
            <h3 className="text-[13px] font-semibold">{tr("Cambios hechos", "Changes made")}</h3>
            <ul className="m-0 list-none p-0">{edits.map((e) => <li key={e.id} className="row" style={{ paddingLeft: 0, paddingRight: 0 }}>
              <span className="min-w-0 flex-1 text-[13px] [overflow-wrap:anywhere]">{e.label}</span>
              <button type="button" className="btn btn-sm" disabled={busy} onClick={() => takeAway(e.id)}>{tr("Quitar", "Take away")}</button></li>)}</ul>
            {model.id === source ? kept.output_id && <a className="btn-link text-[13px]" href={`#/modelo/${kept.output_id}`}>{tr("Ver la pieza con los cambios", "See the part with the changes")}</a>
              : <a className="btn-link text-[13px]" href={`#/modelo/${source}`}>{tr("Ver la pieza original", "See the original part")}</a>}
          </div>
        )}
      </section>
    </div>
  );
}
