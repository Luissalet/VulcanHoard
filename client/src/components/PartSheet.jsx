import React, { useEffect, useRef, useState } from "react";
import { api } from "../api.js";
import { useApp } from "../App.jsx";
import { FORMAT_LABEL, UNITS_LABEL, bytes, dims, num, when } from "../format.js";
import { tr } from "./animationI18n.js";

/** A panel that is not there until someone opens it; from then on it keeps what was done in it. */
export function Fold({ title, note, open: wanted = false, children }) {
  const [open, setOpen] = useState(wanted), [seen, setSeen] = useState(wanted);
  useEffect(() => { if (wanted) { setOpen(true); setSeen(true); } }, [wanted]);
  return <details className="plegable" open={open} onToggle={(event) => { setOpen(event.currentTarget.open); if (event.currentTarget.open) setSeen(true); }}>
    <summary>{title}{note && <small className="help ml-auto num">{note}</small>}</summary>
    {seen && <div className="pb-3">{children}</div>}
  </details>;
}

const PRESETS = [0.1, 0.15, 0.2, 0.3, 0.5, 1];

/** What the part weighs printed, and in what. The choice is the same for the whole library. */
function PrintWeight({ model, onChange }) {
  const { notify } = useApp();
  const [data, setData] = useState(null), [open, setOpen] = useState(false);
  useEffect(() => { if (open && !data) api.printWeight().then(setData).catch((error) => notify(error.message)); }, [open]); // eslint-disable-line react-hooks/exhaustive-deps
  const weight = model.print_weight;
  if (!weight) return null;
  const choose = async (change) => { try { const kept = await api.setPrintWeight(change); setData((old) => ({ ...old, ...kept })); onChange(); } catch (error) { notify(error.message); } };
  const settings = data?.settings || weight;
  return <>
    <dt>{tr("Peso", "Weight")}</dt>
    <dd><button type="button" className="btn-link num" aria-expanded={open} onClick={() => setOpen(!open)}>{num(weight.grams, 1)} g</button> <span className="help">{weight.name}, {Math.round(weight.infill * 100)} %</span></dd>
    {open && data && <div className="trazo col-span-2 pb-2">
      <label><span className="label">{tr("Material", "Material")}</span><select className="field" value={settings.material} onChange={(event) => choose({ material: event.target.value })}>
        {data.materials.map((m) => <option key={m.id} value={m.id}>{m.id === "resin" ? tr("Resina", "Resin") : m.name}</option>)}</select></label>
      <label><span className="label">{tr("Relleno", "Infill")}</span><select className="field" value={settings.infill} onChange={(event) => choose({ infill: Number(event.target.value) })}>
        {[...new Set([...PRESETS, settings.infill])].sort((a, b) => a - b).map((v) => <option key={v} value={v}>{Math.round(v * 100)} %</option>)}</select></label>
      <label><span className="label">{tr("Paredes", "Walls")}</span><select className="field" value={settings.walls} onChange={(event) => choose({ walls: Number(event.target.value) })}>
        {[...new Set([1, 2, 3, 4, 5, 6, settings.walls])].sort((a, b) => a - b).map((v) => <option key={v} value={v}>{v}</option>)}</select></label>
    </div>}
  </>;
}

/** What is known of the part at a glance. */
export function Facts({ model, onChange }) {
  const [x, y, z] = model.bbox || [];
  return <dl className="meta num">
    {model.bbox && <><dt>{tr("Ancho", "Width")}</dt><dd>{num(x, 1)} mm</dd><dt>{tr("Fondo", "Depth")}</dt><dd>{num(y, 1)} mm</dd><dt>{tr("Alto", "Height")}</dt><dd>{num(z, 1)} mm</dd></>}
    <PrintWeight model={model} onChange={onChange} />
    {model.volume_cm3 != null && <><dt>{tr("Volumen", "Volume")}</dt><dd>{num(model.volume_cm3, 2)} cm³</dd></>}
    <dt>{tr("Malla", "Mesh")}</dt><dd>{model.watertight == null ? tr("sin medir", "not measured") : model.watertight ? tr("cerrada", "closed") : tr("con agujeros", "with holes")}</dd>
    {model.bodies > 1 && <><dt>{tr("Cuerpos", "Bodies")}</dt><dd>{model.bodies}</dd></>}
  </dl>;
}

export function MoreFacts({ model }) {
  return <dl className="meta num">
    <dt>{tr("Triángulos", "Triangles")}</dt><dd>{num(model.triangles)}</dd>
    <dt>{tr("Vértices", "Vertices")}</dt><dd>{num(model.vertices)}</dd>
    <dt>{tr("Superficie", "Surface")}</dt><dd>{model.surface_cm2 != null ? `${num(model.surface_cm2, 1)} cm²` : tr("sin medir", "not measured")}</dd>
    <dt>{tr("Cuerpos", "Bodies")}</dt><dd>{model.bodies ?? tr("sin medir", "not measured")}</dd>
    <dt>{tr("Unidades", "Units")}</dt><dd>{UNITS_LABEL[model.units_guess] || model.units_guess}</dd>
    <dt>{tr("Archivo", "File")}</dt><dd>{FORMAT_LABEL[model.format]}, {bytes(model.size_bytes)}</dd>
    <dt>{tr("Modificado", "Modified")}</dt><dd>{when(model.file_modified_at)}</dd>
    <dt>{tr("Leído", "Read")}</dt><dd>{when(model.scanned_at)}</dd>
    <dt>SHA-256</dt><dd className="h-mono" title={model.sha256 || ""}>{model.sha256 ? model.sha256.slice(0, 12) : tr("sin calcular", "not computed")}</dd>
    <dt>Id</dt><dd>{model.id}</dd>
    <dt>{tr("Carpeta", "Folder")}</dt><dd className="h-mono">{model.path}</dd>
  </dl>;
}

/** The variants of the part, under the viewer: one click away and with the same point of view. */
export function VariantStrip({ model }) {
  const [piece, setPiece] = useState(null);
  const turn = useRef(0);
  useEffect(() => {
    const mine = ++turn.current;
    const read = () => api.piece(model.id).then((value) => mine === turn.current && setPiece(value)).catch(() => {});
    read();
    window.addEventListener("vulcan:part", read);
    return () => { turn.current += 1; window.removeEventListener("vulcan:part", read); };
  }, [model.id, model.sha256]);
  if (!piece || piece.count < 2) return null;
  return <nav className="variantes-tira" aria-label={tr("Variantes", "Variants")}>{piece.variants.map((variant) => <a key={variant.id} href={`#/modelo/${variant.id}`} aria-current={variant.id === model.id ? "true" : undefined}
    data-hoard-thing={`hoard://vulcan/model/${variant.id}`} data-hoard-type="model/stl" data-hoard-title={variant.name}>
    <span className="thumb"><img src={`/api/models/${variant.id}/thumb?v=${(variant.sha256 || variant.revision || "").slice(0, 8)}`} alt="" loading="lazy" onError={(event) => { event.currentTarget.style.visibility = "hidden"; }} /></span>
    <span className="min-w-0"><b>{variant.label || variant.name}</b><small className="num">{variant.bbox ? dims(variant) : FORMAT_LABEL[variant.format] || variant.format}</small></span></a>)}</nav>;
}
