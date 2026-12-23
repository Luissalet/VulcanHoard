import React, { useCallback, useEffect, useState } from "react";
import { api } from "../api.js";
import { useApp } from "../App.jsx";
import { useCopilotRefresh } from "../copilot.js";
import { familyUrl } from "../family.js";
import { tr } from "./animationI18n.js";

const MATERIALS = ["PLA", "PETG", "ABS", "ASA", "TPU", "PA", "PC"];
const NUMBERS = [
  ["layer_mm", tr("Capa, mm", "Layer, mm"), 0.04, 1.2, 0.01], ["walls", tr("Paredes", "Walls"), 0, 50, 1], ["infill_pct", tr("Relleno, %", "Infill, %"), 0, 100, 1],
  ["nozzle_mm", tr("Boquilla, mm", "Nozzle, mm"), 0.1, 2, 0.05], ["nozzle_c", tr("Boquilla, °C", "Nozzle, °C"), 120, 400, 1], ["bed_c", tr("Cama, °C", "Bed, °C"), 0, 150, 1],
];
const TEXTS = [["colour", tr("Color", "Colour")], ["printer", tr("Impresora", "Printer")], ["orientation", tr("Orientación", "Orientation")], ["note", tr("Nota", "Note")]];
const FLAGS = [["supports", tr("Soportes", "Supports")], ["brim", tr("Borde de sujeción", "Brim")]];
const words = (row) => tr(row.recipe_text, row.recipe_text_en);

