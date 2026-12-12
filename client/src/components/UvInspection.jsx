import React, { useState } from "react";
import { api } from "../api.js";
import { tr } from "./animationI18n.js";

function title(group) {
  return group.material == null ? tr("Sin material", "No material") : [`Material ${group.material}`, group.name].filter(Boolean).join(" · ");
}

function Surface({ group, grid }) {
  const overlap = group.overlap_pct > 0;
  const missing = group.pieces.some(p => !p.has_uv);
  const outside = group.pieces.some(p => p.outside);
  const flat = group.pieces.some(p => p.degenerate);
  return (
    <div className="mt-3 space-y-3 text-[13px]" data-uv-material={group.material ?? "none"}>
      {group.preview_png && (
        <div className="flex flex-wrap items-center gap-4">
          <img width={128} height={128} className="rounded border" style={{borderColor:"var(--line)"}}
            alt={tr("Atlas UV del material", "Material UV atlas")} src={`data:image/png;base64,${group.preview_png}`} />
          <div className="min-w-0 flex-1 basis-44">
            <div className="flex items-center gap-2"><span className="size-3 rounded-sm bg-[#3d6e61]" />
              {tr("Ocupación", "Coverage")} <strong>{group.coverage_pct}%</strong>
            </div>
            <div className="flex items-center gap-2"><span className="size-3 rounded-sm bg-[#b4471f]" />
              {tr("Solape", "Overlap")} <strong>{group.overlap_pct}%</strong>
            </div>
            <p className="help mt-1 text-[12px]">{tr(
              `Estimación sobre todo el cuadro 0–1 con ${grid} × ${grid} muestras. Incluye el solape en la ocupación. Puede omitir zonas pequeñas.`,
              `Estimate over the full 0–1 tile using ${grid} × ${grid} samples. Coverage includes overlap. Small regions may be missed.`)}</p>
          </div>
        </div>
      )}
      <ul className="max-h-44 space-y-1 overflow-y-auto" style={{overflowWrap:"anywhere"}}>
        {group.pieces.map(p => (
          <li key={`${p.mesh}:${p.primitive}`}>
            <strong>{p.name || tr("Malla", "Mesh")} [{p.mesh}/{p.primitive}]</strong> · {p.triangles} {tr("triángulos", "triangles")}
            {!p.has_uv ? <span className="chip chip-warn ml-1">{tr("Sin UV", "Missing UV")}</span> :
              <> · {p.outside} {tr("fuera", "outside")} · {p.degenerate} {tr("sin área", "zero area")}</>}
          </li>
        ))}
      </ul>
      <div className="help space-y-1 pr-10 text-[12px] sm:pr-0">
        {overlap && <p>{tr("Revisa las zonas naranjas antes de pintar. Si no buscas simetría, separa las islas superpuestas.", "Check orange regions before painting. Separate overlapping islands unless mirroring is intentional.")}</p>}
        {outside && <p>{tr("Comprueba si la textura debe repetirse fuera del cuadro.", "Check whether tiling outside the unit tile is intentional.")}</p>}
        {flat && <p>{tr("Vuelve a desplegar las caras sin área para que reciban textura.", "Unwrap zero-area faces again so they receive texture.")}</p>}
        {missing && <p>{tr("Crea las UV que faltan. Esas piezas se excluyen del muestreo.", "Create the missing UVs. These pieces are excluded from sampling.")}</p>}
      </div>
    </div>
  );
}

