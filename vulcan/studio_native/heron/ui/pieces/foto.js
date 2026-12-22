// A photograph next to a coin, or a sketch by hand: the outline is drawn over the picture and becomes a part.
import { $, call, digits, h, icon, number, say, tr } from "./base.js";

/** The name of the file as a name for the part; the ones a camera gives say nothing. */
const named = (file) => {
  const text = file.replace(/\.[^.]+$/, "").replace(/[_-]+/g, " ").trim();
  return /^(img|dsc|pxl|image|foto|photo|whatsapp)?[\s\d()]*$/i.test(text) ? "" : text.charAt(0).toUpperCase() + text.slice(1);
};

/** ``make(recipe, values, options)`` keeps the part. */
export function photograph(file, catalog, make) {
  const url = URL.createObjectURL(file);
  const F = { kind: "part", reference: "auto", points: [], known: "", level: 0, pick: null, seen: null, found: null, thick: "", complete: "no", whole: "" };
  const drawing = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  drawing.setAttribute("viewBox", "0 0 1 1");
  drawing.setAttribute("preserveAspectRatio", "none");
  const panel = h("aside"), veil = h("div.h-velo");
  const close = () => { box.remove(); veil.remove(); URL.revokeObjectURL(url); };
  const box = h("div.h-suelto.pz-foto", { role: "dialog", "aria-modal": "true", "aria-label": tr("Medir la foto", "Measure the picture") },
    h("header", {}, h("span.h-crece", {}, tr("Medir la foto", "Measure the picture")), h("button.h-btn.h-btn-0.h-btn-i", { type: "button", "aria-label": tr("Cerrar", "Close"), onclick: close }, icon("x"))),
    h("div.lienzo", { data: { look: "content" } }, h("div", {}, h("img", { src: url, alt: "" }), drawing)), panel);
  box.addEventListener("keydown", (event) => { if (event.key === "Escape") close(); });
  document.body.append(veil, box);

  const line = (points, cls) => {
    const el = document.createElementNS("http://www.w3.org/2000/svg", "polyline");
    el.setAttribute("points", points.map((p) => p.join(",")).join(" "));
    el.setAttribute("class", cls);
    drawing.append(el);
  };
  function paint() {
    drawing.replaceChildren();
    const s = F.seen;
    if (s && !s.sheet) {
      line([...s.contour, s.contour[0]], "borde");
      for (const hole of s.holes_px || []) line([...hole, hole[0]], "hueco");
      if (s.reference_px) line(s.reference_px, "vara");
    }
    if (F.reference !== "points") return;
    if (F.points.length === 2) line(F.points, "vara");
    const r = drawing.getBoundingClientRect();
    for (const [x, y] of F.points) {
      const dot = document.createElementNS("http://www.w3.org/2000/svg", "ellipse");
      for (const [key, value] of Object.entries({ cx: x, cy: y, rx: 5 / r.width, ry: 5 / r.height, class: "punto" })) dot.setAttribute(key, value);
      drawing.append(dot);
    }
  }
  drawing.addEventListener("click", (event) => {
    const r = drawing.getBoundingClientRect(), p = [(event.clientX - r.left) / r.width, (event.clientY - r.top) / r.height].map((v) => Number(v.toFixed(4)));
    const marking = F.kind === "part" && F.reference === "points";
    if (marking && F.points.length < 2) F.points.push(p);
    else if (marking && !F.seen) F.points = [p];
    else F.pick = p;
    paint();
    write();
    measure();
  });

  let running = 0;
  async function measure() {
    if (F.kind === "part" && F.reference === "points" && (F.points.length < 2 || !number(F.known))) return;
    const mine = ++running;
    Object.assign(F, { waiting: true, problem: "" });
    write();
    const form = new FormData();
    form.append("file", file);
    form.append("options", JSON.stringify({ kind: F.kind, reference: F.reference, level: F.level, pick: F.pick, complete: F.complete, ...(F.reference === "points" ? { points: F.points } : {}), ...(number(F.known) ? { known_mm: number(F.known) } : {}), ...(F.kind === "part" && number(F.thick) ? { thick: number(F.thick) } : {}), ...(F.kind === "part" && F.complete !== "no" && number(F.whole) ? { whole_mm: number(F.whole) } : {}) }));
    try {
      const found = await call("pieces/photo", { method: "POST", body: form });
      if (mine !== running) return;
      Object.assign(F, { found, seen: found.seen || null });
      if (F.reference === "auto") F.used = F.seen?.reference;
    } catch (error) {
      if (mine !== running) return;
      Object.assign(F, { found: null, seen: null, problem: error.message });
    }
    F.waiting = false;
    paint();
    write();
  }

  const field = (label, value, props) => h("div.h-dato", {}, h("span", {}, label), h("div.pz-num", {}, h("input.h-campo", { inputmode: "decimal", autocomplete: "off", value, "aria-label": label, ...props }), h("small", {}, "mm")));
  function write() {
    const s = F.seen, part = F.kind === "part", marking = part && F.reference === "points", holes = F.found?.values.shape?.holes || [];
    const kinds = h("div.h-seg", { role: "group", "aria-label": tr("Qué es", "What it is") }, [["part", tr("Pieza", "Part")], ["sketch", tr("Boceto", "Sketch")]].map(([v, text]) => h("button", { type: "button", "aria-pressed": String(v === F.kind), onclick: () => { Object.assign(F, { kind: v, seen: null, found: null, known: "" }); paint(); write(); measure(); } }, text)));
    const reference = h("select.h-sel", { "aria-label": tr("Al lado hay", "Next to it"), onchange: () => { Object.assign(F, { reference: reference.value, seen: null, found: null, points: [] }); paint(); write(); measure(); } }, catalog.references.map((r) => h("option", { value: r.id, selected: (F.reference === "auto" ? F.used || "coin_1eur" : F.reference) === r.id }, say(r))));
    const known = { onchange: (event) => { F.known = event.target.value; measure(); } };
    panel.replaceChildren(...[kinds,
      part ? h("div.h-dato.ancho", {}, h("span", {}, tr("Al lado hay", "Next to it")), reference) : field(tr("Ancho real", "Real width"), F.known, known),
      marking && F.points.length < 2 && h("p", {}, tr("Marca en la foto dos puntos de la regla", "Mark two points of the ruler in the picture")),
      marking && F.points.length === 2 && field(tr("Entre los dos puntos", "Between the two points"), F.known, known),
      F.waiting && h("p", { role: "status" }, h("span.h-carga", {}, tr("Midiendo", "Measuring"))),
      F.problem && h("p.h-error", { role: "alert" }, F.problem),
      s && h("p.medidas", {}, `${digits((s.whole_mm || s.size_mm)[0], 1)} × ${digits((s.whole_mm || s.size_mm)[1], 1)} mm${s.doubt_mm ? ` ± ${digits(s.doubt_mm, 1)}` : ""}`),
      s?.tilt_deg > 16 && h("p", {}, tr("La foto está inclinada. Desde arriba mide mejor", "The picture is tilted. From straight above it measures better")),
      s && holes.length > 0 && h("p", {}, `${holes.length === 1 ? tr("1 agujero de", "1 hole of") : `${holes.length} ${tr("agujeros de", "holes of")}`} ${holes.map((q) => digits(q.d, 1)).join(", ")} mm`),
      F.found && F.found.recipe !== "outline" && h("p", {}, `${tr("Es", "It is")}: ${say(catalog.recipes.find((r) => r.id === F.found.recipe))}`),
      part && s && h("div.h-dato", {}, h("span", {}, tr("Más o menos borde", "More or less edge")), h("input.h-des", { type: "range", min: "-1", max: "1", step: "0.1", value: String(F.level), "aria-label": tr("Más o menos borde", "More or less edge"), onchange: (event) => { F.level = Number(event.target.value); measure(); } })),
      part && s && h("div.h-dato", {}, h("span", {}, tr("Completar el lado roto", "Complete the broken side")), h("input.h-int", { type: "checkbox", checked: F.complete !== "no", "aria-label": tr("Completar el lado roto", "Complete the broken side"), onchange: (event) => { F.complete = event.target.checked ? "auto" : "no"; measure(); } })),
      part && s && F.complete !== "no" && field(tr("Cuánto medía entera", "Length when whole"), F.whole, { placeholder: digits(Math.max(...s.size_mm), 0), onchange: (event) => { F.whole = event.target.value; measure(); } }),
      s && field(tr("Grosor", "Thickness"), F.thick, { placeholder: "4", oninput: (event) => { F.thick = event.target.value; }, onchange: () => { if (F.kind === "part") measure(); } }),
      h("div.h-pie", {}, h("button.h-btn", { type: "button", onclick: close }, tr("Cancelar", "Cancel")), h("button.h-btn.h-btn-1", { type: "button", disabled: !F.found || F.waiting, onclick: () => {
        const values = { ...F.found.values };
        if (number(F.thick)) values.thick = number(F.thick);
        const questions = F.found.questions.filter((q) => q.missing.some((p) => !(p in values)));
        const { recipe } = F.found;
        close();
        make(recipe, values, { title: recipe === "outline" ? named(file.name) : "", questions });
      } }, tr("Hacer la pieza", "Make the part")))].filter(Boolean));
  }
  write();
  measure();
  $("button", box)?.focus();
}
