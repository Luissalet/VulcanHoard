// Parts to measure: a sentence, a drawing or a photograph becomes a part whose dimensions are moved over it.
import { $, at, call, digits, h, hours, icon, line, menu, number, problem, say, toast, tr, english } from "./base.js";
import { drawSheet, shownValue, unitOf } from "./ficha.js";
import { photograph } from "./foto.js";
import { Visor, unpack } from "./visor.js";

document.documentElement.lang = english ? "en" : "es";
document.title = tr("Piezas a medida", "Parts to measure");
const app = $("#app");
const S = { catalog: null, pieces: [], piece: null, part: null, old: null, tab: "medidas", questions: [], asked: 0, proposals: [], report: null, checking: "", dims: true, ghosts: true, open: 0, heat: false };
let visor = null;
const recipeOf = (id) => S.catalog.recipes.find((r) => r.id === id);
const paramOf = (name) => recipeOf(S.piece.recipe)?.params.find((p) => p.name === name);
const material = (id) => S.catalog.materials.find((m) => m.id === id)?.name || id;
const fine = () => matchMedia("(pointer: fine)").matches;
const sheet = () => drawSheet(bench);

// ---------------------------------------------------------------------------------------------------- routes and the list of parts
function go(hash) {
  if (location.hash !== hash) history.pushState(null, "", `${location.pathname}${location.search}${hash}`);
  route();
}
addEventListener("popstate", () => route());
async function route() {
  const [, page, id] = location.hash.split(/[/?]/);
  app.dataset.ve = "centro";
  if (page !== "pieza" || !id) { S.piece = null; home(); return; }
  try { await openPiece(id); } catch (error) { problem(error); go("#/"); }
}
async function refreshList() {
  S.pieces = (await call("pieces")).pieces;
  $(".pz-lado .lista")?.replaceChildren(...rows());
}
let refreshing = 0;
const refreshSoon = () => { clearTimeout(refreshing); refreshing = setTimeout(() => refreshList().catch(() => {}), 5000); };
function rows() {
  if (!S.pieces.length) return [h("div.h-vacio", {}, h("b", {}, tr("Aún no hay piezas", "No parts yet")))];
  return S.pieces.map((p) => h("button.h-fila", { type: "button", "aria-current": S.piece?.id === p.id ? "true" : null, onclick: () => go(`#/pieza/${p.id}`), data: { hoardThing: p.uri, hoardType: "mesh", hoardTitle: p.title } },
    h("img", { src: at(p.files?.["picture.png"]?.slice(1) || `api/pieces-ui/samples/${p.recipe}.webp`), alt: "", loading: "lazy", width: "36", height: "36" }),
    h("span.dos.h-crece", {}, h("span", {}, p.title), h("small", {}, p.figures ? `${digits(p.figures.grams, 0)} g, ${hours(p.figures.minutes)}` : tr(p.recipe_es, p.recipe_en)))));
}
const side = () => h("aside.pz-lado", {},
  h("div.h-herr", {}, h("b.h-crece", {}, tr("Mis piezas", "My parts")), h("button.h-btn.h-btn-0.h-btn-i", { type: "button", "aria-label": tr("Pieza nueva", "New part"), title: tr("Pieza nueva", "New part"), onclick: () => go("#/") }, icon("plus"))),
  h("div.h-rueda.lista", {}, rows()),
  h("div.pie", {}, h("button.h-fila", { type: "button", onclick: () => { location.href = document.baseURI; } }, h("span.h-crece", {}, tr("Bocetos y ensamblajes CAD", "CAD sketches and assemblies")))));
const burger = () => h("button.h-btn.h-btn-0.h-btn-i.pz-soloes", { type: "button", "aria-label": tr("Mis piezas", "My parts"), onclick: () => { app.dataset.ve = app.dataset.ve === "lado" ? "centro" : "lado"; } }, icon("menu"));