function LayoutSheet({ layout, current }) {
  const [tile, setTile] = useState(0);
  const material = layout.materials[tile];
  return <div data-uv-layout className="mt-4 space-y-3 text-[13px]" aria-live="polite">
    <h3 className="font-semibold">{tr("Plantillas de la variante", "Variant templates")} #{layout.id}</h3>
    <p>{layout.resolution} × {layout.resolution} px · {layout.texels_per_m.toLocaleString()} px/m · {tr("Margen", "Padding")} {layout.padding_px} px</p>
    <select className="input w-full min-w-0" aria-label={tr("Plantilla de material", "Material template")}
      value={tile} onChange={(e) => setTile(Number(e.target.value))}>
      {layout.materials.map((group, i) => <option key={i} value={i}>{title(group)}</option>)}
    </select>
    <div className="flex flex-wrap gap-3">
      <img width={164} height={164} className="rounded bg-white" src={material.template_url}
        alt={tr("Guía de pintura", "Paint guide") + " · " + title(material)} />
      <div className="min-w-0 flex-1 basis-40 space-y-2">
        <p>{material.islands} {tr("islas", "islands")}</p>
        <p>{tr("Ocupación", "Coverage")} {material.coverage_pct}% · {tr("Solape", "Overlap")} {material.overlap_pct}%</p>
        <a className="btn btn-sm" href={material.template_url} download>{tr("Descargar PNG", "Download PNG")}</a>
      </div>
    </div>
    <div className="flex flex-wrap gap-2">
      <a className="btn btn-sm" href={layout.glb_url} download>{tr("Descargar GLB", "Download GLB")}</a>
      {current
        ? <a className="btn btn-sm" href={`#/modelo/${layout.source_id}`}>{tr("Abrir original", "Open original")}</a>
        : <a className="btn btn-sm" href={`#/modelo/${layout.id}`}>{tr("Abrir variante", "Open variant")}</a>}
    </div>
  </div>;
}

export default function UvInspection({ id }) {
  const [report, setReport] = useState(null);
  const [selected, setSelected] = useState(0);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [layout, setLayout] = useState(null);
  const [resolution, setResolution] = useState(1024);
  const [packing, setPacking] = useState(false);
  const sheet = layout || report?.layout;

  async function unfold() {
    setPacking(true);
    setError("");
    try {
      setLayout(await api.layoutUv(id, resolution));
    } catch (e) {
      setError(e.message);
    } finally {
      setPacking(false);
    }
  }

  async function inspect() {
    setBusy(true);
    setError("");
    setReport(null);
    setSelected(0);
    try {
      setReport(await api.inspectUv(id, tr("es", "en")));
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="panel-white mt-4" data-uv-inspection>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-[16px] font-semibold">{tr("Atlas UV por material", "UV atlas by material")}</h2>
        <button className="btn btn-sm" type="button" onClick={inspect} disabled={busy || packing}>
          {busy ? tr("Midiendo…", "Measuring…") : tr("Medir UV", "Measure UVs")}
        </button>
      </div>
      <p className="help mt-1 text-[12px]">{tr("GLB original · TEXCOORD_0 sin transformaciones · índices de malla y primitiva desde cero.", "Original GLB · untransformed TEXCOORD_0 · zero-based mesh and primitive indices.")}</p>
      {error && <p className="mt-2 text-[13px]" role="alert">{error}</p>}
      {report && (
        <div aria-live="polite">
          <select className="input mt-3 w-full min-w-0" aria-label="Material UV" value={selected} onChange={(e) => setSelected(Number(e.target.value))}>
            {report.materials.map((group, i) => <option key={i} value={i}>
              {title(group)}{group.overlap_pct || group.pieces.some(p => !p.has_uv || p.outside || p.degenerate) ? tr(" · revisar", " · review") : ""}
            </option>)}
          </select>
          <Surface group={report.materials[selected]} grid={report.grid} />
        </div>
      )}
      <p className="help mt-3 text-[12px]">{tr(
        "Para piezas rígidas sin textura. Crea otro GLB con proyección plana por isla y la misma escala en todos los materiales. Solo cambia las UV de la variante.",
        "For rigid meshes without textures. Creates a separate GLB with planar islands at one scale across all materials. Only the variant gets new UVs.")}</p>
      <div className="mt-2 flex flex-wrap items-end gap-2">
        <label><span className="label">{tr("Lado de la plantilla", "Template size")}</span>
          <select className="input" value={resolution} disabled={packing} onChange={(e) => setResolution(Number(e.target.value))}>
            {[512, 1024, 2048, 4096].map(size => <option key={size} value={size}>{size} px</option>)}
          </select>
        </label>
        <button className="btn btn-sm" type="button" onClick={unfold} disabled={busy || packing}>
          {packing ? tr("Desplegando…", "Unwrapping…") : tr("Crear variante UV", "Create UV variant")}
        </button>
      </div>
      {sheet && <LayoutSheet key={sheet.id} layout={sheet} current={Number(id) === sheet.id} />}
    </section>
  );
}
