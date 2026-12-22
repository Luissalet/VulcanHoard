import { h, render } from './dom.js';
import { EN, L, clock, day, forInput, grams, lasts, list, money, num, pick, when } from './words.js';
import { bedView, boxOf, shapeOf, tone } from './bed.js';
import { timeline } from './timeline.js';

const root = document.getElementById('app');
const S = { view: null, tab: 'plan', bed: null, piece: null, item: null, scale: 0, drag: null, ghost: null, hover: null, dialog: null, busy: {}, toast: null, error: '', checks: {}, history: null, q: '', known: null, presets: {}, marks: null, faults: new Set(), show: '', camera: 0 };
const icon = (d, w = 16) => h('svg', { class: 'h-ic', viewBox: '0 0 16 16', width: w, height: w, 'aria-hidden': 'true' }, h('path', { d }));
const I = { plus: 'M8 3v10M3 8h10', undo: 'M6 3 3 6l3 3M3 6h6a4 4 0 0 1 0 8H7', close: 'm4 4 8 8M12 4l-8 8', turn: 'M12.5 8A4.5 4.5 0 1 1 8 3.500h3M9.500 1.500l2 2-2 2', back: 'M10 3 5 8l5 5', dots: 'M3.500 8h.01M8 8h.01M12.500 8h.01', warn: 'M8 2.500 14 13H2ZM8 6.500v3M8 11.300v.1', cart: 'M2 3h2l1.500 7h6.500l1.500-5H5M6.500 13h.01M11 13h.01', cam: 'M2 5h2.500l1-1.500h5l1 1.500H14v8H2ZM8 11.200a2.300 2.300 0 1 0 0-4.600 2.300 2.300 0 0 0 0 4.600' };

// ---------------------------------------------------------------- talking to the bench
async function ask(path, body, method) {
  const response = await fetch(`/api/print/${path}`, body instanceof FormData ? { method: 'POST', body } : body === undefined && !method ? {} : { method: method || 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body ?? {}) });
  const data = await response.json().catch(() => ({}));
  if (data.ok === false && data.blocks?.length) throw Object.assign(new Error(pick(data.blocks[0])), { data });
  if (!response.ok || data.ok === false) throw Object.assign(new Error(typeof data.error === 'string' ? data.error : data.detail?.error || data.detail || data.files?.find((f) => !f.ok)?.error || L('No se ha podido hacer', 'It could not be done')), { data });
  return data;
}
const post = (path, body = {}) => ask(path, body);
let known = -1, waiting = null;
async function load(force) {
  if (force) waiting?.abort();
  const control = (waiting = new AbortController());
  try {
    const data = await (await fetch(`/api/print/view?since=${force ? -1 : known}&wait=20`, { signal: control.signal })).json();
    if (data.error) throw new Error(data.error);
    if (data.same) { S.view.now = data.now; for (const b of data.beds) { const bed = S.view.beds.find((x) => x.id === b.id); if (bed) bed.progress = b.progress; } } else { S.view = data; known = data.version; tidy(); }
    S.error = '';
  } catch (error) { if (error.name === 'AbortError') return; S.error = L('Vulcan no contesta', 'Vulcan does not answer'); await new Promise((r) => setTimeout(r, 2000)); }
  if (!S.drag) draw();
  if (waiting === control) load();
}
function tidy() {
  const beds = S.view.beds;
  if (S.bed && !beds.some((b) => b.id === S.bed)) { S.bed = null; S.piece = null; }
  if (S.item && !S.view.items.some((i) => i.id === S.item)) S.item = null;
  if (!S.bed) S.bed = (beds.find((b) => ['finished', 'failed'].includes(b.status)) || beds.find((b) => b.status === 'printing') || beds[0])?.id || null;
  S.checks = {};
}
const bedNow = () => S.view?.beds.find((b) => b.id === S.bed);
const items = () => new Map(S.view.items.map((i) => [i.id, i]));
const printerOf = (id) => S.view.printers.find((p) => p.id === id);
function say(text, action) { S.toast = { text, action }; clearTimeout(say.timer); say.timer = setTimeout(() => { S.toast = null; draw(); }, action ? 6000 : 4000); draw(); }
async function act(name, work, done) {
  if (S.busy[name]) return null;
  S.busy[name] = true; draw();
  try { const out = await work(); if (done) say(typeof done === 'function' ? done(out) : done, S.view.undo && /^(items|move|put|take-off|keep|beds|printers|advice)/.test(name) ? { label: L('Deshacer', 'Undo'), run: undo } : null); await load(true); return out; }
  catch (error) { S.toast = { text: error.message, bad: true }; clearTimeout(say.timer); say.timer = setTimeout(() => { S.toast = null; draw(); }, 8000); load(true); return null; } finally { delete S.busy[name]; draw(); }
}
let undoing = Promise.resolve();
const undo = () => (undoing = undoing.then(() => act('undo', () => ask('undo', {}), (r) => `${L('Deshecho', 'Undone')}: ${pick(r.undone)}`)).then(() => { if (S.toast) S.toast.action = null; draw(); }));

function openBed(id, go = true) { S.bed = id; S.piece = null; S.item = null; S.marks = null; S.faults = new Set(); if (go) location.hash = `#/cama/${id}`; root.dataset.ve = innerWidth < 761 ? 'centro' : ''; draw(); }
function openItem(id) { S.item = id; S.piece = null; location.hash = `#/pieza/${id}`; if (innerWidth < 761) root.dataset.ve = 'inspector'; draw(); }
function route() {
  const [, kind, id] = location.hash.split('?')[0].split('/');
  if (kind === 'cama' && id) { S.tab = 'plan'; if (S.view?.beds.some((b) => b.id === id)) { S.bed = id; S.item = null; } else if (S.view) { S.tab = 'done'; history(); } } else if (kind === 'pieza' && id) { S.tab = 'plan'; S.item = id; } else if (['rollos', 'hechas', 'impresoras'].includes(kind)) S.tab = { rollos: 'spools', hechas: 'done', impresoras: 'printers' }[kind];
  if (S.tab === 'done') history();
  draw();
}
const goTab = (tab) => { location.hash = { plan: '#/', spools: '#/rollos', done: '#/hechas', printers: '#/impresoras' }[tab]; S.tab = tab; root.dataset.ve = ''; if (tab === 'done') history(); draw(); };
const history = async () => { S.history = await ask(`history?q=${encodeURIComponent(S.q)}`).catch(() => null); draw(); };

// ---------------------------------------------------------------- small parts
const swatch = (hex, title) => h('i', { class: 'swatch', style: { background: hex || 'transparent' }, title: title || hex || L('Cualquier color', 'Any colour'), 'data-look': 'data' });
const btn = (label, onclick, more = {}) => h('button', { type: 'button', class: `h-btn ${more.class || ''}`, onclick, disabled: more.disabled || null, title: more.title || null, 'aria-pressed': more.pressed === undefined ? null : String(more.pressed), 'aria-label': more.label || null }, more.icon && icon(more.icon), label);
const fact = (name, value, bad) => value !== null && value !== undefined && value !== '' && h('div', { class: `h-dato fact${bad ? ' bad' : ''}` }, h('span', name), h('span', value));
function picture(item, side = 36) {
  const s = shapeOf(item.sha256, draw), c = tone((item.colours_shown || [])[0]);
  return h('span', { class: 'mini', style: { width: `${side}px`, height: `${side}px`, '--tone': c }, 'data-look': 'content' }, s?.picture && h('img', { src: s.picture, alt: '', draggable: 'false' }));
}
const spoolName = (s) => s.name || `${s.material} ${pick(s.colour_name)}`;

// ---------------------------------------------------------------- the queue
function queue() {
  const V = S.view, words = S.q.toLowerCase().split(/\s+/).filter(Boolean), rows = V.items.filter((i) => words.every((w) => i.title.toLowerCase().includes(w)));
  return h('aside', { class: 'h-lateral h-panel', ondragover: (e) => { if (e.dataTransfer.types.includes('Files') || S.drag) e.preventDefault(); }, ondrop: dropFiles },
    h('div', { class: 'find' }, h('input', { class: 'h-campo', type: 'search', placeholder: L('Buscar pieza', 'Find a piece'), value: S.q, 'aria-label': L('Buscar pieza', 'Find a piece'), oninput: (e) => { S.q = e.target.value; draw(); } })),
    h('div', { class: 'h-rueda' }, rows.map((i) => {
      const watch = i.warnings.length + i.advice.advice.length, left = i.copies - i.done;
      return h('button', { key: i.id, class: 'h-fila piece-row', 'aria-selected': String(S.item === i.id), draggable: 'true', 'data-hoard-thing': i.uri, 'data-hoard-type': 'print', 'data-hoard-title': i.title, 'data-hoard-drag': 'off', onclick: () => openItem(i.id),
        ondragstart: (e) => { e.dataTransfer.setData('application/x-print-item', i.id); e.dataTransfer.setData('application/x-hoard-thing', JSON.stringify([{ uri: i.uri, title: i.title, type: 'print' }])); S.carry = i; } },
      picture(i), h('span', { class: 'h-crece' }, h('b', i.title), h('small', i.copies > 1 ? `${left} ${L('de', 'of')} ${i.copies}, ` : '', i.material, i.due ? h('em', { class: i.late ? 'late' : '' }, `, ${L('para', 'for')} ${when(i.due, V.now)}`) : '')),
      watch > 0 && h('span', { class: `watch${i.advice.advice.length ? ' on' : ''}`, title: [...i.advice.advice.map((a) => `${pick(a.fault_name)}: ${pick(a.words)}`), ...i.warnings.map(pick)].join('\n') }, icon(I.warn, 14)));
    }), !rows.length && h('div', { class: 'h-vacio' }, h('b', S.q ? L(`Ninguna pieza con «${S.q}»`, `No piece with “${S.q}”`) : L('La cola está vacía', 'The queue is empty')), S.q ? btn(L('Borrar la búsqueda', 'Clear the search'), () => { S.q = ''; draw(); }) : btn(L('Añadir pieza', 'Add a piece'), addPiece))));
}
function dropFiles(e) {
  const id = e.dataTransfer.getData('application/x-print-piece');
  if (e.dataTransfer.files?.length) { e.preventDefault(); addFiles(e.dataTransfer.files); } else if (id) { e.preventDefault(); takeOff([id]); }
}
async function addFiles(files, wishes = {}) {
  const form = new FormData();
  for (const f of files) form.append('files', f, f.name);
  form.append('wishes', JSON.stringify(wishes));
  const out = await act('items', () => ask('items', form), (r) => { const bad = r.files.filter((f) => !f.ok); return bad.length ? `${bad[0].name}: ${bad[0].error}` : r.files.length > 1 ? L(`${r.files.length} piezas en la cola`, `${r.files.length} pieces queued`) : L('En la cola', 'Queued'); });
  if (out?.files?.[0]?.item) openItem(out.files[0].item.id);
}
const takeOff = (ids) => act('take-off', () => ask('take-off', { pieces: ids }), L('De vuelta a la cola', 'Back in the queue')).then(() => { S.piece = null; draw(); });

