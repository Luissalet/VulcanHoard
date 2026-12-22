import React, { useEffect, useRef, useState } from "react";
import { api } from "../api.js";
import { useApp } from "../App.jsx";
import { gltfBadge } from "./GltfValidation.jsx";
import { tr } from "./animationI18n.js";

const STAGES = {
  queued: tr("En cola", "Queued"),
  guides: tr("Blender: cámaras, guías, desplegado UV y horneado", "Blender: cameras, guides, UV unwrapping and baking"),
  generating: tr("ComfyUI: pintando cada vista", "ComfyUI: painting every view"),
  projecting: tr("Proyectando las vistas sobre la malla", "Projecting the views on the mesh"),
  exporting: tr("Blender: texturizado y exportación a GLB", "Blender: texturing and GLB export"),
  validating: tr("Validando el glTF", "Validating the glTF"),
  done: "Terminado",
};
const FINAL = ["done", "failed", "cancelled"];
const WORKFLOW_LABEL = {
  controlnet: tr("ControlNet de profundidad", "Depth ControlNet"),
  kontext: tr("Flux Kontext sobre la vista de arcilla", "Flux Kontext over the clay view"),
  img2img: tr("img2img sobre la vista de arcilla", "img2img over the clay view"),
};
const PROBLEMS = {
  no_blender: tr("Blender no está instalado (o define VULCAN_BLENDER con la ruta de blender.exe).", "Blender is not installed (or set VULCAN_BLENDER to the path of blender.exe)."),
  comfy_down: tr("ComfyUI no está arrancado. Arráncalo desde el Hub (comfyui) y vuelve a intentarlo; «Comprobar cámaras» funciona sin él.", "ComfyUI is not running. Start it from the Hub (comfyui) and try again; \"Check the cameras\" works without it."),
  no_workflow: tr("ComfyUI está en marcha pero le faltan modelos para pintar las vistas (ControlNet de profundidad, Flux Kontext o un checkpoint de imagen).", "ComfyUI is running but lacks the models that paint the views (a depth ControlNet, Flux Kontext or an image checkpoint)."),
};

