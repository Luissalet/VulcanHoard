import React, { Suspense, lazy, useCallback, useEffect, useRef, useState } from "react";
import { api } from "../api.js";
import { familyUrl } from "../family.js";
import { num } from "../format.js";
import { tr } from "./animationI18n.js";

const SideBySide = lazy(() => import("./SideBySide.jsx"));
const KIND = { base: () => tr("original", "original"), geometry: () => tr("forma", "shape"), colour: () => tr("color", "colour") };
const DESTINATIONS = {
  thermal: () => tr("Estudio térmico", "Thermal study"), colour: () => tr("Colorear", "Colour it"), remodel: () => tr("Remodelar", "Remodel it"),
  batch: () => tr("Planificar un lote", "Plan a batch"), enclosure: () => tr("Carcasa de un sensor", "Sensor enclosure"),
};
const MEASURES = {
  x_mm: () => tr("Ancho (X)", "Width (X)"), y_mm: () => tr("Fondo (Y)", "Depth (Y)"), z_mm: () => tr("Alto (Z)", "Height (Z)"),
  volume_cm3: () => tr("Volumen", "Volume"), surface_cm2: () => tr("Superficie", "Surface"), triangles: () => tr("Triángulos", "Triangles"), bodies: () => tr("Cuerpos", "Bodies"),
};
const ERRORS = {
  not_supported_yet: () => tr("Esa app todavía no recibe esta entrega.", "That app does not take this delivery yet."),
  destination_unavailable: () => tr("Esa app no ha respondido. Vuelve a intentarlo.", "That app did not answer. Try again."),
  project_unavailable: () => tr("El proyecto compartido no ha admitido el archivo.", "The shared project did not take the file."),
  revision_unavailable: () => tr("Esa app no ha podido leer esta revisión del archivo.", "That app could not read this revision of the file."),
  invalid_geometry: () => tr("Esa app no puede usar esta geometría.", "That app cannot use this geometry."),
};
const signed = (value, digits = 2) => `${value > 0 ? "+" : ""}${num(value, digits)}`;

function Swatches({ colours }) {
  if (!colours?.length) return null;
  return <span className="swatches" role="img" aria-label={tr("Colores: ", "Colours: ") + colours.join(", ")}>
    {colours.slice(0, 12).map((colour) => <i key={colour} style={{ background: colour }} title={colour} />)}
    {colours.length > 12 && <span className="help text-[11px]">+{colours.length - 12}</span>}
  </span>;
}

function Results({ rows, revision }) {
  if (!rows.length) return null;
  return <ul className="variant-results">
    {rows.slice(0, 6).map((row) => <li key={row.request_id}>
      {row.status === "done" && row.result
        ? <hoard-links endpoint={familyUrl("open").pathname} describe="false" fallback="tab"><a href={row.result.uri}>{DESTINATIONS[row.to]()}</a></hoard-links>
        : <span>{DESTINATIONS[row.to]()}: {row.status === "pending" ? tr("en curso", "in progress") : (ERRORS[row.code] || (() => tr("sin terminar", "not finished")))()}</span>}
      {row.revision !== revision && <span className="help"> · {tr("hecho con una revisión anterior", "made from an earlier revision")}</span>}
    </li>)}
  </ul>;
}

function VariantCard({ variant, current, compared, onCompare, onRemove }) {
  const change = variant.changes;
  const picture = variant.preview_url || variant.thumb_url;
  const moved = change?.size_mm?.some((value) => Math.abs(value) >= 0.01);
  return <li data-hoard-thing={`hoard://vulcan/model/${variant.id}`} data-hoard-type="mesh" data-hoard-title={variant.label || variant.name} className={"variant-card" + (current ? " is-current" : "")} data-variant={variant.id} aria-current={current ? "true" : undefined}>
    <a href={`#/modelo/${variant.id}`} className="variant-picture" aria-label={tr("Abrir ", "Open ") + variant.name}>
      {picture ? <img src={picture} alt="" loading="lazy" /> : <span className="help">{variant.format.toUpperCase()}</span>}
    </a>
    <div className="min-w-0">
      <div className="flex flex-wrap items-center gap-1"><span className="chip">{KIND[variant.kind]()}</span>{variant.watertight === false && <span className="chip chip-warn">{tr("con agujeros", "open mesh")}</span>}</div>
      <a className="variant-name" href={`#/modelo/${variant.id}`} title={variant.name}>{variant.label || variant.name}</a>
      <div className="help num text-[12px]">{variant.bbox_mm ? variant.bbox_mm.map((value) => num(value, 1)).join(" × ") + " mm" : "—"}</div>
      {change && <div className="help num text-[12px]">
        {change.volume_pct ? `${tr("volumen", "volume")} ${signed(change.volume_pct, 1)} %` : moved ? tr("otras medidas", "different size") : tr("mismo volumen", "same volume")}
        {change.triangles_pct ? ` · ${tr("triángulos", "triangles")} ${signed(change.triangles_pct, 0)} %` : ""}</div>}
      <Swatches colours={variant.palette} />
      <Results rows={variant.results} revision={variant.revision} />
      <div className="mt-1 flex flex-wrap gap-2 text-[12px]">
        {!current && <button type="button" className="btn-link" aria-pressed={compared} onClick={() => onCompare(variant.id)}>{compared ? tr("Comparando", "Comparing") : tr("Comparar", "Compare")}</button>}
        {!variant.base && <button type="button" className="btn-link" onClick={() => onRemove(variant)}>{tr("Separar", "Separate")}</button>}
      </div>
    </div>
  </li>;
}

