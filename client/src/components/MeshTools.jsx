import React, { useEffect, useRef, useState } from "react";
import { api } from "../api.js";
import { useApp } from "../App.jsx";
import { bytes, num } from "../format.js";
import { gltfBadge } from "./GltfValidation.jsx";
import { tr } from "./animationI18n.js";

const VIEW_SETS = {
  "iso,top,front,side": tr("Iso, planta, alzado y perfil", "Iso, top, front and side"),
  "front,back,side,left": "Cuatro lados",
  "top,bottom": tr("Arriba y abajo", "Top and bottom"),
};

/** Simplify (LOD): ratio slider with the expected triangle count, mode, borders, preview and a new linked variant. */
export function SimplifyPanel({ model, onCreated }) {
  const { act } = useApp();
  const [percent, setPercent] = useState(50);
  const [useError, setUseError] = useState(false);
  const [error, setError] = useState(0.05);
  const [mode, setMode] = useState("attribute");
  const [borders, setBorders] = useState(true);
  const [busy, setBusy] = useState("");
  const [result, setResult] = useState(null);
  const [variants, setVariants] = useState([]);
  const [engine, setEngine] = useState(null);
  const request = useRef(0);
  const loadVariants = () => api.variants(model.id).then((r) => setVariants(r.variants)).catch(() => setVariants([]));
  useEffect(() => {
    setResult(null);
    loadVariants();
    api.simplifyEngines().then(setEngine).catch(() => setEngine(null));
  }, [model.id]); // eslint-disable-line react-hooks/exhaustive-deps
  const expected = Math.max(4, Math.round((model.triangles || 0) * percent / 100));
  const body = (save, force = false) => ({ ratio: percent / 100, target_error: useError ? Number(error) : null, mode, keep_borders: borders, save,
    preview: !save, allow_over_target: force });
  const run = async (save, force = false) => {
    const id = ++request.current;
    setBusy(save ? tr("Creando variante", "Creating the variant") : tr("Calculando vista previa", "Working out the preview"));
    const r = await act(() => api.simplify(model.id, body(save, force)));
    if (id !== request.current) return;
    setBusy("");
    if (r) {
      setResult(r);
      if (r.saved) { loadVariants(); onCreated?.(r); }
    }
  };
  const after = result?.saved ? api.thumbUrl({ id: result.id, has_thumb: true, sha256: String(result.seconds) }) : result?.preview_png;
  return (
    <section className="panel-white mt-4" data-simplify-panel>
      <h2 className="text-[length:var(--hoard-f2)] font-semibold">Simplificar (LOD)</h2>
      <div className="mt-3 grid gap-3">
        <div>
          <label className="label" htmlFor="lod-ratio">{tr("Triángulos que se conservan: ", "Triangles kept: ")}{percent} %, {num(model.triangles)} → ~{num(expected)}</label>
          <input id="lod-ratio" type="range" className="h-des" min="1" max="100" step="1" value={percent} onChange={(e) => setPercent(Number(e.target.value))} className="w-full" />
        </div>
        <div className="flex flex-wrap items-center gap-4 text-[length:var(--hoard-f2)]">
          <label className="inline-flex items-center gap-2">{tr("Modo", "Mode")}
            <select className="field" style={{ width: "auto" }} value={mode} onChange={(e) => setMode(e.target.value)}>
              <option value="attribute">{tr("Calidad (conserva la forma)", "Quality (keeps the shape)")}</option>
              <option value="sloppy">Rápido y tosco (sloppy)</option>
            </select>
          </label>
          <label className="inline-flex items-center gap-2"><input type="checkbox" className="h-cas" checked={borders} onChange={(e) => setBorders(e.target.checked)} />{tr("Mantener bordes", "Keep the edges")}</label>
          <label className="inline-flex items-center gap-2" title={tr("Máximo de la desviación superficial medida (Hausdorff a dos lados sobre muestras), el mismo «Error medido máx.» que se muestra al terminar. Se mide y se ajusta el motor hasta cumplirlo; si no se puede, no se guarda.", "Maximum of the measured surface deviation (two-sided Hausdorff over samples), the same maximum error shown at the end. The engine is measured and adjusted until it is met; if it cannot be, nothing is saved.")}>
            <input type="checkbox" className="h-cas" checked={useError} onChange={(e) => setUseError(e.target.checked)} />{tr("Desviación máxima de la superficie", "Maximum deviation of the surface")}
            <input type="number" className="field" style={{ width: 90 }} min="0" step="0.01" value={error} disabled={!useError} onChange={(e) => setError(e.target.value)} aria-label={tr("Desviación máxima en mm", "Maximum deviation in mm")} /> mm
          </label>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button type="button" className="btn btn-sm" disabled={!!busy} onClick={() => run(false)}>{tr("Vista previa", "Preview")}</button>
          <button type="button" className="btn btn-sm btn-primary" disabled={!!busy} onClick={() => run(true)}>{tr("Crear variante", "Create a variant")}</button>
          {busy && <span className="help">{busy}</span>}
        </div>
        {result && (
          <div data-simplify-result>
            <div className="grid grid-cols-2 gap-2">
              <figure className="rounded-[var(--hoard-r2)] border p-1 text-center" style={{ borderColor: "var(--line)" }}>
                {model.has_thumb ? <img src={api.thumbUrl(model)} alt={tr("Antes", "Before")} className="mx-auto max-h-48" /> : <div className="help">{tr("sin miniatura", "no thumbnail")}</div>}
                <figcaption className="help text-[length:var(--hoard-f1)]">{tr("Antes, ", "Before, ")}{num(result.triangles_before)}{tr(" triángulos", " triangles")}</figcaption>
              </figure>
              <figure className="rounded-[var(--hoard-r2)] border p-1 text-center" style={{ borderColor: "var(--line)" }}>
                {after && <img src={after} alt={tr("Después", "After")} className="mx-auto max-h-48" />}
                <figcaption className="help text-[length:var(--hoard-f1)]">{tr("Después, ", "After, ")}{num(result.triangles_after)}{tr(" triángulos (", " triangles (")}{num(result.ratio_achieved * 100, 1)} %)</figcaption>
              </figure>
            </div>
            <p className="help mt-2 text-[length:var(--hoard-f1)]">
              {result.saved ? "Variante guardada, " : ""}{tr("Desviación medida de la superficie: máx. (Hausdorff) ", "Measured deviation of the surface: max. (Hausdorff) ")}{result.error.hausdorff_mm}{tr(" mm, media ", " mm, mean ")}{result.error.mean_mm} mm, p95 {result.error.p95_mm} mm, {result.engine}
              {result.watertight_before && !result.watertight_after ? tr(", aviso: la variante ya no es estanca", ", warning: the variant is no longer watertight") : ""}, {result.seconds} s
              {result.saved && <>, <a className="btn-link" href={`#/modelo/${result.id}`}>{tr("abrir variante", "open the variant")}</a></>}
            </p>
            {result.target_error_mm ? (
              <p className="help mt-1 text-[length:var(--hoard-f1)]" data-simplify-target={result.target_met ? "met" : "unmet"} style={result.target_met ? undefined : { color: "var(--danger-ink)" }}>
                {result.target_met
                  ? tr(`Cumple la desviación máxima de ${result.target_error_mm} mm (medida ${result.error.hausdorff_mm} mm, ${result.target_attempts.length} intento${result.target_attempts.length === 1 ? "" : "s"}).`, `Within the maximum deviation of ${result.target_error_mm} mm (measured ${result.error.hausdorff_mm} mm, tries: ${result.target_attempts.length}).`)
                  : tr(`No cumple la desviación máxima de ${result.target_error_mm} mm: lo más cercano mide ${result.error.hausdorff_mm} mm tras ${result.target_attempts.length} intentos.`, `Not within the maximum deviation of ${result.target_error_mm} mm: the closest measures ${result.error.hausdorff_mm} mm after ${result.target_attempts.length} tries.`)}
                {!result.target_met && !result.saved && result.borders_kept !== false && (
                  <> <button type="button" className="btn btn-sm" disabled={!!busy} onClick={() => run(true, true)} data-simplify-force>Guardar igualmente (marcada)</button></>
                )}
              </p>
            ) : null}
            {result.keep_borders && result.borders && (
              <p className="help mt-1 text-[length:var(--hoard-f1)]" data-simplify-borders={result.borders_kept ? "kept" : "moved"} style={result.borders_kept ? undefined : { color: "var(--danger-ink)" }}>
                {result.borders_kept
                  ? (result.borders.border_vertices ? tr(`Bordes abiertos comprobados: ${result.borders.kept_vertices}/${result.borders.border_vertices} vértices y ${result.borders.kept_edges}/${result.borders.border_edges} aristas en su sitio.`, `Open edges checked: ${result.borders.kept_vertices}/${result.borders.border_vertices} vertices and ${result.borders.kept_edges}/${result.borders.border_edges} edges in place.`) : tr("Malla cerrada: no tiene bordes abiertos.", "Closed mesh: it has no open edges."))
                  : tr(`Los bordes se movieron (${result.borders.kept_vertices}/${result.borders.border_vertices} vértices); no se guarda. Desmarca «Mantener bordes» si no importa.`, `The edges moved (${result.borders.kept_vertices}/${result.borders.border_vertices} vertices); nothing is saved. Clear "Keep the edges" if that is fine.`)}
              </p>
            )}
            {result.saved === false && result.note && !result.target_error_mm && result.borders_kept !== false && <p className="help mt-1 text-[length:var(--hoard-f1)]">{result.note}</p>}
            {result.variant_key && <p className="help mt-1 text-[length:var(--hoard-f0)]">{tr("Receta ", "Recipe ")}{result.variant_key}, {result.engine}{tr(", fuente ", ", source ")}{String(result.recipe?.source_sha256 || "").slice(0, 8)}</p>}
          </div>
        )}
        {variants.length > 0 && (
          <div>
            <div className="help text-[length:var(--hoard-f0)]">{tr("Variantes (", "Variants (")}{variants.length})</div>
            <div className="mt-1 rounded-[var(--hoard-r2)] border" style={{ borderColor: "var(--line)" }}>
              {variants.map((v) => (
                <a key={v.id} className="row row-link" href={`#/modelo/${v.id}`}>
                  <div className="min-w-0 flex-1 truncate text-[length:var(--hoard-f2)] font-semibold">{v.name}</div>
                  <span className="help num text-[length:var(--hoard-f1)]">{num(v.triangles)} tri, {bytes(v.size_bytes)}</span>
                </a>
              ))}
            </div>
          </div>
        )}
      </div>
    </section>
  );
}

