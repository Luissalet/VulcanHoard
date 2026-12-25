// The studio's first page is written in Spanish. In an English browser its sentences are said in English as they appear.
// What a person wrote only changes when it is exactly one of these sentences.
const EN = {
  "Inicio": "Home", "Secciones": "Sections", "Funciones": "Functions", "Funciones independientes": "Independent functions", "Proyectos compartidos": "Shared projects", "Estudio 3D": "3D studio",
  "Biblioteca, figuras, siluetas, CAD, terrenos y generación 3D.": "Library, figures, silhouettes, CAD, terrain and 3D generation.",
  "Desactivar todas": "Turn all off", "Conectando…": "Connecting…", "Todo desactivado · ningún motor en segundo plano": "All off · no engine in the background",
  "Reúne los objetos y las revisiones de tus piezas. Los archivos conservan su formato y su ubicación.": "Brings together the objects and revisions of your parts. Files keep their format and their place.",
  "Nombre del proyecto": "Name of the project", "Crear proyecto": "Create project", "Tus datos": "Your data",
  "Desactivar una función detiene su motor y conserva sus datos. Todas las funciones y sus automatismos están apagados en la primera apertura.": "Turning a function off stops its engine and keeps its data. All functions and their automations are off the first time.",
  "Las funciones activadas recuerdan tu elección. Consultar el catálogo de herramientas mantiene los motores apagados.": "The functions you turn on remember your choice. Reading the catalogue of tools keeps the engines off.",
  "Biblioteca 3D": "3D library", "Modelos STL, 3MF, OBJ, GLB, glTF y FBX, medidas, miniaturas, colecciones, animaciones y fichas de tienda.": "STL, 3MF, OBJ, GLB, glTF and FBX models, sizes, thumbnails, collections, animations and shop listings.",
  "Vigilar carpetas y reescanear las bibliotecas al activar.": "Watch the folders and scan the libraries again when it turns on.",
  "Figuras y relieves": "Figures and reliefs", "Texturas, UV, regiones semánticas, relieve editable y proyectos Blender.": "Textures, UV, semantic regions, editable relief and Blender projects.",
  "Generación 3D": "3D generation", "Imagen a malla, refinado, reparación y preparación de modelos para juegos.": "Picture to mesh, refining, repair and models made ready for games.",
  "Reanudar los trabajos pendientes al activar este módulo.": "Go on with the pending jobs when this module turns on.",
  "Siluetas y extrusión": "Silhouettes and extrusion", "Editor de siluetas, composición, ajuste, relieve y exportación STL.": "Silhouette editor, composition, fit, relief and STL export.",
  "CAD con medidas": "CAD with sizes", "Recetas paramétricas, booleanas y sólidos verificados STEP y STL.": "Parametric recipes, booleans and checked STEP and STL solids.",
  "Terrenos y ciudades": "Terrain and cities", "Mapas, relieve geográfico, edificios y conjuntos imprimibles STL y 3MF.": "Maps, geographic relief, buildings and printable STL and 3MF sets.",
  "Imprimir": "Print", "Cola de impresión, reparto en camas, filamento, coste y resultado de cada pieza.": "Print queue, sharing out in beds, filament, cost and how each part came out.",
  "Ubicación de los datos": "Where the data is", "Abrir": "Open", "Activada": "On", "Desactivada": "Off", "Reintentar apagado": "Try to turn off again", "Deteniendo…": "Stopping…", "Activando…": "Turning on…", "Automatismos": "Automations",
  "No se pudo completar la operación.": "The operation could not be completed.",
  "No hay proyectos compartidos. Crea uno para reunir las revisiones de una pieza.": "There are no shared projects. Create one to bring together the revisions of a part.",
  "Indexar en biblioteca": "Index in the library", "Indexando el archivo con la biblioteca…": "Indexing the file with the library…",
  "Vincular una pieza existente": "Link an existing part", "Leer piezas": "Read parts", "Vincular": "Link", "Leyendo la función seleccionada…": "Reading the chosen function…",
  "Selecciona la pieza que quieres vincular.": "Choose the part to link.", "Esta función todavía no tiene piezas.": "This function has no parts yet.",
  "Registrar un archivo exportado": "Record an exported file", "Registrar archivo": "Record file", "Ruta del archivo exportado en este equipo": "Path of the exported file on this computer",
  "Se conserva una referencia con su hash. El archivo no se copia ni se cambia de formato.": "A reference with its hash is kept. The file is not copied and its format does not change.",
};
const PATTERNS = [
  [/^(\d+) cierres pendientes · (\d+) funciones activas$/, "$1 still closing · $2 functions on"], [/^(\d+) de (\d+) funciones activas$/, "$1 of $2 functions on"],
  [/^Referencia registrada · /, "Recorded reference · "], [/ · cierre pendiente$/, " · still closing"], [/ · apagada$/, " · off"], [/ · revisión (?=\S+$)/, " · revision "],
  [/^Pieza de origen del archivo para /, "Source part of the file for "], [/^Ruta del archivo exportado para /, "Path of the exported file for "],
  [/^Función para /, "Function for "], [/^Pieza para /, "Part for "], [/^Abrir (?=.)/, "Open "], [/^Automatismos de /, "Automations of "],
  [/^Activa la función para consultar sus piezas\. /, "Turn the function on to see its parts. "], [/ Comprueba que el servidor siga abierto y recarga la página\.$/, " Check that the server is still running and load the page again."],
];
const WRITTEN = "h3, code";

function say(text) {
  const bare = text.trim();
  if (!bare) return text;
  if (Object.hasOwn(EN, bare)) return text.replace(bare, () => EN[bare]);
  let out = bare;
  for (const [es, en] of PATTERNS) out = out.replace(es, en);
  for (const name of Object.keys(EN)) if (out !== bare && out.endsWith(" " + name)) out = out.slice(0, -name.length) + EN[name];   // «Open Biblioteca 3D»
  const [first, ...rest] = out.split(" · ");
  if (rest.length && Object.hasOwn(EN, first)) out = [EN[first], ...rest].join(" · ");
  return out === bare ? text : text.replace(bare, () => out);
}

function visit(root) {
  if (root.nodeType === Node.TEXT_NODE) {
    if (root.parentElement?.closest(WRITTEN)) return;
    const said = say(root.data);
    if (said !== root.data) root.data = said;
    return;
  }
  if (root.nodeType !== Node.ELEMENT_NODE) return;
  for (const name of ["aria-label", "placeholder"]) if (root.hasAttribute(name)) { const had = root.getAttribute(name), said = say(had); if (said !== had) root.setAttribute(name, said); }
  for (const node of root.childNodes) visit(node);
}

if (navigator.language.toLowerCase().startsWith("en")) {
  document.documentElement.lang = "en";
  visit(document.body);
  new MutationObserver((changes) => { for (const change of changes) if (change.type === "childList") change.addedNodes.forEach(visit); else visit(change.target); })
    .observe(document.body, { subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: ["aria-label", "placeholder"] });
}
