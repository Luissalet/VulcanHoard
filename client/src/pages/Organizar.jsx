import React, { useEffect, useMemo, useState } from "react";
import { api } from "../api.js";
import { useApp } from "../App.jsx";
import { tr } from "../components/animationI18n.js";
import { Empty, PageHeader } from "../components/ui.jsx";
import { num, when } from "../format.js";
import { useCopilotContext, useCopilotRefresh } from "../copilot.js";

const CONFLICT_LABEL = {
  target_is_file: tr("La carpeta de destino es un archivo", "The target folder is a file"),
  destination_exists: tr("Ya existe en el destino", "Already in the target"),
  duplicate_target: tr("Dos grupos van a la misma carpeta", "Two groups go to the same folder"),
  invalid_target_name: tr("Nombre de carpeta no válido", "Invalid folder name"),
};
const SKIP_LABEL = {
  source_missing: tr("ya no está en su sitio", "is no longer there"),
  destination_exists: tr("ya existe en el destino", "is already in the target"),
  target_is_file: tr("el destino es un archivo", "the target is a file"),
  unsafe_name: tr("nombre no permitido", "name not allowed"),
  item_is_the_target_folder: tr("es la propia carpeta de destino", "is the target folder itself"),
  original_location_occupied: tr("su sitio original está ocupado", "its original place is taken"),
  moved_item_missing: tr("ya no está en la carpeta de destino", "is no longer in the target folder"),
};
const EXAMPLE = "001 Bulbasaur > Ivysaur > Venusaur\n004 Charmander > Charmeleon > Charizard\n025 Pichu > Pikachu > Raichu";

function load(key, fallback) {
  try {
    return window.localStorage.getItem(key) ?? fallback;
  } catch {
    return fallback;
  }
}
function save(key, value) {
  try {
    window.localStorage.setItem(key, value);
  } catch {
    // remembering the last values is a convenience only
  }
}

function parseAliases(text) {
  const aliases = {};
  for (const line of text.split("\n")) {
    const at = line.indexOf("=");
    if (at > 0 && line.slice(at + 1).trim()) aliases[line.slice(0, at).trim()] = line.slice(at + 1).trim();
  }
  return aliases;
}

const things = (n) => `${num(n)} ${n === 1 ? tr("elemento", "item") : tr("elementos", "items")}`;

function Fold({ title, count, children, open }) {
  if (!count) return null;
  return <details className="plegable" open={open}><summary>{title}<small className="help num">{num(count)}</small></summary><div className="pb-3">{children}</div></details>;
}
const Skipped = ({ rows }) => rows.length > 0 && <ul className="saltados">{rows.map((k, i) => <li key={i}><b>{k.name || k.path}</b>: {SKIP_LABEL[k.reason] || k.reason || k.error}</li>)}</ul>;

