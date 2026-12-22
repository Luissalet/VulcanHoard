// The part on the bench: orbit, dimensions that are dragged or written over it, the open view, the bed and the stress.
import { Scene, PerspectiveCamera, WebGLRenderer, Group, Mesh, LineSegments, BufferGeometry, BufferAttribute, MeshStandardMaterial, LineBasicMaterial, ShadowMaterial, PlaneGeometry, HemisphereLight, DirectionalLight,
  Vector3, Box3, Color, Matrix4, Quaternion, PCFShadowMap, GridHelper, DoubleSide, OrbitControls } from "./three.js";

const SVG = "http://www.w3.org/2000/svg";
const TINTS = [0xd8d4cb, 0xb9c0c7, 0xc9bda8, 0xc3cbb9];
const VIEWS = { iso: [-0.62, -1, 0.62], front: [0, -1, 0.0001], top: [0, -0.0001, 1], side: [1, -0.0001, 0.0001], back: [0.5, 1, 0.5] };
const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

/** The answer of /api/pieces/view: a head with the numbers and the triangles behind it. */
export function unpack(buffer) {
  const size = new DataView(buffer).getUint32(0, true);
  const head = JSON.parse(new TextDecoder().decode(new Uint8Array(buffer, 4, size)));
  const start = 4 + size;
  const read = (item) => {
    const n = item.corners * 3;
    let at = start + item.at;
    const take = (count) => { const out = new Float32Array(buffer, at, count); at += count * 4; return out; };
    return { ...item, position: take(n), normal: take(n), edges: take(item.lines * 3) };
  };
  return { ...head, bodies: head.bodies.map(read), ghosts: (head.ghosts || []).map(read) };
}

export class Visor {
  constructor(host, { onDrag, onDrop, onType, onHover, format } = {}) {
    Object.assign(this, { host, onDrag, onDrop, onType, onHover, format: format || String });
    this.scene = new Scene();
    this.camera = new PerspectiveCamera(32, 1, 1, 8000);
    this.camera.up.set(0, 0, 1);
    this.renderer = new WebGLRenderer({ antialias: true, alpha: true, preserveDrawingBuffer: true });
    this.renderer.shadowMap.enabled = true;
    this.renderer.shadowMap.type = PCFShadowMap;
    this.renderer.setPixelRatio(Math.min(2, devicePixelRatio || 1));
    this.canvas = this.renderer.domElement;
    this.canvas.tabIndex = 0;
    host.append(this.canvas);
    this.over = document.createElementNS(SVG, "svg");
    this.over.classList.add("cotas");
    this.labels = Object.assign(document.createElement("div"), { className: "rotulos" });
    host.append(this.over, this.labels);
    this.controls = new OrbitControls(this.camera, this.canvas);
    this.controls.enableDamping = true;
    this.controls.dampingFactor = 0.14;
    this.controls.addEventListener("change", () => this.draw());
    this.sky = new HemisphereLight(0xffffff, 0x55524c, 1.55);
    this.sun = new DirectionalLight(0xffffff, 2.3);
    this.sun.castShadow = true;
    this.sun.shadow.mapSize.set(2048, 2048);
    this.sun.shadow.bias = -0.0006;
    this.sun.shadow.normalBias = 0.35;
    this.back = new DirectionalLight(0xdfe6f2, 0.7);
    this.scene.add(this.sky, this.sun, this.sun.target, this.back);
    this.floor = new Mesh(new PlaneGeometry(1, 1), new ShadowMaterial({ opacity: 0.3 }));
    this.floor.receiveShadow = true;
    this.scene.add(this.floor);
    this.root = new Group();
    this.scene.add(this.root);
    this.mode = "use";
    this.open = 0;
    this.showDims = true;
    this.showGhosts = true;
    this.heat = null;
    this.marks = [];
    this.nodes = [];
    new ResizeObserver(() => this.resize()).observe(host);
    this.resize();
    const loop = () => { requestAnimationFrame(loop); if (this.host.offsetParent !== null) { if (this.fly) this.step(); this.controls.update(); if (this.dirty) this.paint(); } };
    loop();
  }

  resize() {
    const { clientWidth: w, clientHeight: h } = this.host;
    if (!w || !h) return;
    this.renderer.setSize(w, h);
    this.camera.aspect = w / h;
    this.camera.updateProjectionMatrix();
    this.over.setAttribute("viewBox", `0 0 ${w} ${h}`);
    this.draw();
  }

