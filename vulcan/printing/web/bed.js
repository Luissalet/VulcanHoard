// The bed from above, in millimetres: the pieces where the plan put them, to drag, turn and send back.
import { h } from './dom.js';
import { L, SHOWN } from './words.js';

const shapes = new Map();
export function shapeOf(sha, redraw) {
  if (!shapes.has(sha)) {
    shapes.set(sha, null);
    fetch(`/api/print/shapes/${sha}`).then((r) => r.json()).then((s) => { shapes.set(sha, s); redraw(); }).catch(() => shapes.delete(sha));
  }
  return shapes.get(sha);
}
const rad = (deg) => (deg * Math.PI) / 180;
export function boxOf(shape, turn) {
  const c = Math.cos(rad(turn)), s = Math.sin(rad(turn));
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
  for (const [x, y] of shape.outline.flat()) { const X = x * c - y * s, Y = x * s + y * c; x0 = Math.min(x0, X); y0 = Math.min(y0, Y); x1 = Math.max(x1, X); y1 = Math.max(y1, Y); }
  return { dx: -x0, dy: -y0, w: x1 - x0, d: y1 - y0, c, s };
}
const lines = (shape, p) => { const b = boxOf(shape, p.turn); return shape.outline.map((line) => line.map(([x, y]) => [x * b.c - y * b.s + b.dx + p.x, x * b.s + y * b.c + b.dy + p.y])); };
const cross = (a, b, c, d) => { const o = (p, q, r) => (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0]); return o(a, b, c) > 0 !== o(a, b, d) > 0 && o(c, d, a) > 0 !== o(c, d, b) > 0; };
const inside = ([x, y], line) => { let is = false; for (let i = 0, j = line.length - 1; i < line.length; j = i++) if (line[i][1] > y !== line[j][1] > y && x < ((line[j][0] - line[i][0]) * (y - line[i][1])) / (line[j][1] - line[i][1]) + line[i][0]) is = !is; return is; };
export function touch(A, a, B, b) {
  const p = lines(A, a), q = lines(B, b);
  for (const m of p) for (const n of q) for (let i = 0; i < m.length; i++) for (let j = 0; j < n.length; j++) if (cross(m[i], m[(i + 1) % m.length], n[j], n[(j + 1) % n.length])) return true;
  return inside(p[0][0], q[0]) || inside(q[0][0], p[0]);
}
const flush = (hex) => { const v = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255); return Math.max(...v) < 0.3; };
export const tone = (hex) => (!hex ? SHOWN : flush(hex) ? '#4b4e53' : hex);

