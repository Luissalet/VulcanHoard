// What the page of the parts is built with: elements, words in two languages, numbers, the server and the notices.
export const english = (navigator.language || "es").toLowerCase().startsWith("en");
export const tr = (es, en) => (english ? en : es);
export const say = (o) => (o ? (english ? o.en : o.es) || o.es || "" : "");
export const $ = (s, el = document) => el.querySelector(s);

/** ``h("button.h-btn", {onclick}, "Text", child)``; false and null children are left out. */
export function h(spec, props = {}, ...children) {
  const [tag, ...classes] = spec.split(".");
  const el = document.createElement(tag || "div");
  if (classes.length) el.className = classes.join(" ");
  for (const [key, value] of Object.entries(props || {})) {
    if (value === undefined || value === null || value === false) continue;
    if (key.startsWith("on")) el.addEventListener(key.slice(2), value);
    else if (key === "data") Object.assign(el.dataset, value);
    else if (key in el && key !== "list" && typeof value !== "string") el[key] = value;
    else el.setAttribute(key, value === true ? "" : value);
  }
  el.append(...children.flat(3).filter((c) => c !== null && c !== undefined && c !== false));
  return el;
}

const ICONS = { menu: "M2 4h12M2 8h12M2 12h12", undo: "M6 3 3 6l3 3M3 6h6.5a3.5 3.5 0 0 1 0 7H6", redo: "m10 3 3 3-3 3M13 6H6.5a3.5 3.5 0 0 0 0 7H10", plus: "M8 3v10M3 8h10", x: "m4 4 8 8M12 4l-8 8", more: "M3.5 8h.01M8 8h.01M12.5 8h.01",
  photo: "M2 5h3l1.2-2h3.6L11 5h3v8H2zM8 11.2a2.4 2.4 0 1 0 0-4.8 2.4 2.4 0 0 0 0 4.8" };
export function icon(name) {
  const el = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  el.setAttribute("viewBox", "0 0 16 16");
  el.setAttribute("class", "i");
  el.setAttribute("aria-hidden", "true");
  const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
  path.setAttribute("d", ICONS[name]);
  if (name === "more") path.setAttribute("stroke-width", "2.4");
  el.append(path);
  return el;
}

export const digits = (value, places = 2) => {
  const fixed = Number(value).toFixed(places);
  const text = fixed.includes(".") ? fixed.replace(/\.?0+$/, "") : fixed;
  return english ? text : text.replace(".", ",");
};
export const number = (text) => Number(String(text).replace(",", ".").replace(/[^\d.-]/g, "") || NaN);
export const hours = (minutes) => (minutes < 60 ? `${minutes} min` : `${Math.floor(minutes / 60)} h ${String(minutes % 60).padStart(2, "0")} min`);
export const signed = (value, unit, places = 1) => (Math.abs(value) < 0.05 ? tr("lo mismo", "the same") : `${digits(Math.abs(value), places)} ${unit} ${value > 0 ? tr("más", "more") : tr("menos", "less")}`);

/** An address of this module; the page also lives one folder down, so relative ones would not do. */
export const at = (path) => new URL(path, document.baseURI).href;

/** What the server says when something cannot be done, with the dimension to blame in ``param``. */
export class Problem extends Error {
  constructor(detail, status) {
    super(say(detail) || tr("El estudio no responde", "The studio does not answer"));
    this.param = detail?.param || "";
    this.status = status;
  }
}
export async function call(path, { method = "GET", body, raw = false } = {}) {
  let response;
  const form = body instanceof FormData;
  try {
    response = await fetch(at(`api/${path}`), { method, headers: body && !form ? { "Content-Type": "application/json" } : {}, body: form ? body : body ? JSON.stringify(body) : undefined });
  } catch { throw new Problem(null, 0); }
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    const detail = data.detail ?? data.error;
    throw new Problem(typeof detail === "object" && detail ? detail : { es: String(detail || response.status), en: String(detail || response.status) }, response.status);
  }
  return raw ? response.arrayBuffer() : response.json();
}

