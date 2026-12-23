// Pieces dragged from anywhere in the app onto the «Colecciones» entry of the menu go into an album, with a way back.
import { useState } from "react";
import { api } from "./api.js";
import { tr } from "./components/animationI18n.js";

const THING = "application/x-hoard-thing";
const accepts = (e) => [...e.dataTransfer.types].some((type) => type === THING || type === "text/uri-list");

/** The model ids a drag carries: the family's own list of things, or else the address of the card's link. */
export function modelIds(data) {
  let text = "";
  try { text = JSON.parse(data.getData(THING) || "[]").map((x) => x.uri).join("\n"); } catch { /* not ours */ }
  text ||= data.getData("text/uri-list");
  return [...new Set([...text.matchAll(/(?:hoard:\/\/vulcan\/model\/|#\/modelo\/)(\d+)/g)].map((m) => Number(m[1])))];
}

export function useAlbumDrop(act, notify) {
  const [over, setOver] = useState(false);
  const say = (text, actions) => (window.hoardGestures?.toast ? window.hoardGestures.toast(text, { actions, ms: 12000 }) : notify(text));
  const add = async (album, ids) => {
    const fresh = ids.filter((id) => !album.model_ids.includes(id));
    if (!fresh.length) return say(tr(`Ya estaba en «${album.name}».`, `Already in “${album.name}”.`));
    const done = await act(() => api.updateAlbum(album.id, { add: fresh }));
    if (!done) return;
    say(tr(`${fresh.length} al álbum «${album.name}».`, `${fresh.length} added to “${album.name}”.`), [{
      title: { es: "Deshacer", en: "Undo" },
      run: async () => { if (await act(() => api.updateAlbum(album.id, { remove: fresh }))) say(tr(`Quitado de «${album.name}».`, `Removed from “${album.name}”.`)); },
    }]);
  };
  const drop = async (e) => {
    setOver(false);
    if (!accepts(e)) return;
    e.preventDefault();
    const ids = modelIds(e.dataTransfer);
    if (!ids.length) return;
    const albums = (await act(() => api.collections()))?.albums;
    if (!albums) return;
    if (!albums.length) return say(tr("Todavía no hay álbumes: crea uno en Colecciones.", "No albums yet: create one in Collections."));
    if (albums.length === 1) return add(albums[0], ids);
    say(tr("¿A qué álbum?", "Which album?"), albums.map((album) => ({ title: album.name, run: () => add(album, ids) })));
  };
  return {
    "data-hoard-own-drop": "",
    style: over ? { background: "var(--hoard-elevated)" } : undefined,
    onDragEnter: (e) => { if (accepts(e)) setOver(true); },
    onDragOver: (e) => { if (accepts(e)) { e.preventDefault(); e.dataTransfer.dropEffect = "copy"; setOver(true); } },
    onDragLeave: (e) => { if (!e.currentTarget.contains(e.relatedTarget)) setOver(false); },
    onDrop: drop,
  };
}