export function bedView({ bed, printer, items, colours, chosen, select, change, redraw, marks, mark, drag, ghost }) {
  const [W, D] = printer.bed, editable = ['planned', 'ready'].includes(bed.status) && !bed.whole, many = bed.figures.filaments.length > 1;
  const grid = [];
  for (let x = 10; x < W; x += 10) grid.push(h('line', { x1: x, y1: 0, x2: x, y2: D, class: x % 50 ? 'fine' : 'thick' }));
  for (let y = 10; y < D; y += 10) grid.push(h('line', { x1: 0, y1: D - y, x2: W, y2: D - y, class: y % 50 ? 'fine' : 'thick' }));
  const pieces = bed.pieces.map((p) => ({ ...p, ...(drag?.moved?.[p.id] || {}) }));
  const known = pieces.map((p) => ({ p, item: items.get(p.item), shape: items.get(p.item) && shapeOf(items.get(p.item).sha256, redraw) }));
  const bad = new Set(bed.clashes || []);
  if (drag?.id) {
    const mine = known.find((k) => k.p.id === drag.id);
    bad.clear();
    if (mine?.shape?.outline) {
      const b = boxOf(mine.shape, mine.p.turn);
      if (mine.p.x < 0 || mine.p.y < 0 || mine.p.x + b.w > W || mine.p.y + b.d > D) bad.add(drag.id);
      for (const other of known) if (other !== mine && other.shape?.outline && touch(mine.shape, mine.p, other.shape, other.p)) { bad.add(drag.id); bad.add(other.p.id); }
    }
  }
  const drawn = known.map(({ p, item, shape }) => {
    if (!shape?.outline) return null;
    const b = boxOf(shape, p.turn), first = (item.colours_shown || [])[0], fill = tone(first ? colours[first] || first : colours[''] || null);
    const path = shape.outline.map((line) => `M${line.map((q) => q.join(' ')).join('L')}Z`).join('');
    const failed = marks?.[p.id];
    return h('g', { key: p.id, class: `piece${p.id === chosen ? ' chosen' : ''}${bad.has(p.id) ? ' bad' : ''}${failed ? ' failed' : ''}`, transform: `translate(${p.x} ${D - p.y}) scale(1 -1) translate(${b.dx} ${b.dy}) rotate(${p.turn})`,
      role: 'button', tabindex: 0, 'aria-label': item.title, 'aria-pressed': String(p.id === chosen), 'data-hoard-thing': item.uri, 'data-hoard-title': item.title, 'data-hoard-drag': 'off', 'data-piece': p.id,
      onpointerdown: (e) => { if (mark) { mark(p.id); return; } select(p.id); if (editable) change.start(e, p, b); } , onfocus: () => mark || select(p.id) },
      h('title', item.title), h('path', { d: path, 'fill-rule': 'evenodd', fill, 'data-look': 'data' }),
      shape.picture && h('image', { href: shape.picture, width: shape.size[0], height: shape.size[1], transform: `translate(0 ${shape.size[1]}) scale(1 -1)`, preserveAspectRatio: 'none' }), h('path', { d: path, class: 'edge' }));
  });
  const sel = known.find((k) => k.p.id === chosen && k.shape?.outline);
  const b = sel && boxOf(sel.shape, sel.p.turn);
  const m = 9, size = Math.max(W, D) / 60;
  return h('svg', { class: 'plate', viewBox: `${-m} ${-m} ${W + 2 * m} ${D + 2 * m}`, role: 'group', 'aria-label': L('Cama', 'Bed'), 'data-look': 'content', ref: change.svg, 'data-hoard-own-drop': '',
    ondragover: change.over, ondrop: change.drop, ondragleave: change.leave, onpointerdown: (e) => { if (e.target.closest('.piece,.turner')) return; select(null); } },
  h('rect', { x: 0, y: 0, width: W, height: D, rx: printer.round ? W / 2 : 2, class: 'sheet' }), h('g', { class: 'grid' }, grid),
  many && printer.tower && h('g', { class: 'tower' }, h('rect', { x: printer.tower[0], y: D - printer.tower[1] - printer.tower[3], width: printer.tower[2], height: printer.tower[3] }),
    h('text', { x: printer.tower[0] + printer.tower[2] / 2, y: D - printer.tower[1] - printer.tower[3] / 2, 'font-size': size }, L('Purga', 'Purge'))),
  drawn,
  ghost && h('rect', { x: ghost.x - ghost.w / 2, y: D - ghost.y - ghost.d / 2, width: ghost.w, height: ghost.d, class: 'ghost' }),
  sel && h('g', { class: 'sizes', 'font-size': size }, h('text', { x: sel.p.x + b.w / 2, y: D - sel.p.y + size * 1.5 }, `${Math.round(b.w)}`), h('text', { x: sel.p.x - size * 0.6, y: D - sel.p.y - b.d / 2, 'text-anchor': 'end' }, `${Math.round(b.d)}`)),
  sel && editable && h('g', { class: 'turner', transform: `translate(${sel.p.x + b.w} ${D - sel.p.y - b.d})`, onpointerdown: (e) => change.turn(e, sel.p, b) }, h('circle', { r: size * 1.25 }),
    h('path', { d: 'M-3.2 1.2A3.4 3.4 0 1 1 0 3.4M-3.2 1.2l-1-2.2M-3.2 1.2l2.2-.6', transform: `scale(${size / 5})` })));
}