let timer = 0;
export function toast(text, action) {
  if (window.hoardGestures?.toast) { window.hoardGestures.toast(text, action ? { actions: [{ title: action.title, run: action.run }] } : undefined); return; }
  $(".pz-aviso")?.remove();
  const el = h("div.h-toast.h-suelto.pz-aviso", { role: "status" }, h("span", {}, text), action && h("button.h-btn.h-btn-0.h-btn-s", { onclick: () => { el.remove(); action.run(); } }, action.title));
  document.body.append(el);
  clearTimeout(timer);
  timer = setTimeout(() => el.remove(), 5000);
}
export const problem = (error) => toast(error.message);

/** A menu under a button. ``items``: ``{title, note, run}``, "-" for a line. */
export function menu(anchor, items) {
  $(".h-menu")?.remove();
  const box = h("div.h-menu.h-suelto", { role: "menu" }, items.filter(Boolean).map((i) => (i === "-" ? h("hr") : h("button.h-fila", { type: "button", role: "menuitem", onclick: () => { close(); i.run(); } }, h("span.h-crece", {}, i.title), i.note && h("small", {}, i.note)))));
  document.body.append(box);
  const r = anchor.getBoundingClientRect();
  box.style.top = `${Math.min(innerHeight - box.offsetHeight - 8, r.bottom + 5)}px`;
  box.style.left = `${Math.max(8, Math.min(innerWidth - box.offsetWidth - 8, r.right - box.offsetWidth))}px`;
  const away = (event) => { if (!box.contains(event.target)) close(); };
  function close() { box.remove(); removeEventListener("pointerdown", away, true); anchor.focus(); }
  addEventListener("pointerdown", away, true);
  box.addEventListener("keydown", (event) => {
    const rows = [...box.querySelectorAll("button")], at = rows.indexOf(document.activeElement);
    if (event.key === "Escape") close();
    else if (event.key === "ArrowDown") { event.preventDefault(); rows[(at + 1) % rows.length].focus(); }
    else if (event.key === "ArrowUp") { event.preventDefault(); rows[(at - 1 + rows.length) % rows.length].focus(); }
  });
  $("button", box)?.focus();
}

/** One line to write under a button: ``run(text)`` may refuse it, and the line stays with what was wrong. */
export function line(anchor, label, { value = "", placeholder = "", send }, run) {
  $(".pz-linea")?.remove();
  const field = h("input.h-campo", { value, placeholder, "aria-label": label, autocomplete: "off", autofocus: true });
  const wrong = h("p.h-mal", { role: "alert", hidden: true }), button = h("button.h-btn.h-btn-1", { type: "submit" }, send);
  const box = h("form.pz-linea.h-suelto", { onsubmit: async (event) => {
    event.preventDefault();
    if (!field.value.trim()) return;
    button.disabled = true;
    try { await run(field.value.trim()); close(); } catch (error) { wrong.textContent = error.message; wrong.hidden = false; button.disabled = false; field.focus(); }
  } }, h("label", {}, label), h("div", {}, field, button), wrong);
  document.body.append(box);
  const r = anchor.getBoundingClientRect();
  box.style.top = `${Math.min(innerHeight - box.offsetHeight - 8, r.bottom + 5)}px`;
  box.style.left = `${Math.max(8, Math.min(innerWidth - box.offsetWidth - 8, r.right - box.offsetWidth))}px`;
  const away = (event) => { if (!box.contains(event.target)) close(); };
  function close() { box.remove(); removeEventListener("pointerdown", away, true); }
  addEventListener("pointerdown", away, true);
  box.addEventListener("keydown", (event) => { if (event.key === "Escape") { event.stopPropagation(); close(); anchor.focus(); } });
  field.focus();
  field.select();
}
