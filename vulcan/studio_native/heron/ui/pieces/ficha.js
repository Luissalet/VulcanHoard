// The sheet beside the part: its dimensions, what the workshop says, the fits and how it is printed.
import { $, at, call, digits, h, hours, number, problem, say, signed, toast, tr } from "./base.js";
import { Visor, unpack } from "./visor.js";

const UNITS = { mm: "mm", kg: "kg", deg: "°" };
export const shownValue = (param, value) => (param.kind === "deg" ? `${digits(value, 0)}°` : param.kind === "count" ? String(value) : `${digits(value)}${UNITS[param.kind] ? ` ${UNITS[param.kind]}` : ""}`);
export const unitOf = (param) => UNITS[param.kind];
const TABS = [["medidas", tr("Medidas", "Dimensions")], ["taller", tr("Taller", "Workshop")], ["encaje", tr("Encaje", "Fit")], ["impresion", tr("Impresión", "Printing")]];
const LEVELS = { bad: ["h-ins.h-ins-x", tr("Arréglalo", "Fix it")], warn: ["h-ins.h-ins-on", tr("Ojo", "Watch")], good: ["h-ins.h-ins-ok", tr("Bien", "Good")], note: ["h-ins", tr("Consejo", "Tip")] };
const SIDES = [["0,0,-1", tr("De pie", "Upright")], ["0,0,1", tr("Boca abajo", "Upside down")], ["0,1,0", tr("Sobre la espalda", "On its back")], ["0,-1,0", tr("Sobre el frente", "On its front")], ["1,0,0", tr("Lado derecho", "Right side")], ["-1,0,0", tr("Lado izquierdo", "Left side")]];
const sideOf = (down) => down.map((v) => Math.round(v) + 0).join(",");

/** ``bench``: the state of the page and what it can do (piezas.js). */
export function drawSheet(bench) {
  const { S } = bench, el = $(".pz-ficha");
  if (!el || !S.piece) return;
  const kept = $(".h-rueda", el)?.scrollTop || 0, tab = el.dataset.tab;
  el.dataset.tab = S.tab;
  const body = h("div.h-rueda", {}, S.part ? { medidas: sizes, taller: workshop, encaje: fits, impresion: printing }[S.tab](bench) : null);
  el.replaceChildren(h("div.h-tabs", { role: "tablist" }, TABS.map(([id, label]) => h("button", { type: "button", role: "tab", "aria-selected": String(S.tab === id), onclick: () => bench.openTab(id) }, label))), body);
  if (tab === S.tab) body.scrollTop = kept;
}

// ---- dimensions
function control(bench, param) {
  const { S, commit, typed, light } = bench, value = S.part.values[param.name], own = param.name in S.piece.params;
  const back = own && param.auto && h("button.quitar", { type: "button", title: tr("Que vuelva a seguir a las demás", "Let it follow the others again"), onclick: () => commit({ [param.name]: null }) }, "auto");
  let input;
  if (param.kind === "choice") {
    input = h("select.h-sel", { "aria-label": say(param), onchange: () => commit({ [param.name]: param.options[input.selectedIndex].value }) }, param.options.map((o) => h("option", { selected: String(o.value) === String(value) }, say(o))));
  } else if (param.kind === "bool") {
    input = h("input.h-int", { type: "checkbox", checked: Boolean(value), "aria-label": say(param), onchange: () => commit({ [param.name]: input.checked }) });
  } else {
    const field = h("input.h-campo", { inputmode: "decimal", autocomplete: "off", value: digits(value), "aria-label": say(param), data: own || !param.auto ? {} : { auto: "1" }, onchange: () => typed(param.name, field.value), onfocus: () => light(param.name), onblur: () => light(null),
      onkeydown: (event) => {
        if (event.key !== "ArrowUp" && event.key !== "ArrowDown") return;
        event.preventDefault();
        typed(param.name, bench.within(param, number(field.value) + (event.key === "ArrowUp" ? 1 : -1) * (param.step || 1) * (event.shiftKey ? 10 : 1)));
      } });
    input = h("div.pz-num", {}, field, UNITS[param.kind] && h("small", {}, UNITS[param.kind]));
  }
  return h(param.kind === "bool" ? "label.h-dato" : "div.h-dato", { data: { param: param.name }, onpointerenter: () => light(param.name), onpointerleave: () => light(null) }, h("span", {}, say(param), back && " ", back), input);
}