  draw() { this.dirty = true; }

  /** Put a part on the bench. ``keep`` leaves the camera where it is: the part changes under the hand. */
  show(part, { keep = false } = {}) {
    this.part = part;
    this.heat = null;
    this.build();
    if (!keep) this.look("iso", true);
    this.labels.toggleAttribute("data-waiting", false);
  }

  build() {
    for (const child of [...this.root.children]) { this.root.remove(child); child.traverse((o) => { o.geometry?.dispose(); if (o.material?.dispose) o.material.dispose(); }); }
    if (!this.part) return;
    const line = new Color(css("--hoard-base") || "#212120").lerp(new Color(0x000000), 0.55);
    this.bodies = [];
    this.part.bodies.forEach((body, i) => {
      const group = new Group();
      const mesh = new Mesh(this.geometry(body, i), new MeshStandardMaterial({ color: this.heat?.body === body.name ? 0xffffff : TINTS[i % TINTS.length], roughness: 0.72, metalness: 0.02, vertexColors: this.heat?.body === body.name, side: DoubleSide }));
      mesh.castShadow = mesh.receiveShadow = true;
      const edges = new BufferGeometry();
      edges.setAttribute("position", new BufferAttribute(body.edges, 3));
      group.add(mesh, new LineSegments(edges, new LineBasicMaterial({ color: line, transparent: true, opacity: 0.5 })));
      group.userData = { body };
      this.root.add(group);
      this.bodies.push(group);
      if (this.mode === "bed") {                                       // as the file for the slicer lays it, one bed after another
        const [a, b, c, d, e, f, g, h, k] = body.turn, [dx, dy, dz] = body.shift;
        group.quaternion.setFromRotationMatrix(new Matrix4().set(a, b, c, 0, d, e, f, 0, g, h, k, 0, 0, 0, 0, 1));
        body.places.forEach(([plate, x, y], copy) => {
          const one = copy ? group.clone() : group;
          one.position.set(dx + x + plate * (this.bed[0] + 24), dy + y, dz);
          if (copy) { one.userData = { body }; this.root.add(one); this.bodies.push(one); }
        });
      }
    });
    if (this.mode === "use" && this.showGhosts) for (const ghost of this.part.ghosts) {
      const geometry = new BufferGeometry();
      geometry.setAttribute("position", new BufferAttribute(ghost.position, 3));
      geometry.setAttribute("normal", new BufferAttribute(ghost.normal, 3));
      const mesh = new Mesh(geometry, new MeshStandardMaterial({ color: new Color(css("--hoard-tinta-3") || "#aaa"), transparent: true, opacity: 0.13, depthWrite: false, roughness: 1 }));
      const edges = new BufferGeometry();
      edges.setAttribute("position", new BufferAttribute(ghost.edges, 3));
      mesh.renderOrder = 2;
      const outline = new LineSegments(edges, new LineBasicMaterial({ color: new Color(css("--hoard-tinta-3") || "#aaa"), transparent: true, opacity: 0.28, depthWrite: false }));
      this.root.add(mesh, outline);
    }
    if (this.old && this.mode === "use" && !sameShape(this.old, this.part)) {
      const edges = new BufferGeometry();
      edges.setAttribute("position", new BufferAttribute(join(this.old.bodies.map((b) => b.edges)), 3));
      const was = new LineSegments(edges, new LineBasicMaterial({ color: new Color(css("--hoard-peligro") || "#e0705f"), transparent: true, opacity: 0.75, depthTest: false }));
      this.root.add(was);
    }
    this.spread();
    this.light();
    this.dims();
    this.draw();
  }

  geometry(body, i) {
    const geometry = new BufferGeometry();
    geometry.setAttribute("position", new BufferAttribute(body.position, 3));
    geometry.setAttribute("normal", new BufferAttribute(body.normal, 3));
    if (this.heat?.body === body.name && this.heat.values.length === body.corners) {
      const colour = new Float32Array(body.corners * 3), stops = [new Color(0x9aa3a8), new Color(0xcfcabd), new Color(0xecb84f), new Color(0xe06a45), new Color(0xc22f2a)], c = new Color();
      for (let n = 0; n < body.corners; n += 1) {
        const t = Math.min(1, this.heat.values[n] / 255 / this.heat.top) * (stops.length - 1), k = Math.min(stops.length - 2, Math.floor(t));
        c.copy(stops[k]).lerp(stops[k + 1], t - k);
        colour.set([c.r, c.g, c.b], n * 3);
      }
      geometry.setAttribute("color", new BufferAttribute(colour, 3));
    }
    geometry.name = String(i);
    return geometry;
  }