// ---------------------------------------------------------------- moving pieces on the bed
let svg = null;
const toBed = (e, printer) => { const p = svg.createSVGPoint(); p.x = e.clientX; p.y = e.clientY; const q = p.matrixTransform(svg.getScreenCTM().inverse()); return { x: q.x, y: printer.bed[1] - q.y }; };
const change = {
  svg: (el) => { svg = el; },
  start(e, p, b) {
    if (e.button) return;
    const printer = printerOf(bedNow().printer_id), from = toBed(e, printer), id = p.id, bed = S.bed;
    let moved = false;
    const go = (ev) => { const at = toBed(ev, printer); if (!moved && Math.hypot(at.x - from.x, at.y - from.y) < 1.5) return; moved = true; S.drag = { id, moved: { [id]: { x: Math.round(p.x + at.x - from.x), y: Math.round(p.y + at.y - from.y) } }, over: document.elementFromPoint(ev.clientX, ev.clientY)?.closest('.block, .h-lateral') }; draw(); };
    const end = (ev) => { removeEventListener('pointermove', go); removeEventListener('pointerup', end); removeEventListener('pointercancel', end); const spot = S.drag?.moved[id]; const under = document.elementFromPoint(ev.clientX, ev.clientY);
      if (!moved) return;
      const other = under?.closest('.block'), back = under?.closest('.h-lateral');
      if (back) { S.drag = null; takeOff([id]); return; }
      if (other && other.dataset.hoardThing && !other.dataset.hoardThing.endsWith(bed)) { S.drag = null; const to = other.dataset.hoardThing.split('/').pop(); act('put', () => ask(`beds/${to}/put`, { piece: id }), L('Pasada a la otra cama', 'Moved to the other bed')); return; }
      send(bed, [{ id, ...spot }]); };
    addEventListener('pointermove', go); addEventListener('pointerup', end); addEventListener('pointercancel', end);
  },
  turn(e, p, b) {
    e.preventDefault(); e.stopPropagation();
    const printer = printerOf(bedNow().printer_id), item = items().get(p.item), shape = shapeOf(item.sha256, draw), bed = S.bed, cx = p.x + b.w / 2, cy = p.y + b.d / 2, from = toBed(e, printer), a0 = Math.atan2(from.y - cy, from.x - cx);
    let turn = p.turn, moved = false;
    const spot = () => { const n = boxOf(shape, turn); return { x: Math.round(cx - n.w / 2), y: Math.round(cy - n.d / 2), turn }; };
    const go = (ev) => { const at = toBed(ev, printer), step = ev.shiftKey ? 1 : 15; const d = ((Math.atan2(at.y - cy, at.x - cx) - a0) * 180) / Math.PI; if (Math.abs(d) > 2) moved = true; turn = (Math.round((p.turn + d) / step) * step + 720) % 360; S.drag = { id: p.id, moved: { [p.id]: spot() } }; draw(); };
    const end = () => { removeEventListener('pointermove', go); removeEventListener('pointerup', end); if (!moved) { turn = (p.turn + 45) % 360; } send(bed, [{ id: p.id, ...spot() }]); };
    addEventListener('pointermove', go); addEventListener('pointerup', end);
  },
  over(e) {
    const item = S.carry; if (!item && !e.dataTransfer.types.includes('Files')) return;
    e.preventDefault();
    if (item) { const at = toBed(e, printerOf(bedNow().printer_id)), s = item.size || [20, 20]; S.ghost = { x: at.x, y: at.y, w: s[0], d: s[1] }; draw(); }
  },
  leave() { S.ghost = null; draw(); },
  drop(e) {
    e.preventDefault(); const item = S.carry, at = S.ghost; S.carry = null; S.ghost = null;
    if (e.dataTransfer.files?.length) { addFiles(e.dataTransfer.files); return; }
    if (item && at) act('put', () => ask(`beds/${S.bed}/put`, { item: item.id, x: Math.round(at.x - at.w / 2), y: Math.round(at.y - at.d / 2) }), L('Puesta en la cama', 'On the bed'));
  },
};
async function send(bed, pieces) {
  const local = S.view.beds.find((b) => b.id === bed);
  for (const p of pieces) Object.assign(local.pieces.find((q) => q.id === p.id), p);
  S.drag = null; draw();
  await act('move', () => ask(`beds/${bed}/move`, { pieces }));
}
function nudge(e) {
  const bed = bedNow(), p = bed?.pieces.find((q) => q.id === S.piece);
  if (!p || S.dialog || e.target.closest('input,select,textarea') || e.ctrlKey || e.metaKey || e.altKey || !['planned', 'ready'].includes(bed.status)) return;
  const step = e.shiftKey ? 10 : 1, by = { ArrowLeft: [-step, 0], ArrowRight: [step, 0], ArrowUp: [0, step], ArrowDown: [0, -step] }[e.key];
  if (by) { e.preventDefault(); p.x += by[0]; p.y += by[1]; draw(); clearTimeout(nudge.timer); nudge.timer = setTimeout(() => send(bed.id, [{ id: p.id, x: p.x, y: p.y, turn: p.turn }]), 450); } else if (e.key.toLowerCase() === 'r') turnBy(e.shiftKey ? -45 : 45); else if (e.key === 'Delete' || e.key === 'Backspace') { e.preventDefault(); takeOff([p.id]); }
}
function turnBy(deg) {
  const bed = bedNow(), p = bed.pieces.find((q) => q.id === S.piece), shape = shapeOf(items().get(p.item).sha256, draw), a = boxOf(shape, p.turn), turn = (p.turn + deg + 360) % 360, b = boxOf(shape, turn);
  send(bed.id, [{ id: p.id, x: Math.round(p.x + (a.w - b.w) / 2), y: Math.round(p.y + (a.d - b.d) / 2), turn }]);
}

// ---------------------------------------------------------------- the middle: bed and week
/** The scale somebody chose, or the one that fills the width with the whole plan. */
function scale() {
  if (S.scale) return S.scale;
  const V = S.view, hours = (Math.max(V.now + 30 * 3600, ...V.beds.map((b) => b.end || b.progress?.ends || 0)) - V.now) / 3600 + 6;
  return Math.round(Math.max(innerWidth > 760 ? 13 : 28, Math.min(44, (innerWidth - (innerWidth > 760 ? 740 : 110)) / hours)));
}
function middle() {
  const V = S.view, bed = bedNow(), printer = bed && printerOf(bed.printer_id), live = bed && ['printing', 'paused'].includes(bed.status);
  if (!V.printers.length) return h('main', { class: 'h-centro' }, h('div', { class: 'h-vacio' }, h('b', L('Falta decir qué impresora tienes', 'Say which printer you have')), L('El plan reparte las piezas según su cama, sus colores y tus horas.', 'The plan shares the pieces out by its bed, its colours and your hours.'), btn(L('Añadir impresora', 'Add a printer'), () => editPrinter(), { class: 'h-btn-1' })));
  const used = bed ? bed.filament || bed.figures.filaments || [] : [], colours = Object.fromEntries(used.map((f) => [f.colour || '', f.colour_shown || f.colour]));
  if (!colours[''] && used.length) colours[''] = used[0].colour_shown || used[0].colour;                  // a piece of any colour takes the one of its bed
  const chosen = S.piece && bed?.pieces.find((p) => p.id === S.piece), item = chosen && items().get(chosen.item);
  return h('main', { class: 'h-centro' },
    bed ? h('div', { class: 'h-herr' }, h('b', { class: 'h-corta' }, printer.name), h('span', { class: 'h-sub h-corta h-crece' }, `${bed.pieces.length} ${bed.pieces.length === 1 ? L('pieza', 'piece') : L('piezas', 'pieces')}, ${bed.material}, ${L('capa de', 'layers of')} ${num(bed.layer_mm, 2)} mm`),
      bed.slicing && h('span', { class: 'h-carga' }, L('Laminando', 'Slicing')), V.planning && h('span', { class: 'h-carga' }, L('Repartiendo', 'Sharing out')),
      live && printer.camera && btn(L('Cámara', 'Camera'), () => { S.show = S.show === 'camera' ? '' : 'camera'; draw(); }, { class: 'h-btn-s', pressed: S.show === 'camera', icon: I.cam })) : h('div', { class: 'h-herr' }, V.planning ? h('span', { class: 'h-carga' }, L('Repartiendo', 'Sharing out')) : h('b', L('Camas', 'Beds'))),
    h('div', { class: 'bench' }, bed ? (live && S.show === 'camera' ? h('img', { class: 'camera', src: `/api/print/printers/${printer.id}/camera?t=${S.camera}`, alt: L('Cámara', 'Camera') }) : bedView({ bed, printer, items: items(), colours, chosen: S.piece, select: (id) => { S.piece = id; S.item = id ? bed.pieces.find((p) => p.id === id).item : null; draw(); }, change, redraw: draw, marks: S.marks, mark: S.marks && ((id) => { S.marks[id] = !S.marks[id]; draw(); }), drag: S.drag, ghost: S.ghost }))
      : h('div', { class: 'h-vacio' }, h('b', V.items.length ? L('Ninguna cama en el plan', 'No bed in the plan') : L('Nada que imprimir', 'Nothing to print')), btn(L('Añadir pieza', 'Add a piece'), addPiece)),
    item && ['planned', 'ready'].includes(bed.status) && !bed.whole && !S.drag && h('div', { class: 'h-flot h-suelto', role: 'toolbar', 'aria-label': item.title }, h('b', item.title), btn(L('Girar', 'Turn'), () => turnBy(45), { class: 'h-btn-0', icon: I.turn }), h('kbd', { class: 'h-tecl' }, 'R'), btn(L('A la cola', 'To the queue'), () => takeOff([S.piece]), { class: 'h-btn-0', icon: I.back }), h('kbd', { class: 'h-tecl' }, L('Supr', 'Del')), btn('', () => { S.piece = null; draw(); }, { class: 'h-btn-0 h-btn-i', icon: I.close, label: L('Cerrar', 'Close') }))),
    timeline({ view: V, scale: scale(), chosen: S.bed, open: openBed, hover: S.hover, over: laneOver, drop: laneDrop, printerMenu: () => goTab('printers') }));
}
function laneOver(e, where) {
  const t = e.dataTransfer.types; if (!t.includes('application/x-print-item') && !t.includes('application/x-print-bed')) return;
  e.preventDefault(); e.stopPropagation(); const id = where.bed || where.printer; if (S.hover !== id) { S.hover = id; draw(); }
}
function laneDrop(e, where) {
  const item = e.dataTransfer.getData('application/x-print-item'), moved = e.dataTransfer.getData('application/x-print-bed'); S.hover = null; S.carry = null;
  if (!item && !moved) return; e.preventDefault(); e.stopPropagation();
  if (item && where.bed) act('put', () => ask(`beds/${where.bed}/put`, { item }), L('Puesta en esa cama', 'On that bed')).then((r) => r && openBed(where.bed));
  else if (item) act('beds', () => ask('beds', { item, printer: where.printer, copies: Math.max(1, Math.min(20, S.view.items.find((i) => i.id === item).pending)) }), L('Cama nueva', 'New bed')).then((r) => r && openBed(r.bed.id));
  else if (where.bed && where.bed !== moved) { const to = S.view.beds.find((b) => b.id === where.bed), from = S.view.beds.find((b) => b.id === moved); act('keep', () => ask(`beds/${moved}/keep`, { ...(to.printer_id !== from.printer_id ? { printer: to.printer_id } : {}), before: where.bed }), L('Va antes', 'It goes first')); } else if (where.printer && S.view.beds.find((b) => b.id === moved)?.printer_id !== where.printer) act('keep', () => ask(`beds/${moved}/keep`, { printer: where.printer }), L('Cambiada de impresora', 'Moved to the other printer'));
}

