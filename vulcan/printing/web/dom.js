// The page is drawn whole from the state and only what changed is touched: focus, scroll and drags survive.
const SVG = new Set(['svg', 'g', 'path', 'rect', 'line', 'circle', 'image', 'text', 'polygon', 'polyline', 'defs', 'pattern', 'clipPath', 'title', 'ellipse', 'filter', 'feColorMatrix', 'use']);
const flat = (list, out = []) => { for (const c of list) { if (Array.isArray(c)) flat(c, out); else if (c !== null && c !== undefined && c !== false && c !== true && c !== '') out.push(c); } return out; };

export function h(tag, attrs, ...children) {
  if (attrs && (typeof attrs !== 'object' || Array.isArray(attrs) || attrs.tag)) { children.unshift(attrs); attrs = null; }
  return { tag, attrs: attrs || {}, key: attrs?.key, children: flat(children).map((c) => (typeof c === 'object' ? c : String(c))) };
}
function set(el, name, value, old) {
  if (name === 'key' || name === 'ref') return;
  if (name.startsWith('on')) { (el.$on ||= {})[name.slice(2).toLowerCase()] = value; listen(el, name.slice(2).toLowerCase()); return; }
  if (name === 'value') { if (document.activeElement !== el || el.type === 'range') { if (el.value !== String(value ?? '')) el.value = value ?? ''; } el.$value = value; return; }
  if (name === 'checked') { el.checked = !!value; return; }
  if (name === 'style' && typeof value === 'object') { for (const k of Object.keys(old || {})) if (!(k in value)) el.style.removeProperty(k); for (const [k, v] of Object.entries(value)) k.startsWith('--') ? el.style.setProperty(k, v) : (el.style[k] = v); return; }
  if (value === false || value === null || value === undefined) el.removeAttribute(name);
  else { const text = value === true ? '' : String(value); if (el.getAttribute(name) !== text) el.setAttribute(name, text); }
}
function listen(el, type) {
  if ((el.$types ||= new Set()).has(type)) return;
  el.$types.add(type);
  el.addEventListener(type, (event) => el.$on?.[type]?.(event), type === 'wheel' || type.startsWith('touch') ? { passive: false } : undefined);
}
function make(node, svg) {
  if (typeof node === 'string') return document.createTextNode(node);
  const own = svg || node.tag === 'svg';
  const el = own && SVG.has(node.tag) ? document.createElementNS('http://www.w3.org/2000/svg', node.tag) : document.createElement(node.tag);
  for (const c of node.children) el.append(make(c, own && node.tag !== 'foreignObject'));
  for (const [k, v] of Object.entries(node.attrs)) set(el, k, v);
  el.$node = node; node.attrs.ref?.(el);
  return el;
}
const same = (el, node) => (typeof node === 'string' ? el.nodeType === 3 : el.$node && el.$node.tag === node.tag && el.$node.key === node.key);
function patch(el, node, svg) {
  if (typeof node === 'string') { if (el.data !== node) el.data = node; return; }
  const old = el.$node, own = svg || node.tag === 'svg';
  for (const k of Object.keys(old.attrs)) if (!(k in node.attrs)) k.startsWith('on') ? delete el.$on?.[k.slice(2).toLowerCase()] : set(el, k, k === 'style' ? {} : null, old.attrs[k]);
  kids(el, node.children, own);
  for (const [k, v] of Object.entries(node.attrs)) if (k.startsWith('on') || k === 'value' || k === 'checked' || k === 'style' || old.attrs[k] !== v) set(el, k, v, old.attrs[k]);
  el.$node = node; node.attrs.ref?.(el);
}
function kids(el, children, svg) {
  const keyed = new Map([...el.childNodes].filter((c) => c.$node?.key !== undefined).map((c) => [c.$node.key, c]));
  let at = el.firstChild;
  for (const child of children) {
    let found = typeof child === 'object' && child.key !== undefined ? keyed.get(child.key) : at && at.$node?.key === undefined && same(at, child) ? at : null;
    if (found && !same(found, child)) found = null;
    if (found) { if (found !== at) el.insertBefore(found, at); else at = at.nextSibling; patch(found, child, svg); } else el.insertBefore(make(child, svg), at);
  }
  while (at) { const next = at.nextSibling; at.remove(); at = next; }
}
export const render = (root, children) => kids(root, flat([children]));