export default function Organizar() {
  const { act, notify } = useApp();
  const [root, setRoot] = useState(() => load("vulcan.organizar.root", ""));
  const [reference, setReference] = useState(() => load("vulcan.organizar.reference", ""));
  const [template, setTemplate] = useState(() => load("vulcan.organizar.template", "{number} {group}"));
  const [aliasText, setAliasText] = useState("");
  const [contains, setContains] = useState(true);
  const [files, setFiles] = useState(true);
  const [folders, setFolders] = useState(true);
  const [roots, setRoots] = useState([]);
  const [plan, setPlan] = useState(null);
  const [stale, setStale] = useState(false);
  const [applied, setApplied] = useState(null);
  const [undone, setUndone] = useState(null);
  const [applies, setApplies] = useState([]);
  const [batch, setBatch] = useState(null);
  const [dry, setDry] = useState(false);

  const loadApplies = () => api.organizeApplies().then((r) => setApplies(r.applies)).catch(() => {});
  useCopilotContext({ root_id: roots.find((item) => item.path === root)?.id, editor: { kind: "organize", fields: { root, reference, template, aliases: aliasText, contains, files, folders, dry }, dirty_fields: ["root", "reference", "template", "aliases"] } }, "organize");
  useCopilotRefresh(() => Promise.all([loadApplies(), api.roots().then((r) => setRoots(r.roots))]));
  useEffect(() => {
    api.roots().then((r) => setRoots(r.roots)).catch(() => {});
    loadApplies();
  }, []);
  useEffect(() => save("vulcan.organizar.root", root), [root]);
  useEffect(() => save("vulcan.organizar.reference", reference), [reference]);
  useEffect(() => save("vulcan.organizar.template", template), [template]);
  useEffect(() => { if (plan) setStale(true); }, [root, reference, template, aliasText, contains, files, folders]);

  const lastApply = useMemo(() => applies.find((a) => !a.fully_undone && a.moved > 0), [applies]);

  const preview = async () => {
    const match = { allow_contains: contains, include_files: files, include_folders: folders, aliases: parseAliases(aliasText) };
    const result = await act(() => api.organizePlan({ root: root.trim(), reference, target_template: template || "{number} {group}", match }));
    if (result) {
      setPlan(result);
      setStale(false);
      setApplied(null);
      setUndone(null);
    }
  };

  const apply = async () => {
    const s = plan.summary;
    if (!window.confirm(tr(`¿Mover ${s.to_move} elementos a ${s.groups_with_items} carpetas? Se puede deshacer.`, `Move ${s.to_move} items into ${s.groups_with_items} folders? It can be undone.`))) return;
    const result = await act(() => api.organizeApply({ plan_id: plan.id }), tr("Movido", "Moved"));
    if (result) {
      setApplied(result);
      setUndone(null);
      setStale(true);
      loadApplies();
    }
  };

  const undo = async () => {
    const result = await act(() => api.organizeUndo({}), tr("Todo ha vuelto a su sitio", "Everything is back in its place"));
    if (result) {
      setUndone(result);
      setApplied(null);
      setStale(true);
      loadApplies();
    }
  };

  const sheets = async () => {
    const result = await act(() => api.sheetsBatch({ path: root.trim(), dry_run: dry }));
    if (result) {
      setBatch(result);
      
    }
  };

  const canPlan = root.trim() && reference.trim();
  const s = plan?.summary;

  const fresh = plan && !stale;
  const option = (value, set, text) => <label className="opcion"><input type="checkbox" className="h-cas" checked={value} onChange={(e) => set(e.target.checked)} />{text}</label>;

  return (
    <div data-copilot-editor="organize">
      <PageHeader title={tr("Organizar", "Organize")}>
        {lastApply && <button type="button" className="btn" onClick={undo} title={when(lastApply.started_at)}>{tr("Deshacer lo último", "Undo the last one")}</button>}
        <button type="button" className={`btn ${fresh ? "" : "btn-primary"}`} disabled={!canPlan} onClick={preview}>{tr("Ver qué se movería", "See what would move")}</button>
        {fresh && <button type="button" className="btn btn-primary" disabled={!s.to_move} onClick={apply}>{s.to_move ? `${tr("Mover", "Move")} ${things(s.to_move)}` : tr("Nada que mover", "Nothing to move")}</button>}
      </PageHeader>
      <div className="dos-lados">
        <section className="grid min-w-0 content-start gap-3" aria-label={tr("Qué se organiza", "What is organized")}>
          <label><span className="label">{tr("Carpeta", "Folder")}</span>
            <input data-copilot-field="root" className="field" list="org-roots" value={root} onChange={(e) => setRoot(e.target.value)} /></label>
          <datalist id="org-roots">{roots.map((r) => <option key={r.id} value={r.path}>{r.name}</option>)}</datalist>
          <label><span className="label">{tr("Grupos, uno por línea", "Groups, one per line")}</span>
            <textarea data-copilot-field="reference" className="field font-mono" style={{ minHeight: 220, fontSize: "var(--hoard-f1)" }} value={reference} onChange={(e) => setReference(e.target.value)} placeholder={EXAMPLE} /></label>
          <p className="help">{tr("También vale un CSV con group, member y number, o la ruta de un archivo de texto.", "A CSV with group, member and number works too, or the path of a text file.")}</p>
          <label><span className="label">{tr("Nombre de cada carpeta", "Name of each folder")}</span>
            <input className="field" value={template} onChange={(e) => setTemplate(e.target.value)} title={"{number} {group} {first} {last} {count} {index}"} /></label>
          <div className="flex flex-wrap gap-1">{["{number}", "{group}", "{first}", "{last}", "{count}", "{index}"].map((v) => <button key={v} type="button" className="btn btn-sm" onClick={() => setTemplate((t) => `${t} ${v}`.trim())}>{v}</button>)}</div>
          <label><span className="label">{tr("Otros nombres, uno por línea", "Other names, one per line")}</span>
            <textarea className="field font-mono" style={{ minHeight: 60, fontSize: "var(--hoard-f1)" }} value={aliasText} onChange={(e) => setAliasText(e.target.value)} placeholder="fushigidane = Bulbasaur" /></label>
          <div>
            {option(contains, setContains, tr("Aceptar el nombre dentro de otro más largo", "Accept the name inside a longer one"))}
            {option(files, setFiles, tr("Archivos sueltos", "Loose files"))}
            {option(folders, setFolders, tr("Subcarpetas", "Subfolders"))}
          </div>
          <div className="panel flex flex-wrap items-center gap-2">
            <button type="button" className="btn" disabled={!root.trim()} onClick={sheets}>{tr("Crear una ficha por carpeta", "Create a listing per folder")}</button>
            {option(dry, setDry, tr("Solo probar", "Only try"))}
          </div>
        </section>

        <section className="min-w-0" aria-live="polite">
          {applied && <div className="aviso-hecho" role="status">
            <b>{things(applied.counts.moved)} {applied.counts.moved === 1 ? tr("movido", "moved") : tr("movidos", "moved")}, {num(applied.created_folders)} {applied.created_folders === 1 ? tr("carpeta nueva", "new folder") : tr("carpetas nuevas", "new folders")}</b>
            <Skipped rows={[...applied.skipped, ...applied.errors]} />
          </div>}
          {undone && <div className="aviso-hecho" role="status">
            <b>{things(undone.restored)} {tr("en su sitio de antes", "back in place")}, {num(undone.removed_folders)} {tr("carpetas vacías retiradas", "empty folders removed")}</b>
            {undone.kept_folders.length > 0 && <p className="help">{tr(`Se quedan ${undone.kept_folders.length} carpetas con algo dentro`, `${undone.kept_folders.length} folders stay: they are not empty`)}</p>}
            <Skipped rows={undone.skipped} />
          </div>}
          {batch && <div className="aviso-hecho" role="status">
            <b>{batch.dry_run ? tr("Prueba: ", "Trial: ") : ""}{num(batch.counts.created)} {tr("fichas nuevas", "new listings")}, {num(batch.counts.refreshed)} {tr("actualizadas", "updated")}, {num(batch.counts.skipped)} {tr("sin tocar", "untouched")}</b>
            <p><a className="btn-link" href="#/fichas">{tr("Ver las fichas", "See the listings")}</a></p>
            <Fold title={tr("Sin tocar", "Untouched")} count={batch.skipped.length}><Skipped rows={batch.skipped} /></Fold>
          </div>}

          {!plan && !applied && !undone && !batch && <Empty title={tr("Nada previsto todavía", "Nothing planned yet")}>{tr("Elige la carpeta y pega los grupos.", "Choose the folder and paste the groups.")}</Empty>}

          {plan && <div style={{ opacity: stale ? .5 : 1 }}>
            <dl className="cuentas">
              {[[tr("Se mueven", "To move"), s.to_move], [tr("Ya en su sitio", "In place"), s.in_place + s.already_inside], [tr("Sin grupo", "No group"), s.unmatched], [tr("En duda", "In doubt"), s.ambiguous, true], [tr("Chocan", "Clash"), s.conflicts, true]].map(([name, value, bad]) =>
                <div key={name}><dt>{name}</dt><dd className="num" style={bad && value > 0 ? { color: "var(--danger-ink)" } : undefined}>{num(value)}</dd></div>)}
            </dl>
            <Fold title={tr("En duda: encajan con varios", "In doubt: several match")} count={s.ambiguous} open>
              <ul className="saltados">{plan.ambiguous.map((x) => <li key={x.name}><b>{x.name}</b>: {x.candidates.map((c) => `${c.member} (${c.group})`).join(", ")}</li>)}</ul>
            </Fold>
            <Fold title={tr("Chocan: se quedan donde están", "Clash: they stay where they are")} count={s.conflicts} open>
              <ul className="saltados">{plan.conflicts.map((c, i) => <li key={i}><b>{c.name || c.group}</b>: {CONFLICT_LABEL[c.type] || c.type}{c.target ? ` («${c.target}»)` : ""}</li>)}</ul>
            </Fold>
            {plan.groups.length > 0 ? <table className="h-tabla destino">
              <thead><tr><th>{tr("Carpeta", "Folder")}</th><th>{tr("Entran", "Going in")}</th><th className="hidden md:table-cell">{tr("Faltan", "Missing")}</th></tr></thead>
              <tbody>{plan.groups.map((g) => <tr key={g.target}>
                <td><b>{g.target}</b>{g.exists && <small className="help">{tr("ya existe", "exists")}{g.already_inside.length ? `, ${things(g.already_inside.length)}` : ""}</small>}</td>
                <td>{g.items.slice(0, 8).map((x) => <span key={x.name} className="entra" title={`${x.member} (${x.match})`}>{x.name}</span>)}{g.items.length > 8 && <span className="help">{tr(`y ${g.items.length - 8} más`, `and ${g.items.length - 8} more`)}</span>}</td>
                <td className="hidden md:table-cell help">{g.missing_members.join(", ")}</td>
              </tr>)}</tbody>
            </table> : <Empty title={tr("Nada encaja con la lista", "Nothing matches the list")}>{tr("Prueba con otros nombres o acepta el nombre dentro de otro más largo.", "Try other names, or accept the name inside a longer one.")}</Empty>}
            {plan.groups_truncated > 0 && <p className="help mt-1">{tr(`y ${plan.groups_truncated} carpetas más`, `and ${plan.groups_truncated} more folders`)}</p>}
            <Fold title={tr("Sin grupo: se quedan donde están", "No group: they stay where they are")} count={s.unmatched}>
              <p>{plan.unmatched.map((u) => <span key={u.name} className="entra">{u.name}</span>)}{plan.unmatched_truncated > 0 && <span className="help">{tr(`y ${plan.unmatched_truncated} más`, `and ${plan.unmatched_truncated} more`)}</span>}</p>
            </Fold>
            <Fold title={tr("Ya en su sitio", "In place")} count={s.in_place}><p>{plan.in_place.map((u) => <span key={u.name} className="entra">{u.name}</span>)}</p></Fold>
            <Fold title={tr("Avisos", "Warnings")} count={plan.warnings.length}><ul className="saltados">{plan.warnings.map((w, i) => <li key={i}>{w}</li>)}</ul></Fold>
          </div>}
        </section>
      </div>
    </div>
  );
}
