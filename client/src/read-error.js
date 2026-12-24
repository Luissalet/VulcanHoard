import { tr } from "./components/animationI18n.js";

// A file that could not be read is recorded with the reader's own exception ("IndexError: …"): the person gets a sentence.
export function readError(raw) {
  const text = String(raw || "");
  if (!/^[A-Za-z_]+(Error|Exception|Warning|BadZipFile|Zip\w*)?: |^BadZipFile/.test(text)) return text;
  if (/no triangles|no geometry|IndexError|out of bounds|empty/i.test(text)) return tr("El archivo no contiene ninguna pieza.", "The file holds no part.");
  if (/BadZipFile/.test(text)) return tr("El 3MF está dañado.", "The 3MF is damaged.");
  if (/PermissionError|FileNotFoundError|OSError/.test(text)) return tr("No se pudo abrir el archivo.", "The file could not be opened.");
  return tr("No se pudo leer el archivo: está dañado o su formato no se admite.", "The file could not be read: it is damaged or its format is not supported.");
}
