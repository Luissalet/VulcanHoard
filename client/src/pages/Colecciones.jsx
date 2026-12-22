import React, { useEffect, useState } from "react";
import { api } from "../api.js";
import { useApp } from "../App.jsx";
import { Thumb, partUri } from "../components/ModelCard.jsx";
import { tr } from "../components/animationI18n.js";
import { Empty, PageHeader } from "../components/ui.jsx";
import { Fold } from "../components/PartSheet.jsx";
import { day, dims, num, folder } from "../format.js";
import { useDraft } from "../useDraft.js";
import { useCopilotContext, useCopilotRefresh } from "../copilot.js";

const parts = (count) => `${num(count)} ${count === 1 ? tr("pieza", "part") : tr("piezas", "parts")}`;

/** The first parts of an album or a folder, on their shelf. */
function Strip({ query, count, href, label }) {
  const [models, setModels] = useState([]);
  useEffect(() => {
    let live = true;
    api.models({ ...query, sort: "-date", group: "copies", limit: 8 }).then((r) => live && setModels(r.models)).catch(() => {});
    return () => { live = false; };
  }, [JSON.stringify(query), count]);
  return <a className="tira" href={href} aria-label={label}>{models.map((m) => <Thumb key={m.id} model={m} />)}</a>;
}

/** Finds a part by its name, its folder or its number and puts it in the album. */
function AddParts({ album, onAdded }) {
  const { act } = useApp();
  const [q, setQ] = useState("");
  const [found, setFound] = useState(null);
  useCopilotContext({ album_id: album.id, editor: { kind: "album_parts", fields: { search: q }, dirty_fields: q ? ["search"] : [] } }, `album:${album.id}:add`, true);
  useEffect(() => {
    const text = q.trim();
    if (!text) { setFound(null); return undefined; }
    let live = true;
    const timer = setTimeout(async () => {
      const [named, numbered] = await Promise.all([api.models({ q: text, limit: 8, group: "copies" }).then((r) => r.models).catch(() => []),
        /^\d+$/.test(text) ? api.model(Number(text)).then((m) => [m]).catch(() => []) : []]);
      if (live) setFound([...numbered, ...named.filter((m) => !numbered.some((n) => n.id === m.id))]);
    }, 180);
    return () => { live = false; clearTimeout(timer); };
  }, [q]);
  const add = (model) => act(() => api.updateAlbum(album.id, { add: [model.id] }), tr(`«${model.name}» está en el álbum`, `“${model.name}” is in the album`)).then((r) => { if (r) { setQ(""); onAdded(); } });
  return <div className="buscador">
    <input type="search" className="field" value={q} onChange={(e) => setQ(e.target.value)} placeholder={tr("Añadir una pieza", "Add a part")} aria-label={tr("Añadir una pieza", "Add a part")} autoFocus />
    {found && <div className="buscador-lista">{found.length ? found.map((m) => <button key={m.id} type="button" className="h-fila" onClick={() => add(m)}><Thumb model={m} /><span className="h-crece h-corta">{m.name}</span><small className="num">{dims(m)}</small></button>)
      : <p className="help px-2 py-1">{tr("Ninguna pieza con ese nombre", "No part with that name")}</p>}</div>}
  </div>;
}

