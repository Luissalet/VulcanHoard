// Where one looks at a part from, in sizes of the part. It is carried to the other variants of the same piece, and kept
// through the family (partPlace.js) until the next visit.
let carried = null; // {piece, target, offset}
let shown = null;   // the part on screen: {model, read, look}
let asked = null;   // {model, view}: a view to start from when that part is painted

const point = (value) => Array.isArray(value) && value.length === 3 && value.every(Number.isFinite);
const valid = (view) => Boolean(view) && point(view.target) && point(view.offset) && view.offset.some(Boolean);

export const carry = (piece, view) => { if (piece && valid(view)) carried = { piece, ...view }; };

/** What the viewer starts from: the view asked for, else the one carried from another variant, else null (its own). */
export function startingView(model, piece) {
  if (asked && asked.model === model) { const { view } = asked; asked = null; return view; }
  return piece && carried?.piece === piece ? carried : null;
}

/** The viewer says that a part is on screen. Returns what to call when it leaves. */
export function onScreen(model, read, look) {
  const mine = { model, read, look };
  shown = mine;
  return () => { if (shown === mine) shown = null; };
}

export const viewOf = (model) => (shown?.model === model ? shown.read() : null);

export function lookFrom(model, view) {
  if (!valid(view)) return;
  if (shown?.model === model) shown.look(view); else asked = { model, view };
}