// ---------------------------------------------------------------------------------------------------- what do you need
const measure = (file) => photograph(file, S.catalog, create);
function home() {
  visor = null;
  app.dataset.pagina = "inicio";
  const field = h("textarea.h-campo", { rows: "1", "aria-label": tr("Qué pieza necesitas", "Which part you need"), placeholder: tr("Qué pieza necesitas: soporte para un router de 23 × 15 × 4 cm, sin taladrar", "Which part you need: a wall mount for a 23 × 15 × 4 cm router, no drilling") });
  const file = h("input", { type: "file", accept: "image/*", hidden: true, onchange: () => { if (file.files[0]) measure(file.files[0]); file.value = ""; } });
  const send = h("button.h-btn.h-btn-1", { type: "submit" }, tr("Diseñar", "Design")), answer = h("div");
  const form = h("form", { onsubmit: async (event) => {
    event.preventDefault();
    if (!field.value.trim()) { field.focus(); return; }
    send.disabled = true;
    answer.replaceChildren();
    try { await fromText(field.value.trim(), answer); } catch (error) { problem(error); } finally { send.disabled = false; }
  } }, burger(), field, h("button.h-btn", { type: "button", onclick: () => file.click() }, icon("photo"), tr("Foto o boceto", "Photo or sketch")), send, file);
  field.addEventListener("keydown", (event) => { if (event.key === "Enter" && !event.shiftKey) { event.preventDefault(); form.requestSubmit(); } });
  field.addEventListener("input", () => { field.style.height = "38px"; field.style.height = `${Math.min(120, field.scrollHeight + 2)}px`; });
  const shelf = h("div.h-rueda.pz-estante", {}, S.catalog.categories.map((c) => {
    const items = S.catalog.recipes.filter((r) => r.category === c.id && r.id !== "outline");
    return items.length > 0 && h("section", {}, h("h2", {}, say(c)), h("div.balda", {}, items.map((r) => h("button.pz-cosa", { type: "button", onclick: () => create(r.id, {}) }, h("img", { src: at(`api/pieces-ui/samples/${r.id}.webp`), alt: "", loading: "lazy" }), h("span", {}, say(r))))));
  }));
  const centre = h("main.pz-pedir", {}, form, answer, shelf);
  centre.addEventListener("dragover", (event) => { if (event.dataTransfer.types.includes("Files")) { event.preventDefault(); centre.classList.add("pz-soltar"); } });
  centre.addEventListener("dragleave", () => centre.classList.remove("pz-soltar"));
  centre.addEventListener("drop", (event) => { centre.classList.remove("pz-soltar"); const f = [...event.dataTransfer.files].find((x) => x.type.startsWith("image/")); if (f) { event.preventDefault(); measure(f); } });
  app.replaceChildren(side(), centre);
  if (fine()) field.focus();
  call("pieces/warm", { method: "POST" }).catch(() => {});
  const query = new URLSearchParams(location.search);
  if (query.get("pide")) { field.value = query.get("pide"); query.delete("pide"); history.replaceState(null, "", `${location.pathname}${query.size ? `?${query}` : ""}`); form.requestSubmit(); }
}
addEventListener("paste", (event) => { const f = [...(event.clipboardData?.files || [])].find((x) => x.type.startsWith("image/")); if (f && !S.piece && !$(".pz-foto")) measure(f); });

async function fromText(text, answer) {
  const found = await call("pieces/ask", { method: "POST", body: { text } });
  if (found.recipe) { await create(found.recipe, found.values, { asked: text, ...found }); return; }
  const near = found.others.map(recipeOf).filter(Boolean);
  answer.replaceChildren(h("div.pz-nada", {}, h("p", {}, near.length ? tr("¿Es alguna de estas?", "Is it one of these?") : tr("No tengo una pieza para eso. Elige abajo la que más se parezca, o súbeme un boceto.", "There is no part for that. Pick the closest one below, or bring a sketch.")),
    near.length > 0 && h("div.fila", {}, near.map((r) => h("button.h-btn", { type: "button", onclick: () => create(r.id, {}, { asked: text }) }, say(r))))));
}
async function create(recipe, params, { asked = "", title = "", setup, notes = [], questions = null, others = [] } = {}) {
  const query = new URLSearchParams(location.search), uri = query.get("origen");
  try {
    const piece = await call("pieces", { method: "POST", body: { recipe, params, asked, title, setup, origin: uri ? { uri, title: query.get("titulo") || "" } : null } });
    if (uri) history.replaceState(null, "", location.pathname);
    S.start = { id: piece.id, questions: questions ?? piece.questions, notes, others };
    go(`#/pieza/${piece.id}`);
    refreshList().catch(() => {});
  } catch (error) { problem(error); }
}