  /** The stress over a body: one value per corner, 255 is broken. ``top``: the share of the strength painted red. */
  setHeat(heat) {
    this.heat = heat;
    this.build();
  }

  setMode(mode) { if (this.mode !== mode) { this.mode = mode; this.build(); this.look("iso"); } }
  setOpen(value) { this.open = value; this.spread(); this.dims(); this.draw(); }
  setGhosts(value) { this.showGhosts = value; this.build(); }
  setDims(value) { this.showDims = value; this.dims(); this.draw(); }
  /** The part as it was, drawn in thin red lines under the one that is proposed. */
  setOld(part) { this.old = part; this.build(); }
  setMarks(marks) { this.marks = marks || []; this.dims(); this.draw(); }
  highlight(param) { this.lit = param; for (const node of this.nodes) node.root.classList.toggle("lit", node.dim?.param === param); for (const node of this.nodes) node.label?.classList.toggle("lit", node.dim?.param === param); }

  spread() {
    if (this.mode !== "use") return;
    for (const group of this.bodies || []) { const [x, y, z] = group.userData.body.apart; group.position.set(x * this.open, y * this.open, z * this.open); }
  }

  box() {
    if (this.mode === "bed" && this.part) return new Box3(new Vector3(0, 0, 0), new Vector3(this.part.plates * (this.bed[0] + 24) - 24, this.bed[1], Math.max(10, ...this.part.bodies.map((b) => 2 * Math.max(...b.high.map((v, k) => (v - b.low[k]) / 4))))));
    const box = new Box3();
    for (const group of this.bodies || []) { group.updateMatrixWorld(true); box.union(boxOf(group.userData.body.position, group.matrixWorld)); }
    return box;
  }

  light() {
    const box = this.box(), size = box.getSize(new Vector3()).length() || 100, c = box.getCenter(new Vector3());
    this.sun.position.set(c.x - size * 0.9, c.y - size * 1.1, c.z + size * 1.7);
    this.sun.target.position.copy(c);
    const cam = this.sun.shadow.camera, r = size * 1.1;
    Object.assign(cam, { left: -r, right: r, top: r, bottom: -r, near: 1, far: size * 5 });
    cam.updateProjectionMatrix();
    this.back.position.set(c.x + size, c.y + size * 0.8, c.z + size * 0.5);
    this.floor.scale.set(size * 12, size * 12, 1);
    this.floor.position.set(c.x, c.y, box.min.z - 0.05);
    if (this.grid) { this.scene.remove(this.grid); this.grid.geometry.dispose(); this.grid.material.dispose(); this.grid = null; }
    if (this.mode === "bed") {
      const [w, d] = this.bed, points = [];
      for (let plate = 0; plate < this.part.plates; plate += 1) {
        const left = plate * (w + 24);
        for (let x = 0; x < w + 9.9; x += 10) { const at = Math.min(x, w); points.push(left + at, 0, 0, left + at, d, 0); }
        for (let y = 0; y < d + 9.9; y += 10) { const at = Math.min(y, d); points.push(left, at, 0, left + w, at, 0); }
      }
      const lines = new BufferGeometry();
      lines.setAttribute("position", new BufferAttribute(new Float32Array(points), 3));
      this.grid = new LineSegments(lines, new LineBasicMaterial({ color: 0x6d6d6a, transparent: true, opacity: 0.32 }));
      this.grid.position.z = -0.1;
      this.scene.add(this.grid);
    }
  }