function LinkForm({ id, onLinked }) {
  const [query, setQuery] = useState(""), [matches, setMatches] = useState(null), [error, setError] = useState("");
  const search = async (event) => {
    event.preventDefault();
    setError("");
    try { setMatches((await api.models({ q: query, limit: 12 })).models.filter((model) => model.id !== id)); } catch (problem) { setError(problem.message); }
  };
  const link = async (other) => {
    setError("");
    try { onLinked(await api.linkPiece(other, { variant_of: id })); setMatches(null); setQuery(""); } catch (problem) { setError(problem.message); }
  };
  return <div className="mt-3">
    <form className="flex flex-wrap items-end gap-2" onSubmit={search}>
      <div className="min-w-0 flex-1"><label className="label" htmlFor={`link-${id}`}>{tr("Añadir otro modelo como variante de este", "Add another model as a variant of this one")}</label>
        <input id={`link-${id}`} type="search" className="field" value={query} onChange={(event) => setQuery(event.target.value)} placeholder={tr("Busca por nombre", "Search by name")} /></div>
      <button type="submit" className="btn">{tr("Buscar", "Search")}</button>
    </form>
    {error && <p role="alert" className="mt-2 text-[13px]" style={{ color: "var(--danger-ink)" }}>{error}</p>}
    {matches && (matches.length ? <ul className="mt-2 rounded-md border" style={{ borderColor: "var(--line)" }}>{matches.map((model) => <li key={model.id} className="row">
      <span className="min-w-0 flex-1 truncate text-[13px]">{model.name}</span><button type="button" className="btn btn-sm" onClick={() => link(model.id)}>{tr("Añadir", "Add")}</button></li>)}</ul>
      : <p className="help mt-2">{tr("Ningún modelo con ese nombre.", "No model with that name.")}</p>)}
  </div>;
}

