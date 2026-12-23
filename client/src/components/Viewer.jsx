import { tr } from "./animationI18n.js";
import React, { useEffect, useRef, useState } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { STLLoader } from "three/examples/jsm/loaders/STLLoader.js";
import { OBJLoader } from "three/examples/jsm/loaders/OBJLoader.js";
import { ThreeMFLoader } from "three/examples/jsm/loaders/3MFLoader.js";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { MeshoptDecoder } from "three/examples/jsm/libs/meshopt_decoder.module.js";

const MATERIAL = () => new THREE.MeshStandardMaterial({ color: 0xd6cdc0, metalness: 0.05, roughness: 0.65, side: THREE.DoubleSide });
export const DENSE_TRIANGLES = 300_000; // from here on the dense (virtual geometry) mode is offered when WebGPU exists
export const WEB_GLB_TO_MM = 1000; // web GLBs are written in metres (glTF units); shown at the library's millimetre scale
// Moving between variants of one piece keeps the point of view: direction, zoom and framing relative to the model's size.
let carriedView = null;
export const hasWebGPU = () => typeof navigator !== "undefined" && !!navigator.gpu;

export function load(format, url) {
  return new Promise((resolve, reject) => {
    const onError = (e) => reject(new Error(e?.message || "No se pudo leer el archivo."));
    if (format === "stl") new STLLoader().load(url, (geometry) => resolve(new THREE.Mesh(geometry, MATERIAL())), undefined, onError);
    else if (format === "obj") new OBJLoader().load(url, (group) => resolve(group), undefined, onError);
    else if (format === "3mf") new ThreeMFLoader().load(url, (group) => resolve(group), undefined, onError);
    else if (format === "glb") new GLTFLoader().setMeshoptDecoder(MeshoptDecoder).load(url, (gltf) => { gltf.scene.animations = gltf.animations || []; resolve(gltf.scene); }, undefined, onError);
    else reject(new Error(`Formato no compatible: ${format}`));
  });
}

export function prepare(object, keepMaterials = false) {
  object.traverse((node) => {
    if (node.isMesh) {
      if (!keepMaterials) node.material = MATERIAL();
      if (!node.geometry.attributes.normal) node.geometry.computeVertexNormals();
    }
  });
  return object;
}

export function dispose(object) {
  object.traverse((node) => {
    if (node.isMesh) {
      node.geometry?.dispose();
      node.material?.dispose();
    }
  });
}

async function makeRenderer(dense) {
  if (dense) {
    const { WebGPURenderer } = await import("three/webgpu");
    const renderer = new WebGPURenderer({ antialias: true });
    await renderer.init();
    if (!renderer.backend?.isWebGPUBackend) { // three falls back to WebGL2 when the GPU device cannot be created
      renderer.dispose();
      throw new Error(tr("el navegador no pudo crear el dispositivo WebGPU", "the browser could not create a WebGPU device"));
    }
    return renderer;
  }
  return new THREE.WebGLRenderer({ antialias: true, alpha: false });
}

/** three.js viewer: orbit controls, Z-up print orientation, auto-fit, grid at the build plate. `glbUrl` shows a (meshopt
 * compressed) GLB instead of the model file. Dense mode: WebGPU renderer + three-virtual-geometry (cluster LOD picked per
 * frame on the GPU), offered for very dense meshes when the browser has WebGPU; anything failing falls back to WebGL. */
