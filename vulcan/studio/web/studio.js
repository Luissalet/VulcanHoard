const english = navigator.language.toLowerCase().startsWith("en");
const tr = (es, en) => (english ? en : es);
document.documentElement.lang = english ? "en" : "es";
if (english) {
  for (const node of document.querySelectorAll("[data-en]")) node.textContent = node.dataset.en;
  for (const node of document.querySelectorAll("[data-en-label]")) { node.placeholder = node.dataset.enLabel; node.setAttribute("aria-label", node.dataset.enLabel); }
}
const ENGLISH = {
  library: ["3D library", "STL, 3MF, OBJ, GLB, glTF and FBX models: measures, collections, changes, animations and shop listings.", "Watch the folders and read them again when it turns on."],
  gepetto: ["Figures and reliefs", "Textures, UV, regions, editable relief and Blender projects."],
  daedalus: ["3D generation", "From a picture to a mesh, with refining, repair and models ready for games.", "Go on with the pending jobs when it turns on."],
  plato: ["Silhouettes", "Outline editor, composition, fit, relief and STL."],
  heron: ["CAD with measures", "Parametric recipes, booleans and checked solids in STEP and STL."],
  gulliver: ["Terrain and cities", "Maps, geographic relief, buildings and printable sets in STL and 3MF."],
  print: ["Print", "Print queue, sharing out in beds, filament, cost and how each piece came out."],
};
const said = (module) => { const [name, description, automation] = (english && ENGLISH[module.id]) || [module.name, module.description, module.automation]; return { name, description, automation }; };
let dockQuery = "";
let dockFocus = null;
const dockFold = (value) => String(value || "").normalize("NFD").replace(/\p{M}/gu, "").toLowerCase().trim();
const dockMatches = (value, query) => dockFold(value).includes(dockFold(query));
const $ = (selector) => document.querySelector(selector);
const element = (tag, value, className = "") => {
  const node = document.createElement(tag);
  node.textContent = value;
  node.className = className;
  return node;
};
async function request(path, options = {}) {
  const response = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  const data = await response.json();
  if (!response.ok)
    throw new Error(
      typeof data.detail === "string"
        ? data.detail
        : data.detail?.error || data.error || tr("No se pudo completar la operación.", "The operation could not be completed."),
    );
  return data;
}
function showError(message) {
  $("#error").textContent = message;
  $("#error").hidden = !message;
}
async function refresh() {
  try {
    const data = await request("/api/modules");
    const active = data.modules.filter((module) => module.enabled).length;
    const pending = data.modules.filter((module) => module.phase === "stopping").length;
    $("#summary").textContent = pending ? tr(`${pending} por cerrar`, `${pending} still closing`) : active ? tr(`${active} de ${data.modules.length} encendidas`, `${active} of ${data.modules.length} on`) : tr("Todas apagadas", "All off");
    $("#stop-all").disabled = !active && !pending;
    // Preserve in-progress project forms while reflecting the current engines.
    for (const select of document.querySelectorAll("[data-module-selector]")) {
      for (const option of select.options) {
        const module = data.modules.find((item) => item.id === option.value);
        if (module) option.textContent = said(module).name + (module.enabled ? "" : tr(" (apagada)", " (off)"));
      }
    }
    $("#modules").replaceChildren();
    for (const module of data.modules) {
      const row = element("article", "", "module");
      row.id = module.id;
      const words = said(module);
      const heading = element("h2", "");
      const open = element("a", words.name);
      open.href = `/${module.id}/`;
      heading.append(open);
      const content = element("p", words.description);
      const details = element("details", "");
      details.append(element("summary", tr("Sus datos", "Its data")), element("code", module.data_dir));
      const controls = element("div", "", "controls");
      const toggle = element("button", "", "switch");
      toggle.type = "button";
      toggle.setAttribute("role", "switch");
      toggle.setAttribute("aria-checked", String(module.enabled));
      toggle.setAttribute("aria-label", words.name);
      const label = element(
        "span",
        module.phase === "stopping" ? tr("Volver a apagar", "Turn off again") : module.enabled ? tr("Encendida", "On") : tr("Apagada", "Off"),
      );
      const track = element("span", "", "switch-track");
      track.setAttribute("aria-hidden", "true");
      track.append(element("span", "", "switch-thumb"));
      toggle.append(label, track);
      toggle.onclick = async () => {
        toggle.disabled = true;
        label.textContent = module.enabled || module.phase === "stopping" ? tr("Apagando", "Turning off") : tr("Encendiendo", "Turning on");
        showError("");
        try {
          await request(`/api/modules/${module.id}`, {
            method: "PUT",
            body: JSON.stringify({ enabled: module.phase !== "stopping" && !module.enabled }),
          });
        } catch (error) {
          showError(error.message);
        } finally {
          await refresh();
          document.getElementById(module.id)?.querySelector("button")?.focus();
        }
      };
      if (module.automation) {
        const auto = element("label", "", "automation");
        const check = element("input", "");
        check.type = "checkbox";
        check.checked = module.automatic;
        check.className = "h-cas";
        auto.title = words.automation;
        auto.append(check, document.createTextNode(module.id === "library" ? tr("Vigilar carpetas", "Watch folders") : tr("Seguir los trabajos", "Resume the jobs")));
        controls.append(auto);
        check.onchange = async () => {
          check.disabled = true;
          try {
            await request(`/api/modules/${module.id}`, {
              method: "PUT",
              body: JSON.stringify({
                enabled: module.enabled,
                automatic: check.checked,
              }),
            });
          } catch (error) {
            showError(error.message);
          } finally {
            await refresh();
          }
        };
      }
      const enter = element("a", tr("Abrir", "Open"), "h-btn");
      enter.href = open.href;
      enter.setAttribute("aria-label", `${tr("Abrir", "Open")} ${words.name}`);
      controls.append(toggle, enter);
      row.append(heading, content, controls, details);
      if (module.error) row.append(element("p", module.error, "module-error"));
      $("#modules").append(row);
    }
    $("#modules").setAttribute("aria-busy", "false");
  } catch (error) {
    showError(
      `${tr("Vulcan no responde", "Vulcan is not answering")}: ${error.message}`,
    );
  }
}
const familyArrival = new URLSearchParams(location.search).get("family") === "1";
let arrivedProject;
function showProjectArrival() {
  if (!familyArrival || !location.hash.startsWith("#project-") || arrivedProject === location.hash) return;
  arrivedProject = location.hash;
  const row = document.getElementById(location.hash.slice(1));
  const notice = $("#family-arrival");
  if (!row) {
    notice.classList.remove("sr-only");
    notice.textContent = english ? "This item is no longer available" : "Este elemento ya no está";
    return;
  }
  row.tabIndex = -1;
  row.focus({ preventScroll: true });
  row.scrollIntoView({ block: "center", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "instant" : "smooth" });
  row.setAttribute("data-hoard-arrived", "");
  notice.textContent = (english ? "Opened from the family: " : "Abierto desde la familia: ") + row.dataset.projectTitle;
  setTimeout(() => row.removeAttribute("data-hoard-arrived"), 4000);
}

