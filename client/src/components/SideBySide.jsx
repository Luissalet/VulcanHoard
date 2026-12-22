import React, { useEffect, useRef, useState } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { dispose, load, prepare, WEB_GLB_TO_MM } from "./Viewer.jsx";
import { tr } from "./animationI18n.js";

const SCENES = ["glb", "gltf", "fbx"];

async function fetchModel(variant, colours) {
  const scene = SCENES.includes(variant.format);
  const version = encodeURIComponent(variant.sha256 || "");
  const object = await load(scene ? "glb" : variant.format, scene ? `/api/models/${variant.id}/glb?v=${version}` : `/api/models/${variant.id}/file?v=${version}`);
  prepare(object, colours && (scene || variant.format === "3mf"));
  const holder = new THREE.Group();
  if (scene) {
    object.scale.setScalar(WEB_GLB_TO_MM);
    object.rotation.x = Math.PI / 2;
  }
  holder.add(object);
  holder.updateMatrixWorld(true);
  const box = new THREE.Box3().setFromObject(holder);
  const centre = box.getCenter(new THREE.Vector3());
  holder.position.set(-centre.x, -centre.y, -box.min.z); // both stand on the same plate, centred
  return { holder, size: box.getSize(new THREE.Vector3()) };
}

/** Two variants with one camera: turning or zooming one moves the other. One canvas, two halves (stacked on a phone). */
export default function SideBySide({ a, b }) {
  const host = useRef(null), controller = useRef(null);
  const [phase, setPhase] = useState(tr("Cargando variantes", "Loading variants"));
  const [colours, setColours] = useState(true), [sameScale, setSameScale] = useState(true);
  const scaleRef = useRef(true);
  useEffect(() => { scaleRef.current = sameScale; controller.current?.fit(); }, [sameScale]);

  useEffect(() => {
    const container = host.current;
    let renderer;
    try { renderer = new THREE.WebGLRenderer({ antialias: true }); }
    catch { setPhase(tr("El visor necesita WebGL. Las medidas siguen debajo.", "The viewer needs WebGL. The measures are below.")); return undefined; }
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.setScissorTest(true);
    renderer.domElement.setAttribute("aria-label", tr("Dos variantes con la misma cámara. Arrastra para girar las dos.", "Two variants with one camera. Drag to turn both."));
    container.appendChild(renderer.domElement);
    const camera = new THREE.PerspectiveCamera(36, 1, 0.1, 100000);
    camera.up.set(0, 0, 1);
    const controls = new OrbitControls(camera, renderer.domElement);
    controls.enableDamping = true;
    const sides = [a, b].map(() => {
      const scene = new THREE.Scene();
      scene.background = new THREE.Color(getComputedStyle(document.documentElement).getPropertyValue('--hoard-pozo').trim() || '#191918');
      scene.add(new THREE.HemisphereLight(0xffffff, 0x8a7f74, 1.6));
      const key = new THREE.DirectionalLight(0xffffff, 1.8);
      key.position.set(-1, -1.5, 2.5);
      scene.add(key);
      return { scene, holder: null, size: null };
    });
    let disposed = false, frame = 0, dirty = true;
    controls.addEventListener("change", () => { dirty = true; });
    const halves = () => {
      const width = container.clientWidth || 600, height = container.clientHeight || 360;
      const stacked = width < 560;
      return stacked ? { width, height, w: width, h: height / 2, at: [[0, height / 2], [0, 0]] } : { width, height, w: width / 2, h: height, at: [[0, 0], [width / 2, 0]] };
    };
    const resize = () => {
      const area = halves();
      renderer.setSize(area.width, area.height, false);
      camera.aspect = area.w / area.h;
      camera.updateProjectionMatrix();
      dirty = true;
    };
    const fit = () => {
      const loaded = sides.filter((side) => side.size);
      if (!loaded.length) return;
      const largest = Math.max(...loaded.map((side) => side.size.length() / 2), 1e-3);
      for (const side of loaded) side.holder.parent.scale.setScalar(scaleRef.current ? 1 : largest / Math.max(side.size.length() / 2, 1e-3));
      const tall = Math.max(...loaded.map((side) => side.size.z * side.holder.parent.scale.z));
      const distance = (largest / Math.sin((camera.fov * Math.PI) / 360)) * Math.max(1, 1 / camera.aspect) * 1.1;
      camera.near = distance / 1000;
      camera.far = distance * 100;
      camera.updateProjectionMatrix();
      controls.target.set(0, 0, tall / 2);
      camera.position.set(distance * 0.55, -distance * 0.68, tall / 2 + distance * 0.42);
      controls.update();
      dirty = true;
    };
    controller.current = { fit };
    const observer = new ResizeObserver(resize);
    observer.observe(container);
    resize();
    const draw = () => {
      if (controls.update() || dirty) {
        const area = halves();
        sides.forEach((side, index) => {
          const [x, y] = area.at[index];
          renderer.setViewport(x, y, area.w, area.h);
          renderer.setScissor(x, y, area.w, area.h);
          renderer.render(side.scene, camera);
        });
        dirty = false;
      }
      frame = requestAnimationFrame(draw);
    };
    draw();
    setPhase(tr("Cargando variantes", "Loading variants"));
    Promise.all([a, b].map((variant) => fetchModel(variant, colours))).then((loaded) => {
      if (disposed) { loaded.forEach(({ holder }) => dispose(holder)); return; }
      loaded.forEach(({ holder, size }, index) => {
        const frameOf = new THREE.Group();
        frameOf.add(holder);
        const span = Math.max(size.x, size.y) * 1.5;
        const grid = new THREE.GridHelper(span, 10, 0x4a4a47, 0x363634);
        grid.rotation.x = Math.PI / 2;
        frameOf.add(grid);
        sides[index].scene.add(frameOf);
        Object.assign(sides[index], { holder, size });
      });
      fit();
      setPhase("");
    }).catch((error) => { if (!disposed) setPhase(tr("No se pudo cargar una de las variantes: ", "One of the variants could not be loaded: ") + error.message); });
    return () => {
      disposed = true;
      controller.current = null;
      cancelAnimationFrame(frame);
      observer.disconnect();
      controls.dispose();
      sides.forEach((side) => side.holder && dispose(side.scene));
      renderer.dispose();
      renderer.domElement.remove();
    };
  }, [a.id, a.sha256, b.id, b.sha256, colours]); // eslint-disable-line react-hooks/exhaustive-deps

  return <div>
    <div className="mb-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-[length:var(--hoard-f2)]">
      <label className="inline-flex items-center gap-1"><input type="checkbox" className="h-cas" checked={colours} onChange={(event) => setColours(event.target.checked)} />{tr("Con colores", "Show colours")}</label>
      <label className="inline-flex items-center gap-1"><input type="checkbox" className="h-cas" checked={sameScale} onChange={(event) => setSameScale(event.target.checked)} />{tr("A la misma escala", "Same scale")}</label>
      <button type="button" className="btn btn-sm sm:ml-auto" onClick={() => controller.current?.fit()}>{tr("Encajar", "Fit")}</button>
    </div>
    <div ref={host} className="side-by-side" data-side-by-side={phase ? "loading" : "ready"}>
      <span className="side-name" data-side="a">A, {a.label || a.name}</span>
      <span className="side-name" data-side="b">B, {b.label || b.name}</span>
      {phase && <p role="status" className="side-phase">{phase}</p>}
    </div>
  </div>;
}