// ---------------------------------------------------------------------------------------------------- the bench
async function openPiece(id) {
  const piece = await call(`pieces/${id}`), start = S.start?.id === id ? S.start : {};
  S.start = null;
  Object.assign(S, { piece, part: null, old: null, questions: start.questions || [], asked: (start.questions || []).length, others: start.others || [], report: piece.check, heat: false, open: 0, proposals: [], tab: "medidas" });
  build();
  await show();
  await loadProposals();
  if (start.notes?.length) $(".pz-visor")?.append(h("p.h-suelto.pz-supuesto", {}, `${tr("He supuesto", "Assumed")}: ${start.notes.map(say).join(", ")}`));
}
function build() {
  app.dataset.pagina = "pieza";
  const host = h("div.pz-visor", { data: { look: "content" } });
  const title = h("input.titulo", { value: S.piece.title, "aria-label": tr("Nombre de la pieza", "Name of the part"), onkeydown: (event) => { if (event.key === "Enter") title.blur(); }, onchange: async () => {
    try { S.piece = await call(`pieces/${S.piece.id}`, { method: "PATCH", body: { title: title.value } }); title.value = S.piece.title; refreshList(); } catch (error) { problem(error); }
  } });
  const small = (id, name, label, run) => h("button.h-btn.h-btn-0.h-btn-i", { type: "button", id, "aria-label": label, title: label, onclick: run }, icon(name));
  app.replaceChildren(side(), h("main.pz-banco", {}, h("div.h-herr", {}, burger(), title, h("span.pz-cifras"), h("span.h-crece"),
    small("deshacer", "undo", tr("Deshacer, Ctrl Z", "Undo, Ctrl Z"), () => step("undo")), small("rehacer", "redo", tr("Rehacer, Ctrl Y", "Redo, Ctrl Y"), () => step("redo")),
    small("mas", "more", tr("Más", "More"), (event) => moreMenu(event.currentTarget)), h("button.h-btn.h-btn-1", { type: "button", "aria-haspopup": "menu", onclick: (event) => printMenu(event.currentTarget) }, tr("Imprimir", "Print"))), host), h("aside.pz-ficha"));
  visor = new Visor(host, { format: (name, value) => { const p = paramOf(name); return p ? shownValue(p, value) : String(value); }, onDrag: dragged, onDrop: (name, value) => commit({ [name]: value }), onType: typed, onHover: light });
  visor.bed = S.piece.setup.bed;
  window.pzVisor = visor;
  host.append(h("div.pz-abajo", {}, h("div"), h("div")));
  corners();
  sheet();
}
function corners() {
  const box = $(".pz-abajo");
  if (!box || !visor) return;
  const press = (label, on, run) => h("button.h-btn", { type: "button", "aria-pressed": String(Boolean(on)), onclick: () => { run(); corners(); } }, label);
  const opens = S.part?.bodies.some((b) => b.apart.some(Boolean));
  box.firstChild.replaceChildren(...[press(tr("Cotas", "Dimensions"), S.dims, () => { S.dims = !S.dims; visor.setDims(S.dims); }),
    S.part?.ghosts.length && press(tr("En su sitio", "In place"), S.ghosts, () => { S.ghosts = !S.ghosts; visor.setGhosts(S.ghosts); }),
    opens && press(tr("Abierta", "Open"), S.open, () => { S.open = S.open ? 0 : 1; visor.setOpen(S.open); visor.look("iso"); }),
    S.report?.heat && press(tr("Esfuerzo", "Stress"), S.heat, () => toggleHeat())].filter(Boolean));
  const views = h("div.h-seg.vistas", { role: "group", "aria-label": tr("Vista", "View") }, [["iso", tr("Perspectiva", "Perspective")], ["front", tr("Alzado", "Front")], ["top", tr("Planta", "Top")], ["side", tr("Perfil", "Side")]].map(([name, label]) => h("button", { type: "button", onclick: () => visor.look(name) }, label)));
  const modes = h("div.h-seg", { role: "group", "aria-label": tr("Cómo se ve", "How it is shown") }, [["use", tr("En uso", "In use")], ["bed", tr("En la cama", "On the bed")]].map(([mode, label]) => h("button", { type: "button", "aria-pressed": String(visor.mode === mode), onclick: () => { visor.setMode(mode); corners(); } }, label)));
  box.lastChild.replaceChildren(views, modes);
}
function light(name) {
  visor?.highlight(name);
  for (const row of document.querySelectorAll(".pz-ficha [data-param]")) row.classList.toggle("lit", row.dataset.param === name);
}

