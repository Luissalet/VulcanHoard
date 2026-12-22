import React, { Suspense, lazy, useCallback, useEffect, useRef, useState } from "react";
import { api } from "../api.js";
import FamilyRelated, { FamilyText } from "../components/FamilyRelated.jsx";
import { tr } from "../components/animationI18n.js";
import { focusArrival } from "../family.js";
import { Icon, useApp } from "../App.jsx";
import { Thumb } from "../components/ModelCard.jsx";
import { FormatChip, TagEditor } from "../components/ui.jsx";
import { SCENE_FORMATS, UNITS_LABEL, bytes, listingText, num, when, folder } from "../format.js";
import { useDraft } from "../useDraft.js";
import { useCopilotContext, useCopilotRefresh } from "../copilot.js";
import CadParameters from "../components/CadParameters.jsx";
import ModelComparison from "../components/ModelComparison.jsx";
import PieceVariants from "../components/PieceVariants.jsx";
import PieceChanges, { ChangeBar } from "../components/PieceChanges.jsx";
import { usePieceChanges } from "../components/usePieceChanges.js";
import { usePartPlace } from "../partPlace.js";
import { Facts, Fold, MoreFacts, VariantStrip } from "../components/PartSheet.jsx";
import { LookPanel, PhotosPanel, SimplifyPanel, WebGlbPanel } from "../components/MeshTools.jsx";
import UvInspection from "../components/UvInspection.jsx";
import TexturePanel from "../components/TexturePanel.jsx";
import CodeModelLink from "../components/CodeModelLink.jsx";
import SlicerButton from "../components/SlicerButton.jsx";
import PrintAgain from "../components/PrintAgain.jsx";
import GltfValidationPanel, { GltfChip } from "../components/GltfValidation.jsx";
import AssetInspectionPanel from "../components/AssetInspection.jsx";
import { ModelAnimation } from "../components/AnimationPanel.jsx";

const Viewer = lazy(() => import("../components/Viewer.jsx")); // three.js loads only on the model page

function useDebouncedSave(save, owner, delay = 700) {
  const timer = useRef(null);
  useEffect(() => () => clearTimeout(timer.current), [owner]);
  return (value) => {
    clearTimeout(timer.current);
    timer.current = setTimeout(() => save(value), delay);
  };
}

function PartRow({ model, detail }) {
  return <a className="h-fila no-underline" href={`#/modelo/${model.id}`} title={model.path} data-hoard-thing={`hoard://vulcan/model/${model.id}`} data-hoard-title={model.name}>
    <span className="h-crece h-corta">{model.name}</span><small className="num">{detail}</small><FormatChip format={model.format} /></a>;
}

const TABS = [["pieza", tr("Pieza", "Part")], ["cambios", tr("Cambios", "Changes")], ["preparar", tr("Preparar", "Prepare")], ["ficha", tr("Ficha", "Listing")], ["familia", tr("Familia", "Family")]];
const ACTIONS = { agujero: "agujero", cambio: "", corte: "corte", bloque: "bloque", escala: "escala", pieza: "pieza" };

export default function Modelo(props) {
  const id = Number(props.param);
  const { notify } = useApp();
  const [model, setModel] = useState(null);
  const [error, setError] = useState(null);
  const owner = useRef(id);
  owner.current = id;
  const request = useRef(0);
  const load = useCallback(({ preserve = false } = {}) => {
    const mine = ++request.current;
    if (!Number.isSafeInteger(id) || id <= 0) { setModel(null); setError({ status: 404 }); return Promise.resolve(); }
    return api.model(id).then((value) => { if (owner.current === id && mine === request.current) { setModel(value); setError(null); } })
      .catch((problem) => { if (owner.current === id && mine === request.current) { if (preserve) notify(tr("No se pudo actualizar la pieza: ", "The part could not be refreshed: ") + problem.message); else { setModel(null); setError(problem); } } });
  }, [id, notify]);
  useEffect(() => { setModel(null); setError(null); load(); }, [load]);
  if (error) return <div className="cuerpo pt-4"><p role="alert">{error.status === 404 ? tr("Este elemento ya no está", "This item is no longer available") : tr("No se pudo cargar el modelo.", "The model could not be loaded.")}</p>
    <p className="flex gap-2 pt-2">{error.status !== 404 && <button type="button" className="btn" onClick={() => load()}>{tr("Reintentar", "Retry")}</button>}<a className="btn" href="#/galeria">{tr("Volver a la galería", "Back to the gallery")}</a></p></div>;
  if (!model || model.id !== id) return <p className="h-carga m-4">{tr("Abriendo la pieza", "Opening the part")}</p>;
  return <Part key={id} {...props} id={id} model={model} setModel={setModel} load={load} />;
}