function localProjectUrl(value, module) {
  try {
    const target = new URL(value, location.origin);
    if (target.origin === location.origin && !target.username && !target.password && target.pathname.startsWith("/" + module + "/")) return target.href;
  } catch { /* use the module page */ }
  return "/" + encodeURIComponent(module) + "/";
}

async function projects() {
  const [data, modules] = await Promise.all([
    request("/api/studio/projects"),
    request("/api/modules"),
  ]);
  const list = $("#project-list");
  // Capture after the requests, immediately before replacing rows, including later typing.
  const drafts = [...list.querySelectorAll('[data-project-id]')].map((row) => ({
    id: row.id, fields: [...row.querySelectorAll('input, select')].map((el, index) => ({ index, value: el.value, focused: el === document.activeElement, start: el.selectionStart, end: el.selectionEnd,
      dirty: el.tagName === 'SELECT' ? el.value !== ([...el.options].find((option) => option.defaultSelected) || el.options[0])?.value : el.value !== el.defaultValue,
    })).filter((field) => field.dirty),
  }));
  list.replaceChildren();
  if (!data.projects.length)
    list.append(
      element(
        "p",
        tr("Ningún proyecto todavía.", "No projects yet."),
      ),
    );
  for (const project of data.projects) {
    const row = element("article", "");
    row.id = "project-" + project.id;
    row.dataset.projectId = project.id;
    row.dataset.projectTitle = project.title;
    row.hidden = !dockMatches(project.title, dockQuery);
    row.append(element("h3", project.title));
    const status = element("p", "", "project-status");
    status.setAttribute("role", "status");
    const objects = element("div", "", "objetos");
    row.append(objects);
    const named = (key) => said(modules.modules.find((module) => module.id === key) || { id: key, name: key }).name;
    for (const link of project.links) {
      const target = element("a", "");
      target.href = localProjectUrl(link.url, link.module);
      target.append(element("span", link.title || link.native_id), element("small", named(link.module)), element("small", link.revision ? `${tr("revisión", "revision")} ${String(link.revision).slice(0, 12)}` : ""));
      objects.append(target);
    }
    project.artifacts.forEach((artifact, index) => {
      const block = element("div", "", "artifact-path");
      const download = element("a", artifact.path.split(/[\\/]/).pop());
      download.href = `/api/studio/projects/${project.id}/artifacts/${index}/file`;
      const from = element("small", named(artifact.module));
      from.title = `SHA-256 ${artifact.sha256}`;
      block.append(download, from);
      const indexButton = element(
        "button",
        tr("Llevar a la biblioteca", "Take to the library"),
        "h-btn h-btn-s",
      );
      indexButton.type = "button";
      indexButton.onclick = async () => {
        indexButton.disabled = true;
        status.textContent = tr("Llevándolo a la biblioteca", "Taking it to the library");
        try {
          await request(`/api/studio/projects/${project.id}/index-artifact`, {
            method: "POST",
            body: JSON.stringify({ artifact_index: index }),
          });
          await projects();
        } catch (error) {
          status.textContent = error.message;
        } finally {
          indexButton.disabled = false;
        }
      };
      block.append(indexButton);
      objects.append(block);
    });
    const more = element("details", "");
    more.append(element("summary", tr("Añadir", "Add")));
    row.append(more);
    const bind = element("fieldset", "");
    bind.append(element("legend", tr("Una pieza de una mesa", "A part from a table")));
    const fields = element("div", "", "piece-fields");
    const moduleSelect = element("select", "");
    moduleSelect.dataset.moduleSelector = "true";
    moduleSelect.className = "h-campo";
    moduleSelect.setAttribute("aria-label", `${tr("Mesa para", "Table for")} ${project.title}`);
    for (const module of modules.modules) {
      const option = element(
        "option",
        said(module).name + (module.enabled ? "" : tr(" (apagada)", " (off)")),
      );
      option.value = module.id;
      moduleSelect.append(option);
    }
    const read = element("button", tr("Ver sus piezas", "See its parts"), "h-btn");
    read.type = "button";
    const objectSelect = element("select", "");
    objectSelect.className = "h-campo";
    objectSelect.setAttribute("aria-label", `${tr("Pieza para", "Part for")} ${project.title}`);
    objectSelect.disabled = true;
    const save = element("button", tr("Añadir", "Add"), "h-btn");
    save.type = "button";
    save.disabled = true;
    let available = [];
    moduleSelect.onchange = () => {
      available = [];
      objectSelect.replaceChildren();
      objectSelect.disabled = save.disabled = true;
    };
    read.onclick = async () => {
      read.disabled = true;
      status.textContent = tr("Leyendo sus piezas", "Reading its parts");
      try {
        const result = await request(
          "/api/studio/objects/" + moduleSelect.value,
        );
        available = result.objects;
        objectSelect.replaceChildren();
        for (const object of available) {
          const option = element(
            "option",
            object.title,
          );
          option.value = object.native_id;
          objectSelect.append(option);
        }
        objectSelect.disabled = save.disabled = !available.length;
        status.textContent = available.length
          ? ""
          : tr("Esta mesa todavía no tiene piezas.", "This table has no parts yet.");
      } catch (error) {
        status.textContent =
          tr("Enciende la mesa para ver sus piezas.", "Turn the table on to see its parts.");
      } finally {
        read.disabled = false;
      }
    };
    save.onclick = async () => {
      const object = available.find(
        (item) => item.native_id === objectSelect.value,
      );
      if (!object) return;
      save.disabled = true;
      try {
        await request(`/api/studio/projects/${project.id}/links`, {
          method: "POST",
          body: JSON.stringify(object),
        });
        await projects();
      } catch (error) {
        status.textContent = error.message;
        save.disabled = false;
      }
    };
    fields.append(moduleSelect, read, objectSelect, save);
    bind.append(fields);
    more.append(bind);
    const artifactForm = element("form", "");
    const artifacts = element("fieldset", "");
    artifacts.append(element("legend", tr("Un archivo exportado", "An exported file")));
    const origin = element("select", "");
    origin.setAttribute(
      "aria-label",
      `${tr("De qué pieza sale el archivo de", "Which part the file comes from in")} ${project.title}`,
    );
    project.links.forEach((link, index) => {
      const option = element(
        "option",
        `${link.title || link.native_id} (${named(link.module)})`,
      );
      option.value = String(index);
      origin.append(option);
    });
    const path = element("input", "");
    path.required = true;
    path.className = "h-campo";
    origin.className = "h-campo";
    path.placeholder = tr("Ruta del archivo", "Path of the file");
    path.setAttribute(
      "aria-label",
      `${tr("Ruta del archivo exportado para", "Path of the exported file for")} ${project.title}`,
    );
    const register = element("button", tr("Añadir", "Add"), "h-btn");
    register.type = "submit";
    register.disabled = !project.links.length;
    const artifactFields = element("div", "", "piece-fields");
    artifactFields.append(origin, path, register);
    artifacts.append(artifactFields);
    artifactForm.append(artifacts);
    artifactForm.onsubmit = async (event) => {
      event.preventDefault();
      const link = project.links[Number(origin.value)];
      if (!link) return;
      register.disabled = true;
      try {
        await request(`/api/studio/projects/${project.id}/artifacts`, {
          method: "POST",
          body: JSON.stringify({
            module: link.module,
            native_id: link.native_id,
            revision: link.revision,
            path: path.value,
          }),
        });
        await projects();
      } catch (error) {
        status.textContent = error.message;
        register.disabled = false;
      }
    };
    more.append(artifactForm);
    row.append(status);
    list.append(row);
  }
  for (const draft of drafts) {
    const fields = document.getElementById(draft.id)?.querySelectorAll('input, select');
    for (const draftField of draft.fields) {
      const field = fields?.[draftField.index];
      if (!field) continue;
      field.value = draftField.value;
      if (draftField.focused) { field.focus(); if (typeof draftField.start === 'number') field.setSelectionRange(draftField.start, draftField.end); }
    }
  }
  showProjectArrival();
}
$("#project-form").onsubmit = async (event) => {
  event.preventDefault();
  const button = event.currentTarget.querySelector("button");
  button.disabled = true;
  showError("");
  try {
    await request("/api/studio/projects", {
      method: "POST",
      body: JSON.stringify({ title: $("#project-title").value }),
    });
    $("#project-form").reset();
    await projects();
  } catch (error) {
    showError(error.message);
  } finally {
    button.disabled = false;
  }
};
$("#stop-all").onclick = async () => {
  showError("");
  try {
    await request("/api/modules/stop-all", { method: "POST", body: "{}" });
  } catch (error) {
    showError(error.message);
  } finally {
    await refresh();
  }
};
installAppDock();
await refresh();
try {
  await projects();
} catch (error) {
  showError(error.message);
}