/** Views sheet (the same render the assistant gets from model_look) and the scene summary with warnings. */
export function LookPanel({ model }) {
  const [views, setViews] = useState("iso,top,front,side");
  const [shown, setShown] = useState(false);
  const [scene, setScene] = useState(null);
  useEffect(() => {
    setShown(false);
    api.scene(model.id).then(setScene).catch(() => setScene(null));
  }, [model.id]);
  return (
    <section className="panel-white" data-look-panel>
      <h2 className="text-[length:var(--hoard-f2)] font-semibold">{tr("Vistas y comprobación", "Views and check")}</h2>
      {scene?.warnings?.length > 0 ? (
        <ul className="mt-2 list-disc pl-5 text-[length:var(--hoard-f1)]" style={{ color: "var(--warn-ink, var(--danger-ink))" }}>{scene.warnings.map((w) => <li key={w}>{w}</li>)}</ul>
      ) : scene && <p className="help mt-1">{tr("Sin avisos: malla ", "No warnings: mesh ")}{scene.watertight ? "estanca" : "abierta"}, {scene.bodies}{tr(" cuerpo", " body")}{scene.bodies === 1 ? "" : "s"}.</p>}
      {scene?.source_model_id && <p className="help mt-1">{tr("Variante de ", "Variant of ")}<a className="btn-link" href={`#/modelo/${scene.source_model_id}`}>#{scene.source_model_id}</a>.</p>}
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <select className="field" style={{ width: "auto" }} aria-label={tr("Vistas", "Views")} value={views} onChange={(e) => setViews(e.target.value)}>
          {Object.entries(VIEW_SETS).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
        </select>
        <button type="button" className="btn btn-sm" onClick={() => setShown(true)}>{tr("Ver vistas", "See the views")}</button>
      </div>
      {shown && <img className="mt-3 w-full rounded-[var(--hoard-r2)] border" style={{ borderColor: "var(--line)" }} alt={`Vistas ${views}`} src={api.lookUrl(model.id, views, 320, model.sha256?.slice(0, 8))} />}
    </section>
  );
}

const PHOTO_VIEWS = [["hero", "3/4"], ["iso", "Iso"], ["front", "Frontal"], ["side", "Lateral"], ["back", "Trasera"], ["left", "Izquierda"], ["top", "Planta"]];
const PHOTO_ENGINES = { workbench: tr("Workbench (rápido, estudio)", "Workbench (fast, studio)"), eevee: tr("EEVEE (luces en tiempo real)", "EEVEE (real-time lights)"), cycles: tr("Cycles en CPU (lento, el mejor)", "Cycles on the CPU (slow, the best)") };

/** Listing photos rendered by Blender in the background: angles, engine, filament and background colour, transparent PNG. */
export function PhotosPanel({ model }) {
  const { act } = useApp();
  const [status, setStatus] = useState(null);
  const [views, setViews] = useState(["hero", "front", "side", "top"]);
  const [engine, setEngine] = useState("workbench");
  const [color, setColor] = useState("#d6cdc0");
  const [background, setBackground] = useState("#f4f3ee");
  const [transparent, setTransparent] = useState(false);
  const [size, setSize] = useState(1024);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState(null);
  const [sets, setSets] = useState([]);
  const loadSets = () => api.photoSets(model.id).then((r) => setSets(r.sets || [])).catch(() => setSets([]));
  useEffect(() => {
    setResult(null);
    api.blender().then(setStatus).catch(() => setStatus(null));
    loadSets();
  }, [model.id]); // eslint-disable-line react-hooks/exhaustive-deps
  const toggle = (view) => setViews((list) => (list.includes(view) ? list.filter((v) => v !== view) : [...list, view]));
  const render = async (force = false) => {
    setBusy(true);
    const r = await act(() => api.renderPhotos(model.id, { views, engine, color, background, transparent, size: Number(size), force }), "Fotos listas.");
    setBusy(false);
    if (r) { setResult(r); loadSets(); }
  };
  const shown = result?.photos || sets[0]?.photos || [];
  return (
    <section className="panel-white" data-photos-panel>
      <h2 className="text-[length:var(--hoard-f2)] font-semibold">Fotos para la ficha (Blender)</h2>
      
      {status && !status.available && <p className="help mt-1">{tr("Blender no está instalado. Indica su ruta con VULCAN_BLENDER.", "Blender is not installed. Set its path with VULCAN_BLENDER.")}</p>}
      <div className="mt-3 flex flex-wrap gap-3 text-[length:var(--hoard-f2)]" role="group" aria-label={tr("Ángulos", "Angles")}>
        {PHOTO_VIEWS.map(([key, label]) => (
          <label key={key} className="inline-flex items-center gap-1"><input type="checkbox" className="h-cas" checked={views.includes(key)} onChange={() => toggle(key)} />{label}</label>
        ))}
      </div>
      <div className="mt-3 flex flex-wrap items-center gap-3 text-[length:var(--hoard-f2)]">
        <label className="inline-flex items-center gap-2">{tr("Motor", "Engine")}
          <select className="field" style={{ width: "auto" }} value={engine} onChange={(e) => setEngine(e.target.value)} data-photos-engine>
            {Object.entries(PHOTO_ENGINES).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
          </select>
        </label>
        <label className="inline-flex items-center gap-2">{tr("Filamento", "Filament")}<input type="color" value={color} onChange={(e) => setColor(e.target.value)} aria-label={tr("Color del filamento", "Filament colour")} /></label>
        <label className="inline-flex items-center gap-2">{tr("Fondo", "Background")}<input type="color" value={background} disabled={transparent} onChange={(e) => setBackground(e.target.value)} aria-label={tr("Color del fondo", "Background colour")} /></label>
        <label className="inline-flex items-center gap-2"><input type="checkbox" className="h-cas" checked={transparent} onChange={(e) => setTransparent(e.target.checked)} />{tr("PNG transparente", "Transparent PNG")}</label>
        <label className="inline-flex items-center gap-2">{tr("Tamaño", "Size")}
          <select className="field" style={{ width: "auto" }} value={size} onChange={(e) => setSize(e.target.value)}>
            {[512, 1024, 1600, 2048].map((s) => <option key={s} value={s}>{s} px</option>)}
          </select>
        </label>
      </div>
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <button type="button" className="btn btn-sm btn-primary" disabled={busy || !views.length || (status && !status.available)} onClick={() => render(false)} data-photos-render>{tr("Renderizar fotos", "Render photos")}</button>
        <button type="button" className="btn btn-sm" disabled={busy || !views.length || (status && !status.available)} onClick={() => render(true)}>{tr("Volver a renderizar", "Render again")}</button>
        {busy && <span className="help">{tr("Blender está renderizando", "Blender is rendering")}</span>}
      </div>
      {result && (
        <p className="help mt-2 text-[length:var(--hoard-f1)]" data-photos-result>
          {result.rendered.length ? tr(`Renderizadas ${result.rendered.length}`, `Rendered ${result.rendered.length}`) : tr("Todas en caché", "All from the cache")}{result.cached.length && result.rendered.length ? tr(`, ${result.cached.length} en caché`, `, ${result.cached.length} from the cache`) : ""}, {result.engine}
          {result.blender?.version ? `, Blender ${result.blender.version}` : ""}, {result.seconds} s, <a className="btn-link" href={result.sheet_url} target="_blank" rel="noreferrer">{tr("hoja de contacto", "contact sheet")}</a>
        </p>
      )}
      {shown.length > 0 && (
        <div className="mt-3 grid grid-cols-2 gap-2" data-photos-grid>
          {shown.map((p) => (
            <figure key={p.url} className="rounded-[var(--hoard-r2)] border p-1 text-center" style={{ borderColor: "var(--line)" }}>
              <a href={p.url} target="_blank" rel="noreferrer" download={`${model.name}-${p.view}.png`}><img src={p.url} alt={`Foto ${p.label}`} className="mx-auto w-full" loading="lazy" /></a>
              <figcaption className="help text-[length:var(--hoard-f1)]">{p.label}, {bytes(p.bytes)}</figcaption>
            </figure>
          ))}
        </div>
      )}
      {sets.length > 1 && <p className="help mt-2 text-[length:var(--hoard-f0)]">{sets.length}{tr(" juegos de fotos guardados para este modelo (el más reciente arriba).", " sets of photos saved for this model (the latest on top).")}</p>}
    </section>
  );
}

/** GLB for the web, compressed with meshopt (gltfpack); the viewer can show it to check the result. */
export function WebGlbPanel({ model, onPreview }) {
  const { act } = useApp();
  const [result, setResult] = useState(null);
  useEffect(() => setResult(null), [model.id]);
  const build = async () => {
    const r = await act(() => api.webGlb(model.id), tr("GLB para la web listo.", "The web GLB is ready."));
    if (r) setResult(r);
  };
  return (
    <section className="panel-white" data-webglb-panel>
      <h2 className="text-[length:var(--hoard-f2)] font-semibold">{tr("GLB comprimido para la web", "Compressed GLB for the web")}</h2>
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <button type="button" className="btn btn-sm" onClick={build}>{tr("Exportar GLB web", "Export a web GLB")}</button>
        {result && <a className="btn btn-sm" href={api.webGlbUrl(model.id)} download>{tr("Descargar (", "Download (")}{bytes(result.bytes)})</a>}
        {result && onPreview && <button type="button" className="btn btn-sm" onClick={() => onPreview(api.webGlbUrl(model.id) + `?v=${result.semantics || ""}-${result.bytes}`)}>{tr("Ver en el visor", "See in the viewer")}</button>}
      </div>
      {result && <p className="help mt-2 text-[length:var(--hoard-f1)]">{result.compressed ? tr("Comprimido con ", "Compressed with ") + result.tool : tr("Sin comprimir: ", "Not compressed: ") + (result.note || "")}, original {bytes(result.original_bytes)} → {bytes(result.bytes)}</p>}
      {result?.gltf_validation && (
        <p className="help mt-1 text-[length:var(--hoard-f1)]" data-webglb-validation={result.gltf_validation.state}>
          {tr("Validador Khronos: ", "Khronos validator: ")}<span className={`chip ${gltfBadge(result.gltf_validation).cls}`}>{gltfBadge(result.gltf_validation).text}</span>
          {result.gltf_validation.state === "errors" ? tr(", el GLB se ha guardado igualmente; revisa el informe en «Validación glTF».", ", the GLB was saved anyway; see the report in \"glTF validation\".") : ""}
        </p>
      )}
      {result?.units && (
        <p className="help mt-1 text-[length:var(--hoard-f1)]" data-webglb-units={result.units}>
          En metros, como pide glTF: {(result.extent_m || []).join(" × ")} m ({(result.extent_mm || []).join(" × ")} mm × 0,001)
          {result.compressed ? tr(`, cuantización ±${result.quantization_tolerance_m} m`, `, quantisation ±${result.quantization_tolerance_m} m`) : ""}.
        </p>
      )}
    </section>
  );
}
