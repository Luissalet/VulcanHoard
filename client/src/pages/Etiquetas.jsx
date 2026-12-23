import React, { useEffect, useRef, useState } from "react";
import { api } from "../api.js";
import { useApp } from "../App.jsx";
import { tr } from "../components/animationI18n.js";
import { PageHeader } from "../components/ui.jsx";

const STYLES = [["relief", tr("Relieve", "Raised")], ["engraved", tr("Hundido", "Sunken")], ["inlay", tr("Incrustado", "Flush")]];
const MOUNTS = [["none", tr("Lisa", "Plain")], ["hole", tr("Agujero", "Hole")], ["tape", tr("Hueco para adhesivo", "Adhesive recess")]];
const KEY = "vulcan.labels";
const blank = () => ({ key: Math.random().toString(36).slice(2), title: "", line: "", target: "" });
const EXAMPLE = [{ key: "example", target: "TALLER-07", title: tr("Tornillos M4", "M4 screws"), line: tr("Cajón 2", "Drawer 2") }];
const START = { style: "relief", mount: "none", width: "", height: "", base: "#ffffff", code: "#111111", copies: 1, bed_x: 256, bed_y: 256 };

function remembered() {
  try { return { ...START, ...JSON.parse(localStorage.getItem(KEY) || "{}") }; } catch { return START; }
}

function Choice({ label, options, value, onChange }) {
  return (
    <div role="group" aria-label={label}>
      <span className="label">{label}</span>
      <div className="seg flex-wrap">
        {options.map(([id, text]) => (
          <button key={id} type="button" aria-pressed={value === id} onClick={() => onChange(id)}>{text}</button>
        ))}
      </div>
    </div>
  );
}

function body(rows, opt) {
  const labels = rows.filter((r) => r.target.trim()).map((r) => {
    const target = r.target.trim();
    const link = /^https?:\/\//i.test(target);
    return { code: link ? "" : target, link: link ? target : "", title: r.title.trim(), lines: r.line.trim() ? [r.line.trim()] : [] };
  });
  const size = (v) => (v === "" || v === null ? null : Number(String(v).replace(",", ".")));
  return { labels, style: opt.style, mount: opt.mount, width_mm: size(opt.width), height_mm: size(opt.height), colour_base: opt.base, colour_code: opt.code,
    copies: Number(opt.copies) || 1, bed_x_mm: Number(opt.bed_x) || 256, bed_y_mm: Number(opt.bed_y) || 256 };
}