function SendForm({ variant, project, onSent }) {
  const [to, setTo] = useState("thermal"), [projects, setProjects] = useState(null), [busy, setBusy] = useState(false), [answer, setAnswer] = useState(null);
  const [fields, setFields] = useState({ project: project?.uri || "", material: "abs", ambient_c: "20", quantity: "1", requested_by: "", design: "", study: "" });
  const edit = (key) => (event) => setFields((previous) => ({ ...previous, [key]: event.target.value }));
  useEffect(() => {
    api.sharedProjects().then((reply) => {
      setProjects(reply);
      setFields((previous) => ({ ...previous, project: previous.project || reply.projects[0]?.uri || "" }));
    }).catch(() => setProjects({ ok: false, projects: [] }));
  }, []);
  const studies = variant.results.filter((row) => row.to === "thermal" && row.status === "done");
  const submit = async (event) => {
    event.preventDefault();
    setBusy(true);
    setAnswer(null);
    const body = { id: variant.id, to, project: fields.project };
    if (to === "thermal") Object.assign(body, { material: fields.material, ambient_c: Number(fields.ambient_c) });
    if (to === "batch") Object.assign(body, { quantity: Number(fields.quantity), requested_by: fields.requested_by });
    if (to === "enclosure") Object.assign(body, { design: fields.design, study: fields.study });
    try { setAnswer(await api.sendVariant(body)); } catch (error) { setAnswer({ status: "failed", text: error.message }); } finally { setBusy(false); onSent(); }
  };
  const text = { className: "field" };
  return <form className="mt-3 grid gap-3 sm:grid-cols-3" onSubmit={submit}>
    <div><label className="label" htmlFor="send-to">{tr("Qué hacer con esta variante", "What to do with this variant")}</label>
      <select id="send-to" {...text} value={to} onChange={(event) => { setTo(event.target.value); setAnswer(null); }}>{Object.entries(DESTINATIONS).map(([key, label]) => <option key={key} value={key}>{label()}</option>)}</select></div>
    <div><label className="label" htmlFor="send-project">{tr("Proyecto compartido", "Shared project")}</label>
      <select id="send-project" {...text} required value={fields.project} onChange={edit("project")}>
        {!projects && <option value={fields.project}>{tr("Cargando…", "Loading…")}</option>}
        {projects && !projects.projects.length && <option value="">{projects.ok ? tr("No hay proyectos activos", "No active projects") : tr("Los proyectos no responden", "The projects do not answer")}</option>}
        {projects?.projects.map((item) => <option key={item.uri} value={item.uri}>{item.name}</option>)}
      </select></div>
    {to === "thermal" && <><div><label className="label" htmlFor="send-material">{tr("Material", "Material")}</label><input id="send-material" list="send-materials" {...text} required value={fields.material} onChange={edit("material")} />
        <datalist id="send-materials">{["abs", "aluminium_6061_t6", "copper", "fr4_board", "steel_s235"].map((name) => <option key={name} value={name} />)}</datalist></div>
      <div><label className="label" htmlFor="send-ambient">{tr("Temperatura ambiente (°C)", "Ambient temperature (°C)")}</label><input id="send-ambient" {...text} type="number" step="any" required value={fields.ambient_c} onChange={edit("ambient_c")} /></div></>}
    {to === "batch" && <><div><label className="label" htmlFor="send-quantity">{tr("Unidades", "Units")}</label><input id="send-quantity" {...text} type="number" min="1" required value={fields.quantity} onChange={edit("quantity")} /></div>
      <div><label className="label" htmlFor="send-date">{tr("Para cuándo", "Needed by")}</label><input id="send-date" {...text} type="date" required value={fields.requested_by} onChange={edit("requested_by")} /></div></>}
    {to === "enclosure" && <><div><label className="label" htmlFor="send-design">{tr("Dirección del registro del sensor", "Sensor record address")}</label><input id="send-design" {...text} required placeholder="hoard://shannon/record/…" value={fields.design} onChange={edit("design")} /></div>
      <div><label className="label" htmlFor="send-study">{tr("Estudio térmico (opcional)", "Thermal study (optional)")}</label><select id="send-study" {...text} value={fields.study} onChange={edit("study")}><option value="">—</option>{studies.map((row) => <option key={row.request_id} value={row.result.uri}>{row.result.uri}</option>)}</select></div></>}
    <div className="flex flex-wrap items-center gap-3 sm:col-span-3">
      <button type="submit" className="btn btn-primary" disabled={busy || !fields.project}>{busy ? tr("Enviando…", "Sending…") : tr("Enviar", "Send")}</button>
      {answer && <span role="status" className="text-[13px]" data-send-status={answer.status}>
        {answer.status === "done" ? <hoard-links endpoint={familyUrl("open").pathname} describe="false" fallback="tab"><a href={answer.result.uri}>{tr("Abrir el resultado", "Open the result")}</a></hoard-links>
          : answer.status === "pending" ? tr("En curso. Aparecerá en la ficha de la variante.", "In progress. It will appear on the variant.")
            : answer.text || answer.details?.questions?.join(" ") || (ERRORS[answer.code] || (() => answer.message || answer.code))()}</span>}
    </div>
  </form>;
}

function Comparison({ a, b }) {
  const [data, setData] = useState(null), [error, setError] = useState(""), [busy, setBusy] = useState(false);
  useEffect(() => {
    let live = true;
    setData(null);
    setError("");
    api.comparePiece(a.id, b.id).then((result) => live && setData(result)).catch((problem) => live && setError(problem.message));
    return () => { live = false; };
  }, [a.id, a.sha256, b.id, b.sha256]);
  const measure = async () => {
    setBusy(true);
    try { setData(await api.comparePiece(a.id, b.id, true)); } catch (problem) { setError(problem.message); } finally { setBusy(false); }
  };
  return <div className="mt-4 border-t pt-4" style={{ borderColor: "var(--line)" }} data-piece-comparison>
    <Suspense fallback={<div className="side-by-side"><p className="side-phase">{tr("Cargando variantes…", "Loading variants…")}</p></div>}><SideBySide a={a} b={b} /></Suspense>
    {error && <p role="alert" className="mt-2 text-[13px]" style={{ color: "var(--danger-ink)" }}>{error}</p>}
    {data && <>
      <div className="overflow-x-auto"><table className="measure-table mt-3"><thead><tr><th scope="col">{tr("Medida", "Measure")}</th><th scope="col">A</th><th scope="col">B</th><th scope="col">{tr("Diferencia", "Difference")}</th></tr></thead>
        <tbody>{data.measures.map((row) => <tr key={row.key} className={row.delta ? "is-changed" : ""}><th scope="row">{MEASURES[row.key]()}</th><td>{num(row.a, 2)} {row.unit}</td><td>{num(row.b, 2)} {row.unit}</td>
          <td>{row.delta ? `${signed(row.delta)} ${row.unit}${row.pct != null ? ` (${signed(row.pct, 1)} %)` : ""}` : "="}</td></tr>)}</tbody></table></div>
      {(data.a.palette.length > 0 || data.b.palette.length > 0) && <p className="mt-2 flex flex-wrap items-center gap-3 text-[13px]">
        {data.colours.shared.length > 0 && <span>{tr("En las dos", "In both")} <Swatches colours={data.colours.shared} /></span>}
        {data.colours.only_a.length > 0 && <span>{tr("Solo en A", "Only in A")} <Swatches colours={data.colours.only_a} /></span>}
        {data.colours.only_b.length > 0 && <span>{tr("Solo en B", "Only in B")} <Swatches colours={data.colours.only_b} /></span>}</p>}
      {data.surface ? <p className="mt-2 text-[13px]">{data.surface.within_tolerance
        ? tr(`Las superficies coinciden: ninguna muestra se separa más de ${num(data.surface.tolerance_mm, 2)} mm.`, `The surfaces match: no sample is more than ${num(data.surface.tolerance_mm, 2)} mm apart.`)
        : tr(`La mayor separación medida es de ${num(data.surface.max_mm, 2)} mm.`, `The largest measured gap is ${num(data.surface.max_mm, 2)} mm.`)}</p>
        : <button type="button" className="btn btn-sm mt-3" disabled={busy} onClick={measure}>{busy ? tr("Midiendo…", "Measuring…") : tr("Medir la separación entre superficies", "Measure the gap between surfaces")}</button>}
    </>}
  </div>;
}