  look(name, now = false) {
    const box = this.box();
    if (box.isEmpty()) return;
    const c = box.getCenter(new Vector3()), way = new Vector3(...VIEWS[name]).normalize();
    // far enough for the part and its dimensions
    const corners = [];
    const grow = this.showDims && this.mode === "use" ? 0.2 : 0.1;
    const size = box.getSize(new Vector3()), pad = Math.max(size.x, size.y, size.z) * grow;
    for (const x of [box.min.x - pad, box.max.x + pad]) for (const y of [box.min.y - pad, box.max.y + pad]) for (const z of [box.min.z - pad, box.max.z + pad]) corners.push(new Vector3(x, y, z).sub(c));
    const forward = way.clone().negate(), right = new Vector3().crossVectors(forward, new Vector3(0, 0, 1)).normalize(), up = new Vector3().crossVectors(right, forward);
    const v = Math.tan((this.camera.fov * Math.PI) / 360), h = v * this.camera.aspect;
    const far = Math.max(...corners.map((p) => Math.max(Math.abs(p.dot(right)) / h, Math.abs(p.dot(up)) / v) + p.dot(way)));
    const to = { position: c.clone().addScaledVector(way, far * 1.02), target: c };
    this.camera.near = Math.max(0.5, far / 200);
    this.camera.far = far * 20;
    this.camera.updateProjectionMatrix();
    if (now || matchMedia("(prefers-reduced-motion: reduce)").matches) { this.camera.position.copy(to.position); this.controls.target.copy(c); this.controls.update(); this.draw(); return; }
    this.fly = { from: { position: this.camera.position.clone(), target: this.controls.target.clone() }, to, start: performance.now() };
  }

  step() {
    const t = Math.min(1, (performance.now() - this.fly.start) / 200), e = 1 - (1 - t) ** 3;
    this.camera.position.lerpVectors(this.fly.from.position, this.fly.to.position, e);
    this.controls.target.lerpVectors(this.fly.from.target, this.fly.to.target, e);
    if (t === 1) this.fly = null;
    this.draw();
  }

  // ---- dimensions
  dims() {
    if (this.drag) { this.refreshDrag(); return; }
    const typing = this.labels.querySelector("input");
    if (typing && document.activeElement === typing) return;
    this.over.replaceChildren();
    this.labels.replaceChildren();
    this.nodes = [];
    if (!this.part || this.mode !== "use") return;
    const box = this.box(), size = box.getSize(new Vector3()), big = Math.max(size.x, size.y, size.z);
    if (this.showDims) for (const dim of this.part.dims) {
      const body = this.bodies.find((g) => g.userData.body.name === (dim.body || this.part.bodies[0].name)) || this.bodies[0];
      const root = document.createElementNS(SVG, "g");
      root.classList.add("cota");
      const part = (cls, tag = "line") => { const el = document.createElementNS(SVG, tag); el.setAttribute("class", cls); root.append(el); return el; };
      const node = { dim, body, root, e1: part("ref"), e2: part("ref"), hit: part("hit"), line: part("eje"), t1: part("tope"), t2: part("tope"), gap: Math.max(dim.gap, big * 0.045) + (dim.gap > 15 ? big * 0.03 : 0) };
      node.label = Object.assign(document.createElement("button"), { type: "button", className: "rotulo" });
      node.label.dataset.param = dim.param;
      this.write(node, this.part.values[dim.param]);
      this.over.append(root);
      this.labels.append(node.label);
      for (const el of [node.label, node.hit]) el.addEventListener("pointerdown", (event) => this.grab(event, node));
      node.label.addEventListener("keydown", (event) => { if (event.key === "Enter" || event.key === " ") { event.preventDefault(); this.edit(node); } });
      for (const el of [node.label, root]) { el.addEventListener("pointerenter", () => { this.highlight(dim.param); this.onHover?.(dim.param); }); el.addEventListener("pointerleave", () => { if (!this.drag) { this.highlight(null); this.onHover?.(null); } }); }
      this.nodes.push(node);
    }
    for (const mark of this.marks) {
      const body = this.bodies.find((g) => g.userData.body.name === mark.body) || this.bodies[0];
      const root = document.createElementNS(SVG, "g");
      root.classList.add("marca", mark.level);
      const ring = document.createElementNS(SVG, "circle");
      ring.setAttribute("r", 9);
      const cross = document.createElementNS(SVG, "path");
      root.append(ring, cross);
      this.over.append(root);
      this.nodes.push({ mark, body, root, ring, cross });
    }
    if (this.lit) this.highlight(this.lit);
  }

  write(node, value) { node.label.textContent = this.format(node.dim.param, value); }

  place(v) {
    const p = v.clone().project(this.camera);
    return { x: ((p.x + 1) / 2) * this.host.clientWidth, y: ((1 - p.y) / 2) * this.host.clientHeight, z: p.z };
  }