// ---- drawing the part. One request at a time: while the hand moves, only the last value matters.
let busy = false, next = null;
function draw(params, { keep = true, setup = S.piece.own_setup, orient = S.piece.orient } = {}) {
  return new Promise((resolve, reject) => { next?.resolve(null); next = { params, keep, setup, orient, resolve, reject }; if (!busy) pump(); });
}
async function pump() {
  if (!next || !S.piece) return;
  const job = next, piece = S.piece, here = visor;
  next = null;
  busy = true;
  const slow = setTimeout(() => { if (visor === here && !$(".pz-espera")) $(".pz-visor")?.append(h("div.h-suelto.pz-espera", { role: "status" }, tr("Calculando", "Computing"))); }, 700);
  try {
    const part = unpack(await call("pieces/view", { method: "POST", raw: true, body: { recipe: piece.recipe, params: job.params, setup: job.setup, orient: job.orient } }));
    if (S.piece?.id === piece.id && visor === here) { S.part = part; $(".pz-calor")?.remove(); visor.show(part, { keep: job.keep }); figures(); }
    job.resolve(part);
  } catch (error) { job.reject(error); } finally { clearTimeout(slow); $(".pz-espera")?.remove(); busy = false; pump(); }
}
async function show() {
  try { await draw(S.piece.params, { keep: Boolean(S.part) }); } catch (error) { problem(error); }
  settle();
}
function settle() { figures(); corners(); sheet(); ask(); marks(); }
function figures() {
  const el = $(".pz-cifras");
  if (el && S.part) el.textContent = `${digits(S.part.figures.grams, S.part.figures.grams < 10 ? 1 : 0)} g, ${hours(S.part.figures.minutes)}`;
  if ($("#deshacer")) { $("#deshacer").disabled = S.piece.step <= 1; $("#rehacer").disabled = S.piece.step >= S.piece.steps; }
}
function within(param, value, delicate = false) {
  const size = param.kind === "count" ? 1 : delicate ? Math.min(0.1, param.step || 1) : param.step || 0.5;
  return Number(Math.min(param.high, Math.max(param.low, Math.round(value / size) * size)).toFixed(3));
}
function dragged(name, raw, delicate) {
  const param = paramOf(name);
  if (!param) return undefined;
  const value = within(param, raw, delicate), field = $(`.pz-ficha [data-param="${name}"] input`);
  if (field) field.value = digits(value);
  draw({ ...S.piece.params, [name]: value }).catch(() => {});
  return value;
}
function typed(name, text) {
  const value = number(text);
  if (!Number.isFinite(value)) { toast(tr("Escribe un número, por ejemplo 42,5", "Write a number, for example 42.5")); sheet(); return; }
  commit({ [name]: paramOf(name).kind === "count" ? Math.round(value) : value });
}
// changes and steps back go one after another, as the hand made them
let last = Promise.resolve();
const turn = (work) => (last = last.then(work, work));
/** Keep a change: it has to be a part before it is written. ``null`` gives a value back to the recipe. */
const commit = (params, more = {}) => turn(() => keep(params, more));
async function keep(params, { setup, orient, note }) {
  $(".pz-supuesto")?.remove();
  const before = S.piece, merge = (own, more) => Object.fromEntries(Object.entries({ ...own, ...(more || {}) }).filter(([, v]) => v !== null));
  try {
    await draw(merge(before.params, params), { setup: merge(before.own_setup, setup), orient: merge(before.orient, orient) });
    if (S.piece !== before) return;
    S.piece = await call(`pieces/${before.id}`, { method: "PATCH", body: { params, setup, orient, note } });
    Object.assign(S, { report: S.piece.check, heat: false, questions: S.questions.filter((q) => q.missing.some((p) => !(p in S.piece.params))) });
    visor.bed = S.piece.setup.bed;
    settle();
    refreshSoon();
    if (S.tab === "taller" && !S.report) check();
  } catch (error) {
    problem(error);
    await draw(before.params).catch(() => {});
    settle();
    if (error.param) light(error.param);
  }
}
const step = (way) => turn(async () => {
  try { S.piece = await call(`pieces/${S.piece.id}/${way}`, { method: "POST" }); Object.assign(S, { report: S.piece.check, heat: false }); await show(); refreshSoon(); } catch (error) { problem(error); }
});
async function reload() { S.piece = await call(`pieces/${S.piece.id}`); S.report = S.piece.check; await show(); }
addEventListener("keydown", (event) => {
  if (!S.piece || event.defaultPrevented || event.target.closest?.("input, textarea, select, [contenteditable]")) return;
  const key = event.key.toLowerCase(), control = event.ctrlKey || event.metaKey;
  if (control && (key === "z" || key === "y")) { event.preventDefault(); step(key === "y" || event.shiftKey ? "redo" : "undo"); }
  else if (!control && !event.altKey && S.proposals.length && (key === "a" || key === "x")) decide(key === "a" ? "keep" : "discard", "all");
});