function sizes(bench) {
  const { S, commit, recipeOf, create } = bench;
  const params = recipeOf(S.piece.recipe).params.filter((p) => p.kind !== "data" && S.part.shown.includes(p.name));
  const rest = params.filter((p) => p.detail), out = [params.filter((p) => !p.detail).map((p) => control(bench, p))];
  if (rest.length) out.push(h("h2", {}, tr("Más medidas", "More dimensions")), rest.map((p) => control(bench, p)));
  if (S.piece.recipe === "outline") {
    const copy = async (axis) => { try { const done = await call("pieces/photo/complete", { method: "POST", body: { shape: S.part.values.shape, axis } }); await commit({ shape: done.shape, width: null, height: null }); } catch (error) { problem(error); } };
    out.push(h("h2", {}, tr("Lo que falta", "What is missing")), h("div.pz-fila", {}, h("button.h-btn", { type: "button", onclick: () => copy("x") }, tr("Copiar de lado a lado", "Copy across")), h("button.h-btn", { type: "button", onclick: () => copy("y") }, tr("Copiar de arriba abajo", "Copy up and down"))));
  }
  const others = (S.others || []).slice(0, 3).map(recipeOf).filter(Boolean);
  if (others.length) out.push(h("h2", {}, tr("También podría ser", "It could also be")), h("div.pz-fila", {}, others.map((r) => h("button.h-btn", { type: "button", onclick: () => create(r.id, {}, { asked: S.piece.asked }) }, say(r)))));
  if (S.part.hardware.length) out.push(h("h2", {}, tr("Además hace falta", "You also need")), h("ul.pz-lista", {}, S.part.hardware.map((x) => h("li", {}, h("span", {}, say(x)), x.count > 1 && h("span", {}, String(x.count))))));
  if (S.part.notes.length) out.push(h("h2", {}, tr("Al montarla", "When you fit it")), S.part.notes.map((n) => h("p", {}, say(n))));
  for (const [head, thing] of [[tr("Es para", "It is for"), S.piece.origin], [tr("Se guarda en", "It is kept in"), S.piece.place]]) {
    if (!thing?.uri) continue;
    out.push(h("h2", {}, head), h("button.h-fila", { type: "button", data: { hoardThing: thing.uri, hoardTitle: thing.title || "" }, onclick: () => bench.openUri(thing.uri) }, h("span.h-crece", {}, thing.title || thing.uri.replace("hoard://", ""))));
  }
  return out;
}

// ---- the workshop
function workshop(bench) {
  const { S, check, propose } = bench, out = [];
  if (S.proposals.length) out.push(waiting(bench));
  if (!S.report) {
    out.push(S.checking ? h("p", { role: "status" }, h("span.h-carga", {}, tr("Calculando dónde se rompe", "Working out where it breaks"))) : h("div.h-vacio", {}, h("b", {}, tr("Sin revisar", "Not checked")), h("button.h-btn.h-btn-1", { type: "button", onclick: check }, tr("Revisar la pieza", "Check the part"))));
    return out;
  }
  for (const r of S.report.remarks) {
    const [cls, label] = LEVELS[r.level];
    out.push(h("div.pz-nota", {}, h("div.cab", {}, h("p", {}, say(r)), h(`span.${cls}`, {}, label)), r.fixes.map((f) => {
      const cost = f.minutes === undefined ? null : [f.margin && `${tr("aguanta", "holds")} ${digits(f.margin * S.report.strength.asked_kg, 0)} kg`, signed(f.grams, "g"), f.minutes ? signed(f.minutes, "min", 0) : null].filter(Boolean).join(", ");
      return h("div.arreglo", {}, h("span", {}, say(f)), cost && h("small", {}, cost), f.test ? h("button.h-btn.h-btn-s", { type: "button", onclick: () => bench.openTab("encaje") }, tr("Ver", "See")) : h("button.h-btn.h-btn-s", { type: "button", onclick: () => propose(f, r) }, tr("Probar", "Try")));
    })));
  }
  if (!S.report.remarks.length) out.push(h("div.h-vacio", {}, h("b", {}, tr("Nada que cambiar", "Nothing to change"))));
  return out;
}