/** AI texturing by view projection: prompt, number of views, progress of the job and the textured result with the viewer. */
export default function TexturePanel({ model, onPreview }) {
  const { act } = useApp();
  const [status, setStatus] = useState(null);
  const [prompt, setPrompt] = useState("");
  const [style, setStyle] = useState("");
  const [views, setViews] = useState(6);
  const [textureSize, setTextureSize] = useState(1024);
  const [workflow, setWorkflow] = useState("auto");
  const [busy, setBusy] = useState(false);
  const [refusal, setRefusal] = useState(null);
  const [guides, setGuides] = useState(null);
  const [job, setJob] = useState(null);
  const timer = useRef(null);

  const watch = (id) => {
    clearTimeout(timer.current);
    api.textureJob(id).then((j) => {
      setJob(j);
      if (!FINAL.includes(j.status)) timer.current = setTimeout(() => watch(id), 2000);
      else api.textureStatus().then(setStatus).catch(() => {});
    }).catch(() => {});
  };
  useEffect(() => {
    setGuides(null); setRefusal(null); setJob(null);
    api.textureStatus().then(setStatus).catch(() => setStatus(null));
    api.textureJobs(model.id).then((r) => {
      const last = (r.jobs || [])[0];
      if (last) { setJob(last); if (!FINAL.includes(last.status)) watch(last.job_id); }
    }).catch(() => {});
    return () => clearTimeout(timer.current);
  }, [model.id]); // eslint-disable-line react-hooks/exhaustive-deps

  const send = async (mode, force = false) => {
    setBusy(true); setRefusal(null);
    const r = await act(() => api.texture(model.id, { mode, prompt: prompt.trim() || undefined, style: style.trim() || undefined, views: Number(views), texture_size: Number(textureSize), workflow, force }));
    setBusy(false);
    if (!r) return;
    if (r.ok === false) { setRefusal(r); return; }
    if (mode === "preview") { setGuides(r); return; }
    setJob(r);
    if (r.job_id && !FINAL.includes(r.status)) watch(r.job_id);
  };
  const cancel = async () => { const r = await act(() => api.textureCancel(job.job_id)); if (r) setJob(r); };

  const running = job && !FINAL.includes(job.status);
  const ready = status?.texture_ready;
  const problem = refusal ? (PROBLEMS[refusal.code] || refusal.error) : status && !status.preview_ready ? PROBLEMS.no_blender : status?.problem ? (PROBLEMS[status.problem.code] || status.problem.message) : null;
  const done = job?.status === "done" && !job.cached ? job : null;
  const progress = job?.progress?.total ? Math.round((100 * job.progress.done) / job.progress.total) : 0;
  return (
    <section className="panel-white" data-texture-panel>
      <h2 className="text-[length:var(--hoard-f2)] font-semibold">{tr("Texturizar con IA (proyección de vistas)", "Texture with AI (view projection)")}</h2>
      
      <div className="mt-2 flex flex-wrap gap-2 text-[length:var(--hoard-f1)]" data-texture-status>
        <span className={`chip ${status?.blender?.available ? "chip-ok" : "chip-warn"}`}>Blender {status ? (status.blender.available ? tr("listo", "ready") : tr("no encontrado", "not found")) : "…"}</span>
        <span className={`chip ${status?.comfy?.reachable ? "chip-ok" : "chip-warn"}`}>ComfyUI {status ? (status.comfy.reachable ? tr("en marcha", "running") : tr("apagado", "off")) : "…"}</span>
        {status?.workflow && <span className="chip chip-ok">{WORKFLOW_LABEL[status.workflow.kind] || status.workflow.kind}</span>}
      </div>
      {problem && <p className="help mt-2" style={{ color: "var(--danger-ink)" }} data-texture-problem>{problem}</p>}
      <label className="label mt-3" htmlFor="texture-prompt">{tr("Descripción de la textura", "Description of the texture")}</label>
      <textarea id="texture-prompt" className="field" rows={2} value={prompt} onChange={(e) => setPrompt(e.target.value)} placeholder={tr("Bronce envejecido con pátina verde y detalles dorados", "Aged bronze with a green patina and golden details")} data-texture-prompt />
      <div className="mt-3 flex flex-wrap items-center gap-3 text-[length:var(--hoard-f2)]">
        <label className="inline-flex items-center gap-2">{tr("Vistas", "Views")}
          <select className="field" style={{ width: "auto" }} value={views} onChange={(e) => setViews(e.target.value)} data-texture-views>
            {[4, 5, 6, 7, 8].map((n) => <option key={n} value={n}>{n}</option>)}
          </select>
        </label>
        <label className="inline-flex items-center gap-2">{tr("Textura", "Texture")}
          <select className="field" style={{ width: "auto" }} value={textureSize} onChange={(e) => setTextureSize(e.target.value)}>
            {[512, 1024, 2048].map((s) => <option key={s} value={s}>{s} px</option>)}
          </select>
        </label>
        <label className="inline-flex items-center gap-2">{tr("Pintado", "Painting")}
          <select className="field" style={{ width: "auto" }} value={workflow} onChange={(e) => setWorkflow(e.target.value)}>
            <option value="auto">{tr("Automático", "Automatic")}</option>
            <option value="controlnet">{tr("ControlNet de profundidad", "Depth ControlNet")}</option>
            <option value="kontext">Flux Kontext</option>
            <option value="img2img">img2img</option>
          </select>
        </label>
        <label className="inline-flex min-w-[10rem] flex-1 items-center gap-2">{tr("Estilo", "Style")}
          <input className="field" value={style} onChange={(e) => setStyle(e.target.value)} placeholder={tr("opcional: pintado a mano, pixel art", "optional: hand painted, pixel art")} />
        </label>
      </div>
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <button type="button" className="btn btn-sm btn-primary" disabled={busy || running || prompt.trim().length < 3 || (status && !ready)} onClick={() => send("texture")} data-texture-start>{tr("Texturizar con IA", "Texture with AI")}</button>
        <button type="button" className="btn btn-sm" disabled={busy || running || (status && !status.preview_ready)} onClick={() => send("preview")} data-texture-preview>{tr("Comprobar cámaras", "Check the cameras")}</button>
        {running && <button type="button" className="btn btn-sm" onClick={cancel} data-texture-cancel>{tr("Cancelar", "Cancel")}</button>}
        {busy && <span className="help">{tr("Blender está preparando las guías", "Blender is preparing the guides")}</span>}
      </div>
      {guides && (
        <div className="mt-3" data-texture-guides>
          <p className="help text-[length:var(--hoard-f1)]">{guides.cameras.length}{tr(" cámaras, ", " cameras, ")}{guides.cached ? tr("en caché", "from the cache") : `${guides.seconds} s`}{tr(", cada fila: vista de arcilla, profundidad y normales ·", ". In each row: clay view, depth and normals.")}{" "}
            <a className="btn-link" href={guides.sheet_url} target="_blank" rel="noreferrer">{tr("abrir hoja", "open the sheet")}</a></p>
          <img className="mt-2 w-full rounded-[var(--hoard-r2)] border" style={{ borderColor: "var(--line)" }} src={guides.sheet_url} alt={tr("Pasadas guía de las cámaras", "Guide passes of the cameras")} loading="lazy" />
        </div>
      )}
      {job && (
        <div className="mt-3" data-texture-job data-texture-status-value={job.status}>
          {running && (
            <>
              <p className="text-[length:var(--hoard-f2)]">{STAGES[job.stage] || job.stage}{job.stage === "generating" ? ` (${job.progress.done}/${job.progress.total})` : ""}</p>
              <div className="mt-1 h-2 w-full overflow-hidden rounded" style={{ background: "var(--line)" }} role="progressbar" aria-valuenow={progress} aria-valuemin={0} aria-valuemax={100}>
                <div className="h-full" style={{ width: `${job.stage === "generating" ? progress : 100}%`, background: "var(--accent, #4a9e6d)", opacity: job.stage === "generating" ? 1 : 0.45 }} />
              </div>
            </>
          )}
          {job.status === "failed" && <p className="help" style={{ color: "var(--danger-ink)" }} data-texture-error>{PROBLEMS[job.error_code] || job.error}</p>}
          {job.status === "cancelled" && <p className="help">{tr("Cancelado.", "Cancelled.")}</p>}
          {job.cached && (
            <div data-texture-cached>
              <p className="help">{tr("Esta textura ya existe como variante de este modelo.", "This texture already exists as a variant of this model.")}</p>
              <div className="mt-2 flex flex-wrap gap-2">
                {job.variant?.id && <a className="btn btn-sm btn-primary" href={`#/modelo/${job.variant.id}`}>{tr("Abrir variante", "Open the variant")}</a>}
                <button type="button" className="btn btn-sm" disabled={busy} onClick={() => send("texture", true)}>{tr("Volver a pintar", "Paint again")}</button>
              </div>
            </div>
          )}
          {done && (
            <div data-texture-result>
              <div className="flex flex-wrap items-center gap-2">
                {done.result?.gltf_validation && <span className={`chip ${gltfBadge(done.result.gltf_validation).cls}`}>{gltfBadge(done.result.gltf_validation).text}</span>}
                <span className="help text-[length:var(--hoard-f1)]">{done.result?.views?.length}{tr(" vistas, ", " views, ")}{Math.round((done.result?.coverage || 0) * 100)}{tr(" % de la superficie vista, ", " % of the surface seen, ")}{WORKFLOW_LABEL[done.result?.workflow] || done.result?.workflow}</span>
              </div>
              <div className="mt-2 flex flex-wrap items-center gap-2">
                {onPreview && done.files?.["final.glb"] && <button type="button" className="btn btn-sm btn-primary" onClick={() => { onPreview(done.files["final.glb"] + `?v=${done.updated_at}`); window.scrollTo({ top: 0, behavior: "smooth" }); }} data-texture-view>{tr("Ver en el visor", "See in the viewer")}</button>}
                {done.files?.["final.glb"] && <a className="btn btn-sm" href={done.files["final.glb"]} download={`${model.name}-textura.glb`}>{tr("Descargar GLB", "Download GLB")}</a>}
                {done.result?.variant?.id && <a className="btn btn-sm" href={`#/modelo/${done.result.variant.id}`}>{tr("Abrir variante", "Open the variant")}</a>}
                <button type="button" className="btn btn-sm" disabled={busy || running} onClick={() => send("texture", true)}>{tr("Volver a pintar", "Paint again")}</button>
              </div>
              <div className="mt-3 grid grid-cols-2 gap-2">
                {["texture.png", "preview-front.png", "preview-back.png"].filter((n) => done.files?.[n]).map((n) => (
                  <figure key={n} className="rounded-[var(--hoard-r2)] border p-1 text-center" style={{ borderColor: "var(--line)" }}>
                    <a href={done.files[n]} target="_blank" rel="noreferrer"><img src={done.files[n]} alt={n === "texture.png" ? tr("Textura final", "Final texture") : `Vista previa ${n.includes("front") ? "frontal" : "trasera"}`} className="mx-auto w-full" loading="lazy" /></a>
                    <figcaption className="help text-[length:var(--hoard-f1)]">{n === "texture.png" ? tr("Textura", "Texture") : n.includes("front") ? "Frontal" : "Trasera"}</figcaption>
                  </figure>
                ))}
              </div>
              {done.generated?.length > 0 && (
                <details className="mt-2"><summary className="help cursor-pointer">{tr("Vistas pintadas por ComfyUI (", "Views painted by ComfyUI (")}{done.generated.length})</summary>
                  <div className="mt-2 grid grid-cols-3 gap-2">{done.generated.map((g) => <img key={g.url} src={g.url} alt={`Vista ${g.name}`} className="w-full rounded border" style={{ borderColor: "var(--line)" }} loading="lazy" />)}</div>
                </details>
              )}
            </div>
          )}
          {job.log?.length > 0 && <details className="mt-2"><summary className="help cursor-pointer">{tr("Registro", "Log")}</summary><pre className="help mt-1 whitespace-pre-wrap text-[length:var(--hoard-f0)]">{job.log.join("\n")}</pre></details>}
        </div>
      )}
    </section>
  );
}
