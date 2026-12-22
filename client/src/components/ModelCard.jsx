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
  if (model.dupe_of && model.copies == null) return <span className="h-ins">{tr("Repetida", "Duplicate")}</span>;
  return null;
}

const shelf = (what) => `#/galeria?${new URLSearchParams(what)}`;
const count = (n) => `${num(n)} ${n === 1 ? tr("pieza", "part") : tr("piezas", "parts")}`;

/** How many equal files a part stands for; it opens them. */
function Copies({ model }) {
  if (!(model.copies > 1)) return null;
  const label = tr(`Ver las ${num(model.copies)} iguales`, `See the ${num(model.copies)} equal files`);
  return <a className="h-ins num iguales" href={shelf({ same: model.id })} aria-label={label} title={label}>×{num(model.copies)}</a>;
}

/** A part on the shelf, or what one job left. `largest` is the biggest side in sight: the parts keep their size beside each other. */
export default function ModelCard({ model, largest = 0, where = false }) {
  const side = Math.max(...(model.bbox || [0]));
  const share = largest > 0 && side > 0 ? Math.sqrt(Math.min(1, side / largest)) : 0.7;
  const width = Math.round(92 + 108 * share), job = model.job;
  if (job) return (
    <a className="h-cosa trabajo" href={shelf({ job: job.key })} style={{ width: Math.max(150, width) }}>
      <Thumb model={model} />
      <b>{job.title}</b>
      <small className="num"><span className="h-crece h-corta">{count(job.n)}</span>{day(job.at)}</small>
    </a>
  );
  const card = (
    <a className="h-cosa" href={`#/modelo/${model.id}`} title={model.rel_path} style={{ width }} {...thing(model)}>
      <Thumb model={model} />
      <b>{model.title || model.name}</b>
      <small className="num"><span className="h-crece h-corta">{where ? model.rel_path.split("/").slice(0, -1).join("/") || dims(model) : dims(model)}</span><Warning model={model} /></small>
    </a>
  );
  return model.copies > 1 && !where ? <div className="pila">{card}<Copies model={model} /></div> : card;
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
export function ModelTable({ models, sort, onSort, where = false }) {
  return <table className="h-tabla piezas">
    <thead><tr><th aria-label={tr("Vista", "Picture")} />{COLUMNS.map((column) => {
      const at = column.sort?.indexOf(sort);
      const next = column.sort && (at === 0 && column.sort[1] ? column.sort[1] : column.sort[0]);
      const falling = sort?.startsWith("-");
      return <th key={column.key} className={`${column.number ? "h-num" : ""} ${column.wide ? "hidden lg:table-cell" : ""}`} aria-sort={at >= 0 ? (falling ? "descending" : "ascending") : undefined}>
        {next ? <button type="button" onClick={() => onSort(next)}>{column.label()}{at >= 0 ? (falling ? " ↓" : " ↑") : ""}</button> : column.label()}</th>;
    })}</tr></thead>
    <tbody>{models.map((model) => model.job ? <tr key={model.id} tabIndex={0} onKeyDown={(event) => { if (event.key === "Enter") window.location.hash = shelf({ job: model.job.key }); }}>
      <td><Thumb model={model} /></td>
      <td><a href={shelf({ job: model.job.key })}>{model.job.title}</a></td>
      <td className="h-num">{count(model.job.n)}</td>
      <td className="hidden lg:table-cell" /><td className="hidden lg:table-cell" /><td className="hidden lg:table-cell" />
      <td className="hidden lg:table-cell num">{day(model.job.at)}</td>
      <td />
    </tr> : <tr key={model.id} tabIndex={0} onKeyDown={(event) => { if (event.key === "Enter") window.location.hash = `#/modelo/${model.id}`; }} onDoubleClick={() => { window.location.hash = `#/modelo/${model.id}`; }} {...thing(model)}>
      <td><Thumb model={model} /></td>
      <td><span className="inline-flex max-w-full items-center gap-2"><a href={`#/modelo/${model.id}`}>{model.title || model.name}</a>{!where && <Copies model={model} />}</span></td>
      <td className="h-num">{dims(model)}</td>
      <td className="h-num hidden lg:table-cell">{model.volume_cm3 != null ? `${num(model.volume_cm3, 1)} cm³` : ""}</td>
      <td className="h-num hidden lg:table-cell">{num(model.triangles)}</td>
      <td className="hidden lg:table-cell">{where ? model.rel_path.split("/").slice(0, -1).join("/") : model.job_title || folder(model.collection)}</td>
      <td className="hidden lg:table-cell num">{day(model.file_modified_at)}</td>
      <td><span className="inline-flex gap-1"><FormatChip format={model.format} />{model.has_listing && <span className="h-ins hidden sm:inline-flex">{tr("Con ficha", "Listed")}</span>}<Warning model={model} /></span></td>
    </tr>)}</tbody>
  </table>;
}