function AlbumPanel({ album, onChange, fresh }) {
  const { act } = useApp();
  const [models, setModels] = useState(null);
  const [open, setOpen] = useState(fresh);
  const draft = useDraft(album.id, { name: album.name });
  useEffect(() => { draft.receive({ name: album.name }); }, [album.name]);
  useCopilotContext({ album_id: album.id, editor: { kind: "album", fields: { ...draft.fields }, dirty_fields: draft.dirty } }, `album:${album.id}`, true);
  const loadModels = () => api.models({ album: album.id, limit: 200 }).then((r) => setModels(r.models)).catch(() => {});
  useCopilotRefresh(() => open ? loadModels() : undefined);
  useEffect(() => { if (open) loadModels(); }, [open, album.count, album.id]);

  const rename = async () => {
    const name = draft.fields.name.trim();
    if (name && draft.dirty.includes("name")) {
      const saved = await act(() => api.updateAlbum(album.id, { name }), tr("Nombre guardado", "Name saved"));
      if (saved) { draft.acknowledge({ name: draft.fields.name }, saved); onChange(); }
    }
  };
  const remove = (m) => act(() => api.updateAlbum(album.id, { remove: [m.id] }), tr(`«${m.name}» ya no está en el álbum`, `“${m.name}” is no longer in the album`)).then(onChange);
  const destroy = () => {
    if (!window.confirm(tr(`¿Eliminar el álbum «${album.name}»? Sus piezas se quedan en la biblioteca.`, `Delete the album “${album.name}”? Its parts stay in the library.`))) return;
    act(() => api.removeAlbum(album.id), tr("Álbum eliminado", "Album deleted")).then(onChange);
  };
  const drop = (event) => {
    let things = [];
    try { things = JSON.parse(event.dataTransfer.getData("application/x-hoard-thing") || "[]"); } catch { /* not one of ours */ }
    const ids = things.map((t) => /^hoard:\/\/vulcan\/model\/(\d+)$/.exec(t.uri || "")).filter(Boolean).map((m) => Number(m[1]));
    if (!ids.length) return;
    event.preventDefault(); event.stopPropagation();
    act(() => api.updateAlbum(album.id, { add: ids }), tr("Añadida al álbum", "Added to the album")).then(onChange);
  };

  return (
    <section data-copilot-editor={`album:${album.id}`} className="album" data-hoard-own-drop onDrop={drop}
      onDragOver={(e) => { if ([...e.dataTransfer.types].includes("application/x-hoard-thing")) e.preventDefault(); }}>
      <div className="album-cab">
        <input data-copilot-field="name" className="pieza-nombre" value={draft.fields.name} onChange={(e) => draft.edit({ name: e.target.value })} onBlur={rename}
          onKeyDown={(e) => { if (e.key === "Enter") e.currentTarget.blur(); }} aria-label={tr("Nombre del álbum", "Album name")} />
        <small className="help num">{parts(album.count)}</small>
        <button type="button" className="btn btn-sm" aria-expanded={open} onClick={() => setOpen((v) => !v)}>{open ? tr("Cerrar", "Close") : tr("Cambiar piezas", "Change parts")}</button>
        {album.count > 0 && <a className="btn btn-sm" href={new URL(`api/collections/${album.id}/package`, document.baseURI).href} download>{tr("Descargar ZIP", "Download ZIP")}</a>}
        <button type="button" className="btn btn-sm btn-danger" onClick={destroy}>{tr("Eliminar", "Delete")}</button>
      </div>
      {!open && album.count > 0 && <Strip query={{ album: album.id }} count={album.count} href={`#/galeria?album=${album.id}`} label={tr(`Ver ${album.name} en la galería`, `See ${album.name} in the gallery`)} />}
      {open && <>
        <AddParts album={album} onAdded={onChange} />
        {models && models.length > 0 && <ul className="album-piezas">{models.map((m) => <li key={m.id} data-hoard-thing={partUri(m)} data-hoard-type="mesh" data-hoard-title={m.name}>
          <a href={`#/modelo/${m.id}`}><Thumb model={m} /><b>{m.name}</b></a>
          <button type="button" className="btn btn-sm" onClick={() => remove(m)} aria-label={tr(`Quitar ${m.name} del álbum`, `Take ${m.name} out of the album`)} title={tr("Quitar del álbum", "Take out of the album")}>×</button></li>)}</ul>}
      </>}
    </section>
  );
}

export default function Colecciones() {
  const { status, act } = useApp();
  const [data, setData] = useState(null);
  const [name, setName] = useState("");
  const [fresh, setFresh] = useState(null);
  const load = () => api.collections().then(setData).catch(() => {});
  useCopilotRefresh(load);
  useCopilotContext({ editor: { kind: "album", fields: { name }, dirty_fields: name ? ["name"] : [] } }, "album:new");
  useEffect(() => { load(); }, [status?.counts?.models]);

  const create = async (e) => {
    e.preventDefault();
    if (!name.trim()) return;
    const created = await act(() => api.createAlbum({ name: name.trim(), model_ids: [] }), tr("Álbum creado", "Album created"));
    if (created) { setName(""); setFresh(created.id); load(); }
  };

  return (
    <div>
      <PageHeader title={tr("Colecciones", "Collections")}>
        <form data-copilot-editor="album:new" className="flex gap-2" onSubmit={create}>
          <input data-copilot-field="name" className="field" style={{ width: 220 }} placeholder={tr("Nombre del álbum", "Album name")} value={name} onChange={(e) => setName(e.target.value)} aria-label={tr("Nombre del álbum", "Album name")} />
          <button type="submit" className="btn btn-primary" disabled={!name.trim()}>{tr("Crear álbum", "Create album")}</button>
        </form>
      </PageHeader>
      <section className="seccion">
        <h2>{tr("Álbumes", "Albums")}</h2>
        {data && data.albums.length === 0 && <Empty title={tr("Ningún álbum", "No albums")}>{tr("Ponle nombre a uno y añade las piezas que van juntas.", "Name one and add the parts that go together.")}</Empty>}
        {(data?.albums || []).map((a) => <AlbumPanel key={a.id} album={a} onChange={load} fresh={a.id === fresh} />)}
      </section>
      <section className="seccion">
        <h2>{tr("Carpetas", "Folders")}</h2>
        {data && data.folders.length === 0 && <Empty title={tr("Ninguna carpeta", "No folders")} action={<a className="btn" href="#/carpetas">{tr("Añadir una carpeta", "Add a folder")}</a>} />}
        {(data?.folders || []).map((f) => {
          const href = `#/galeria?collection=${encodeURIComponent(f.name)}`;
          return <div key={f.name} className="album">
            <div className="album-cab"><a className="album-nombre" href={href}>{folder(f.name)}</a><small className="help num">{parts(f.count)}</small></div>
            <Strip query={{ collection: f.name }} count={f.count} href={href} label={tr(`Ver ${folder(f.name)} en la galería`, `See ${folder(f.name)} in the gallery`)} />
          </div>;
        })}
        {data?.jobs?.length > 0 && <Fold title={tr("Trabajos", "Jobs")} note={num(data.jobs.length)}>{data.jobs.map((job) =>
          <a key={job.key} className="h-fila" href={`#/galeria?job=${encodeURIComponent(job.key)}`}><span className="h-crece h-corta">{job.title}</span><small className="num">{parts(job.n)}, {day(job.at)}</small></a>)}</Fold>}
      </section>
    </div>
  );
}