// ---- the questions, one after another over the part that is already there
function ask() {
  $(".pz-pregunta")?.remove();
  const question = S.questions[0];
  if (!question || !S.part) return;
  const params = question.params.map(paramOf).filter((p) => p && S.part.shown.includes(p.name));
  if (!params.length) { S.questions.shift(); ask(); return; }
  const done = (values) => { S.questions.shift(); if (Object.keys(values).length) commit(values); else ask(); };
  const only = params.length === 1 ? params[0] : null, count = S.asked > 1 && h("span.cuenta", {}, `${S.asked - S.questions.length + 1} ${tr("de", "of")} ${S.asked}`);
  const box = h("form.h-suelto.pz-pregunta", { onsubmit: (event) => {
    event.preventDefault();
    const values = {};
    for (const input of box.querySelectorAll("input[data-param]")) { const v = number(input.value), p = paramOf(input.dataset.param); if (Number.isFinite(v)) values[p.name] = p.kind === "count" ? Math.round(v) : v; }
    done(values);
  } }, h("p", {}, say(question)), h("button.h-btn.h-btn-0.h-btn-i.h-btn-s.cerrar", { type: "button", "aria-label": tr("Dejarla así", "Leave it as it is"), title: tr("Dejarla así", "Leave it as it is"), onclick: () => { S.questions = []; ask(); } }, icon("x")));
  if (only?.kind === "choice") box.append(h("div.campos", {}, only.options.map((o) => h("button.h-btn", { type: "button", onclick: () => done({ [only.name]: o.value }) }, say(o))), count));
  else if (only?.kind === "bool") box.append(h("div.campos", {}, h("button.h-btn", { type: "button", onclick: () => done({ [only.name]: true }) }, tr("Sí", "Yes")), h("button.h-btn", { type: "button", onclick: () => done({ [only.name]: false }) }, "No"), count));
  else {
    box.append(h("div.campos", {}, params.map((p, i) => h("label", {}, params.length > 1 && h("span", {}, say(p)), h("input.h-campo", { inputmode: "decimal", autocomplete: "off", "aria-label": say(p), data: { param: p.name }, placeholder: digits(S.part.values[p.name]), onfocus: () => light(p.name) }), i === params.length - 1 && unitOf(p) && h("span", {}, unitOf(p)))),
      h("button.h-btn.h-btn-1", { type: "submit" }, tr("Poner", "Set")), count));
  }
  $(".pz-visor").append(box);
  if (fine()) $("input", box)?.focus();
}

// ---------------------------------------------------------------------------------------------------- the workshop
function openTab(id) {
  Object.assign(S, { tab: id });
  sheet(); marks();
  if (id === "impresion" && !S.printers) call("pieces/printers").then((r) => { S.printers = r.printers; if (S.printers.length && S.tab === id) sheet(); }).catch(() => {});
  if (id === "taller" && !S.report && !S.proposals.length) check();
}
async function check() {
  if (S.checking || !S.piece) return;
  const piece = S.piece;
  S.checking = piece.digest;
  sheet();
  try { const report = await call(`pieces/${piece.id}/check`, { method: "POST" }); if (S.piece?.digest === piece.digest) S.report = report; } catch (error) { problem(error); }
  S.checking = "";
  if (!S.piece) return;
  sheet(); corners(); marks();
  if (S.tab === "taller" && !S.report && S.piece.digest !== piece.digest) check();
}
function marks() {
  const list = S.tab === "taller" && S.report && !S.old ? S.report.remarks.filter((r) => r.spot && /^(strength|overhang)/.test(r.id)) : [];
  visor?.setMarks(list.map((r) => ({ spot: r.spot, body: r.body, level: r.level })));
}
async function toggleHeat() {
  $(".pz-calor")?.remove();
  if (S.heat) { S.heat = false; visor.setHeat(null); corners(); return; }
  try {
    const values = new Uint8Array(await call(`pieces/${S.piece.id}/heat`, { raw: true })), top = Math.max(0.12, values.reduce((a, b) => Math.max(a, b), 0) / 255);
    S.heat = true;
    visor.setHeat({ body: S.report.heat.body, values, top });
    $(".pz-visor").append(h("div.h-suelto.pz-calor", {}, h("span", {}, tr("Resistencia gastada con esa carga", "Strength used under that load")), h("i", { data: { look: "data" } }), h("div", {}, h("span", {}, "0"), h("span", {}, `${Math.round(top * 100)} %`))));
  } catch (error) { problem(error); }
  corners();
}

