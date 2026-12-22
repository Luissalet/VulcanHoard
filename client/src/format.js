import { tr } from "./components/animationI18n.js";

export const FORMAT_LABEL = { stl: "STL", obj: "OBJ", "3mf": "3MF", glb: "GLB", gltf: "glTF", fbx: "FBX" };
export const SCENE_FORMATS = ["glb", "gltf", "fbx"]; // glTF scenes (metres, Y up); an FBX is shown through its Blender conversion

export const PHASE_LABEL = {
  queued: tr("En cola", "Queued"),
  scanning: tr("Explorando carpeta", "Reading the folder"),
  parsing: tr("Leyendo modelos", "Reading models"),
  done: tr("Al día", "Up to date"),
  error: "Error",
  cancelled: tr("Cancelado", "Cancelled"),
};

export const UNITS_LABEL = {
  mm: "mm",
  inches: tr("¿pulgadas?", "inches?"),
  meters: tr("¿metros?", "metres?"),
  large: tr("¿demasiado grande?", "too big?"),
};

export const SORT_OPTIONS = [
  { value: "name", label: tr("Por nombre, A a Z", "By name, A to Z") },
  { value: "-name", label: tr("Por nombre, Z a A", "By name, Z to A") },
  { value: "-date", label: tr("Más recientes", "Newest") },
  { value: "date", label: tr("Más antiguos", "Oldest") },
  { value: "-extent", label: tr("Más grandes (mm)", "Largest (mm)") },
  { value: "extent", label: tr("Más pequeños (mm)", "Smallest (mm)") },
  { value: "-volume", label: tr("Más volumen", "Most volume") },
  { value: "-size", label: tr("Más grandes (bytes)", "Heaviest file") },
  { value: "size", label: tr("Más pequeños (bytes)", "Lightest file") },
  { value: "-triangles", label: tr("Más triángulos", "Most triangles") },
  { value: "triangles", label: tr("Menos triángulos", "Fewest triangles") },
];

const DATED = /^Imported · (\d{2})(\d{2})(\d{2})[0-9a-f]{6}$/;
/** A folder the studio made for one job, named with its day and a code. */
export const jobFolder = (name) => DATED.test(name || "");

/** The name of a folder as it is said: the ones the studio keeps for itself are called by what is in them. */
export function folder(name) {
  const own = /^Imported · (.+)$/.exec(name || "")?.[1];
  if (!own) return name || "";
  const made = DATED.exec(name);
  if (made) return tr(`Trabajo del ${made[3]}/${made[2]}/20${made[1]}`, `Job of ${made[3]}/${made[2]}/20${made[1]}`);
  return { cad: tr("Diseñadas aquí", "Designed here"), edits: tr("Cambiadas aquí", "Changed here"), variants: tr("Variantes", "Variants"), code_models: tr("Hechas con código", "Made with code"), anim_prepared: tr("Animaciones preparadas", "Prepared animations") }[own] || own;
}

export function bytes(n) {
  if (n == null) return "";
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(0)} KB`;
  if (n < 1024 * 1024 * 1024) return `${(n / 1024 / 1024).toFixed(1)} MB`;
  return `${(n / 1024 / 1024 / 1024).toFixed(2)} GB`;
}

export function num(n, digits = 0) {
  if (n == null) return "";
  return Number(n).toLocaleString(tr("es-ES", "en-GB"), { maximumFractionDigits: digits, minimumFractionDigits: 0 });
}

export function mm(v) {
  if (v == null) return "";
  return v >= 100 ? num(v, 0) : num(v, 1);
}

export function dims(model) {
  if (!model || !model.bbox) return "";
  const [x, y, z] = model.bbox;
  return `${mm(x)} × ${mm(y)} × ${mm(z)} mm`;
}

export function when(epoch) {
  if (!epoch) return "";
  const date = new Date(epoch * 1000);
  return date.toLocaleString(tr("es-ES", "en-GB"), { day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit" });
}

export function day(epoch) {
  if (!epoch) return "";
  return new Date(epoch * 1000).toLocaleDateString("es-ES", { day: "2-digit", month: "2-digit", year: "numeric" });
}

export function splitTags(text) {
  return text.split(/[,\n;]/).map((t) => t.trim().toLowerCase()).filter(Boolean);
}

/** Plain-text version of a listing, ready to paste into a marketplace form. */
export function listingText(listing, model) {
  if (!listing) return "";
  const parts = [];
  if (listing.title) parts.push(listing.title);
  if (listing.description) parts.push("", listing.description);
  if (model && model.bbox) parts.push("", `Medidas: ${dims(model)}`);
  if (listing.category) parts.push(tr(`Categoría: ${listing.category}`, `Category: ${listing.category}`));
  if (listing.tags && listing.tags.length) parts.push(`Etiquetas: ${listing.tags.join(", ")}`);
  if (listing.price_hint) parts.push(`Precio orientativo: ${listing.price_hint}`);
  return parts.join("\n");
}

export function duration(seconds) {
  if (seconds == null || !isFinite(seconds)) return "";
  const s = Math.max(0, Math.round(seconds));
  if (s < 60) return `${s} s`;
  const m = Math.floor(s / 60);
  if (m < 60) return `${m} min ${String(s % 60).padStart(2, "0")} s`;
  return `${Math.floor(m / 60)} h ${String(m % 60).padStart(2, "0")} min`;
}

export const THUMB_MODES = [
  { value: "all", label: tr("Todos los archivos", "All the files") },
  { value: "top-level", label: tr("Solo carpeta raíz y primer nivel", "Only the root folder and the first level") },
  { value: "none", label: tr("Sin miniaturas", "No thumbnails") },
];