  paint() {
    this.dirty = false;
    this.renderer.render(this.scene, this.camera);
    const busy = [];
    for (const node of this.nodes) {
      node.body.updateMatrixWorld(true);
      const world = (p) => new Vector3(...p).applyMatrix4(node.body.matrixWorld);
      if (node.mark) {
        const p = this.place(world(node.mark.spot));
        node.root.setAttribute("transform", `translate(${p.x.toFixed(1)} ${p.y.toFixed(1)})`);
        node.cross.setAttribute("d", "M-14 0h8M6 0h8M0-14v8M0 6v8");
        continue;
      }
      const { dim } = node, out = new Vector3(...dim.out).normalize();
      const a = world(dim.a), b = world(dim.b), a2 = a.clone().addScaledVector(out, node.gap), b2 = b.clone().addScaledVector(out, node.gap);
      const [pa, pb, qa, qb] = [a, b, a2, b2].map((v) => this.place(v));
      const dx = qb.x - qa.x, dy = qb.y - qa.y, long = Math.hypot(dx, dy);
      const flat = long < 7 && a.distanceTo(b) > 1.5;                       // seen end on: it says nothing
      node.root.style.display = node.label.style.display = flat ? "none" : "";
      if (flat) continue;
      const set = (el, p, q) => { el.setAttribute("x1", p.x.toFixed(1)); el.setAttribute("y1", p.y.toFixed(1)); el.setAttribute("x2", q.x.toFixed(1)); el.setAttribute("y2", q.y.toFixed(1)); };
      const beyond = (p, q) => { const l = Math.hypot(q.x - p.x, q.y - p.y) || 1; return { x: q.x + ((q.x - p.x) / l) * 5, y: q.y + ((q.y - p.y) / l) * 5 }; };
      set(node.e1, pa, beyond(pa, qa)); set(node.e2, pb, beyond(pb, qb)); set(node.line, qa, qb); set(node.hit, qa, qb);
      const nx = -dy / (long || 1), ny = dx / (long || 1);
      set(node.t1, { x: qa.x + nx * 4 + (dx / long) * 4, y: qa.y + ny * 4 + (dy / long) * 4 }, { x: qa.x - nx * 4 - (dx / long) * 4, y: qa.y - ny * 4 - (dy / long) * 4 });
      set(node.t2, { x: qb.x + nx * 4 + (dx / long) * 4, y: qb.y + ny * 4 + (dy / long) * 4 }, { x: qb.x - nx * 4 - (dx / long) * 4, y: qb.y - ny * 4 - (dy / long) * 4 });
      const wide = node.label.offsetWidth || 50, tall = 22;
      // short lines get their number to one side; numbers never sit on each other
      let x = (qa.x + qb.x) / 2, y = (qa.y + qb.y) / 2;
      if (long < wide + 14) { const o = { x: qb.x - pb.x, y: qb.y - pb.y }, l = Math.hypot(o.x, o.y) || 1; x += (o.x / l) * (wide / 2 + 9); y += (o.y / l) * 17; }
      for (let tries = 0; tries < 6; tries += 1) {
        const other = busy.find((r) => Math.abs(r.x - x) < (r.w + wide) / 2 + 3 && Math.abs(r.y - y) < tall);
        if (!other) break;
        y = other.y + (y >= other.y ? tall : -tall);
      }
      const room = this.host.clientWidth, tallest = this.host.clientHeight;
      if (x > -20 && x < room + 20) x = Math.min(Math.max(x, wide / 2 + 4), room - wide / 2 - 4);       // the number stays on the page while its line does
      if (y > -20 && y < tallest + 20) y = Math.min(Math.max(y, 14), tallest - 14);
      busy.push({ x, y, w: wide });
      node.at = { qa, qb, mm: a.distanceTo(b) };
      node.label.style.transform = `translate(${x.toFixed(1)}px, ${y.toFixed(1)}px) translate(-50%, -50%)`;
    }
  }