const SETUP = { material: tr("Plástico", "Plastic"), walls: tr("Paredes", "Walls"), infill: tr("Relleno", "Infill"), layer: tr("Capa", "Layer"), nozzle: tr("Boquilla", "Nozzle"), printer: tr("Impresora", "Printer") };
function waiting(bench) {
  const { S, paramOf, decide } = bench, changes = S.proposals.flatMap((p) => p.changes), before = S.old?.figures, after = S.part?.figures;
  const name = (path) => { const [group, key] = path.split("/"); return group === "params" ? say(paramOf(key)) || key : group === "orient" ? tr("En la cama", "On the bed") : SETUP[key] || key; };
  const value = (path, v) => {
    const [group, key] = path.split("/"), p = group === "params" && paramOf(key);
    if (v === null || v === undefined) return "auto";
    if (group === "orient") return (SIDES.find(([side]) => side === sideOf(v))?.[1] || tr("girada", "turned")).toLowerCase();
    if (!p) return key === "infill" ? `${Math.round(v * 100)} %` : key === "material" ? bench.material(v) : typeof v === "number" ? digits(v) : String(v);
    return p.kind === "choice" ? say(p.options.find((o) => String(o.value) === String(v))) : p.kind === "bool" ? (v ? tr("sí", "yes") : "no") : p.kind === "data" ? tr("otro dibujo", "another drawing") : shownValue(p, v);
  };
  const was = (c) => { const [group, key] = c.path.split("/"); return c.before ?? (group === "params" ? S.old?.values?.[key] : group === "setup" ? S.piece.setup[key] : S.old?.bodies?.find((b) => b.name === key)?.down); };
  return h("section", {}, h("h2", {}, tr("Cambios por decidir", "Changes to decide")),
    changes.map((c) => h("div.pz-cambio", {}, h("span", {}, `${name(c.path)} `, h("s", {}, value(c.path, was(c))), " ", h("b", {}, value(c.path, c.after))),
      h("button.h-btn.h-btn-s", { type: "button", onclick: () => decide("keep", [c.id]) }, tr("Conservar", "Keep")), h("button.h-btn.h-btn-0.h-btn-s", { type: "button", onclick: () => decide("discard", [c.id]) }, tr("Descartar", "Discard")), c.reason && h("small", {}, c.reason))),
    before && after && h("p.pz-cifras", { style: "padding:8px 0 0" }, `${signed(after.grams - before.grams, "g")}, ${signed(after.minutes - before.minutes, "min", 0)}`),
    changes.length > 1 && h("div.pz-fila", { style: "padding:8px 0" }, h("button.h-btn.h-btn-1", { type: "button", onclick: () => decide("keep", "all") }, tr("Conservar todo", "Keep all"), " ", h("kbd.h-tecl", {}, "A")), h("button.h-btn.h-btn-0", { type: "button", onclick: () => decide("discard", "all") }, tr("Descartar todo", "Discard all"), " ", h("kbd.h-tecl", {}, "X"))));
}

