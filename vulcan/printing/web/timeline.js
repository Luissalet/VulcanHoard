// The week of the printers: one row each, the beds as blocks, and the hours with nobody at home in the dark.
import { h } from './dom.js';
import { L, clock, day, lasts } from './words.js';

export function timeline({ view, scale, chosen, open, drop, over, hover, printerMenu }) {
  const now = view.now, begin = Math.floor((now - 3600) / 3600) * 3600, last = Math.max(now + 30 * 3600, ...view.beds.map((b) => b.end || b.progress?.ends || 0)) + 4 * 3600, px = (t) => ((t - begin) / 3600) * scale;
  const width = px(last), days = [], hours = [];
  for (let d = new Date(begin * 1000); d.getTime() / 1000 < last; d = new Date(new Date(d).setHours(24, 0, 0, 0))) { const t = d.getTime() / 1000; const next = new Date(new Date(d).setHours(24, 0, 0, 0)).getTime() / 1000; days.push(h('span', { class: 'day', style: { left: `${px(t)}px` } }, Math.min(px(next), width) - Math.max(0, px(t)) > 72 ? day(t) : '')); }
  const step = scale >= 22 ? 3 : scale >= 11 ? 6 : 12;
  for (let t = begin; t < last; t += 3600) { const hour = new Date(t * 1000).getHours(); if (hour % step === 0) hours.push(h('span', { class: hour ? 'hour' : 'hour midnight', style: { left: `${px(t)}px` } }, hour ? String(hour) : '')); }
  const home = view.presence.filter(([a, b]) => b > begin && a < last).map(([a, b]) => h('i', { class: 'home', title: `${L('En casa', 'At home')}, ${clock(a)}–${clock(b)}`, style: { left: `${px(Math.max(a, begin))}px`, width: `${px(Math.min(b, last)) - px(Math.max(a, begin))}px` } }));
  const rows = view.printers.map((p) => {
    const beds = view.beds.filter((b) => b.printer_id === p.id);
    return h('div', { class: `lane${p.enabled ? '' : ' off'}${hover === p.id ? ' over' : ''}`, key: p.id, style: { width: `${width}px` }, ondragover: (e) => over(e, { printer: p.id }), ondrop: (e) => drop(e, { printer: p.id }) },
      beds.map((b) => {
        const live = ['printing', 'paused'].includes(b.status), done = ['finished', 'failed'].includes(b.status), start = b.start || b.started_at, end = b.end || b.progress?.ends || start + b.figures.seconds;
        const late = b.pieces.some((q) => { const item = view.items.find((i) => i.id === q.item); return item?.due && end > item.due; });
        const w = Math.max(6, px(done ? Math.max(now, b.ended_at) : end) - px(start) - 2);
        return h('button', { key: b.id, class: `block ${b.status}${b.fixed ? ' fixed' : ''}${late ? ' late' : ''}${hover === b.id ? ' over' : ''}`, 'aria-pressed': String(b.id === chosen), draggable: ['planned', 'ready'].includes(b.status) ? 'true' : null, style: { left: `${px(start)}px`, width: `${w}px` },
          'data-hoard-thing': b.uri, 'data-hoard-type': 'print', 'data-hoard-title': b.title, title: `${b.title}. ${clock(start)}–${clock(end)}, ${lasts(b.figures.seconds)}`, onclick: () => open(b.id),
          ondragstart: (e) => { e.dataTransfer.setData('application/x-print-bed', b.id); e.dataTransfer.effectAllowed = 'move'; }, ondragover: (e) => over(e, { bed: b.id }), ondrop: (e) => drop(e, { bed: b.id }) },
        live && h('i', { class: 'done', style: { width: `${(b.progress.progress || 0) * 100}%` } }), w > 34 && h('b', b.title), h('small', w > 96 ? lasts(b.figures.seconds) : ''));
      }));
  });
  return h('div', { class: 'weeks' },
    h('div', { class: 'names' }, h('div', { class: 'head' }), view.printers.map((p) => {
      const live = view.beds.find((b) => b.id === p.bed_now), state = live ? (live.status === 'printing' ? `${Math.round((live.progress?.progress || 0) * 100)} %` : live.status === 'paused' ? L('En pausa', 'Paused') : L('Por quitar', 'To clear')) : p.live?.state === 'away' ? L('No contesta', 'Away') : !p.enabled ? L('Fuera del plan', 'Out of the plan') : L('Libre', 'Free');
      return h('button', { key: p.id, class: 'h-fila', onclick: () => (live ? open(live.id) : printerMenu(p.id)), title: p.name }, h('span', { class: 'h-crece' }, p.name), h('small', { class: live && live.status !== 'printing' ? 'wait' : '' }, state));
    })),
    h('div', { class: 'h-rueda week', ref: (el) => { if (!el.$placed) { el.$placed = true; el.scrollLeft = 0; } } },
      h('div', { class: 'head', style: { width: `${width}px` } }, days, hours), h('div', { class: 'lanes', style: { width: `${width}px`, '--hours': `${scale}px` } }, home, h('i', { class: 'now', style: { left: `${px(now)}px` } }), rows)));
}