// ---------------------------------------------------------------- the inspector
function checkOf(bed) {
  if (!(bed.id in S.checks)) { S.checks[bed.id] = null; ask(`beds/${bed.id}/check`).then((c) => { S.checks[bed.id] = c; draw(); }).catch(() => {}); }
  return S.checks[bed.id];
}
const said = (rows, bad) => rows.map((n) => h('p', { class: `note${bad ? ' bad' : ''}` }, icon(I.warn, 14), h('span', pick(n))));
function filamentRows(bed) {
  const V = S.view, open = ['planned', 'ready'].includes(bed.status), spools = V.spools;
  return (bed.filament || bed.figures.filaments).map((f, n) => {
    const fits = spools.filter((s) => s.material === f.material), spool = spools.find((s) => s.id === f.spool);
    return h('div', { class: 'spool-row' }, swatch(f.colour_shown || f.colour || spool?.colour), h('div', { class: 'h-crece' },
      open && fits.length ? h('select', { class: 'h-sel', 'aria-label': L('Rollo', 'Spool'), value: f.spool || '', onchange: (e) => act('keep', () => ask(`beds/${bed.id}/keep`, { spools: { [n]: e.target.value } })) }, !f.spool && h('option', { value: '' }, `${f.material} ${L('sin rollo', 'without a spool')}`), fits.map((s) => h('option', { value: s.id, selected: s.id === f.spool || null }, `${spoolName(s)}, ${grams(s.left_g)}`))) : h('span', spool ? spoolName(spool) : f.material),
      f.enough === false ? h('small', { class: 'bad' }, f.before === null ? L('No hay ninguno', 'There is none') : L(`Faltan ${grams(f.grams - f.before)}`, `${grams(f.grams - f.before)} short`), f.others?.length ? btn(L(`Usar ${spoolName(spools.find((s) => s.id === f.others[0]))}`, `Use ${spoolName(spools.find((s) => s.id === f.others[0]))}`), () => act('keep', () => ask(`beds/${bed.id}/keep`, { spools: { [n]: f.others[0] } })), { class: 'h-btn-0 h-btn-s' }) : f.together ? L(', juntando rollos llega', ', all together would do') : '')
        : open && f.after !== null && f.after !== undefined && h('small', L(`Quedarán ${grams(f.after)}`, `${grams(f.after)} will be left`))), h('b', { class: 'h-num' }, grams(bed.spent?.[n] ?? f.grams)));
  });
}
function bedPanel(bed) {
  const V = S.view, p = printerOf(bed.printer_id), f = bed.figures, open = ['planned', 'ready'].includes(bed.status), live = ['printing', 'paused'].includes(bed.status), check = open && checkOf(bed), state = p.live || {};
  const late = [...new Set(bed.pieces.map((q) => items().get(q.item)).filter((i) => i?.due && (bed.end || 0) > i.due))];
  const can = V.slicer && p.profile && !bed.whole, ready = bed.status === 'ready';
  return h('aside', { class: 'h-inspector h-panel' }, h('div', { class: 'h-panel-cab' }, h('button', { class: 'h-btn h-btn-0 h-btn-i only-small', onclick: () => { root.dataset.ve = ''; draw(); }, 'aria-label': L('Volver', 'Back') }, icon(I.back)), h('span', { class: 'h-corta h-crece', title: bed.title }, bed.title), bed.fixed && open && !ready && h('span', { class: 'h-ins', title: L('El plan no la cambia', 'The plan leaves it as it is') }, L('Fijada', 'Kept'))),
    h('div', { class: 'h-rueda body' },
      live && h('div', { class: 'live' }, h('div', { class: 'h-prog', style: { '--v': bed.progress.progress } }), h('div', { class: 'big' }, h('b', `${Math.round(bed.progress.progress * 100)} %`), h('span', bed.progress.over ? L('Ya debería haber acabado', 'It should be over by now') : `${L('quedan', 'left')} ${lasts(bed.progress.remaining)}, ${L('acaba', 'ends')} ${when(bed.progress.ends, V.now)}`))),
      live && bed.live_photo && S.show !== 'camera' && h('button', { class: 'peek', title: L('Ver la cámara en grande', 'See the camera larger'), onclick: () => { S.show = 'camera'; S.camera = Date.now(); root.dataset.ve = ''; draw(); } }, h('img', { src: bed.live_photo, alt: L('Lo que ve la cámara', 'What the camera sees') })),
      live && state.nozzle !== undefined && fact(L('Boquilla', 'Nozzle'), `${num(state.nozzle)} °C`), live && state.bed !== undefined && fact(L('Cama', 'Bed'), `${num(state.bed)} °C`), live && state.message && said([{ es: state.message, en: state.message }], true),
      open && fact(L('Empieza', 'Starts'), when(bed.start, V.now)), open && fact(L('Acaba', 'Ends'), `${when(bed.end, V.now)}${bed.attended ? '' : `, ${L('se quita', 'taken off')} ${when(bed.clear, V.now)}`}`),
      !live && fact(L('Dura', 'Takes'), `${lasts(bed.real_s || f.seconds)}${f.source === 'model' && open ? ` ${L('(calculado)', '(worked out)')}` : ''}`), late.length > 0 && said([{ es: `Tarde para ${list(late.map((i) => i.title))}`, en: `Late for ${list(late.map((i) => i.title))}` }], true),
      h('h3', L('Filamento', 'Filament')), filamentRows(bed), f.purge_g > 0.5 && fact(L('Purga', 'Purge'), `${grams(f.purge_g)}${f.changes > 0 ? `, ${num(f.changes)} ${f.changes === 1 ? L('cambio de color', 'colour change') : L('cambios de color', 'colour changes')}` : ''}`), f.support_g > 0.5 && fact(L('Soportes', 'Supports'), grams(f.support_g)),
      h('h3', L('Coste', 'Cost')), fact(L('Material', 'Filament'), money(bed.cost.material, bed.cost.currency)), fact(L('Luz', 'Electricity'), money(bed.cost.electricity, bed.cost.currency)), fact(L('Máquina', 'Machine'), money(bed.cost.machine, bed.cost.currency)), bed.cost.labour > 0 && fact(L('Manos', 'Labour'), money(bed.cost.labour, bed.cost.currency)), bed.cost.failures > 0 && fact(L('Fallos', 'Failures'), money(bed.cost.failures, bed.cost.currency)),
      h('div', { class: 'h-dato fact total' }, h('span', L('Total', 'Total')), h('b', money(bed.cost.total, bed.cost.currency))),
      open && h('div', { class: 'h-dato' }, h('span', L('Impresora', 'Printer')), h('select', { class: 'h-sel', value: bed.printer_id, 'aria-label': L('Impresora', 'Printer'), onchange: (e) => act('keep', () => ask(`beds/${bed.id}/keep`, { printer: e.target.value }), L('Cambiada de impresora', 'Moved to the other printer')) }, V.printers.map((q) => h('option', { value: q.id, selected: q.id === bed.printer_id || null }, q.name)))),
      open && !bed.whole && h('label', { class: 'h-dato' }, h('span', L('Dejarla así', 'Keep it so')), h('input', { type: 'checkbox', class: 'h-int', checked: bed.fixed, onchange: (e) => act('keep', () => ask(`beds/${bed.id}/keep`, { fixed: e.target.checked })) })),
      bed.slice_error && said([bed.slice_said || { es: bed.slice_error, en: bed.slice_error }], true), check && [said(check.blocks.filter((b) => b.code !== 'not_sliced' && b.code !== 'busy'), true), said(check.notes)], (bed.warnings || []).length > 0 && said(bed.warnings)),
    ['finished', 'failed'].includes(bed.status) ? resultForm(bed) : h('div', { class: 'foot' }, footOf(bed, p, { can, ready, check, live })));
}
function footOf(bed, p, { can, ready, check, live }) {
  const name = `run-${bed.id}`, busy = S.busy[name] || bed.slicing;
  if (live) return [bed.by_hand ? null : btn(bed.status === 'paused' ? L('Seguir', 'Resume') : L('Pausar', 'Pause'), () => act(name, () => post(`beds/${bed.id}/${bed.status === 'paused' ? 'resume' : 'pause'}`)), { disabled: busy }), btn(L('Cancelar la impresión', 'Cancel the print'), () => confirmIt({ title: L('¿Cancelar la impresión?', 'Cancel the print?'), text: L(`Se pierde lo que lleva: ${Math.round(bed.progress.progress * 100)} %.`, `What is done is lost: ${Math.round(bed.progress.progress * 100)} %.`), yes: L('Cancelar la impresión', 'Cancel the print'), run: () => act(name, () => post(`beds/${bed.id}/cancel`)) }), { class: 'h-btn-x', disabled: busy }), bed.by_hand && btn(L('Ha terminado', 'It has ended'), () => act(name, () => post(`beds/${bed.id}/finish`)), { class: 'h-btn-1', disabled: busy })];
  const blocked = check?.blocks.filter((b) => b.code !== 'not_sliced') || [], short = blocked.length === 1 && blocked[0].code === 'filament', wait = blocked.find((b) => b.code === 'busy');
  const slice = can && !ready && btn(bed.slicing || S.busy[`slice-${bed.id}`] ? L('Laminando', 'Slicing') : L('Laminar', 'Slice'), () => act(`slice-${bed.id}`, () => post(`beds/${bed.id}/slice`), (r) => L(`Laminada: ${lasts(r.bed.figures.seconds)}, ${grams(r.bed.figures.grams)}`, `Sliced: ${lasts(r.bed.figures.seconds)}, ${grams(r.bed.figures.grams)}`)), { class: p.remote ? 'h-btn-1' : '', disabled: busy || S.busy[`slice-${bed.id}`] });
  const more = btn('', (e) => menu(e, [[L('Abrir en el laminador', 'Open in the slicer'), () => act('open', () => post(`beds/${bed.id}/open`), (r) => L(`Abriendo en ${r.slicer}`, `Opening in ${r.slicer}`))], ready && [L('Descargar el G-code', 'Download the G-code'), () => { location.href = scoped(`/api/print/beds/${bed.id}/file/gcode`); }], !bed.whole && [L('Descargar la cama en 3MF', 'Download the bed as 3MF'), () => { location.href = scoped(`/api/print/beds/${bed.id}/file/project`); }], !bed.whole && ready && [L('Laminar otra vez', 'Slice again'), () => act(`slice-${bed.id}`, () => post(`beds/${bed.id}/slice`), L('Laminada', 'Sliced'))], null, !bed.whole && [L('Devolver todas a la cola', 'Send them all back to the queue'), () => takeOff(bed.pieces.map((q) => q.id))]]), { class: 'h-btn-i', icon: I.dots, label: L('Más', 'More') });
  const start = (force) => act(name, () => ask(`beds/${bed.id}/start`, { force }), p.remote ? L(`En marcha en ${p.name}`, `Printing on ${p.name}`) : L('Apuntada: imprimiendo', 'Noted: printing'));
  const launch = (p.remote ? ready : true) && btn(p.remote ? L('Imprimir', 'Print') : L('Ya está imprimiendo', 'It is printing now'), () => (short ? confirmIt({ title: L('No llega el filamento', 'The filament does not reach'), text: pick(blocked[0]), yes: L('Imprimir de todas formas', 'Print anyway'), run: () => start(true) }) : p.remote ? confirmIt({ title: L(`¿Imprimir en ${p.name}?`, `Print on ${p.name}?`), text: `${bed.title}. ${lasts(bed.figures.seconds)}, ${grams(bed.figures.grams)}.`, yes: L('Imprimir', 'Print'), good: true, run: () => start(false) }) : start(false)), { class: 'h-btn-1', disabled: busy || !check || (blocked.length > 0 && !short), title: wait ? pick(wait) : null });
  return [more, slice, launch, wait && h('p', { class: 'note' }, pick(wait))];
}
const STOPPED = { idle: L('Dejó de imprimir sin decir por qué', 'It stopped printing without saying why'), stopped: L('La pararon en la impresora', 'It was stopped at the printer'), error: L('La impresora da un error', 'The printer reports an error'), other_file: L('La impresora está con otro archivo', 'The printer is busy with another file') };
function resultForm(bed) {
  const V = S.view, bad = S.marks && Object.values(S.marks).filter(Boolean).length, name = `result-${bed.id}`;
  const send = (body) => { const form = new FormData(); form.append('result', JSON.stringify({ ...body, note: S.note || '' })); if (S.photo) form.append('photo', S.photo); return act(name, () => ask(`beds/${bed.id}/result/form`, form), (r) => (r.again ? L(`${r.again} de vuelta a la cola`, `${r.again} back in the queue`) : L('Apuntado', 'Noted'))).then((r) => { S.marks = null; S.faults = new Set(); S.note = ''; S.photo = null; if (r?.advice?.some((a) => a.advice.length)) S.dialog = { kind: 'advice', rows: r.advice.filter((a) => a.advice.length) }; draw(); }); };
  return h('div', { class: 'result' }, h('b', bed.status === 'failed' ? L(`Se paró al ${Math.round((bed.progress.progress || 0) * 100)} %`, `It stopped at ${Math.round((bed.progress.progress || 0) * 100)} %`) : L('¿Cómo ha salido?', 'How did it come out?')), bed.message && bed.message !== 'cancelled' && h('small', STOPPED[bed.message] || bed.message),
    bed.photo && !S.marks && h('img', { src: bed.photo, alt: L('Última imagen de la cámara', 'Last picture of the camera') }),
    S.marks && [bed.pieces.length > 1 && h('small', bad ? L(`${bad} con fallo. Pulsa en la cama las que han salido mal.`, `${bad} went wrong. Tap the bad ones on the bed.`) : L('Pulsa en la cama las que han salido mal', 'Tap the bad ones on the bed')),
      h('div', { class: 'faults' }, Object.entries(V.faults).map(([k, v]) => h('label', h('input', { type: 'checkbox', class: 'h-cas', checked: S.faults.has(k), onchange: (e) => { e.target.checked ? S.faults.add(k) : S.faults.delete(k); draw(); } }), pick(v))))],
    h('div', { class: 'more' }, h('input', { class: 'h-campo', placeholder: L('Nota', 'Note'), 'aria-label': L('Nota', 'Note'), value: S.note || '', oninput: (e) => { S.note = e.target.value; } }), h('label', { class: 'h-btn' }, icon(I.cam), S.photo ? L('Foto puesta', 'Picture added') : L('Foto', 'Picture'), h('input', { type: 'file', accept: 'image/*', capture: 'environment', hidden: true, onchange: (e) => { S.photo = e.target.files[0]; draw(); } }))),
    h('div', { class: 'h-pie' }, S.marks ? [btn(L('Volver', 'Back'), () => { S.marks = null; draw(); }), btn(L('Apuntar el fallo', 'Write down the fault'), () => { const pieces = Object.fromEntries(bed.pieces.map((p) => [p.id, S.marks[p.id] ? [...(S.faults.size ? S.faults : ['other'])] : 'ok'])); send({ result: bad === bed.pieces.length ? 'failed' : 'partly', pieces }); }, { class: 'h-btn-1', disabled: !bad || !S.faults.size || S.busy[name] })]
      : [btn(L('Algo ha fallado', 'Something failed'), () => { S.marks = Object.fromEntries(bed.pieces.map((p) => [p.id, bed.pieces.length === 1 || bed.status === 'failed'])); draw(); }), btn(L('Ha salido bien', 'It came out well'), () => send({ result: 'ok' }), { class: 'h-btn-1', disabled: S.busy[name] })]));
}
function adviceRows(item, rows) {
  return rows.map((a) => h('div', { class: 'advice' }, h('b', `${pick(a.words)[0].toUpperCase()}${pick(a.words).slice(1)}`), h('small', a.source === 'worked' ? `${pick(a.fault_name)}: ${L(`así salió bien ${a.times} de ${a.of}`, `it came out well ${a.times} of ${a.of} times`)}${a.same_piece ? '' : L(` en «${a.piece}»`, ` on “${a.piece}”`)}` : `${pick(a.fault_name)}: ${L('lo primero que se prueba', 'the usual first step')}`),
    h('div', btn(L('Aplicar', 'Apply'), () => act(`advice-${item}`, () => ask(`items/${item}/advice`, { change: a.change }), L('Aplicado', 'Applied')).then(closeAdvice), { class: 'h-btn-s' }), btn(L('No', 'No'), () => act(`advice-${item}`, () => ask(`items/${item}/advice`, { change: a.change, accept: false })).then(closeAdvice), { class: 'h-btn-0 h-btn-s' }))));
}
const closeAdvice = () => { if (S.dialog?.kind === 'advice') { S.dialog = null; draw(); } };
const FIELDS = [['layer_mm', L('Capa', 'Layer'), 'mm', 0.04], ['walls', L('Paredes', 'Walls'), '', 1], ['infill_pct', L('Relleno', 'Infill'), '%', 5], ['brim_mm', L('Borde', 'Brim'), 'mm', 1], ['nozzle_c', L('Boquilla', 'Nozzle'), '°C', 5], ['bed_c', L('Cama', 'Bed'), '°C', 5], ['speed_pct', L('Velocidad', 'Speed'), '%', 10], ['support_gap_mm', L('Hueco de soporte', 'Support gap'), 'mm', 0.02]];
function itemPanel(i) {
  const V = S.view, put = (values, text) => act('items', () => ask(`items/${i.id}`, values, 'PATCH'), text), size = i.size ? i.size.map((v) => num(v, v < 10 && Math.abs(v - Math.round(v)) > 0.04 ? 1 : 0)).join(' × ') : '';
  const setting = (k, v) => put({ settings: { [k]: v === '' ? null : v } });
  return h('aside', { class: 'h-inspector h-panel' }, h('div', { class: 'h-panel-cab' }, h('button', { class: 'h-btn h-btn-0 h-btn-i', onclick: () => { S.item = null; S.piece = null; root.dataset.ve = ''; draw(); }, 'aria-label': L('Volver a la cama', 'Back to the bed') }, icon(I.back)), h('span', { class: 'h-corta h-crece', title: i.title }, i.title)),
    h('div', { class: 'h-rueda body' }, h('div', { class: 'shown' }, picture(i, 104), h('div', fact(L('Medidas', 'Size'), size && `${size} mm`), fact(L('Cada una', 'Each'), `${lasts(i.seconds)}, ${grams(i.grams)}`), fact(L('Lista', 'Ready'), i.ready_at ? when(i.ready_at, V.now) : i.pending ? L('sin sitio', 'no room') : '', i.late))),
      i.advice.advice.length > 0 && adviceRows(i.id, i.advice.advice), said(i.warnings), i.advice.faults.length > 0 && h('small', { class: 'h-sub' }, `${L('Le ha pasado', 'It has had')}: ${list(i.advice.faults.slice(0, 3).map((f) => `${pick(f.name).toLowerCase()} (${f.times})`))}`),
      h('label', { class: 'h-dato' }, h('span', L('Copias', 'Copies')), h('input', { key: `c${i.id}`, class: 'h-campo', type: 'number', min: Math.max(1, i.done), max: 500, value: i.copies, onchange: (e) => put({ copies: Number(e.target.value) }) })), i.done > 0 && fact(L('Hechas', 'Printed'), String(i.done)),
      h('label', { class: 'h-dato' }, h('span', L('Para', 'For')), h('input', { key: `d${i.id}`, class: 'h-campo', type: 'datetime-local', value: forInput(i.due), onchange: (e) => put({ due: e.target.value || null }) })),
      h('div', { class: 'h-dato' }, h('span', L('Prioridad', 'Priority')), h('div', { class: 'h-seg', role: 'group', 'aria-label': L('Prioridad', 'Priority') }, [[-1, L('Luego', 'Later')], [0, L('Normal', 'Normal')], [1, L('Antes', 'Sooner')]].map(([v, t]) => h('button', { type: 'button', 'aria-pressed': String(Math.min(1, i.priority) === v), onclick: () => put({ priority: v }) }, t)))),
      h('label', { class: 'h-dato' }, h('span', L('Material', 'Plastic')), h('select', { class: 'h-sel', value: i.material, onchange: (e) => put({ material: e.target.value }) }, V.materials.map((m) => h('option', { value: m, selected: m === i.material || null }, m)))),
      h('div', { class: 'h-dato' }, h('span', i.colours_shown.length > 1 ? L('Colores', 'Colours') : L('Color', 'Colour')), h('div', { class: 'tints' }, i.colours_shown.map((c, n) => h('label', { class: 'tint', title: c || L('Cualquier color', 'Any colour') }, swatch(c), h('input', { type: 'color', value: c || '#c8c8c8', 'aria-label': `${L('Color', 'Colour')} ${n + 1}`, onchange: (e) => put({ colours: i.colours_shown.map((x, m) => (m === n ? e.target.value : x)) }) }))), i.colours_shown.length === 1 && i.colours_shown[0] && btn(L('Cualquiera', 'Any'), () => put({ colours: [] }), { class: 'h-btn-0 h-btn-s' }), !i.colours_shown[0] && h('span', { class: 'h-sub' }, L('Cualquiera', 'Any')))),
      h('h3', L('Ajustes', 'Settings')), h('div', { class: 'h-dato' }, h('span', L('Soportes', 'Supports')), h('div', { class: 'h-seg', role: 'group', 'aria-label': L('Soportes', 'Supports') }, [[null, L('Solos', 'Auto')], [true, L('Sí', 'Yes')], [false, L('No', 'No')]].map(([v, t]) => h('button', { type: 'button', 'aria-pressed': String((i.settings.supports ?? null) === v), onclick: () => setting('supports', v) }, t)))),
      h('div', { class: 'grid2' }, FIELDS.map(([k, name, unit, step]) => h('label', h('span', name), h('span', { class: 'unit' }, h('input', { key: `${i.id}${k}`, class: 'h-campo', type: 'number', step, value: i.settings[k] ?? '', placeholder: L('la suya', 'its own'), 'aria-label': name, onchange: (e) => setting(k, e.target.value === '' ? '' : Number(e.target.value)) }), unit)))),
      h('label', { class: 'h-dato' }, h('span', L('Nota', 'Note')), h('input', { key: `n${i.id}`, class: 'h-campo', value: i.note || '', onchange: (e) => put({ note: e.target.value }) })), i.source_uri && fact(L('Viene de', 'Comes from'), i.origin ? i.origin[0].toUpperCase() + i.origin.slice(1) : '')),
    h('div', { class: 'foot' }, btn(L('Quitar de la cola', 'Take off the queue'), () => put({ status: 'removed' }, L('Quitada de la cola', 'Taken off the queue')).then(() => { S.item = null; draw(); }), { class: 'h-btn-x' })));
}
function summary() {
  const V = S.view, end = Math.max(0, ...V.beds.map((b) => b.end || b.progress?.ends || 0)), total = V.beds.reduce((a, b) => a + (b.figures.grams || 0), 0);
  return h('aside', { class: 'h-inspector h-panel' }, h('div', { class: 'h-panel-cab' }, L('El plan', 'The plan')), h('div', { class: 'h-rueda body' }, V.beds.length > 0 && [fact(L('Acaba', 'Ends'), when(end, V.now)), fact(L('Camas', 'Beds'), String(V.beds.length)), fact(L('Filamento', 'Filament'), grams(total))], leftOut()));
}
const leftOut = () => S.view.left.length > 0 && [h('h3', L('Sin sitio', 'No room')), S.view.left.map((r) => h('p', { class: 'note bad' }, icon(I.warn, 14), h('span', pick(r.words), btn(L('Ver', 'See'), () => openItem(r.item), { class: 'h-btn-0 h-btn-s' }))))];

