// Where a part is left: the sheet that was open, the point of view and what was made of it. The family's place.js keeps it
// in the Hub and brings it back the next time the part is opened. Without it nothing happens.
import { useEffect, useRef } from "react";
import { familyUrl } from "./family.js";
import { lookFrom, viewOf } from "./pointOfView.js";

const NAMES = { name: ["el nombre", "its name"], notes: ["las notas", "its notes"], collection: ["la colección", "its collection"], listing: ["la ficha", "its listing"] };
const joined = (words, and) => (words.length > 1 ? `${words.slice(0, -1).join(", ")} ${and} ${words.at(-1)}` : words[0]);

/** What the person did in this visit, in a sentence: the changes made to the part, else what was written about it. */
export function whatWasDone(before, edits, touched) {
  const made = before && edits ? edits.filter((edit) => !before.includes(edit.id)) : [];
  if (made.length) {
    const labels = made.map((edit) => edit.label).filter(Boolean).slice(-3).join("; ");
    return { es: `Le hiciste ${made.length === 1 ? "un cambio" : `${made.length} cambios`}${labels ? `: ${labels}` : ""}`, en: `You made ${made.length === 1 ? "a change" : `${made.length} changes`} to it${labels ? `: ${labels}` : ""}` };
  }
  const fields = Object.keys(NAMES).filter((key) => touched.has(key));
  return fields.length ? { es: `Cambiaste ${joined(fields.map((key) => NAMES[key][0]), "y")}`, en: `You changed ${joined(fields.map((key) => NAMES[key][1]), "and")}` } : null;
}

/** `came`: the address already says what to show (a listing, a change), so the sheet stays where it asks. */
export function usePartPlace(model, { tab, edits, dirty, came, show }) {
  const now = useRef({});
  now.current = { tab, edits, came, show, name: model.name };
  const before = useRef(null), touched = useRef(new Set());
  useEffect(() => { if (edits && !before.current) before.current = edits.map((edit) => edit.id); }, [edits]);
  useEffect(() => { dirty.forEach((field) => touched.current.add(field)); }, [dirty.join()]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    let over = false, stop = () => {};
    const first = now.current.tab;
    import(/* @vite-ignore */ familyUrl("place.js").href).then((module) => {
      if (over) return;
      stop = module.track(`hoard://vulcan/model/${model.id}`, {
        title: () => now.current.name,
        did: () => { const text = whatWasDone(before.current, now.current.edits, touched.current); return text && { text }; },
        view: () => ({ tab: now.current.tab, look: viewOf(model.id) }),
        restore: (view, _found, asked) => {
          if (view?.tab && (asked || (!now.current.came && now.current.tab === first))) now.current.show(view.tab);
          lookFrom(model.id, view?.look);
        },
      });
    }).catch(() => {});
    return () => { over = true; stop(); };
  }, [model.id]);
}
