// The screens of the library are written in Spanish. In an English browser every sentence is looked up in lang-en.js on
// its way to the page: the JSX of the app goes through this folder (`jsxImportSource` in vite.config.js). What a person
// wrote only changes when it is exactly one of those sentences.
import { EN, PATTERNS } from "./lang-en.js";

export const english = (navigator.language || "es").toLowerCase().startsWith("en");
export const locale = english ? "en-GB" : "es-ES";

const filled = english
  ? PATTERNS.map(([es, en]) => ({ es: new RegExp(`^${es.split("{}").map((part) => part.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("([\\s\\S]*?)")}$`), en }))
  : [];

export function say(text) {
  if (!english || typeof text !== "string") return text;
  const bare = text.replace(/\s+/g, " ").trim();
  if (!bare) return text;
  const around = (words) => (/^\s/.test(text) ? " " : "") + words + (/\s$/.test(text) ? " " : "");
  if (Object.hasOwn(EN, bare)) return around(EN[bare]);
  for (const { es, en } of filled) {
    const found = es.exec(bare);
    if (!found) continue;
    let next = 1;
    return around(en.replace(/\{(\d*)\}/g, (_, n) => say(found[n ? Number(n) : next++] ?? "")));
  }
  return text;
}

const SPOKEN = ["title", "label", "placeholder", "aria-label", "alt", "fallback", "description", "help", "message", "action"];
const child = (value) => (typeof value === "string" ? say(value) : Array.isArray(value) ? value.map(child) : value);

export function spoken(props, type) {
  if (!english || !props || type === "code" || type === "pre") return props;
  const shown = { ...props };
  for (const name of SPOKEN) if (typeof shown[name] === "string") shown[name] = say(shown[name]);
  if ("children" in shown) shown.children = child(shown.children);
  return shown;
}