/** Labels to print in 3D: a code or a link, its name and how it is fixed. */
export default function Etiquetas() {
  const { act } = useApp();
  const [rows, setRows] = useState(() => [blank()]);
  const [opt, setOpt] = useState(remembered);
  const [plan, setPlan] = useState(null);
  const [error, setError] = useState("");
  const [made, setMade] = useState(null);
  const [busy, setBusy] = useState(false);
  const turn = useRef(0);
  const change = (patch) => { setOpt({ ...opt, ...patch }); setMade(null); };
  const edit = (key, patch) => { setRows(rows.map((r) => (r.key === key ? { ...r, ...patch } : r))); setMade(null); };
  const written = rows.some((r) => r.target.trim());
  const wanted = body(written ? rows : EXAMPLE, opt);       // until something is written, an example shows how it will look
  const signature = JSON.stringify(wanted);

  useEffect(() => { try { localStorage.setItem(KEY, JSON.stringify(opt)); } catch { /* private window */ } }, [opt]);
  useEffect(() => {
    const mine = ++turn.current;
    if (!wanted.labels.length) { setPlan(null); setError(""); return undefined; }
    const timer = setTimeout(async () => {
      try {
        const result = await api.labelsPlan(wanted);
        if (mine === turn.current) { setPlan(result); setError(""); }
      } catch (e) {
        if (mine === turn.current) { setPlan(null); setError(e.message); }
      }
    }, 300);
    return () => clearTimeout(timer);
  }, [signature]);

  const create = async () => {
    setBusy(true);
    const result = await act(() => api.labelsMake(wanted));
    setBusy(false);
    if (result) setMade(result);
  };
  const plates = plan?.plates || [];
  return (
    <div lang={tr("es", "en")}>
      <PageHeader title={tr("Etiquetas", "Labels")}>{written && plan && !made && <button type="button" className="btn btn-primary" disabled={busy} onClick={create}>{busy ? tr("Creando", "Creating") : tr("Crear", "Create")}</button>}</PageHeader>
      <div className="grid gap-5 lg:grid-cols-2">
        <div className="panel-white grid min-w-0 content-start gap-4">
          {rows.map((r, i) => (
            <fieldset key={r.key} className="grid min-w-0 gap-3 border-0 p-0">
              <legend className="sr-only">{tr("Etiqueta", "Label")} {i + 1}</legend>
              <label><span className="label">{tr("Código o enlace", "Code or link")}</span>
                <input className="field" value={r.target} maxLength={200} onChange={(e) => edit(r.key, { target: e.target.value })} data-label-target /></label>
              <div className="grid grid-cols-2 gap-3">
                <label><span className="label">{tr("Nombre", "Name")}</span><input className="field" value={r.title} maxLength={120} onChange={(e) => edit(r.key, { title: e.target.value })} /></label>
                <label><span className="label">{tr("Segunda línea", "Second line")}</span><input className="field" value={r.line} maxLength={120} onChange={(e) => edit(r.key, { line: e.target.value })} /></label>
              </div>
              {rows.length > 1 && <div><button type="button" className="btn" onClick={() => { setRows(rows.filter((x) => x.key !== r.key)); setMade(null); }}>{tr("Quitar", "Remove")}</button></div>}
            </fieldset>
          ))}
          <div><button type="button" className="btn" onClick={() => setRows([...rows, blank()])}>{tr("Otra etiqueta", "Another label")}</button></div>
          <Choice label={tr("Acabado", "Finish")} options={STYLES} value={opt.style} onChange={(style) => change({ style })} />
          <Choice label={tr("Sujeción", "Mounting")} options={MOUNTS} value={opt.mount} onChange={(mount) => change({ mount })} />
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
            {[["width", tr("Ancho, mm", "Width, mm"), 8, 300], ["height", tr("Alto, mm", "Height, mm"), 8, 300], ["copies", tr("Copias de cada una", "Copies of each"), 1, 50],
              ["bed_x", tr("Ancho de la placa", "Plate width"), 60, 1000], ["bed_y", tr("Fondo de la placa", "Plate depth"), 60, 1000]].map(([key, label, min, max]) => (
              <label key={key}><span className="label">{label}</span>
                <input className="field num" type="number" min={min} max={max} value={opt[key]} placeholder={key === "width" || key === "height" ? tr("Automático", "Automatic") : ""} onChange={(e) => change({ [key]: e.target.value })} /></label>
            ))}
          </div>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
            {[["base", tr("Color de la placa", "Plate colour")], ["code", tr("Color del código", "Code colour")]].map(([key, label]) => (
              <label key={key}><span className="label">{label}</span>
                <input className="field" style={{ height: 32, padding: 3 }} type="color" value={opt[key]} onChange={(e) => change({ [key]: e.target.value })} /></label>
            ))}
          </div>
        </div>

        <div className="min-w-0">
          {error && <p role="alert" className="mb-3" style={{ color: "var(--danger-ink)" }}>{error}</p>}
          {plates.map((plate, n) => (
            <figure key={n} className="mb-4 min-w-0">
              <div className="[&>svg]:h-auto [&>svg]:w-full [&>svg]:rounded-lg" data-ejemplo={written ? undefined : ""} dangerouslySetInnerHTML={{ __html: plate.svg }} />
              {!written && <figcaption className="help mt-2">{tr("Ejemplo", "Example")}</figcaption>}
              {plates.length > 1 && <figcaption className="help mt-2">{tr("Placa", "Plate")} {n + 1}, {plate.count}</figcaption>}
            </figure>
          ))}
          {plan && written && (
            <dl className="meta mb-4" style={{ maxWidth: 440 }}>
              {plan.labels.map((l, i) => <React.Fragment key={i}>
                <dt>{l.title || l.code || `${tr("Etiqueta", "Label")} ${i + 1}`}</dt>
                <dd className="num">{l.size_mm.map((v) => v.toLocaleString(tr("es-ES", "en-GB"))).join(" × ")} mm{l.symbol === "datamatrix" ? ", Data Matrix" : ", QR"}{wanted.labels[i]?.link && !l.opens ? tr(", solo el código", ", code only") : ""}</dd>
              </React.Fragment>)}
            </dl>
          )}
          {made && (
            <section className="panel-white" aria-live="polite">
              <h2 className="text-[16px] font-semibold">{made.count === 1 ? tr("Etiqueta creada", "Label created") : tr(`${made.count} etiquetas creadas`, `${made.count} labels created`)}</h2>
              <dl className="meta mt-2" style={{ maxWidth: 440 }}>
                {made.colour_change_mm && <><dt>{tr("Cambio de filamento", "Filament change")}</dt><dd className="num">{tr("a", "at")} {made.colour_change_mm.toLocaleString(tr("es-ES", "en-GB"))} mm</dd></>}
                <dt>{tr("Filamentos", "Filaments")}</dt>
                <dd className="flex items-center gap-2">{made.filaments.map((hex) => <span key={hex} title={hex} aria-label={hex} style={{ width: 20, height: 20, borderRadius: 4, background: hex, border: "1px solid var(--button-line)" }} />)}</dd>
                {made.face_down && <><dt>{tr("Posición", "Position")}</dt><dd>{tr("Con el código hacia la placa", "Code facing the plate")}</dd></>}
              </dl>
              {made.plates.map((p, n) => (
                <div key={p.model_id} className="row flex-wrap" style={{ paddingLeft: 0, paddingRight: 0 }}>
                  <a className="btn-link min-w-0 flex-1" href={`#/modelo/${p.model_id}`}>{made.plates.length > 1 ? `${tr("Placa", "Plate")} ${n + 1}` : tr("Ver el modelo", "See the model")}</a>
                  <button type="button" className="btn btn-primary" onClick={() => act(() => api.openInSlicer({ model_ids: [p.model_id] }), tr("Abierta en el laminador", "Open in the slicer"))}>{tr("Abrir en el laminador", "Open in the slicer")}</button>
                  <a className="btn" href={api.fileUrl(p.model_id)} download>3MF</a>
                  {Object.entries(p.stl).map(([key, path]) => <a key={key} className="btn" href={api.labelStlUrl(path)} download>{key === "whole" ? "STL" : key === "base" ? tr("STL, placa", "STL, plate") : tr("STL, código", "STL, code")}</a>)}
                </div>
              ))}
            </section>
          )}
        </div>
      </div>
    </div>
  );
}