// ---- changes that wait to be kept or discarded (docs/commons/proposals.md)
async function loadProposals() {
  const { uri } = S.piece;
  try {
    const list = await call(`family/proposals?uri=${encodeURIComponent(uri)}&status=ready`);
    const full = await Promise.all(list.proposals.map((p) => call(`family/proposals/${p.id}`)));
    if (S.piece?.uri !== uri) return;
    S.proposals = full.map((p) => p.proposal || p).map((p) => ({ ...p, changes: p.changes.filter((c) => c.status === "pending") })).filter((p) => p.changes.length);
  } catch { S.proposals = []; return; }
  await preview();
}
async function propose(fix, remark) {
  try {
    await call(`pieces/${S.piece.id}/propose`, { method: "POST", body: { request: say(fix), summary: say(remark), changes: fix.changes.map((c) => ({ path: c.path, after: c.after, reason: say(fix) })) } });
    await loadProposals();
  } catch (error) { problem(error); }
}
async function preview() {
  const changes = S.proposals.flatMap((p) => p.changes);
  if (!changes.length) { if (S.old) { S.old = visor.old = null; await show(); } sheet(); return; }
  const to = { params: { ...S.piece.params }, setup: { ...S.piece.own_setup }, orient: { ...S.piece.orient } };
  for (const c of changes) { const [group, name] = c.path.split("/"); if (to[group]) to[group][name] = c.after; }
  S.old = visor.old = S.old || S.part;
  S.tab = "taller";
  try { await draw(to.params, { setup: to.setup, orient: to.orient }); } catch (error) { problem(error); }
  settle();
}
async function decide(what, ids) {
  try {
    for (const p of S.proposals) {
      const own = ids === "all" ? "all" : ids.filter((id) => p.changes.some((c) => c.id === id));
      if (own.length) await call(`family/proposals/${p.id}/decide`, { method: "POST", body: { [what]: own } });
    }
    S.old = visor.old = null;
    S.proposals = [];
    await reload();
    await loadProposals();
    if (S.proposals.length) return;
    if (what === "keep") toast(tr("Conservado", "Kept"), { title: tr("Deshacer", "Undo"), run: () => step("undo") });
    if (S.tab === "taller" && !S.report) check();
    refreshSoon();
  } catch (error) { problem(error); }
}