function Part({ id, param, query, model, setModel, load }) {
  const { act, notify, refresh } = useApp();
  const ok = model.status === "ok";
  const asked = query.get("hacer"), family = query.get("family") === "1", fragment = query.get("focus");
  const [tab, setTab] = useState(asked != null ? "cambios" : fragment === "listing" ? "ficha" : "pieza");
  const [seen, setSeen] = useState(() => new Set([tab]));
  const [relatedCount, setRelatedCount] = useState(0);
  const [announcement, setAnnouncement] = useState("");
  const header = useRef(null), listingSection = useRef(null), notesSection = useRef(null), sheet = useRef(null);
  const metadata = useDraft(id, { name: "", notes: "", collection: "" });
  const empty = { title: "", description: "", tags: [], category: "", price_hint: "", language: "es" };
  const listingDraft = useDraft(id, empty);
  const listing = listingDraft.fields;
  const { name, notes, collection } = metadata.fields;
  const owner = useRef(id);
  owner.current = id;
  const [saved, setSaved] = useState("");
  const [similar, setSimilar] = useState(null);
  const [similarBusy, setSimilarBusy] = useState(false);
  const [similarError, setSimilarError] = useState("");
  const similarRequest = useRef(0);
  const [glbUrl, setGlbUrl] = useState(null);
  const [overlay, setOverlay] = useState(null);
  const [pieceKey, setPieceKey] = useState(null); // variants of one piece share the point of view
  const [bounds, setBounds] = useState(null);
  const [tool, setTool] = useState(ACTIONS[asked] || "");
  const [spot, setSpot] = useState(null);
  const reload = useCallback(() => { load({ preserve: true }); refresh(); window.dispatchEvent(new Event("vulcan:part")); }, [load, refresh]);
  const work = usePieceChanges(model, reload);
  work.bounds = bounds;

  const show = (next) => { setTab(next); setSeen((old) => new Set([...old, next])); sheet.current?.scrollTo?.({ top: 0 }); };
  usePartPlace(model, { tab, edits: work.kept?.edits, dirty: [...metadata.dirty, ...(listingDraft.dirty.length ? ["listing"] : [])], came: asked != null || Boolean(fragment), show });
  useEffect(() => {
    listingDraft.receive(model.listing || empty);
    metadata.receive({ name: model.name || "", notes: model.notes || "", collection: model.collection || "" });
  }, [model]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { if (asked != null) { show("cambios"); setTool(ACTIONS[asked] || ""); } }, [asked]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    setAnnouncement("");
    if (!family) return undefined;
    if (fragment === "listing") show("ficha"); else if (fragment === "notes") show("pieza");
    let leave = () => {};
    const timer = setTimeout(() => {
      const node = fragment === "listing" ? listingSection.current : fragment === "notes" ? notesSection.current : header.current;
      setAnnouncement(tr("Abierto desde la familia: ", "Opened from the family: ") + model.name);
      leave = focusArrival(node, true) || leave;
    }, 0);
    return () => { clearTimeout(timer); leave(); };
  }, [fragment, family]); // eslint-disable-line react-hooks/exhaustive-deps
  // A proposal is waiting: its changes are what the person came to see. It opens once, and only over the first sheet.
  const waiting = work.changes.filter((change) => change.status === "pending").length;
  const opened = useRef(false);
  useEffect(() => { if (waiting && !opened.current) { opened.current = true; if (tab === "pieza" && !family) show("cambios"); } }, [waiting]); // eslint-disable-line react-hooks/exhaustive-deps
  // The part with its changes is a variant of the original: go to it when it appears, and back when it goes.
  const lastOutput = useRef(undefined);
  useEffect(() => {
    if (!work.kept) return;
    const { output_id: output, model_id: source } = work.kept, before = lastOutput.current;
    lastOutput.current = output;
    if (before === undefined) return;
    if (output && output !== before && id === source) window.location.hash = `#/modelo/${output}?hacer=cambio`;
    if (!output && id !== source) window.location.hash = `#/modelo/${source}?hacer=cambio`;
  }, [work.kept, id]);
  useCopilotRefresh(load);
  useCopilotContext({ model_id: param, uri: `hoard://vulcan/model/${id}`, editor: { kind: "model", fields: { ...metadata.fields, listing: listingDraft.fields }, dirty_fields: [...metadata.dirty, ...listingDraft.dirty.map((field) => `listing.${field}`)] },
    ...(spot ? { picked: { at_mm: spot.at, direction: spot.direction } } : {}) }, `model:${param}`);
  useEffect(() => { if (!tool) setSpot(null); }, [tool]);

  const patch = async (changes, message, edited = changes) => {
    const updated = await act(() => api.updateModel(id, changes), message);
    if (updated && metadata.isCurrent()) {
      setModel((m) => ({ ...m, ...Object.fromEntries(Object.keys(changes).map((key) => [key, updated[key]])) }));
      metadata.acknowledge(edited, updated);
    }
  };
  const saveNotes = useDebouncedSave((value) => patch({ notes: value }).then(() => { if (owner.current === id) setSaved(tr("Notas guardadas", "Notes saved")); }), id);
  const saveName = useDebouncedSave((value) => value.trim() && patch({ name: value.trim() }, undefined, { name: value }), id);
  const saveListing = useDebouncedSave((changes) =>
    act(() => api.saveListing(id, { ...changes, source: "manual" })).then((r) => {
      if (r && listingDraft.isCurrent()) {
        setModel((m) => ({ ...m, has_listing: true, listing: r.listing }));
        listingDraft.acknowledge(changes, r.listing);
        setSaved(tr("Ficha guardada", "Listing saved"));
      }
    }),
    id,
  );
  const editListing = (changes) => { saveListing(listingDraft.edit(changes)); };
  const copy = async () => {
    try { await navigator.clipboard.writeText(listingText(listing, model)); notify(tr("Ficha copiada", "Listing copied")); }
    catch { notify(tr("No se pudo copiar; selecciona el texto a mano.", "It could not be copied; select the text by hand.")); }
  };
  const removeModel = async () => {
    let plan;
    try { plan = await api.removeModel(id, { dry_run: true }); }
    catch (e) { notify(tr("No se pudo preparar el borrado: ", "The removal could not be prepared: ") + e.message); return; }
    const files = plan.files?.map((f) => f.split(/[\\/]/).pop()).join(", ");
    const what = plan.file_kept
      ? tr(`El archivo se queda en ${plan.path}. Se quitan su entrada, su ficha, sus álbumes y su miniatura.`, `The file stays in ${plan.path}. Its entry, listing, albums and thumbnail are removed.`)
      : tr(`Vulcan creó este archivo: se borran también ${files}.`, `Vulcan made this file: ${files} are deleted too.`);
    if (!window.confirm(`${tr("¿Eliminar", "Delete")} «${model.name}»?\n\n${what}`)) return;
    const exclude = plan.file_kept && plan.root_change === null
      && window.confirm(tr("La carpeta se vuelve a leer y la pieza aparecería otra vez. ¿Dejarla fuera también de las próximas lecturas?", "The folder is read again and the part would come back. Leave it out of future reads too?"));
    const done = await act(() => api.removeModel(id, { exclude }));
    if (!done) return;
    notify(done.file_kept ? tr(`«${done.name}» ya no está en la biblioteca; el archivo sigue en su carpeta`, `«${done.name}» is out of the library; its file stays in its folder`) : tr(`«${done.name}» eliminado`, `«${done.name}» deleted`));
    window.location.hash = "#/galeria";
  };
  const findSimilar = async () => {
    const requestId = ++similarRequest.current;
    setSimilarBusy(true);
    setSimilarError("");
    try {
      const result = await api.similarModels(id);
      if (requestId === similarRequest.current) setSimilar(result.matches);
    } catch (e) {
      if (requestId === similarRequest.current) setSimilarError(e.message);
    } finally {
      if (requestId === similarRequest.current) setSimilarBusy(false);
    }
  };
  const dupes = model.dupes || { exact: [], near: [] };
  const picking = tab === "cambios" && ["agujero", "bloque", "pieza"].includes(tool);
  const sheetOf = (key, content) => seen.has(key) && <div key={key} hidden={tab !== key} role="tabpanel" aria-label={TABS.find((t) => t[0] === key)[1]}>{content}</div>;

  return (
    <div className="pieza" data-copilot-editor={`model:${param}`}>
      <p className="sr-only" role="status">{announcement}</p>
      <header ref={header} tabIndex={-1} aria-label={model.name} className="h-herr">
        <a className="h-btn h-btn-0 h-btn-i" href="#/galeria" aria-label={tr("Volver a la galería", "Back to the gallery")} title={tr("Galería", "Gallery")}><Icon d="M15 5l-7 7 7 7" /></a>
        {model.collection && <a className="help h-corta hidden md:block" style={{ maxWidth: 180 }} href={`#/galeria?collection=${encodeURIComponent(model.collection)}`}>{folder(model.collection)}</a>}
        <input data-copilot-field="name" className="pieza-nombre" value={name} aria-label={tr("Nombre", "Name")} title={model.path} data-look="content" onChange={(e) => { metadata.edit({ name: e.target.value }); saveName(e.target.value); }} />
        <span className="hidden items-center gap-2 md:flex">
          <FormatChip format={model.format} />
          {model.watertight === false && <span className="chip chip-warn">{tr("con agujeros", "with holes")}</span>}
          {model.units_guess !== "mm" && <span className="chip chip-warn">{UNITS_LABEL[model.units_guess]}</span>}
          {ok && <GltfChip key={id} model={model} />}
          {model.status === "skipped" && <span className="chip chip-warn">{tr("no analizado", "not analysed")}</span>}
          {model.status === "error" && <span className="chip chip-danger">{tr("no se pudo leer", "could not be read")}</span>}
        </span>
        <a className="h-btn" href={api.fileUrl(model.id)} download>{tr("Descargar", "Download")}</a>
        {ok && <SlicerButton modelIds={[model.id]} />}
      </header>

      <div className="escena" data-hoard-thing={`hoard://vulcan/model/${id}`} data-hoard-type="model/stl" data-hoard-title={model.name}>
        <ChangeBar work={work} />
        {model.error && <p className="h-aviso" role="alert" style={{ color: "var(--danger-ink)" }}>{model.error}</p>}
        {ok ? <Suspense fallback={<div className="visor"><span className="visor-espera h-carga">{tr("Abriendo la pieza", "Opening the part")}</span></div>}>
          <Viewer model={model} fill glbUrl={glbUrl} onCloseGlb={() => setGlbUrl(null)} overlay={overlay} pieceKey={pieceKey} change={glbUrl || overlay ? null : work.view} changeMode={work.mode}
            onPick={picking ? setSpot : null} spot={picking ? spot : null} onBounds={setBounds} /></Suspense> : <Thumb model={model} className="visor" />}
        <VariantStrip model={model} />
      </div>

      <aside className="ficha" data-hoard-pane="inspector">
        <div className="h-tabs" role="tablist">{TABS.map(([key, label]) => <button key={key} type="button" role="tab" aria-selected={tab === key} onClick={() => show(key)}>{label}
          {key === "cambios" && waiting + work.keptEdits.length > 0 && <span className="h-ins">{waiting || work.keptEdits.length}</span>}
          {key === "familia" && relatedCount > 0 && <span className="h-ins">{relatedCount}</span>}</button>)}</div>
        <div className="ficha-hoja" ref={sheet}>
          {sheetOf("pieza", <>
            <section className="panel"><Facts model={model} onChange={reload} /></section>
            <section className="panel flex flex-wrap gap-2">
              {ok && [["agujero", tr("Agujero", "Hole")], ["bloque", tr("Bloque", "Block")], ["corte", tr("Corte plano", "Flat cut")], ["escala", tr("Escala", "Scale")]].map(([key, label]) =>
                <button key={key} type="button" className="h-btn" onClick={() => { show("cambios"); setTool(key); }}>{label}</button>)}
            </section>
            {ok && <PrintAgain key={`print-${id}`} model={model} />}
            <section ref={notesSection} tabIndex={-1} className="panel">
              <h2>{tr("Etiquetas y notas", "Tags and notes")}</h2>
              <div className="mt-2"><TagEditor tags={model.tags} onChange={(tags) => patch({ tags })} /></div>
              <label className="label mt-3" htmlFor="notes">{tr("Notas", "Notes")}</label>
              <textarea data-copilot-field="notes" id="notes" className="field" value={notes} onChange={(e) => { metadata.edit({ notes: e.target.value }); saveNotes(e.target.value); }} placeholder={tr("Capa, soportes, material", "Layer, supports, material")} />
              <label className="label mt-3" htmlFor="collection">{tr("Colección", "Collection")}</label>
              <input data-copilot-field="collection" id="collection" className="field" value={collection} onChange={(e) => metadata.edit({ collection: e.target.value })} onBlur={() => metadata.dirty.includes("collection") && patch({ collection }, tr("Colección guardada", "Collection saved"))} />
              {model.albums?.length > 0 && <p className="help mt-2">{tr("Álbumes", "Albums")}: {model.albums.map((a) => <a key={a.id} className="btn-link" href={`#/galeria?album=${a.id}`}>{a.name}</a>).reduce((acc, el) => (acc.length ? [...acc, ", ", el] : [el]), [])}</p>}
            </section>
            {model.source_ref && <FamilyText key={model.source_ref} text={model.source_ref} />}
            <Fold title={tr("Archivo y malla", "File and mesh")} note={bytes(model.size_bytes)}><MoreFacts model={model} /></Fold>
            <div className="panel"><button type="button" className="h-btn h-btn-0 h-btn-s h-btn-x" onClick={removeModel}>{tr("Eliminar la pieza", "Delete the part")}</button></div>
          </>)}
          {sheetOf("cambios", <PieceChanges work={work} model={model} tool={tool} setTool={setTool} spot={spot}>
            {model.has_recipe && <CadParameters key={id} id={id} work={work} onRegenerated={reload} />}
            <CodeModelLink key={`code-${id}`} model={model} />
          </PieceChanges>)}
          {sheetOf("preparar", ok ? <>
            <Fold title={tr("Comprobar y preparar", "Check and prepare")} open><AssetInspectionPanel model={model} onPreview={setGlbUrl} onOverlay={(o) => { setGlbUrl(null); setOverlay(o); }} /></Fold>
            <Fold title={tr("Aligerar", "Make lighter")} note={`${num(model.triangles)} ${tr("triángulos", "triangles")}`}><SimplifyPanel model={model} /></Fold>
            <Fold title={tr("Colores e imágenes", "Colours and pictures")}><LookPanel model={model} /></Fold>
            <Fold title={tr("Texturizar", "Texture")}><TexturePanel key={id} model={model} onPreview={setGlbUrl} /></Fold>
            <Fold title={tr("GLB para la web", "GLB for the web")}><WebGlbPanel model={model} onPreview={setGlbUrl} /></Fold>
            {SCENE_FORMATS.includes(model.format) && <Fold title={tr("Animaciones", "Animations")} open><ModelAnimation key={id} model={model} onPreview={setGlbUrl} /></Fold>}
            {["glb", "gltf"].includes(model.format) && <Fold title={tr("Validar el glTF", "Validate the glTF")}><GltfValidationPanel key={id} model={model} /></Fold>}
            {model.format === "glb" && <Fold title={tr("Mapa UV", "UV map")}><UvInspection key={id} id={id} /></Fold>}
          </> : <p className="help pt-3">{tr("La pieza no se pudo leer.", "The part could not be read.")}</p>)}
          {sheetOf("ficha", <>
            <section ref={listingSection} tabIndex={-1} className="panel grid gap-3">
              <div><label className="label" htmlFor="l-title">{tr("Título", "Title")}</label>
                <input data-copilot-field="listing.title" id="l-title" className="field" value={listing.title} onChange={(e) => editListing({ title: e.target.value })} /></div>
              <div><label className="label" htmlFor="l-desc">{tr("Descripción", "Description")}</label>
                <textarea data-copilot-field="listing.description" id="l-desc" className="field" style={{ minHeight: 180 }} value={listing.description} onChange={(e) => editListing({ description: e.target.value })} /></div>
              <div className="trazo">
                <div><label className="label" htmlFor="l-cat">{tr("Categoría", "Category")}</label><input id="l-cat" className="field" value={listing.category} onChange={(e) => editListing({ category: e.target.value })} /></div>
                <div><label className="label" htmlFor="l-price">{tr("Precio", "Price")}</label><input id="l-price" className="field" value={listing.price_hint} onChange={(e) => editListing({ price_hint: e.target.value })} placeholder="3-5" /></div>
                <div><label className="label" htmlFor="l-lang">{tr("Idioma", "Language")}</label><input id="l-lang" className="field" value={listing.language} onChange={(e) => editListing({ language: e.target.value })} maxLength={10} /></div>
              </div>
              <div><span className="label">{tr("Etiquetas", "Tags")}</span><TagEditor tags={listing.tags} onChange={(tags) => editListing({ tags })} /></div>
              <div className="flex flex-wrap items-center gap-3">
                <button type="button" className="h-btn" onClick={copy}>{tr("Copiar la ficha", "Copy the listing")}</button>
                {saved ? <span className="help" role="status">{saved}</span> : model.listing && <span className="help">{tr("Guardada", "Saved")} {when(model.listing.listing_updated_at)}</span>}
              </div>
            </section>
            {ok && <PhotosPanel model={model} />}
          </>)}
          {seen.has("familia") || relatedCount > 0 || true ? <div hidden={tab !== "familia"} role="tabpanel" aria-label={tr("Familia", "Family")}>
            <PieceVariants model={model} onPiece={setPieceKey} />
            <Fold title={tr("Comparar con otra", "Compare with another")}><ModelComparison key={id} model={model} /></Fold>
            {(dupes.exact.length > 0 || dupes.near.length > 0) && <section className="panel" data-dupes>
              {dupes.exact.length > 0 && <><h2>{tr("Copias exactas", "Exact copies")}</h2>{dupes.exact.map((m) => <PartRow key={m.id} model={m} detail={bytes(m.size_bytes)} />)}</>}
              {dupes.near.length > 0 && <><h2 className="mt-2" title={tr("Mismos triángulos, y volumen y medidas a menos del 1 %", "Same triangles, and volume and measures within 1 %")}>{tr("Casi iguales", "Nearly the same")}</h2>{dupes.near.map((m) => <PartRow key={m.id} model={m} detail={bytes(m.size_bytes)} />)}</>}
            </section>}
            <section className="panel">
              <h2>{tr("Formas parecidas", "Similar shapes")}</h2>
              {model.watertight ? !similar && <button type="button" className="h-btn mt-2" disabled={similarBusy} onClick={findSimilar}>{similarBusy ? tr("Comparando", "Comparing") : tr("Buscar", "Search")}</button>
                : <p className="help mt-1">{tr("Hace falta una malla cerrada.", "It needs a closed mesh.")}</p>}
              {similarError && <p className="mt-2" role="alert" style={{ color: "var(--danger-ink)" }}>{similarError}</p>}
              {similar?.length === 0 && <p className="help mt-1">{tr("Ninguna se parece lo bastante.", "None is close enough.")}</p>}
              {similar?.length > 0 && <div className="mt-1">{similar.map((match) => <PartRow key={match.model.id} model={match.model} detail={`${Math.round(match.score * 100)} %`} />)}</div>}
            </section>
            <FamilyRelated key={id} uri={model.ref} title={model.name} onCount={setRelatedCount} />
          </div> : null}
        </div>
      </aside>
    </div>
  );
}