// ---------------------------------------------------------------- spools, what is done, printers
function buyBar() {
  const V = S.view; if (!V.buy.length) return null;
  return h('div', { class: 'h-aviso' }, h('span', { class: 'h-crece' }, L('Falta ', 'Missing: '), list(V.buy.map((b) => `${grams(b.grams)} ${L('de', 'of')} ${b.material} ${pick(b.colour_name)}`))), btn(L('A la lista de la compra', 'To the shopping list'), () => act('buy', () => ask('buy', { lines: V.buy }), L('En la lista de la compra', 'On the shopping list')), { class: 'h-btn-s', icon: I.cart, disabled: !V.home.ok, title: V.home.ok ? null : L('Home está apagado', 'Home is off') }));
}
function spools() {
  const V = S.view, after = {}, placed = V.spools.some((s) => s.location);
  for (const b of V.beds.filter((x) => ['planned', 'ready'].includes(x.status))) for (const f of b.filament || []) if (f.spool && f.after !== null) after[f.spool] = f.after;
  const where = Object.fromEntries(V.printers.flatMap((p) => (p.loaded || []).filter((s) => s.spool).map((s) => [s.spool, p.name])));
  return h('main', { class: 'h-centro wide' }, h('div', { class: 'h-herr' }, h('b', { class: 'h-crece' }, `${V.spools.length} ${V.spools.length === 1 ? L('rollo', 'spool') : L('rollos', 'spools')}, ${grams(V.spools.reduce((a, s) => a + s.left_g, 0))}`), !V.home.ok && V.home.reason !== 'not_asked' && h('span', { class: 'h-sub' }, L('Se guardan aquí hasta que se abra Home', 'Kept here until Home opens')), btn(L('Añadir rollo', 'Add a spool'), () => { S.dialog = { kind: 'spool', d: { material: V.preferences.material, colour: '#c8c8c8', left_g: 1000, total_g: 1000 } }; draw(); }, { class: 'h-btn-1', icon: I.plus })), buyBar(),
    h('div', { class: 'h-rueda' }, V.spools.length ? h('table', { class: 'h-tabla' }, h('thead', h('tr', [L('Rollo', 'Spool'), L('Material', 'Plastic'), L('Puesto en', 'Loaded in')].map((t, n) => h('th', { class: n ? 'opt' : '' }, t)), h('th', { class: 'h-num' }, L('Queda', 'Left')), h('th', { class: 'h-num' }, L('Tras el plan', 'After the plan')), placed && h('th', { class: 'opt' }, L('Dónde', 'Where')), h('th', { class: 'h-num opt' }, L('El kilo', 'Per kilo')))),
      h('tbody', V.spools.map((s) => h('tr', { key: s.id, tabindex: 0, 'data-hoard-thing': s.uri || null, onclick: () => { S.dialog = { kind: 'spool', d: { ...s } }; draw(); }, onkeydown: (e) => e.key === 'Enter' && e.currentTarget.click() }, h('td', h('span', { class: 'cell' }, swatch(s.colour), spoolName(s))), h('td', { class: 'opt' }, s.material), h('td', { class: 'opt' }, where[s.id] || ''), h('td', { class: 'h-num' }, h('span', { class: 'gauge' }, h('span', { class: 'h-prog h-neutro', style: { '--v': Math.min(1, s.left_g / (s.total_g || 1000)) } }), grams(s.left_g))), h('td', { class: `h-num${after[s.id] !== undefined && after[s.id] < 60 ? ' low' : ''}` }, after[s.id] === undefined ? '' : grams(after[s.id])), placed && h('td', { class: 'opt' }, s.location || ''), h('td', { class: 'h-num opt' }, s.price && s.total_g ? money((s.price / s.total_g) * 1000, V.preferences.money.currency) : ''))))) : h('div', { class: 'h-vacio' }, h('b', L('Ningún rollo apuntado', 'No spool written down')), L('Con ellos el plan sabe si llega el filamento y cuánto cuesta cada pieza.', 'With them the plan knows whether the filament reaches and what each piece costs.'))));
}
function done() {
  const H = S.history, T = H?.totals;
  return h('main', { class: 'h-centro wide' }, h('div', { class: 'h-herr' }, h('input', { class: 'h-campo short', type: 'search', placeholder: L('Buscar', 'Find'), 'aria-label': L('Buscar', 'Find'), value: S.q, oninput: (e) => { S.q = e.target.value; clearTimeout(done.timer); done.timer = setTimeout(history, 250); } }), T && h('span', { class: 'h-crece h-corta' }, L(`En ${T.days} días: ${T.pieces} piezas, ${T.failed} con fallo, ${grams(T.grams)}, ${num(T.hours)} h, ${money(T.cost, S.view.preferences.money.currency)}`, `In ${T.days} days: ${T.pieces} pieces, ${T.failed} failed, ${grams(T.grams)}, ${num(T.hours)} h, ${money(T.cost, S.view.preferences.money.currency)}`))),
    h('div', { class: 'h-rueda' }, H?.prints.length ? h('table', { class: 'h-tabla' }, h('thead', h('tr', h('th', ''), [L('Cama', 'Bed'), L('Impresora', 'Printer'), L('Acabó', 'Ended')].map((t, n) => h('th', { class: n ? 'opt' : '' }, t)), h('th', { class: 'h-num opt' }, L('Duró', 'Took')), h('th', { class: 'h-num opt' }, L('Gastó', 'Used')), h('th', { class: 'h-num opt' }, L('Costó', 'Cost')), h('th', L('Resultado', 'Result')))),
      h('tbody', H.prints.map((b) => h('tr', { key: b.id, 'data-hoard-thing': `hoard://vulcan/print/${b.id}`, 'data-hoard-title': b.title, tabindex: 0 }, h('td', { class: 'photo' }, b.photo ? h('a', { href: b.photo, target: '_blank', rel: 'noopener' }, h('img', { src: b.photo, alt: b.title, loading: 'lazy' })) : ''), h('td', b.title), h('td', { class: 'opt' }, b.printer), h('td', { class: 'opt' }, when(b.ended_at, S.view.now)), h('td', { class: 'h-num opt' }, lasts(b.seconds)), h('td', { class: 'h-num opt' }, grams(b.grams)), h('td', { class: 'h-num opt' }, money(b.cost.total, b.cost.currency)), h('td', b.failed ? h('span', { class: 'h-ins h-ins-x' }, `${b.good ? `${b.failed} ${L('de', 'of')} ${b.good + b.failed}: ` : ''}${list(b.faults.map((f) => pick(S.view.faults[f]).toLowerCase()))}`) : h('span', { class: 'h-ins h-ins-ok' }, L('Bien', 'Good'))))))) : h('div', { class: 'h-vacio' }, h('b', H ? L('Todavía no hay ninguna', 'None yet') : L('Leyendo', 'Reading')))));
}
const LINKS = { by_hand: L('Sin conexión', 'No connection'), moonraker: 'Klipper (Moonraker)', octoprint: 'OctoPrint', prusalink: 'PrusaLink', simulated: L('Simulada', 'Simulated') };
function printers() {
  const V = S.view, P = V.preferences;
  return h('main', { class: 'h-centro wide' }, h('div', { class: 'h-herr' }, h('b', { class: 'h-crece' }, L('Impresoras', 'Printers')), btn(L('Añadir impresora', 'Add a printer'), () => editPrinter(), { class: 'h-btn-1', icon: I.plus })),
    h('div', { class: 'h-rueda' }, h('table', { class: 'h-tabla' }, h('thead', h('tr', [L('Nombre', 'Name'), L('Cama', 'Bed'), L('Puesto', 'Loaded'), L('Conexión', 'Connection'), L('Estado', 'State')].map((t, n) => h('th', { class: n === 1 || n === 3 ? 'opt' : '' }, t)))), h('tbody', V.printers.map((p) => h('tr', { key: p.id, tabindex: 0, onclick: () => editPrinter(p), onkeydown: (e) => e.key === 'Enter' && editPrinter(p) }, h('td', p.name), h('td', { class: 'opt' }, `${p.bed.map((v) => num(v)).join(' × ')} mm`), h('td', h('span', { class: 'cell' }, (p.loaded || []).map((s) => swatch(s.colour, `${s.material}`)))), h('td', { class: 'opt' }, LINKS[p.link.kind]), h('td', p.bed_now ? pick({ es: 'Con una cama puesta', en: 'With a bed on' }) : p.live?.state === 'away' ? h('span', { class: 'h-ins h-ins-x' }, L('No contesta', 'Away')) : !p.enabled ? L('Fuera del plan', 'Out of the plan') : L('Libre', 'Free')))))),
      h('section', { class: 'prefs' }, h('h3', L('Cuándo hay alguien para quitar una cama', 'When somebody can take a bed off')), h('div', { class: 'hours' }, ['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun'].map((d, n) => h('label', h('span', [L('Lunes', 'Monday'), L('Martes', 'Tuesday'), L('Miércoles', 'Wednesday'), L('Jueves', 'Thursday'), L('Viernes', 'Friday'), L('Sábado', 'Saturday'), L('Domingo', 'Sunday')][n]), h('input', { class: 'h-campo', key: d, value: P.presence.week[d].map((s) => s.join('-')).join(', '), placeholder: L('nadie', 'nobody'), onchange: (e) => { const spans = e.target.value.split(',').map((t) => t.trim()).filter(Boolean).map((t) => t.split(/\s*[-–a]\s*/)); act('prefs', () => ask('preferences', { presence: { week: { ...P.presence.week, [d]: spans } } }, 'PUT'), L('Guardado', 'Saved')); } })))),
        h('h3', L('Fuera de casa', 'Away')), P.presence.away.filter((a) => a.to > V.now).map((a) => h('div', { class: 'away' }, h('span', { class: 'h-crece' }, `${day(a.from)}, ${clock(a.from)} – ${day(a.to)}, ${clock(a.to)}`), btn(L('Quitar', 'Remove'), () => act('prefs', () => ask('preferences', { presence: { away: P.presence.away.filter((x) => x !== a) } }, 'PUT')), { class: 'h-btn-0 h-btn-s' }))), h('div', { class: 'away' }, h('input', { class: 'h-campo', type: 'datetime-local', id: 'away-from', 'aria-label': L('Desde', 'From') }), h('input', { class: 'h-campo', type: 'datetime-local', id: 'away-to', 'aria-label': L('Hasta', 'To') }), btn(L('Añadir ausencia', 'Add an absence'), () => { const from = document.getElementById('away-from').value, to = document.getElementById('away-to').value; if (from && to) act('prefs', () => ask('preferences', { presence: { away: [...P.presence.away, { from, to }] } }, 'PUT'), L('Guardado', 'Saved')); })),
        h('h3', L('Precios', 'Prices')), h('div', { class: 'grid2 prices' }, [['kwh', L('Luz, el kWh', 'Electricity, per kWh'), 0.01], ['labour_h', L('Tu hora', 'Your hour'), 1], ['minutes_bed', L('Minutos por cama', 'Minutes per bed'), 1], ['minutes_piece', L('Minutos por pieza', 'Minutes per piece'), 0.5]].map(([k, name, step]) => h('label', h('span', name), h('input', { key: k, class: 'h-campo', type: 'number', step, min: 0, value: P.money[k], onchange: (e) => act('prefs', () => ask('preferences', { money: { [k]: Number(e.target.value) } }, 'PUT'), L('Guardado', 'Saved')) })))), h('label', { class: 'h-dato' }, h('span', L('Repartir solo', 'Plan by itself')), h('input', { type: 'checkbox', class: 'h-int', checked: P.automatic, onchange: (e) => act('prefs', () => ask('preferences', { automatic: e.target.checked }, 'PUT')) })))));
}