// ---------------------------------------------------------------------------------------------------- where the part goes from here
const save = (name) => { const a = h("a", { href: at(`api/pieces/${S.piece.id}/files/${name}`), download: "" }); document.body.append(a); a.click(); a.remove(); };
const openUri = (uri) => { if (window.hoardGestures?.openThing) window.hoardGestures.openThing({ uri }); else toast(uri); };
const act = (action, then, body) => async () => { try { const { id } = S.piece; const made = await call(`pieces/${id}/${action}`, { method: "POST", body }); if (S.piece?.id === id) S.piece = await call(`pieces/${id}`); then(made); } catch (error) { problem(error); } };
const opener = (made) => made.url && { title: tr("Abrir", "Open"), run: () => { location.href = made.url; } };
function printMenu(anchor) {
  const parts = S.part?.bodies || [], { goes = {} } = S.catalog;
  menu(anchor, [
    goes.queue && { title: tr("Mandar a la cola de impresión", "Send to the print queue"), run: act("queue", (made) => toast(tr("En la cola de impresión", "In the print queue"), opener(made))) },
    goes.slicer && { title: tr("Abrir en el laminador", "Open in the slicer"), run: act("slicer", (made) => toast(tr("Abierta en el laminador y guardada en la biblioteca", "Open in the slicer and saved in the library"), opener(made))) },
    (goes.queue || goes.slicer) && "-",
    { title: tr("Bajar la cama", "Download the plate"), note: "3MF", run: () => save("plate.3mf") },
    ...parts.map((b) => ({ title: parts.length > 1 ? `${tr("Bajar", "Download")} ${say(b).toLowerCase()}` : tr("Bajar la malla", "Download the mesh"), note: "STL", run: () => save(`${b.name}.stl`) })),
    { title: tr("Bajar el sólido para otro CAD", "Download the solid for another CAD"), note: "STEP", run: () => save("part.step") },
  ]);
}
function moreMenu(anchor) {
  const { id, title, place } = S.piece, { goes = {} } = S.catalog;
  const back = async () => { await call(`pieces/${id}/restore`, { method: "POST" }); await refreshList(); go(`#/pieza/${id}`); };
  menu(anchor, [
    { title: tr("Duplicar", "Duplicate"), run: act("copy", async (made) => { await refreshList(); go(`#/pieza/${made.id}`); }) },
    goes.library && { title: tr("Guardar en la biblioteca", "Save in the library"), run: act("library", (made) => toast(tr("Guardada en la biblioteca", "Saved in the library"), opener(made))) },
    goes.settle && { title: place ? tr("Cambiar de sitio en casa…", "Move it at home…") : tr("Guardar en su sitio de casa…", "Give it a place at home…"), run: () => line(anchor, tr("Cajón, mueble o habitación", "Drawer, furniture or room"), { value: place?.title || "", send: tr("Guardar", "Save") }, async (location) => {
      const made = await call(`pieces/${id}/settle`, { method: "POST", body: { location } });
      if (S.piece?.id === id) { S.piece.place = made.place; sheet(); }
      toast(tr(`Guardada en ${made.place.title}`, `Kept in ${made.place.title}`), { title: tr("Hacer su etiqueta", "Make its label"), run: label });
    }) },
    goes.label && { title: tr("Hacer su etiqueta", "Make its label"), run: label },
    "-",
    { title: tr("Eliminar", "Delete"), run: async () => { try { await call(`pieces/${id}`, { method: "DELETE" }); await refreshList(); go("#/"); toast(tr(`«${title}» eliminada`, `“${title}” deleted`), { title: tr("Deshacer", "Undo"), run: () => back().catch(problem) }); } catch (error) { problem(error); } } },
  ]);
}
const label = act("label", (made) => toast(tr("Etiqueta hecha y guardada en la biblioteca", "Label made and saved in the library"), opener(made)));

const bench = { S, recipeOf, paramOf, material, within, typed, commit, light, create, openUri, openTab, check, propose, decide, reload };
window.hoardGestures = Object.assign(window.hoardGestures || {}, {
  open: (thing) => { if (thing.app !== "vulcan" || thing.kind !== "piece") return false; go(`#/pieza/${thing.id}`); return true; },
  actions: [
    { id: "piece-new", title: { es: "Pieza nueva", en: "New part" }, icon: "plus", when: (things) => !things.length, run: () => go("#/") },
    { id: "piece-check", title: { es: "Revisar la pieza", en: "Check the part" }, icon: "ok", keywords: "taller aguanta rompe workshop", when: () => Boolean(S.piece), run: () => openTab("taller") },
    { id: "piece-fit", title: { es: "Prueba de encaje", en: "Fit test" }, icon: "copy", keywords: "holgura tolerancia clearance", when: () => Boolean(S.piece), run: () => openTab("encaje") },
    { id: "piece-3mf", title: { es: "Bajar la cama en 3MF", en: "Download the plate as 3MF" }, icon: "down", when: () => Boolean(S.piece), run: () => save("plate.3mf") },
  ],
});

try {
  [S.catalog] = await Promise.all([call("pieces/catalog"), refreshList().catch(() => {})]);
  await route();
} catch (error) {
  app.replaceChildren(h("div.h-vacio", {}, h("b", {}, error.message), h("button.h-btn", { type: "button", onclick: () => location.reload() }, tr("Volver a probar", "Try again"))));
}