function RecipeForm({ about, slicers, onSave, onClose }) {
  const [draft, setDraft] = useState(() => Object.fromEntries(Object.entries(about.recipe).map(([k, v]) => [k, String(v)])));
  const [path, setPath] = useState("");
  const put = (key) => (e) => setDraft({ ...draft, [key]: e.target.value });
  const save = () => {
    const set = {};
    for (const [key] of NUMBERS) set[key] = draft[key] === undefined || draft[key] === "" ? null : Number(String(draft[key]).replace(",", "."));
    for (const [key] of TEXTS) set[key] = draft[key]?.trim() || null;
    for (const [key] of FLAGS) set[key] = draft[key] ? draft[key] === "true" : null;
    set.material = draft.material?.trim() || null;
    set.slicer = draft.slicer || null;
    onSave({ set });
  };
  return (
    <div className="mt-3 grid gap-3" data-recipe-form>
      <div className="grid gap-2 sm:flex sm:items-end">
        <label className="min-w-0 flex-1"><span className="label">{tr("Proyecto o G-code del laminador", "Slicer project or G-code")}</span>
          <input className="field" value={path} onChange={(e) => setPath(e.target.value)} placeholder="D:\3D\pieza.3mf" /></label>
        <button type="button" className="btn" disabled={!path.trim()} onClick={() => onSave({ from_file: path.trim() })}>{tr("Leer ajustes", "Read settings")}</button>
      </div>
      <div className="grid grid-cols-2 gap-3">
        <label><span className="label">{tr("Laminador", "Slicer")}</span>
          <select className="field" value={draft.slicer || ""} onChange={put("slicer")}>
            <option value="">{tr("El habitual", "The usual one")}</option>
            {slicers.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
          </select></label>
        <label><span className="label">Material</span>
          <input className="field" list="print-materials" value={draft.material || ""} onChange={put("material")} />
          <datalist id="print-materials">{MATERIALS.map((m) => <option key={m} value={m} />)}</datalist></label>
        {NUMBERS.map(([key, label, min, max, step]) => (
          <label key={key}><span className="label">{label}</span>
            <input className="field num" type="number" min={min} max={max} step={step} value={draft[key] ?? ""} onChange={put(key)} /></label>
        ))}
        {FLAGS.map(([key, label]) => (
          <label key={key}><span className="label">{label}</span>
            <select className="field" value={draft[key] ?? ""} onChange={put(key)}>
              <option value="">{tr("Sin anotar", "Not noted")}</option><option value="true">{tr("Sí", "Yes")}</option><option value="false">No</option>
            </select></label>
        ))}
        {TEXTS.map(([key, label]) => (
          <label key={key}><span className="label">{label}</span><input className="field" value={draft[key] || ""} onChange={put(key)} /></label>
        ))}
      </div>
      <div className="flex gap-2">
        <button type="button" className="btn btn-primary" onClick={save}>{tr("Guardar", "Save")}</button>
        <button type="button" className="btn" onClick={onClose}>{tr("Cancelar", "Cancel")}</button>
      </div>
    </div>
  );
}

function MadeFor({ about, onChange }) {
  const { act } = useApp();
  const [adding, setAdding] = useState(false);
  const [query, setQuery] = useState("");
  const [label, setLabel] = useState("");
  const [found, setFound] = useState(null);
  useEffect(() => {
    if (query.trim().length < 2) { setFound(null); return undefined; }
    let live = true;
    const timer = setTimeout(() => api.homeThings(query.trim()).then((r) => live && setFound(r)).catch(() => live && setFound({ ok: false, things: [] })), 300);
    return () => { live = false; clearTimeout(timer); };
  }, [query]);
  const save = async (body, message) => {
    const done = await act(() => api.madeFor(about.id, body), message);
    if (done) { onChange({ ...about, links: done.links }); setAdding(false); setQuery(""); setLabel(""); }
  };
  return (
    <div className="mt-4 border-t pt-3" style={{ borderColor: "var(--line)" }}>
      <div className="flex items-center justify-between gap-2">
        <h3 className="text-[13px] font-semibold">{tr("Es una pieza de", "It is a part of")}</h3>
        {!adding && <button type="button" className="btn btn-sm" onClick={() => setAdding(true)}>{tr("Añadir", "Add")}</button>}
      </div>
      {about.links.map((l) => (
        <div key={l.ref} className="row" style={{ paddingLeft: 0, paddingRight: 0 }}>
          <a className="min-w-0 flex-1 text-inherit" href={`${familyUrl("open").pathname}?uri=${encodeURIComponent(l.ref)}`} target="_blank" rel="noreferrer">
            <span className="block truncate">{l.name || tr("Cosa de la casa", "Thing of the home")}</span>
            {l.label && <span className="help block truncate">{l.label}</span>}
          </a>
          <button type="button" className="btn btn-sm" onClick={() => save({ ref: l.ref, remove: true }, tr("Vínculo quitado", "Link removed"))}>{tr("Quitar", "Remove")}</button>
        </div>
      ))}
      {!about.links.length && !adding && <p className="help mt-1">{tr("Sin vincular", "Not linked")}</p>}
      {adding && (
        <div className="mt-2 grid gap-2" data-made-for-form>
          <label><span className="label">{tr("Qué pieza es", "Which part it is")}</span>
            <input className="field" value={label} maxLength={120} onChange={(e) => setLabel(e.target.value)} placeholder={tr("Pestillo de la puerta", "Door latch")} /></label>
          <label><span className="label">{tr("Cosa de Home Hoard (busca por su nombre)", "Thing in Home Hoard (search by name)")}</span>
            <input className="field" type="search" value={query} onChange={(e) => setQuery(e.target.value)} /></label>
          {found && !found.ok && <p className="help">{tr("Home Hoard no está abierto", "Home Hoard is not open")}</p>}
          {found?.ok && !found.things.length && <p className="help">{tr("No hay nada con ese nombre", "Nothing has that name")}</p>}
          {found?.things.map((t) => (
            <button key={t.ref} type="button" className="btn w-full justify-start" style={{ whiteSpace: "normal", textAlign: "left" }} onClick={() => save({ ref: t.ref, name: t.name, label }, tr("Vinculada", "Linked"))}>
              <span className="min-w-0 flex-1"><span className="block truncate">{t.name}</span>{t.where && <span className="help block truncate">{t.where}</span>}</span>
            </button>
          ))}
          <div><button type="button" className="btn" onClick={() => setAdding(false)}>{tr("Cancelar", "Cancel")}</button></div>
        </div>
      )}
    </div>
  );
}

/** The part again, with the settings of the last time, and what it was made for. */
export default function PrintAgain({ model }) {
  const { act } = useApp();
  const [about, setAbout] = useState(null);
  const [slicers, setSlicers] = useState([]);
  const [editing, setEditing] = useState(false);
  const [copies, setCopies] = useState(1);
  const load = useCallback(() => api.printRecipe(model.id).then(setAbout).catch(() => {}), [model.id]);
  useEffect(() => { load(); api.slicers().then((r) => setSlicers(r.slicers)).catch(() => {}); }, [load]);
  useCopilotRefresh(load);
  if (!about) return null;
  const save = async (body) => {
    const done = await act(() => api.savePrintRecipe(model.id, body), tr("Ajustes guardados", "Settings saved"));
    if (done) { setAbout(done); setEditing(false); }
  };
  const print = async () => {
    const done = await act(() => api.printAgain(model.id, { copies: Number(copies) || 1 }));
    if (done) {
      act(async () => {}, done.settings_applied === false && done.recipe_text
        ? tr(`Abierto en ${done.slicer_name}. Los ajustes se ponen allí: ${done.recipe_text}`, `Open in ${done.slicer_name}. Set these there: ${done.recipe_text_en}`)
        : tr(`Abierto en ${done.slicer_name}`, `Open in ${done.slicer_name}`));
      load();
    }
  };
  const extra = [about.recipe.printer, about.recipe.orientation, about.recipe.note].filter(Boolean);
  return (
    <section className="panel-white" id="print-again" lang={tr("es", "en")}>
      <h2 className="text-[16px] font-semibold">{tr("Volver a imprimir", "Print again")}</h2>
      <div className="mt-2 flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p>{words(about) || tr("Sin ajustes guardados", "No settings saved")}</p>
          {extra.map((line) => <p key={line} className="help mt-1 [overflow-wrap:anywhere]">{line}</p>)}
          {about.recipe.project_path && <p className="help mt-1 [overflow-wrap:anywhere]">{about.project_found ? about.recipe.project_path : tr("El proyecto guardado ya no está en su sitio", "The saved project is no longer there")}</p>}
        </div>
        {!editing && <button type="button" className="btn btn-sm shrink-0" onClick={() => setEditing(true)}>{words(about) ? tr("Cambiar", "Change") : tr("Anotar", "Note them")}</button>}
      </div>
      {editing && <RecipeForm about={about} slicers={slicers} onSave={save} onClose={() => setEditing(false)} />}
      {!editing && (
        <div className="mt-3 flex flex-wrap items-end gap-2">
          <label><span className="label">{tr("Copias", "Copies")}</span>
            <input className="field num" style={{ width: 80 }} type="number" min="1" max="100" value={copies} onChange={(e) => setCopies(e.target.value)} /></label>
          <button type="button" className="btn btn-primary" onClick={print}>{tr("Abrir en el laminador", "Open in the slicer")}</button>
        </div>
      )}
      <MadeFor about={about} onChange={setAbout} />
      {about.jobs.length > 0 && (
        <div className="mt-4 border-t pt-3" style={{ borderColor: "var(--line)" }}>
          <h3 className="text-[13px] font-semibold">{tr("Veces que se ha mandado", "Times sent")}</h3>
          <dl className="meta mt-2">
            {about.jobs.slice(0, 5).map((j) => <React.Fragment key={j.id}><dt className="num">{new Date(`${j.day}T12:00`).toLocaleDateString(tr("es-ES", "en-GB"))}</dt>
              <dd>{j.copies === 1 ? tr("1 copia", "1 copy") : `${j.copies} ${tr("copias", "copies")}`}{words(j) && words(j) !== words(about) && `, ${words(j)}`}</dd></React.Fragment>)}
          </dl>
        </div>
      )}
    </section>
  );
}