// ---------------------------------------------------------------- dialogs
const scoped = (path) => (document.querySelector('base')?.getAttribute('href') || '/').replace(/\/$/, '') + path;
const close = () => { S.dialog = null; draw(); };
const confirmIt = (d) => { S.dialog = { kind: 'confirm', ...d }; draw(); };
function menu(e, rows) { const r = e.currentTarget.getBoundingClientRect(); S.menu = { x: r.left, y: r.top, rows: rows.filter((x) => x !== false && x !== undefined) }; draw(); setTimeout(() => addEventListener('pointerdown', (ev) => { if (!ev.target.closest('.h-menu')) { S.menu = null; draw(); } }, { once: true })); }
function addPiece() { S.dialog = { kind: 'add', d: { path: '', copies: 1 } }; draw(); }
async function editPrinter(p) {
  S.dialog = { kind: 'printer', d: p ? { ...p, link: { ...p.link } } : { name: '', bed: [220, 220, 250], nozzle_mm: 0.4, slots: 1, materials: ['PLA', 'PETG', 'TPU'], speed: 'normal', link: { kind: 'by_hand' }, watts: 120, price: 400, enabled: true, loaded: [] } }; draw();
  if (!S.known) { S.known = await ask('printers/known').then((r) => r.printers).catch(() => []); draw(); }
}
function dialogs() {
  const D = S.dialog; if (!D) return null; const V = S.view, d = D.d, set = (k, v) => { d[k] = v; draw(); };
  const wrap = (title, body, foot, wide) => [h('div', { class: 'h-velo', key: 'velo', onclick: close }), h('form', { key: 'dialog', class: `h-dialogo h-suelto${wide ? ' wide-dialog' : ''}`, role: 'dialog', 'aria-modal': 'true', 'aria-label': title, onsubmit: (e) => { e.preventDefault(); D.go?.(); }, ref: (el) => { if (!el.$open) { el.$open = true; setTimeout(() => el.querySelector('input:not([type=file]),select,button.h-btn-1')?.focus()); } } }, h('h2', title), body, h('div', { class: 'h-pie' }, foot))];
  if (D.kind === 'confirm') { D.go = () => { close(); D.run(); }; return wrap(D.title, D.text, [btn(L('No', 'No'), close), h('button', { class: `h-btn ${D.good ? 'h-btn-1' : 'h-btn-x h-lleno'}` }, D.yes)]); }
  if (D.kind === 'advice') return wrap(L('Para la próxima', 'For the next one'), D.rows.map((r) => h('div', h('b', r.title), adviceRows(r.item, r.advice))), [btn(L('Cerrar', 'Close'), close)]);
  if (D.kind === 'add') { D.go = () => { if (!d.path.trim()) return; const value = d.path.trim().replace(/^"|"$/g, ''); close(); act('items', () => ask('items', { [value.startsWith('hoard://') ? 'uri' : 'path']: value, copies: Number(d.copies) || 1, due: d.due || null }), L('En la cola', 'Queued')).then((r) => r && openItem(r.item.id)); };
    return wrap(L('Añadir pieza', 'Add a piece'), [h('label', { class: 'h-btn file' }, L('Elegir archivos', 'Choose files'), h('input', { type: 'file', multiple: true, accept: '.stl,.3mf,.obj,.glb,.gltf,.gcode', hidden: true, onchange: (e) => { const files = [...e.target.files]; close(); addFiles(files, { copies: Number(d.copies) || 1, due: d.due || null }); } })), h('label', { class: 'h-dato' }, h('span', L('O su ruta', 'Or its path')), h('input', { class: 'h-campo', value: d.path, oninput: (e) => { d.path = e.target.value; draw(); } })), h('label', { class: 'h-dato' }, h('span', L('Copias', 'Copies')), h('input', { class: 'h-campo', type: 'number', min: 1, max: 500, value: d.copies, oninput: (e) => { d.copies = e.target.value; } })), h('label', { class: 'h-dato' }, h('span', L('Para', 'For')), h('input', { class: 'h-campo', type: 'datetime-local', value: d.due || '', onchange: (e) => { d.due = e.target.value; } }))], [btn(L('Cancelar', 'Cancel'), close), h('button', { class: 'h-btn h-btn-1', disabled: !d.path.trim() || null }, L('Añadir', 'Add'))]); }
  if (D.kind === 'spool') { D.go = () => { const body = { ...(d.id ? { id: d.id } : {}), material: d.material, colour: d.colour, name: d.name || '', brand: d.brand || '', total_g: Number(d.total_g) || 1000, price: d.price === '' || d.price === undefined || d.price === null ? null : Number(d.price), location: d.location || '', ...(d.weighed_g ? { weighed_g: Number(d.weighed_g) } : { left_g: Number(d.left_g) }) }; close(); act('spools', () => ask('spools', body), L('Guardado', 'Saved')); };
    const field = (k, name, more = {}) => h('label', { class: 'h-dato' }, h('span', name), h('input', { class: 'h-campo', value: d[k] ?? '', oninput: (e) => { d[k] = e.target.value; }, ...more }));
    return wrap(d.id ? spoolName(d) : L('Añadir rollo', 'Add a spool'), [h('label', { class: 'h-dato' }, h('span', L('Material', 'Plastic')), h('select', { class: 'h-sel', value: d.material, onchange: (e) => set('material', e.target.value) }, V.materials.map((m) => h('option', { value: m, selected: m === d.material || null }, m)))), h('label', { class: 'h-dato' }, h('span', L('Color', 'Colour')), h('input', { type: 'color', class: 'h-campo', value: d.colour || '#c8c8c8', oninput: (e) => { d.colour = e.target.value; } })), field('name', L('Nombre', 'Name')), field('brand', L('Marca', 'Maker')), field('left_g', L('Quedan, g', 'Left, g'), { type: 'number', min: 0 }), field('weighed_g', L('O pesado, g', 'Or weighed, g'), { type: 'number', min: 0, title: L('El rollo entero en la báscula: se le resta el carrete', 'The whole spool on the scales: its empty weight comes off') }), field('total_g', L('Nuevo traía, g', 'New it had, g'), { type: 'number', min: 1 }), field('price', L('Costó', 'It cost'), { type: 'number', step: '0.01', min: 0 }), field('location', L('Dónde está', 'Where it is'))], [d.id && btn(L('Se acabó', 'It is finished'), () => { close(); act('spools', () => ask(`spools/${d.id}`, undefined, 'DELETE'), L('Rollo quitado', 'Spool removed')); }, { class: 'h-btn-x' }), btn(L('Cancelar', 'Cancel'), close), h('button', { class: 'h-btn h-btn-1' }, L('Guardar', 'Save'))]); }
  if (D.kind === 'printer') return printerDialog(D, d, set, wrap);
  return null;
}
function printerDialog(D, d, set, wrap) {
  const V = S.view, link = d.link, text = (k, name, more = {}, at = d) => h('label', { class: 'h-dato' }, h('span', name), h('input', { class: 'h-campo', value: at[k] ?? '', oninput: (e) => { at[k] = more.type === 'number' ? Number(e.target.value) : e.target.value; }, ...more }));
  D.go = () => { const body = { ...(d.id ? { id: d.id } : {}) }; for (const k of ['name', 'bed', 'nozzle_mm', 'slots', 'materials', 'speed', 'watts', 'price', 'life_h', 'change_s', 'purge_factor', 'enabled', 'quiet', 'loaded', 'profile', 'model', 'round']) if (d[k] !== undefined && d[k] !== null) body[k] = d[k]; body.link = Object.fromEntries(Object.entries(link).filter(([k]) => k !== 'has_key')); act('printers', () => ask('printers', body), L('Guardada', 'Saved')).then((r) => { if (r) { S.presets = {}; close(); } }); };
  const slots = Array.from({ length: d.slots || 1 }, (_, n) => n + 1), quiet = (d.quiet || []).map((s) => s.join('-')).join(', '), prof = d.profile || {};
  const preset = (kind, name, value, put) => { if (!S.presets[kind]) { S.presets[kind] = { mine: [], makers: [] }; ask(`presets/${kind}`).then((r) => { S.presets[kind] = r; draw(); }).catch(() => {}); } return h('label', { class: 'h-dato' }, h('span', name), h('input', { class: 'h-campo', list: `presets-${kind}`, value: value || '', onchange: (e) => { put(e.target.value); draw(); } })); };
  const lists = ['machine', 'process', 'filament'].map((k) => h('datalist', { id: `presets-${k}` }, [...(S.presets[k]?.mine || []), ...(S.presets[k]?.makers || [])].slice(0, 1500).map((n) => h('option', { value: n }))));
  return wrap(d.id ? d.name : L('Añadir impresora', 'Add a printer'), h('div', { class: 'form-scroll' }, !d.id && S.known?.length > 0 && h('div', { class: 'known' }, h('span', L('Las del laminador', 'From the slicer')), S.known.slice(0, 8).map((k) => btn(k.name, () => { Object.assign(d, { name: k.model || k.name, model: k.model, bed: k.bed, round: k.round, nozzle_mm: k.nozzle_mm, profile: k.profile, speed: 'fast', materials: Object.keys(k.profile.filaments).length ? Object.keys(k.profile.filaments) : d.materials }); draw(); }, { class: 'h-btn-s', disabled: k.declared }))),
    text('name', L('Nombre', 'Name'), { required: true }), h('div', { class: 'h-dato' }, h('span', L('Cama, mm', 'Bed, mm')), h('div', { class: 'three' }, [L('Ancho', 'Width'), L('Fondo', 'Depth'), L('Alto', 'Height')].map((n, i) => h('input', { class: 'h-campo', type: 'number', min: 30, value: d.bed[i], 'aria-label': n, oninput: (e) => { d.bed = d.bed.map((v, j) => (j === i ? Number(e.target.value) : v)); } })))),
    text('nozzle_mm', L('Boquilla, mm', 'Nozzle, mm'), { type: 'number', step: 0.05, min: 0.1 }), h('label', { class: 'h-dato' }, h('span', L('Colores a la vez', 'Colours at once')), h('input', { class: 'h-campo', type: 'number', min: 1, max: 32, value: d.slots, oninput: (e) => set('slots', Math.max(1, Number(e.target.value) || 1)) })),
    h('div', { class: 'h-dato' }, h('span', L('Ritmo', 'Pace')), h('div', { class: 'h-seg', role: 'group', 'aria-label': L('Ritmo', 'Pace') }, [['slow', L('Lenta', 'Slow')], ['normal', L('Normal', 'Normal')], ['fast', L('Rápida', 'Fast')]].map(([v, t]) => h('button', { type: 'button', 'aria-pressed': String(d.speed === v), onclick: () => set('speed', v) }, t)))),
    h('div', { class: 'h-dato' }, h('span', L('Materiales', 'Plastics')), h('div', { class: 'checks' }, V.materials.map((m) => h('label', h('input', { type: 'checkbox', class: 'h-cas', checked: d.materials.includes(m), onchange: (e) => set('materials', e.target.checked ? [...d.materials, m] : d.materials.filter((x) => x !== m)) }), m)))),
    slots.map((n) => h('label', { class: 'h-dato' }, h('span', slots.length > 1 ? `${L('Ranura', 'Slot')} ${n}` : L('Lleva puesto', 'It has on')), h('select', { class: 'h-sel', value: (d.loaded || []).find((s) => s.slot === n)?.spool || '', onchange: (e) => set('loaded', [...(d.loaded || []).filter((s) => s.slot !== n), ...(e.target.value ? [{ slot: n, spool: e.target.value }] : [])]) }, h('option', { value: '' }, L('Nada', 'Nothing')), V.spools.map((s) => h('option', { value: s.id, selected: (d.loaded || []).find((x) => x.slot === n)?.spool === s.id || null }, `${spoolName(s)}, ${grams(s.left_g)}`))))),
    h('label', { class: 'h-dato' }, h('span', L('Horas de silencio', 'Quiet hours')), h('input', { class: 'h-campo', placeholder: '23:30-23:59, 00:00-08:00', value: quiet, onchange: (e) => { d.quiet = e.target.value.split(',').map((t) => t.trim()).filter(Boolean).map((t) => t.split(/\s*[-–]\s*/)); } })), h('label', { class: 'h-dato' }, h('span', L('En el plan', 'In the plan')), h('input', { type: 'checkbox', class: 'h-int', checked: d.enabled, onchange: (e) => set('enabled', e.target.checked) })),
    h('h3', L('Conexión', 'Connection')), h('label', { class: 'h-dato' }, h('span', L('Cómo', 'How')), h('select', { class: 'h-sel', value: link.kind, onchange: (e) => { d.link = { ...link, kind: e.target.value }; draw(); } }, Object.entries(LINKS).map(([k, t]) => h('option', { value: k, selected: k === link.kind || null }, t)))),
    link.kind === 'by_hand' ? text('folder', L('Dejar el G-code en', 'Leave the G-code in'), { placeholder: L('carpeta, opcional', 'folder, optional') }, link) : link.kind !== 'simulated' && [text('url', L('Dirección', 'Address'), { placeholder: 'http://192.168.1.40' }, link), link.kind === 'prusalink' ? [text('user', L('Usuario', 'User'), { placeholder: 'maker', autocomplete: 'off' }, link), text('password', L('Contraseña', 'Password'), { type: 'password', autocomplete: 'new-password', placeholder: link.has_key ? L('guardada', 'kept') : '' }, link)] : text('key', L('Clave de la API', 'API key'), { type: 'password', autocomplete: 'new-password', placeholder: link.has_key ? L('guardada', 'kept') : link.kind === 'moonraker' ? L('si la pide', 'if it asks') : '' }, link), text('camera', L('Cámara', 'Camera'), { placeholder: L('la suya', 'its own') }, link), d.id && btn(L('Probar la conexión', 'Try the connection'), () => act('ask', () => post(`printers/${d.id}/ask`), L('Contesta', 'It answers')), { class: 'h-btn-s' })],
    h('h3', L('Laminado', 'Slicing')), preset('machine', L('Máquina', 'Machine'), prof.machine, (v) => { d.profile = { slicer: 'orcaslicer', ...prof, machine: v }; }), preset('process', L('Proceso', 'Process'), prof.process, (v) => { d.profile = { slicer: 'orcaslicer', ...prof, process: v }; }), d.materials.map((m) => preset('filament', m, prof.filaments?.[m], (v) => { d.profile = { slicer: 'orcaslicer', ...prof, filaments: { ...(prof.filaments || {}), [m]: v } }; })), lists,
    h('h3', L('Lo que gasta', 'What it spends')), text('watts', L('Vatios', 'Watts'), { type: 'number', min: 0 }), text('price', L('Costó', 'It cost'), { type: 'number', min: 0 }), text('life_h', L('Horas de vida', 'Hours of life'), { type: 'number', min: 100, placeholder: '4000' }), d.slots > 1 && [text('change_s', L('Cambio de color, s', 'Colour change, s'), { type: 'number', min: 0, placeholder: '75' }), text('purge_factor', L('Purga, por uno', 'Purge, times'), { type: 'number', min: 0, step: 0.1, placeholder: '1' })]),
  [d.id && btn(L('Quitar', 'Remove'), () => confirmIt({ title: L(`¿Quitar ${d.name}?`, `Remove ${d.name}?`), text: L('Su historial se conserva.', 'Its history stays.'), yes: L('Quitar', 'Remove'), run: () => act('printers', () => ask(`printers/${d.id}`, undefined, 'DELETE'), L('Quitada', 'Removed')) }), { class: 'h-btn-x' }), btn(L('Cancelar', 'Cancel'), close), h('button', { class: 'h-btn h-btn-1', disabled: S.busy.printers || null }, L('Guardar', 'Save'))], true);
}