function installAppDock() {
  const app = window.HoardApp ||= { q: [] };
  const send = (method, ...args) => app[method] ? app[method](...args) : app.q.push([method, ...args]);
  const error = (code, message, candidates) => Object.assign(new Error(message), { code, candidates });
  const choose = (items, args, label) => {
    const exact = items.filter((item) => args.id ? item.id === args.id : dockFold(label(item)) === dockFold(args.name));
    const matches = exact.length || args.id ? exact : items.filter((item) => dockMatches(label(item), args.name));
    if (matches.length !== 1) throw error(matches.length ? 'ambiguous' : 'not_found', matches.length ? 'Several records match; use an id' : 'Record not found', matches.slice(0, 8).map((item) => ({ id: item.id, label: label(item) })));
    return matches[0];
  };
  const point = async (cursor, el) => { if (el) { el.scrollIntoView({ block: 'center' }); await cursor.to(el); } };
  const tool = (name, description, properties, required, handler) => send('registerTool', name, {
    description, inputSchema: { type: 'object', properties, required, additionalProperties: false },
  }, handler);
  const reference = { id: { type: 'string', minLength: 1 }, name: { type: 'string', minLength: 1 } };
  const requireRef = (args) => { if (!args.id && !args.name?.trim()) throw error('bad_args', 'Provide id or name'); };
  tool('vulcan_project', 'Select a shared project by id or unique name', reference, [], async (args, { cursor }) => {
    requireRef(args);
    const project = choose((await request('/api/studio/projects')).projects, args, (item) => item.title);
    dockQuery = ''; await projects();
    const row = document.getElementById('project-' + project.id);
    await point(cursor, row); location.hash = '#project-' + project.id;
    dockFocus = { kind: 'project', id: project.id, label: project.title };
    return { selected: project.id };
  });
  tool('vulcan_filter', 'Filter the shared projects by name; empty query clears it', { query: { type: 'string' } }, ['query'], async ({ query }, { cursor }) => {
    dockQuery = query; await projects();
    const rows = [...document.querySelectorAll('[data-project-id]')].filter((row) => !row.hidden);
    await point(cursor, rows[0] || $('#projects-title')); location.hash = '#projects'; dockFocus = null;
    return { query, count: rows.length };
  });
  tool('vulcan_module', 'Open a native module by id or unique name; it turns on by itself', reference, [], async (args, { cursor }) => {
    requireRef(args);
    const module = choose((await request('/api/modules')).modules, args, (item) => item.name);
    await point(cursor, document.getElementById(module.id));
    location.assign(`/${encodeURIComponent(module.id)}/`);
    return { opened: module.id };
  });
  tool('vulcan_view', 'Show functions or shared projects', { view: { type: 'string', enum: ['functions', 'projects'] } }, ['view'], async ({ view }, { cursor }) => {
    await point(cursor, document.getElementById(view)); location.hash = '#' + view; dockFocus = null; return { view };
  });
  const focus = (event) => {
    const project = event.target.closest?.('[data-project-id]');
    const module = event.target.closest?.('.module');
    if (project) dockFocus = { kind: 'project', id: project.dataset.projectId, label: project.dataset.projectTitle };
    else if (module) dockFocus = { kind: 'module', id: module.id, label: module.querySelector('h2')?.firstChild?.textContent || module.id };
  };
  document.addEventListener('click', focus); document.addEventListener('focusin', focus);
  send('setContext', () => ({ view: location.hash.startsWith('#project') ? 'projects' : 'functions', focus: dockFocus, summary: dockQuery ? `Project filter: ${dockQuery}` : '' }));
  send('onChanged', async () => { await refresh(); await projects(); });
}
