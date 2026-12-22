export const EN = (navigator.language || 'es').toLowerCase().startsWith('en') || new URLSearchParams(location.search).get('lang') === 'en';
document.documentElement.lang = EN ? 'en' : 'es';
export const L = (es, en) => (EN ? en : es);
export const pick = (both) => (both ? (EN ? both.en : both.es) : '');
const locale = EN ? 'en-GB' : 'es-ES';
export const num = (v, digits = 0) => (v === null || v === undefined || Number.isNaN(v) ? '' : Number(v).toLocaleString(locale, { minimumFractionDigits: digits, maximumFractionDigits: digits, useGrouping: 'always' }));
export const grams = (g) => (g >= 1000 ? `${num(g / 1000, 2)} kg` : `${num(g, g < 10 ? 1 : 0)} g`);
export const money = (v, currency = 'EUR') => Number(v || 0).toLocaleString(locale, { style: 'currency', currency });
export function lasts(s) {
  const m = Math.max(1, Math.round((s || 0) / 60));
  if (m < 60) return `${m} min`;
  const h = Math.floor(m / 60);
  return h < 24 ? `${h} h${m % 60 ? ` ${String(m % 60).padStart(2, '0')} min` : ''}` : `${Math.floor(h / 24)} d ${h % 24} h`;
}
const DAYS = EN ? ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'] : ['dom', 'lun', 'mar', 'mié', 'jue', 'vie', 'sáb'];
const MONTHS = EN ? ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'] : ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic'];
export const clock = (t) => { const d = new Date(t * 1000); return `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`; };
export const day = (t) => { const d = new Date(t * 1000); return `${DAYS[d.getDay()]} ${d.getDate()} ${MONTHS[d.getMonth()]}`; };
export function when(t, now) {
  if (!t) return '';
  const a = new Date(t * 1000), b = new Date((now || Date.now() / 1000) * 1000);
  const days = Math.round((new Date(a).setHours(0, 0, 0, 0) - new Date(b).setHours(0, 0, 0, 0)) / 86400000);
  return days === 0 ? clock(t) : days === 1 ? `${L('mañana', 'tomorrow')} ${clock(t)}` : days === -1 ? `${L('ayer', 'yesterday')} ${clock(t)}` : `${DAYS[a.getDay()]} ${a.getDate()}, ${clock(t)}`;
}
export const forInput = (t) => { if (!t) return ''; const d = new Date(t * 1000 - new Date(t * 1000).getTimezoneOffset() * 60000); return d.toISOString().slice(0, 16); };
export const SHOWN = '#c9c7c1';           // a piece that takes any colour
export const list = (words) => (words.length < 2 ? words.join('') : `${words.slice(0, -1).join(', ')} ${L('y', 'and')} ${words.at(-1)}`);