// ---------------------------------------------------------------- everything
function draw() { if (draw.asked) return; draw.asked = true; requestAnimationFrame(() => { draw.asked = false; paint(); }); }
function paint() {
  const V = S.view;
  if (!V) { render(root, [h('header', { class: 'h-barra' }), h('main', { class: 'h-centro' }, h('div', { class: 'h-vacio' }, h('b', S.error || L('Leyendo', 'Reading'))))]); return; }
  const plan = S.tab === 'plan', bed = bedNow(), item = S.item && items().get(S.item), pending = V.items.reduce((a, i) => a + i.copies - i.done, 0), end = Math.max(0, ...V.beds.map((b) => b.end || b.progress?.ends || 0));
  root.dataset.sin = plan ? '' : 'lateral inspector';
  render(root, [
    h('header', { class: 'h-barra' }, h('nav', { class: 'tabs' }, [['plan', L('Plan', 'Plan')], ['spools', L('Rollos', 'Spools')], ['done', L('Hechas', 'Done')], ['printers', L('Impresoras', 'Printers')]].map(([k, t]) => h('button', { key: k, class: 'h-btn h-btn-0', 'aria-pressed': String(S.tab === k), onclick: () => goTab(k) }, t))), h('span', { class: 'h-crece' }), S.error && h('span', { class: 'h-ins h-ins-x' }, S.error),
      btn('', undo, { class: 'h-btn-0 h-btn-i', icon: I.undo, disabled: !V.undo, label: V.undo ? `${L('Deshacer', 'Undo')}: ${pick(V.undo)}` : L('Nada que deshacer', 'Nothing to undo'), title: V.undo ? `${L('Deshacer', 'Undo')}: ${pick(V.undo)}` : null }), btn(h('span', { class: 'long' }, L('Añadir pieza', 'Add a piece')), addPiece, { class: plan ? 'h-btn-1' : '', icon: I.plus, label: L('Añadir pieza', 'Add a piece') })),
    plan && queue(), plan ? middle() : S.tab === 'spools' ? spools() : S.tab === 'done' ? done() : printers(), plan && (item ? itemPanel(item) : bed ? bedPanel(bed) : summary()),
    h('footer', { class: 'h-estado h-barra h-abajo' }, h('span', `${num(pending)} ${pending === 1 ? L('pieza por imprimir', 'piece to print') : L('piezas por imprimir', 'pieces to print')}`), V.beds.length > 0 && h('span', `${V.beds.length} ${V.beds.length === 1 ? L('cama', 'bed') : L('camas', 'beds')}, ${L('acaban', 'they end')} ${when(end, V.now)}`), V.left.length > 0 && h('button', { class: 'link', onclick: () => { S.item = null; openItem(V.left[0].item); } }, `${V.left.length} ${L('sin sitio', 'with no room')}`), V.buy.length > 0 && h('button', { class: 'link', onclick: () => goTab('spools') }, L('Falta filamento', 'Filament missing')), h('span', { class: 'h-crece' }), plan && h('label', { class: 'zoom' }, L('Escala', 'Scale'), h('input', { type: 'range', class: 'h-des', min: 5, max: 60, value: scale(), oninput: (e) => { S.scale = Number(e.target.value); draw(); } }))),
    plan && h('nav', { class: 'below only-small' }, [['lateral', L('Cola', 'Queue')], ['centro', L('Cama', 'Bed')], ['inspector', L('Ficha', 'Details')]].map(([k, t]) => h('button', { class: 'h-btn h-btn-0', 'aria-pressed': String((root.dataset.ve || 'centro') === k), onclick: () => { root.dataset.ve = k; draw(); } }, t))),
    dialogs(), S.menu && h('div', { class: 'h-menu h-suelto', role: 'menu', style: { left: `${Math.max(8, Math.min(S.menu.x, innerWidth - 260))}px`, bottom: `${innerHeight - S.menu.y + 6}px` } }, S.menu.rows.map((r) => (r ? h('button', { class: 'h-fila', role: 'menuitem', onclick: () => { S.menu = null; draw(); r[1](); } }, h('span', { class: 'h-crece' }, r[0])) : h('hr')))),
    S.toast && h('div', { class: `h-toast h-suelto${S.toast.bad ? ' bad' : ''}`, role: S.toast.bad ? 'alert' : 'status' }, h('span', S.toast.text), S.toast.action && btn(S.toast.action.label, S.toast.action.run, { class: 'h-btn-0 h-btn-s' })),
  ]);
}
addEventListener('hashchange', route);
addEventListener('keydown', (e) => { if (e.key === 'Escape') { if (S.menu) S.menu = null; else if (S.dialog) S.dialog = null; else S.piece = null; draw(); } else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'z' && !e.target.closest('input,textarea') && S.view?.undo) { e.preventDefault(); undo(); } else nudge(e); });
addEventListener('dragend', () => { S.carry = null; S.ghost = null; S.hover = null; draw(); });
addEventListener('pointermove', (e) => { const b = e.target.closest?.('.h-btn'); if (b) b.style.setProperty('--x', `${e.clientX - b.getBoundingClientRect().x}px`); }, { passive: true });
setInterval(() => { if (S.show === 'camera' && !document.hidden) { S.camera = Date.now(); draw(); } }, 4000);
window.hoardGestures = Object.assign(window.hoardGestures || {}, { open: (t) => { const id = t.uri.split('/').pop(); if (t.kind === 'print') openBed(id); else if (t.kind === 'print-item') openItem(id); else return false; return true; }, actions: [{ id: 'print-add', title: { es: 'Añadir pieza a la cola', en: 'Add a piece to the queue' }, icon: 'plus', when: (t) => !t.length, run: addPiece }, { id: 'print-plan', title: { es: 'Repartir otra vez en camas', en: 'Share out in beds again' }, icon: 'play', when: (t) => !t.length, run: () => act('plan', () => ask('plan', {}), L('Repartido', 'Shared out')) }, { id: 'print-remove', title: { es: 'Quitar de la cola', en: 'Take off the queue' }, icon: 'trash', when: (t) => t.length && t.every((x) => x.kind === 'print-item'), run: (t) => act('items', () => Promise.all(t.map((x) => ask(`items/${x.id}`, { status: 'removed' }, 'PATCH'))), L('Quitadas de la cola', 'Taken off the queue')) }] });
draw(); load(true).then(route); setTimeout(route, 400);