export default function Viewer({ model, glbUrl = null, onCloseGlb, overlay = null, glbNote = null, roomView = false, roomLighting = null, pieceKey = null,
  change = null, changeMode = "change", onPick = null, spot = null, onBounds = null }) {
  const host = useRef(null);
  const live = useRef({ scene: null, radius: 1, marker: null });
  const [state, setState] = useState({ phase: "loading", error: null });
  const [dense, setDense] = useState(false);
  const [denseNote, setDenseNote] = useState("");
  const [shownSize, setShownSize] = useState(null); // world box of what is on screen, in mm
  const [sceneVersion, setSceneVersion] = useState(0);
  const [cutaway, setCutaway] = useState(true);
  const cutawayRef = useRef(true);
  useEffect(() => { cutawayRef.current = cutaway; }, [cutaway]);
  // Clip preview of animated GLBs: mixer on the loaded glTF scene, a clip selector and a time bar.
  const anim = useRef({ mixer: null, action: null, clips: [], playing: false, clock: new THREE.Clock(), lastUi: 0 });
  const [clips, setClips] = useState([]);
  const [clipIndex, setClipIndex] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [clipTime, setClipTime] = useState(0);
  const [marking, setMarking] = useState(false);
  const [mark, setMark] = useState(null);
  const [markUrl, setMarkUrl] = useState(null);
  const markingRef = useRef(false);
  const restoreCamera = useRef(null);
  const [cameraError, setCameraError] = useState(false);
  const pickRef = useRef(null);
  pickRef.current = onPick;
  const boundsRef = useRef(null);
  boundsRef.current = onBounds;
  const denseOffer = hasWebGPU() && (model?.triangles || 0) >= DENSE_TRIANGLES;
  useEffect(() => { setDense(false); setDenseNote(""); }, [model?.id]);

  useEffect(() => {
    if (!host.current || !model) return undefined;
    const container = host.current;
    const scene = new THREE.Scene();
    scene.background = new THREE.Color(0xfbf9f6);
    live.current = { scene, radius: 1, marker: null };
    let camera = new THREE.PerspectiveCamera(40, 4 / 3, 0.1, 100000);
    let orthographicSpan = null;
    camera.up.set(0, 0, 1);
    scene.add(new THREE.HemisphereLight(0xffffff, 0x8a7f74, roomView ? .8 : 1.1));
    const key = new THREE.DirectionalLight(0xffffff, 1.4);
    key.position.set(-1, -1.5, 2.5);
    scene.add(key);
    const fill = new THREE.DirectionalLight(0xffe9d6, 0.5);
    fill.position.set(2, 1, 0.5);
    scene.add(fill);

    let disposed = false;
    let renderer = null;
    let controls = null;
    let observer = null;
    let object = null;
    let grid = null;
    let vg = null;
    let pointerStart = null;
    let marker = null;
    let capture = null;
    const restMatrices = new WeakMap();
    let roomDirty = true;
    let lastCutaway = true;
    const resize = () => {
      if (!renderer) return;
      const width = container.clientWidth || 640;
      const height = container.clientHeight || 480;
      renderer.setSize(width, height, false);
      camera.aspect = width / height;
      if (camera.isOrthographicCamera) {
        const half = orthographicSpan * WEB_GLB_TO_MM / 2;
        camera.left = -half;
        camera.right = half;
        camera.top = half / camera.aspect;
        camera.bottom = -half / camera.aspect;
      }
      camera.updateProjectionMatrix();
      roomDirty = true;
    };

    const fit = (target) => {
      // Skinned meshes measure through their bones: world matrices must be current (the mm wrapper included) first.
      target.updateMatrixWorld(true);
      target.traverse((node) => { if (node.isSkinnedMesh) node.boundingBox = null; });
      const box = new THREE.Box3().setFromObject(target);
      if (box.isEmpty()) return;
      const size = box.getSize(new THREE.Vector3());
      const centre = box.getCenter(new THREE.Vector3());
      const radius = Math.max(size.length() / 2, 1e-3);
      live.current.radius = radius;
      const distance = radius / Math.sin((camera.fov * Math.PI) / 360) * 1.15;
      camera.near = distance / 100;
      camera.far = distance * 100;
      camera.position.set(centre.x + distance * (roomView ? 0.38 : 0.62), centre.y - distance * (roomView ? 0.42 : 0.62), centre.z + distance * (roomView ? 0.84 : 0.48));
      camera.updateProjectionMatrix();
      controls.target.copy(centre);
      if (pieceKey && carriedView?.piece === pieceKey) {
        controls.target.addScaledVector(carriedView.target, radius);
        camera.position.copy(controls.target).addScaledVector(carriedView.offset, radius);
      }
      controls.update();
      live.current.centre = centre.clone();
      boundsRef.current?.({ min: box.min.toArray(), max: box.max.toArray() });
      if (!disposed) setShownSize(size.toArray().map((v) => Math.round(v * 100) / 100));
      const span = Math.max(size.x, size.y) * 1.6;
      grid = new THREE.GridHelper(span, 10, 0xd9cfc7, 0xe9e2dc);
      grid.rotation.x = Math.PI / 2;
      grid.position.set(centre.x, centre.y, box.min.z);
      if (!roomView) scene.add(grid);

      if (roomView && roomLighting) {
        key.intensity = .65;
        fill.intensity = .3;
        const shadowSize = Math.max(size.x, size.y);
        const setupShadow = (light) => {
          light.castShadow = true;
          light.shadow.mapSize.set(2048, 2048);
          light.shadow.bias = -.0002;
          light.shadow.normalBias = 3;
          light.shadow.radius = 4;
          light.shadow.camera.near = 20;
          light.shadow.camera.far = shadowSize*4;
          light.shadow.camera.updateProjectionMatrix();
        };
        for (const window of roomLighting.windows || []) {
          const daylight = new THREE.DirectionalLight(0xf2f7ff, 2.2);
          const [x, y, z] = window.center.map((v) => v*1000);
          const [nx, ny] = window.outward;
          daylight.position.set(x+nx*2500, y+ny*2500, z+1500);
          daylight.target.position.set(x-nx*2200, y-ny*2200, 0);
          setupShadow(daylight);
          Object.assign(daylight.shadow.camera, { left: -shadowSize, right: shadowSize, top: shadowSize, bottom: -shadowSize });
          daylight.shadow.camera.updateProjectionMatrix();
          scene.add(daylight, daylight.target);
        }
        for (const position of roomLighting.lamps || []) {
          const lamp = new THREE.SpotLight(0xffdfb2, 2.2, shadowSize*3, Math.PI/2.5, .85, 0);
          lamp.position.set(...position.map((v) => v*1000));
          lamp.target.position.set(position[0]*1000, position[1]*1000, 0);
          setupShadow(lamp);
          scene.add(lamp, lamp.target);
        }
        object.traverse((node) => {
          if (!node.isMesh) return;
          node.castShadow = node.material?.name !== 'glass';
          node.receiveShadow = true;
        });
      }
    };

    const start = async () => {
      try {
        renderer = await makeRenderer(dense);
      } catch (error) {
        if (!disposed && dense) { setDenseNote(tr(`Modo denso no disponible (${error.message}). Se usa el visor normal.`, `Dense mode unavailable (${error.message}). Using the standard viewer.`)); setDense(false); }
        return;
      }
      if (disposed) { renderer.dispose(); return; }
      renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
      if (roomView) { renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.PCFSoftShadowMap; }
      container.appendChild(renderer.domElement);
      controls = new OrbitControls(camera, renderer.domElement);
      controls.enableDamping = true;
      restoreCamera.current = (view) => {
        const vector = (v) => Array.isArray(v) && v.length === 3 && v.every(Number.isFinite);
        const hasSpan = Number.isFinite(view.span) && view.span > 0;
        const hasFov = Number.isFinite(view.fov) && view.fov > 0 && view.fov < 180;
        if (!vector(view.position) || !vector(view.target) || !vector(view.up) || !view.up.some(Boolean) ||
            view.position.every((value, index) => value === view.target[index]) || !(hasSpan || hasFov)) throw new Error("camera");
        orthographicSpan = hasSpan ? view.span : null;
        camera = orthographicSpan
          ? new THREE.OrthographicCamera(-1, 1, 1, -1, 0.1, 100000)
          : new THREE.PerspectiveCamera(view.fov, 1, 0.1, 100000);
        controls.object = camera;
        camera.position.fromArray(view.position).multiplyScalar(WEB_GLB_TO_MM);
        camera.up.fromArray(view.up).normalize();
        controls.target.fromArray(view.target).multiplyScalar(WEB_GLB_TO_MM);
        controls.update();
        resize();
      };
      const canvas = renderer.domElement;
      canvas.addEventListener("pointerdown", (event) => {
        pointerStart = event.button === 0 ? [event.clientX, event.clientY] : null;
      });
      canvas.addEventListener("click", (event) => {
        // A tool is waiting for a place on the part: the point and the way out of the surface there.
        if (pickRef.current && object && pointerStart && Math.hypot(event.clientX - pointerStart[0], event.clientY - pointerStart[1]) <= 4) {
          const bounds = canvas.getBoundingClientRect(), ray = new THREE.Raycaster();
          ray.setFromCamera(new THREE.Vector2(2 * (event.clientX - bounds.left) / bounds.width - 1, 1 - 2 * (event.clientY - bounds.top) / bounds.height), camera);
          const shown = live.current.change ? live.current.change.children.filter((mesh) => mesh.visible && mesh.name !== "removed") : [object];
          const hit = ray.intersectObjects(shown, true).find((item) => item.face);
          if (hit) {
            const normal = hit.face.normal.clone().transformDirection(hit.object.matrixWorld);
            if (normal.dot(ray.ray.direction) > 0) normal.negate();
            pickRef.current({ at: hit.point.toArray().map((v) => Math.round(v * 100) / 100), direction: normal.toArray().map((v) => (Math.abs(v) < 1e-4 ? 0 : Math.round(v * 1e5) / 1e5)) });
          }
          return;
        }
        if (!markingRef.current || !object || !pointerStart ||
            Math.hypot(event.clientX - pointerStart[0], event.clientY - pointerStart[1]) > 4) return;
        const bounds = canvas.getBoundingClientRect();
        const uv = [(event.clientX - bounds.left) / bounds.width, (event.clientY - bounds.top) / bounds.height];
        const ray = new THREE.Raycaster();
        object.updateMatrixWorld(true);
        // Skinned meshes need bounds from the current pose, particularly once the limb moves outside its rest box.
        object.traverse((node) => {
          if (node.isSkinnedMesh) { node.boundingBox = null; node.boundingSphere = null; }
        });
        ray.setFromCamera(new THREE.Vector2(2 * uv[0] - 1, 1 - 2 * uv[1]), camera);
        const hit = ray.intersectObject(object, true).find((item) => item.object.visible && item.face);
        if (!hit) return;
        if (!marker) {
          marker = new THREE.Mesh(new THREE.SphereGeometry(live.current.radius * 0.004),
            new THREE.MeshBasicMaterial({ color: 0xf07022, depthTest: false }));
          marker.renderOrder = 20;
          scene.add(marker);
          live.current.marker = marker;
        }
        marker.visible = true;
        marker.position.copy(hit.point);
        const a = anim.current;
        const metres = (p) => p.toArray().map((x) => x / WEB_GLB_TO_MM);
        const bindPoint = new THREE.Vector3();
        const weights = hit.barycoord?.toArray();
        if (weights) {
          [hit.face.a, hit.face.b, hit.face.c].forEach((index, i) => {
            bindPoint.addScaledVector(new THREE.Vector3().fromBufferAttribute(hit.object.geometry.attributes.position, index), weights[i]);
          });
          bindPoint.applyMatrix4(restMatrices.get(hit.object));
        }
        const receipt = {
          source_sha256: model.sha256,
          part: hit.object.userData.articulation_part || hit.object.name,
          material: (Array.isArray(hit.object.material) ? hit.object.material[hit.face.materialIndex] : hit.object.material)?.name || null,
          displayed_face: hit.faceIndex,
          point: metres(hit.point),
          origin: metres(ray.ray.origin),
          direction: ray.ray.direction.toArray(),
          ...(weights ? { bind_point: metres(bindPoint) } : {}),
          camera: { position: metres(camera.position), target: metres(controls.target), up: camera.up.toArray(),
            ...(camera.isOrthographicCamera ? { span: orthographicSpan / camera.zoom } : { fov: camera.fov }),
            aspect: camera.aspect, uv },
          pose: a.action ? { clip: a.action.getClip().name, seconds: a.action.time } : null,
        };
        a.playing = false;
        setPlaying(false);
        markingRef.current = false;
        setMarking(false);
        capture = () => {
          const crop = document.createElement("canvas");
          const side = Math.min(320, canvas.width, canvas.height);
          crop.width = crop.height = side;
          const left = Math.max(0, Math.min(canvas.width - side, uv[0] * canvas.width - side / 2));
          const top = Math.max(0, Math.min(canvas.height - side, uv[1] * canvas.height - side / 2));
          crop.getContext("2d").drawImage(canvas, left, top, side, side, 0, 0, side, side);
          setMark({ ...receipt, crop: crop.toDataURL("image/png") });
        };
      });
      observer = new ResizeObserver(resize);
      observer.observe(container);
      resize();
      renderer.setAnimationLoop(() => {
        const moved = controls.update();
        if (roomView && !roomDirty && !moved && lastCutaway === cutawayRef.current) return;
        roomDirty = false;
        lastCutaway = cutawayRef.current;
        if (roomView && object) {
          const direction = camera.position.clone().sub(controls.target);
          object.traverse((node) => {
            if (!node.isMesh) return;
            const normal = node.userData.room_outward;
            const hidden = cutawayRef.current && (node.userData.room_ceiling || (normal && normal[0]*direction.x+normal[1]*direction.y > 0));
            node.visible = !hidden;
          });
        }
        const a = anim.current;
        const delta = a.clock.getDelta();
        if (a.mixer && a.action && a.playing) {
          a.mixer.update(delta);
          const now = performance.now();
          if (now - a.lastUi > 100) { a.lastUi = now; setClipTime(a.action.time); }
        }
        renderer.render(scene, camera);
        if (capture) { capture(); capture = null; }
      });
      setState({ phase: "loading", error: null });
      const textured = !!glbUrl && glbUrl.includes("/texture/jobs/");
      const scene3d = !glbUrl && ["glb", "gltf", "fbx"].includes(model.format); // library glTF scene: one GLB (glTF packed, FBX converted)
      let loaded = await load(glbUrl || scene3d ? "glb" : model.format,
        glbUrl || (scene3d ? `/api/models/${model.id}/glb?v=${encodeURIComponent(model.sha256 || "")}` : `/api/models/${model.id}/file?v=${encodeURIComponent(model.sha256 || "")}`));
      if (disposed) { dispose(loaded); return; }
      if (loaded.animations?.length) { // animated GLB: the mixer drives the glTF scene itself (track names resolve inside it)
        const mixer = new THREE.AnimationMixer(loaded);
        anim.current = { ...anim.current, mixer, clips: loaded.animations, action: null, playing: false };
        setClips(loaded.animations.map((c) => ({ name: c.name || "(sin nombre)", duration: c.duration })));
        setClipIndex(0); setClipTime(0); setPlaying(false);
      } else {
        anim.current = { ...anim.current, mixer: null, clips: [], action: null, playing: false };
        setClips([]);
      }
      if (glbUrl && textured) { // an AI-textured GLB: metres and Y up like any library glTF, shown upright with its own texture
        const upright = new THREE.Group();
        upright.add(loaded);
        upright.scale.setScalar(WEB_GLB_TO_MM);
        upright.rotation.x = Math.PI / 2;
        loaded = upright;
      } else if (glbUrl) { // the web GLB is in metres (glTF); the viewer works in millimetres like the library files
        const inMillimetres = new THREE.Group();
        inMillimetres.add(loaded);
        inMillimetres.scale.setScalar(WEB_GLB_TO_MM);
        loaded = inMillimetres;
      } else if (scene3d) { // a library GLB/glTF/FBX: metres and Y up, shown like its measurements (millimetres, Z up)
        const upright = new THREE.Group();
        upright.add(loaded);
        upright.scale.setScalar(WEB_GLB_TO_MM);
        upright.rotation.x = Math.PI / 2;
        loaded = upright;
      }
      object = prepare(loaded, textured || scene3d);
      if (dense) {
        try {
          const { VirtualGeometry } = await import("three-virtual-geometry");
          vg = new VirtualGeometry();
          await vg.add(object);
          if (!disposed) setDenseNote(tr("Modo denso activo: WebGPU + geometría virtual (detalle por clústeres según la distancia).", "Dense mode active: WebGPU and virtual geometry (cluster detail varies by distance)."));
        } catch (error) {
          if (!disposed) { setDenseNote(tr(`La geometría virtual falló (${error.message}). Se usa el visor normal.`, `Virtual geometry failed (${error.message}). Using the standard viewer.`)); setDense(false); }
          return;
        }
      }
      if (disposed) return;
      scene.add(object);
      fit(object);
      object.updateMatrixWorld(true);
      object.traverse((node) => { if (node.isMesh) restMatrices.set(node, node.matrixWorld.clone()); });
      roomDirty = true;
      setState({ phase: "ready", error: null });
      setSceneVersion((v) => v + 1);
    };
    start().catch((error) => !disposed && setState({ phase: "error", error: error.message }));

    return () => {
      if (pieceKey && controls && live.current.centre && !camera.isOrthographicCamera) {
        const scale = 1 / live.current.radius;
        carriedView = { piece: pieceKey, target: controls.target.clone().sub(live.current.centre).multiplyScalar(scale),
          offset: camera.position.clone().sub(controls.target).multiplyScalar(scale) };
      }
      disposed = true;
      restoreCamera.current = null;
      anim.current.mixer?.stopAllAction();
      anim.current = { ...anim.current, mixer: null, action: null, clips: [], playing: false };
      renderer?.setAnimationLoop(null);
      observer?.disconnect();
      controls?.dispose();
      if (object) dispose(object);
      if (grid) grid.dispose();
      if (marker) dispose(marker);
      vg?.dispose?.();
      renderer?.dispose();
      renderer?.domElement.remove();
    };
  }, [model?.id, model?.format, model?.sha256, glbUrl, dense, roomView, roomLighting]); // eslint-disable-line react-hooks/exhaustive-deps

  // A change seen over the part: what stays, what goes (red, see-through) and what comes (accent). The part's own mesh steps aside.
  const [changeError, setChangeError] = useState("");
  useEffect(() => {
    const { scene } = live.current;
    setChangeError("");
    if (!change?.meshes || !scene || state.phase !== "ready") return undefined;
    let gone = false;
    const own = scene.children.filter((child) => (child.isMesh && child.name !== "spot") || (child.isGroup && child.name !== "change"));
    const group = new THREE.Group();
    group.name = "change";
    Promise.all(Object.entries(change.meshes).map(async ([name, url]) => {
      const mesh = await load("stl", url);
      mesh.name = name;
      mesh.geometry.computeVertexNormals();
      return mesh;
    })).then((meshes) => {
      if (gone) { meshes.forEach(dispose); return; }
      meshes.forEach((mesh) => group.add(mesh));
      own.forEach((child) => { child.visible = false; });
      scene.add(group);
      live.current.change = group;
      live.current.paint?.();
    }).catch((error) => { if (!gone) setChangeError(error.message); });
    return () => {
      gone = true;
      own.forEach((child) => { child.visible = true; });
      scene.remove(group);
      group.children.forEach(dispose);
      if (live.current.change === group) live.current.change = null;
    };
  }, [change?.digest, sceneVersion, state.phase]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
    live.current.paint = () => {
      for (const mesh of live.current.change?.children || []) {
        mesh.material.dispose();
        const tinted = changeMode === "change" && mesh.name !== "common";
        mesh.visible = !(changeMode === "before" && mesh.name === "added") && !(changeMode === "after" && mesh.name === "removed");
        mesh.material = !tinted ? MATERIAL() : mesh.name === "added"
          ? new THREE.MeshStandardMaterial({ color: css("--hoard-accent") || "#d4a843", roughness: 0.8, side: THREE.DoubleSide })
          : new THREE.MeshStandardMaterial({ color: 0xc4463a, roughness: 0.9, transparent: true, opacity: 0.55, depthWrite: false, side: THREE.DoubleSide });
      }
    };
    live.current.paint();
  }, [changeMode, change?.digest, sceneVersion]);

  // Where the person clicked for a tool.
  useEffect(() => {
    const { scene, radius } = live.current;
    if (!spot || !scene || state.phase !== "ready") return undefined;
    const dot = new THREE.Mesh(new THREE.SphereGeometry(radius * 0.025, 16, 10), new THREE.MeshBasicMaterial({ color: 0x2060d0, depthTest: false }));
    dot.name = "spot";
    dot.renderOrder = 20;
    dot.position.set(...spot.at);
    scene.add(dot);
    return () => { scene.remove(dot); dispose(dot); };
  }, [spot, sceneVersion, state.phase]);

  // Defect overlay (open-edge loops red, bodies blue boxes, thin-wall samples orange): file coordinates, original file only.
  useEffect(() => {
    const { scene, radius } = live.current;
    if (!overlay || glbUrl || !scene || state.phase !== "ready") return undefined;
    const group = new THREE.Group();
    group.name = "defect-overlay";
    const lines = [];
    for (const loop of overlay.loops || []) lines.push(...loop.segments);
    if (lines.length) {
      const geometry = new THREE.BufferGeometry();
      geometry.setAttribute("position", new THREE.Float32BufferAttribute(lines, 3));
      const material = new THREE.LineBasicMaterial({ color: 0xe02020, depthTest: false, transparent: true });
      const segments = new THREE.LineSegments(geometry, material);
      segments.renderOrder = 10;
      group.add(segments);
    }
    for (const body of overlay.bodies || []) {
      const box = new THREE.Box3(new THREE.Vector3(...body.min), new THREE.Vector3(...body.max));
      const helper = new THREE.Box3Helper(box, 0x2060d0);
      helper.material.depthTest = false;
      helper.renderOrder = 9;
      group.add(helper);
    }
    for (const point of overlay.points || []) {
      const marker = new THREE.Mesh(new THREE.SphereGeometry(radius * 0.015, 12, 8), new THREE.MeshBasicMaterial({ color: 0xf08000, depthTest: false }));
      marker.position.set(...point.position);
      marker.renderOrder = 11;
      group.add(marker);
    }
    scene.add(group);
    return () => {
      scene.remove(group);
      group.traverse((node) => { node.geometry?.dispose(); node.material?.dispose?.(); });
    };
  }, [overlay, glbUrl, sceneVersion, state.phase]);

  const selectClip = (i) => {
    const a = anim.current;
    if (!a.mixer || !a.clips[i]) return;
    if (live.current.marker) live.current.marker.visible = false;
    a.mixer.stopAllAction();
    const action = a.mixer.clipAction(a.clips[i]);
    action.reset();
    action.play();
    a.action = action;
    a.playing = true;
    a.clock.getDelta();
    setClipIndex(i); setPlaying(true); setClipTime(0);
  };
  const togglePlay = () => {
    const a = anim.current;
    if (!a.action) { selectClip(clipIndex); return; }
    if (live.current.marker) live.current.marker.visible = false;
    a.playing = !a.playing;
    a.clock.getDelta();
    setPlaying(a.playing);
  };
  const scrub = (t) => {
    if (!anim.current.action) selectClip(clipIndex);
    const a = anim.current;
    if (!a.action) return;
    if (live.current.marker) live.current.marker.visible = false;
    a.action.time = t;
    a.mixer.update(0);
    a.playing = false;
    setPlaying(false); setClipTime(t);
  };
  const shownClip = clips[clipIndex];

  useEffect(() => {
    markingRef.current = false;
    setMarking(false);
    setMark(null);
    setCameraError(false);
  }, [sceneVersion]);

  useEffect(() => {
    if (!mark) { setMarkUrl(null); return undefined; }
    const url = URL.createObjectURL(new Blob([JSON.stringify(mark, null, 2)], { type: "application/json" }));
    setMarkUrl(url);
    return () => URL.revokeObjectURL(url);
  }, [mark]);

  return (
    <div>
      {roomView && <label className="room-cutaway"><input type="checkbox" checked={cutaway} onChange={(event) => setCutaway(event.target.checked)} /> Sección de inspección (oculta techo y paredes cercanas)</label>}
      <div className="viewer" ref={host} aria-label={tr("Visor 3D", "3D viewer")} data-viewer-mode={dense ? "dense" : glbUrl ? "glb" : "normal"}>
        <div className="hud">
          {state.phase === "loading" && tr("Cargando modelo…", "Loading model…")}
          {changeError && <span role="alert" style={{ color: "var(--danger-ink)" }}>{changeError} </span>}
          {state.phase === "ready" && onPick && !spot && tr("Pulsa en la pieza donde va. ", "Click on the part where it goes. ")}
          {state.phase === "ready" && tr("Arrastra para girar · rueda para acercar · botón derecho para desplazar", "Drag to rotate · scroll to zoom · right-drag to pan")}
          {state.phase === "error" && <span style={{ color: "var(--danger-ink)" }}>{state.error}</span>}
        </div>
      </div>
      {state.phase === "ready" && !dense && !glbUrl && !roomView && model.format === "glb" && (
        <div className="mt-1 flex flex-wrap items-center gap-2 text-[12px]">
          <button type="button" className="btn btn-sm" aria-pressed={marking} onClick={() => {
            markingRef.current = !marking;
            setMarking(!marking);
          }}>{tr("Marcar contacto", "Mark contact")}</button>
          <label className="btn btn-sm">
            {tr("Cargar cámara", "Load camera")}
            <input className="sr-only" type="file" accept=".json,application/json" onChange={async (event) => {
              const input = event.currentTarget;
              const file = input.files[0];
              input.value = "";
              if (!file) return;
              try {
                const data = JSON.parse(await file.text());
                restoreCamera.current?.(data.camera || data);
                setCameraError(false);
              } catch {
                setCameraError(true);
              }
            }} />
          </label>
          {cameraError && <span role="status">{tr("Archivo de cámara no válido.", "Invalid camera file.")}</span>}
          {marking && <span role="status">{tr("Selecciona un punto en la malla.", "Select a point on the mesh.")}</span>}
          {mark && <span role="status" data-marked-part>{tr("Pieza", "Part")}: <b>{mark.part || "—"}</b>{mark.material && <> · {tr("material", "material")}: <b>{mark.material}</b></>}</span>}
          {markUrl && <a className="btn btn-sm" data-contact-receipt download="mesh-contact.json" href={markUrl}>
            {tr("Descargar contacto y recorte", "Download contact and crop")}</a>}
        </div>
      )}
      {clips.length > 0 && (
        <div className="mt-1 flex flex-wrap items-center gap-2 text-[12px]" data-anim-controls>
          <select className="field" style={{ width: "auto" }} aria-label="Clip de animación" value={clipIndex} onChange={(e) => selectClip(Number(e.target.value))} data-anim-clip>
            {clips.map((c, i) => <option key={i} value={i}>{c.name} · {c.duration.toFixed(2)} s</option>)}
          </select>
          <button type="button" className="btn btn-sm" onClick={togglePlay} data-anim-play>{playing ? "Pausa" : "Reproducir"}</button>
          <input type="range" min={0} max={shownClip ? shownClip.duration : 1} step={0.01} value={Math.min(clipTime, shownClip ? shownClip.duration : 1)}
                 onChange={(e) => scrub(Number(e.target.value))} aria-label="Tiempo del clip" style={{ flex: "1 1 160px" }} data-anim-time />
          <span className="help num" data-anim-time-label>{clipTime.toFixed(2)} / {shownClip ? shownClip.duration.toFixed(2) : "0.00"} s</span>
        </div>
      )}
      <div className="mt-1 flex flex-wrap items-center gap-3 text-[12px]">
        {overlay && !glbUrl && <span className="help" data-overlay-note>Marcas del inspector: aristas abiertas en rojo, cuerpos en azul, zonas finas en naranja.</span>}
        {glbUrl && glbNote && <span className="help" data-glb-shown-size={shownSize ? shownSize.join("x") : ""}>{glbNote}{shownSize ? ` · ${shownSize.join(" × ")} mm` : ""}</span>}
        {glbUrl && !glbNote && glbUrl.includes("/texture/jobs/") && <span className="help" data-glb-shown-size={shownSize ? shownSize.join("x") : ""}>Viendo la variante texturizada con IA{shownSize ? ` (${shownSize.join(" × ")} mm)` : ""} · <button type="button" className="btn-link" onClick={onCloseGlb}>volver al archivo original</button></span>}
        {glbUrl && !glbNote && !glbUrl.includes("/texture/jobs/") && <span className="help" data-glb-shown-size={shownSize ? shownSize.join("x") : ""}>Viendo el GLB web comprimido (en metros, mostrado en mm{shownSize ? `: ${shownSize.join(" × ")} mm` : ""}) · <button type="button" className="btn-link" onClick={onCloseGlb}>volver al archivo original</button></span>}
        {denseOffer && (
          <label className="inline-flex items-center gap-1" title={tr("WebGPU + three-virtual-geometry: dibuja solo el detalle que se ve", "WebGPU + three-virtual-geometry: draws visible detail only")}>
            <input type="checkbox" checked={dense} onChange={(e) => { setDenseNote(""); setDense(e.target.checked); }} />{tr("Modo denso (WebGPU)", "Dense mode (WebGPU)")}
          </label>
        )}
        {!denseOffer && (model?.triangles || 0) >= DENSE_TRIANGLES && (
          <span className="help">{tr("Malla muy densa y este navegador no tiene WebGPU: crea una variante en «Simplificar (LOD)» para moverla con fluidez.", "This dense mesh needs WebGPU for smooth movement. Create a lower-detail variant with Simplify (LOD).")}</span>
        )}
        {denseNote && <span className="help" data-dense-note>{denseNote}</span>}
      </div>
    </div>
  );
}