// ---- the fit
function fits(bench) {
  const { S } = bench, out = [], kindName = (kind) => say(S.catalog.kinds[kind]).toLowerCase();
  if (!S.part.critical.length) return [h("div.h-vacio", {}, h("b", {}, tr("No tiene que encajar con nada", "It does not have to fit anything")))];
  for (const zone of S.part.critical) {
    const now = S.part.fits[zone.kind], test = S.piece.tests.find((t) => t.zone === zone.id);
    const source = { tested: tr("Probada", "Tested"), moved: tr("Por tus pruebas", "From your tests"), table: tr("De tabla", "From the table") }[now.source];
    out.push(h("div.pz-nota", {}, h("div.cab", {}, h("p", {}, h("b", {}, say(zone))), h(`span.h-ins${now.source === "tested" ? ".h-ins-ok" : ""}`, {}, source)),
      h("p", {}, `${digits(now.mm)} mm ${tr("por lado", "per side")}, ${kindName(zone.kind)}, ${bench.material(S.piece.setup.material)}`), test && samples(bench, test, zone),
      h("div.pz-fila", {}, h("button.h-btn", { type: "button", onclick: (event) => make(bench, zone.id, event.currentTarget) }, test ? tr("Hacer otra prueba", "Make another test") : tr("Hacer la prueba de encaje", "Make the fit test")))));
  }
  const kept = S.catalog.fits.filter((f) => f.printer === S.piece.setup.printer);
  const forget = async (f) => { try { S.catalog.fits = (await call(`pieces/fits/${f.id}`, { method: "DELETE" })).fits; await bench.reload(); } catch (error) { problem(error); } };
  if (kept.length) out.push(h("h2", {}, tr("Lo que ya sabe tu impresora", "What your printer has taught")), h("ul.pz-lista", {}, kept.map((f) => h("li", {}, h("span", {}, `${bench.material(f.material)}, ${digits(f.nozzle)}, ${kindName(f.kind)}`), h("span", {}, `${digits(f.clearance)} mm `, h("button.quitar", { type: "button", onclick: () => forget(f) }, tr("olvidar", "forget")))))));
  return out;
}
async function make(bench, zone, button) {
  const text = button.textContent;
  button.disabled = true;
  button.textContent = tr("Preparando la prueba", "Preparing the test");
  try { await call(`pieces/${bench.S.piece.id}/test`, { method: "POST", body: { zone } }); await bench.reload(); } catch (error) { problem(error); button.disabled = false; button.textContent = text; }
}
function samples(bench, test, zone) {
  const host = h("div.pz-mini", { data: { look: "content" } });
  call(`pieces/tests/${test.id}/test.bin`, { raw: true }).then((data) => {
    if (!host.isConnected) return;
    const small = new Visor(host, {});
    small.showDims = false;
    small.show(unpack(data));
  }).catch(() => {});
  const pick = async (mark) => {
    try {
      const done = await call("pieces/fits", { method: "POST", body: { test: test.id, mark } });
      if (done.fits) bench.S.catalog.fits = done.fits;
      await bench.reload();
      toast(done.kept ? tr(`Guardado: ${digits(done.kept.clearance)} mm. Desde ahora todas las piezas salen así`, `Kept: ${digits(done.kept.clearance)} mm. From now on every part uses it`) : tr("Aquí tienes otra tanda", "Here is another round"));
    } catch (error) { problem(error); }
  };
  const asked = zone.kind === "hinge" ? tr("¿Cuál gira suave?", "Which one turns smoothly?") : tr("¿Cuál entró bien?", "Which one fitted?");
  return h("div", { style: "display:grid;gap:8px" }, host,
    h("div.pz-fila", {}, h("a.h-btn", { href: at(`api/pieces/tests/${test.id}/test.3mf`), download: "prueba.3mf" }, tr("Bajar la prueba", "Download the test")), h("span.pz-cifras", {}, `${digits(test.figures.grams)} g, ${hours(test.figures.minutes)}`)),
    h("p", {}, test.chosen?.clearance !== undefined ? `${tr("Entró bien la", "The one that fitted")}: ${test.chosen.mark}` : asked),
    h("div.pz-muestras", {}, test.samples.map((s) => h("button.h-btn", { type: "button", "aria-pressed": String(test.chosen?.mark === s.mark), onclick: () => pick(s.mark) }, s.mark, h("small", {}, digits(s.clearance))))),
    h("div.pz-fila", {}, h("button.h-btn.h-btn-0", { type: "button", onclick: () => pick("tight") }, tr("Todas aprietan", "All too tight")), h("button.h-btn.h-btn-0", { type: "button", onclick: () => pick("loose") }, tr("Todas bailan", "All too loose"))));
}

