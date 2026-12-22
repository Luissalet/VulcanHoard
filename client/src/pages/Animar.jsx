import React, { Suspense, lazy, useEffect, useState } from "react";
import { PageHeader } from "../components/ui.jsx";
import { Thumb } from "../components/ModelCard.jsx";
import { api } from "../api.js";
import { FORMAT_LABEL } from "../format.js";
import { useApp } from "../App.jsx";
import AnimationPanel from "../components/AnimationPanel.jsx";
import { tr } from "../components/animationI18n.js";

const Viewer = lazy(() => import("../components/Viewer.jsx"));
const KEY = "vulcan.animar.path";

function remembered() {
  try { return localStorage.getItem(KEY) || ""; } catch (e) { return ""; }
}

/** Animated assets (rigged GLB/glTF): open a file, preview its clips, inspect against an animated profile and prepare a variant. */
export default function Animar() {
  const { act } = useApp();
  const [text, setText] = useState(remembered);
  const [path, setPath] = useState(remembered);
  const [preview, setPreview] = useState(null);
  const [scenes, setScenes] = useState(null);
  useEffect(() => { api.models({ format: "glb,gltf,fbx", sort: "-date", limit: 60 }).then((r) => setScenes(r.models)).catch(() => setScenes([])); }, []);
  const open = (value) => {
    const clean = value.trim().replace(/^"|"$/g, "");
    setText(clean); setPath(clean); setPreview(null);
    try { localStorage.setItem(KEY, clean); } catch (e) { /* private window: the path is simply not remembered */ }
  };
  const example = async () => {
    const r = await act(() => api.animExample(), tr("Ejemplo inventado escrito en la carpeta de datos.", "Example saved in the data folder."));
    if (r) open(r.path);
  };
  const glb = /\.(glb|fbx)$/i.test(path); // an FBX previews through its Blender conversion
  const shown = preview || (glb ? api.animSourceUrl(path) : null);
  const pseudo = { id: `anim:${path}:${preview || ""}`, format: "glb", sha256: "" };
  return (
    <div data-page-animar className="animar">
      <PageHeader title={tr("Animaciones", "Animations")}>
        <input className="field" style={{ flex: "1 1 320px" }} placeholder={tr("Ruta absoluta del GLB, glTF o FBX", "Absolute path to the GLB, glTF or FBX")} value={text} onChange={(e) => setText(e.target.value)}
               onKeyDown={(e) => e.key === "Enter" && open(text)} aria-label={tr("Ruta del archivo animado", "Animated file path")} data-anim-path />
        <button type="button" className="btn btn-primary" disabled={!text.trim()} onClick={() => open(text)} data-anim-open>{tr("Abrir", "Open")}</button>
        <button type="button" className="btn" onClick={example} data-anim-example>{tr("Usar un ejemplo inventado", "Use an example")}</button>
      </PageHeader>
      {scenes?.length > 0 && (
        <nav className="variantes-tira" aria-label={tr("Escenas de la biblioteca", "Scenes in the library")}>
          {scenes.map((m) => (
            <a key={m.id} href="#/animar" onClick={(e) => { e.preventDefault(); open(m.path); }} aria-current={m.path === path ? "true" : undefined} title={m.path}>
              <Thumb model={m} /><span className="min-w-0"><b>{m.name}</b><small>{FORMAT_LABEL[m.format] || m.format}</small></span>
            </a>
          ))}
        </nav>
      )}
      {path && (
        <div className="mt-3 grid gap-5 lg:grid-cols-[minmax(0,1fr)_384px]">
          <div className="min-w-0">
            {shown ? (
              <Suspense fallback={<div className="viewer"><div className="hud">{tr("Cargando visor", "Loading viewer")}</div></div>}>
                <Viewer model={pseudo} glbUrl={shown} onCloseGlb={() => setPreview(null)} glbNote={preview
                  ? tr("Variante preparada (GLB en metros, mostrado en mm)", "Prepared variant (GLB in metres, shown in mm)")
                  : tr("Archivo original (GLB en metros, mostrado en mm)", "Original file (GLB in metres, shown in mm)")} />
              </Suspense>
            ) : <p className="help">{tr("La vista previa lee archivos .glb y .fbx; un .gltf se puede inspeccionar y preparar, y la variante preparada (GLB) sí se ve aquí.",
              "Preview supports .glb and .fbx files. You can inspect and prepare a .gltf file, then preview its prepared GLB.")}</p>}
            {preview && <p className="help mt-1 text-[length:var(--hoard-f1)]" data-anim-showing-prepared>{tr("Viendo la variante preparada", "Viewing prepared variant")}, <button type="button" className="btn-link" onClick={() => setPreview(null)}>{tr("volver al original", "back to the original")}</button></p>}
          </div>
          <div className="min-w-0">
            <AnimationPanel key={path} path={path} onPreview={setPreview} />
          </div>
        </div>
      )}
    </div>
  );
}
