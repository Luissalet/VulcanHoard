import React from "react";
import { api } from "../api.js";
import { tr } from "./animationI18n.js";
import { FormatChip } from "./ui.jsx";
import { day, dims, num, folder } from "../format.js";

export function Thumb({ model, className = "" }) {
  const url = api.thumbUrl(model);
  const [lost, setLost] = React.useState("");  // the picture that could not be read: words, not a broken image
  return (
    <div className={`thumb ${className}`} data-look="content">
      {url && lost !== url ? <img src={url} alt="" loading="lazy" decoding="async" onError={() => setLost(url)} /> : <span className="ph">{model.status === "ok" ? tr("Sin vista", "No picture") : model.status === "skipped" ? tr("Muy grande", "Too big") : tr("No se lee", "Unreadable")}</span>}
    </div>
  );
}

export const partUri = (model) => `hoard://vulcan/model/${model.id}`;
const thing = (model) => ({ "data-hoard-thing": partUri(model), "data-hoard-type": "mesh", "data-hoard-title": model.name });

/** The one thing worth knowing before printing it; nothing when it is fine. */
function Warning({ model }) {
  if (model.status === "error") return <span className="h-ins h-ins-x">{tr("No se lee", "Unreadable")}</span>;
  if (model.watertight === false) return <span className="h-ins h-ins-on">{tr("Abierta", "Open mesh")}</span>;
  if (model.units_guess !== "mm") return <span className="h-ins h-ins-on">{tr("Unidades", "Units")}</span>;
  if (model.dupe_of) return <span className="h-ins">{tr("Repetida", "Duplicate")}</span>;
  return null;
}

/** A part on the shelf. `largest` is the biggest side in sight: the parts keep their size beside each other. */
export default function ModelCard({ model, largest = 0 }) {
  const side = Math.max(...(model.bbox || [0]));
  const share = largest > 0 && side > 0 ? Math.sqrt(Math.min(1, side / largest)) : 0.7;
  return (
    <a className="h-cosa" href={`#/modelo/${model.id}`} title={model.rel_path} style={{ width: Math.round(92 + 108 * share) }} {...thing(model)}>
      <Thumb model={model} />
      <b>{model.name}</b>
      <small className="num"><span className="h-crece h-corta">{dims(model)}</span><Warning model={model} /></small>
    </a>
  );
}

const COLUMNS = [
  { key: "name", label: () => tr("Pieza", "Part"), sort: ["name", "-name"] },
  { key: "bbox", label: () => tr("Medidas", "Size"), sort: ["-extent", "extent"], number: true },
  { key: "volume", label: () => tr("Volumen", "Volume"), sort: ["-volume", null], number: true, wide: true },
  { key: "triangles", label: () => tr("Triángulos", "Triangles"), sort: ["-triangles", "triangles"], number: true, wide: true },
  { key: "collection", label: () => tr("Carpeta", "Folder"), wide: true },
  { key: "date", label: () => tr("Cambiada", "Changed"), sort: ["-date", "date"], wide: true },
  { key: "state", label: () => "" },
];

/** The same parts as a dense table. */
export function ModelTable({ models, sort, onSort }) {
  return <table className="h-tabla piezas">
    <thead><tr><th aria-label={tr("Vista", "Picture")} />{COLUMNS.map((column) => {
      const at = column.sort?.indexOf(sort);
      const next = column.sort && (at === 0 && column.sort[1] ? column.sort[1] : column.sort[0]);
      const falling = sort?.startsWith("-");
      return <th key={column.key} className={`${column.number ? "h-num" : ""} ${column.wide ? "hidden lg:table-cell" : ""}`} aria-sort={at >= 0 ? (falling ? "descending" : "ascending") : undefined}>
        {next ? <button type="button" onClick={() => onSort(next)}>{column.label()}{at >= 0 ? (falling ? " ↓" : " ↑") : ""}</button> : column.label()}</th>;
    })}</tr></thead>
    <tbody>{models.map((model) => <tr key={model.id} tabIndex={0} onKeyDown={(event) => { if (event.key === "Enter") window.location.hash = `#/modelo/${model.id}`; }} onDoubleClick={() => { window.location.hash = `#/modelo/${model.id}`; }} {...thing(model)}>
      <td><Thumb model={model} /></td>
      <td><a href={`#/modelo/${model.id}`}>{model.name}</a></td>
      <td className="h-num">{dims(model)}</td>
      <td className="h-num hidden lg:table-cell">{model.volume_cm3 != null ? `${num(model.volume_cm3, 1)} cm³` : ""}</td>
      <td className="h-num hidden lg:table-cell">{num(model.triangles)}</td>
      <td className="hidden lg:table-cell">{folder(model.collection)}</td>
      <td className="hidden lg:table-cell num">{day(model.file_modified_at)}</td>
      <td><span className="inline-flex gap-1"><FormatChip format={model.format} />{model.has_listing && <span className="h-ins hidden sm:inline-flex">{tr("Con ficha", "Listed")}</span>}<Warning model={model} /></span></td>
    </tr>)}</tbody>
  </table>;
}