// ---- how it is printed
function printing(bench) {
  const { S, commit } = bench, { setup, own_setup: own } = S.piece;
  const put = (values) => commit({}, { setup: values });
  const line = (label, input) => h("div.h-dato", {}, h("span", {}, label), input);
  const amount = (key, unit, scale = 1) => { const field = h("input.h-campo", { inputmode: "decimal", value: digits(setup[key] * scale), "aria-label": SETUP[key], data: key in own ? {} : { auto: "1" }, onchange: () => { const v = number(field.value); if (Number.isFinite(v)) put({ [key]: v / scale }); else drawSheet(bench); } }); return line(SETUP[key], h("div.pz-num", {}, field, unit && h("small", {}, unit))); };
  const pick = (label, options, value, run) => { const el = h("select.h-sel", { "aria-label": label, onchange: () => run(el.value) }, options.map(([id, text]) => h("option", { value: id, selected: id === value }, text))); return line(label, el); };
  const printer = h("input.h-campo", { value: setup.printer, placeholder: tr("Sin nombre", "No name"), "aria-label": SETUP.printer, onchange: () => {
    const name = printer.value.trim(), known = (S.printers || []).find((p) => p.name === name);
    put({ printer: name, ...(known?.bed ? { bed: known.bed } : {}), ...(known?.nozzle ? { nozzle: known.nozzle } : {}) });
  } });
  printer.setAttribute("list", "impresoras");
  const bed = h("input.h-campo", { value: setup.bed.map((v) => digits(v, 0)).join(" × "), "aria-label": tr("Cama", "Bed"), onchange: () => { const v = bed.value.split(/[^\d.,]+/).filter(Boolean).map(number); if (v.length === 3 && v.every(Number.isFinite)) put({ bed: v }); else drawSheet(bench); } });
  const clear = Object.fromEntries(Object.keys(own).map((k) => [k, null])), f = S.part.figures;
  const forAll = async () => { try { S.catalog.setup = (await call("pieces/setup", { method: "PUT", body: setup })).setup; await call(`pieces/${S.piece.id}`, { method: "PATCH", body: { setup: clear } }); await bench.reload(); toast(tr("Así se imprimirán todas las piezas", "Every part will be printed like this")); } catch (error) { problem(error); } };
  return [h("datalist", { id: "impresoras" }, [...new Set([...S.catalog.printers, ...(S.printers || []).map((p) => p.name)])].map((p) => h("option", { value: p }))), line(SETUP.printer, printer), pick(SETUP.material, S.catalog.materials.map((m) => [m.id, m.name]), setup.material, (material) => put({ material })),
    amount("nozzle", "mm"), amount("layer", "mm"), amount("walls"), amount("infill", "%", 100), Object.assign(line(tr("Cama", "Bed"), bed), { className: "h-dato cama" }), pick(tr("Velocidad", "Speed"), S.catalog.paces.map((p) => [p.id, say(p)]), setup.pace, (pace) => put({ pace })),
    Object.keys(own).length > 0 && h("div.pz-fila", { style: "padding:8px 0 0" }, h("button.h-btn", { type: "button", onclick: forAll }, tr("Usar para todas", "Use for all")), h("button.h-btn.h-btn-0", { type: "button", onclick: () => put(clear) }, tr("Volver a lo de siempre", "Back to the usual"))),
    h("h2", {}, tr("En la cama", "On the bed")),
    S.part.bodies.map((body) => { const set = S.piece.orient[body.name]; return pick(`${say(body)}${body.copies > 1 ? ` × ${body.copies}` : ""}`, [["auto", tr("La mejor", "The best one")], ...SIDES], set ? sideOf(set) : "auto", (v) => commit({}, { orient: { [body.name]: v === "auto" ? null : v.split(",").map(Number) } })); }),
    h("h2", {}, tr("Lo que gasta", "What it takes")), h("ul.pz-lista", {}, h("li", {}, h("span", {}, SETUP.material), h("span", {}, `${digits(f.grams, 1)} g, ${digits(f.cost)} €`)), h("li", {}, h("span", {}, tr("Tiempo", "Time")), h("span", {}, hours(f.minutes))), h("li", {}, h("span", {}, tr("Alto", "Height")), h("span", {}, `${digits(f.height_mm, 1)} mm`)))];
}