/** The piece this model belongs to: its variants of shape and colour, what was made with them and a comparison of two. */
export default function PieceVariants({ model, onPiece }) {
  const [piece, setPiece] = useState(null), [error, setError] = useState(""), [open, setOpen] = useState("");
  const [other, setOther] = useState(null);
  const asked = useRef(0);
  const receive = useCallback((value) => { setPiece(value); onPiece?.(value.count > 1 ? `piece-${value.base_id}` : null); }, [onPiece]);
  const load = useCallback(() => {
    const turn = ++asked.current;
    return api.piece(model.id).then((value) => turn === asked.current && receive(value)).catch((problem) => turn === asked.current && setError(problem.message));
  }, [model.id, receive]);
  useEffect(() => { load(); return () => { asked.current += 1; }; }, [load, model.sha256]);
  useEffect(() => { import(/* @vite-ignore */ familyUrl("uri-links.js").href).catch(() => {}); }, []);
  if (error) return <section className="panel-white mb-5"><p role="alert" className="text-[13px]">{error} <button type="button" className="btn-link" onClick={() => { setError(""); load(); }}>{tr("Reintentar", "Try again")}</button></p></section>;
  if (!piece) return null;
  const mine = piece.variants.find((variant) => variant.id === model.id);
  const second = piece.variants.find((variant) => variant.id === other);
  const toggle = (name) => setOpen(open === name ? "" : name);
  const remove = (variant) => api.unlinkPiece(variant.id).then(() => { if (other === variant.id) setOther(null); return load(); }).catch((problem) => setError(problem.message));
  return <section className="panel-white mb-5" aria-labelledby="piece-title" data-piece={piece.base_id}>
    <div className="flex flex-wrap items-center justify-between gap-2">
      <h2 id="piece-title" className="text-[16px] font-semibold">{piece.count > 1 ? tr(`Variantes de la pieza (${piece.count})`, `Variants of this piece (${piece.count})`) : tr("Variantes de la pieza", "Variants of this piece")}</h2>
      <div className="flex flex-wrap gap-2">
        <button type="button" className="btn btn-sm" aria-expanded={open === "send"} onClick={() => toggle("send")}>{tr("Llevar a otra app", "Take to another app")}</button>
        <button type="button" className="btn btn-sm" aria-expanded={open === "link"} onClick={() => toggle("link")}>{tr("Añadir variante", "Add variant")}</button>
      </div>
    </div>
    {piece.count > 1 ? <ul className="variant-strip">{piece.variants.map((variant) => <VariantCard key={variant.id} variant={variant} current={variant.id === model.id}
      compared={variant.id === other} onCompare={(id) => setOther(id === other ? null : id)} onRemove={remove} />)}</ul>
      : <><p className="help mt-1">{tr("Este modelo no tiene variantes todavía. Aparecen aquí al simplificarlo, colorearlo o remodelarlo.", "This model has no variants yet. They appear here when you simplify, colour or remodel it.")}</p><Results rows={mine.results} revision={mine.revision} /></>}
    {open === "link" && <LinkForm id={model.id} onLinked={receive} />}
    {open === "send" && <SendForm key={model.id} variant={mine} project={piece.project} onSent={load} />}
    {second && mine && second.id !== mine.id && <Comparison a={mine} b={second} />}
  </section>;
}