  grab(event, node) {
    if (event.button !== 0 || event.target.tagName === "INPUT") return;
    event.preventDefault();
    event.stopPropagation();
    const { qa, qb, mm } = node.at, dx = qb.x - qa.x, dy = qb.y - qa.y, long = Math.hypot(dx, dy) || 1;
    const host = this.host.getBoundingClientRect(), x = event.clientX - host.left, y = event.clientY - host.top;
    const nearA = Math.hypot(x - qa.x, y - qa.y) < 0.3 * long && Math.hypot(x - qa.x, y - qa.y) < Math.hypot(x - qb.x, y - qb.y);
    const start = Number(this.part.values[node.dim.param]);
    this.drag = { node, start, value: start, moved: false, x: event.clientX, y: event.clientY, ux: (dx / long) * (nearA ? -1 : 1), uy: (dy / long) * (nearA ? -1 : 1), per: (mm / long) * (node.dim.both ? 2 : 1) * (node.dim.scale || 1), id: event.pointerId };
    const el = event.currentTarget;
    el.setPointerCapture(event.pointerId);
    document.body.classList.add("arrastrando");
    this.highlight(node.dim.param);
    const move = (e) => {
      const d = (e.clientX - this.drag.x) * this.drag.ux + (e.clientY - this.drag.y) * this.drag.uy;
      if (!this.drag.moved && Math.hypot(e.clientX - this.drag.x, e.clientY - this.drag.y) < 4) return;
      this.drag.moved = true;
      const value = this.onDrag?.(node.dim.param, this.drag.start + d * this.drag.per, e.shiftKey);
      if (value === undefined || value === this.drag.value) return;
      this.drag.value = value;
      this.write(this.drag.node, value);
    };
    const end = () => {
      el.removeEventListener("pointermove", move); el.removeEventListener("pointerup", end); el.removeEventListener("pointercancel", end);
      document.body.classList.remove("arrastrando");
      const { moved, value } = this.drag;
      const last = this.drag.node;
      this.drag = null;
      if (moved) this.onDrop?.(last.dim.param, value); else this.edit(last);
      this.dims();
      this.draw();
    };
    el.addEventListener("pointermove", move); el.addEventListener("pointerup", end); el.addEventListener("pointercancel", end);
  }

  refreshDrag() {
    // the part came back while the hand is still on it: the line moves, the number is the one of the hand
    const fresh = this.part.dims.find((d) => d.param === this.drag.node.dim.param);
    for (const node of this.nodes) {
      if (!node.dim) continue;
      const now = this.part.dims.find((d) => d.param === node.dim.param && d.kind === node.dim.kind);
      if (now) node.dim = now;
      node.body = this.bodies.find((g) => g.userData.body.name === (node.dim.body || this.part.bodies[0].name)) || this.bodies[0];
      if (now && now !== fresh) this.write(node, this.part.values[now.param]);
    }
  }

  edit(node) {
    const input = Object.assign(document.createElement("input"), { className: "h-campo", inputMode: "decimal", value: String(this.part.values[node.dim.param]).replace(".", ","), ariaLabel: node.dim.param });
    node.label.replaceChildren(input);
    node.label.classList.add("escribiendo");
    input.focus();
    input.select();
    let done = false;
    const finish = (keep) => {
      if (done) return;
      done = true;
      const value = input.value.trim();
      node.label.classList.remove("escribiendo");
      input.remove();
      this.write(node, this.part.values[node.dim.param]);
      if (keep && value !== "") this.onType?.(node.dim.param, value);
      this.dims();
      this.draw();
    };
    input.addEventListener("keydown", (event) => { event.stopPropagation(); if (event.key === "Enter") finish(true); else if (event.key === "Escape") finish(false); });
    input.addEventListener("pointerdown", (event) => event.stopPropagation());
    input.addEventListener("blur", () => finish(true));
  }

  picture() { this.paint(); return this.canvas.toDataURL("image/png"); }
}

function sameShape(a, b) {
  return a.bodies.length === b.bodies.length && a.bodies.every((one, i) => { const other = b.bodies[i]; return one.volume_mm3 === other.volume_mm3 && one.edges.length === other.edges.length && one.low.every((v, k) => v === other.low[k]) && one.high.every((v, k) => v === other.high[k]); });
}

function boxOf(position, matrix) {
  const box = new Box3(), v = new Vector3(), step = Math.max(3, Math.floor(position.length / 3 / 40000) * 3);
  for (let i = 0; i < position.length; i += step) box.expandByPoint(v.set(position[i], position[i + 1], position[i + 2]).applyMatrix4(matrix));
  return box;
}

function join(arrays) {
  const out = new Float32Array(arrays.reduce((n, a) => n + a.length, 0));
  let at = 0;
  for (const a of arrays) { out.set(a, at); at += a.length; }
  return out;
}
