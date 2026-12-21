// The changes of a part: what an agent proposes, what the person is trying out and what is already kept, and the
// geometry each selection shows over the part.
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api } from "../api.js";
import { familyUrl } from "../family.js";
import { tr } from "./animationI18n.js";

const GEOMETRY = new Set(["params", "recipe", "edits"]);
export const isGeometry = (change) => change.op !== "call" && GEOMETRY.has((change.path || "").split("/")[0]);

/** The store of proposals.js for one address; it is shared with every other mark of the page. */
function useProposals(uri, onApplied) {
  const [store, setStore] = useState(null);
  const [, repaint] = useState(0);
  const applied = useRef(onApplied);
  applied.current = onApplied;
  useEffect(() => {
    if (!uri) return undefined;
    let leave = () => {}, live = true;
    import(/* @vite-ignore */ familyUrl("proposals.js").href).then((module) => {
      if (!live) return;
      const found = module.store(uri, { endpoint: familyUrl("proposals").pathname });
      leave = found.subscribe(() => repaint((n) => n + 1));
      setStore(found);
    }).catch(() => {});
    const done = (event) => { if (event.detail?.uri === uri) applied.current?.(event.detail); };
    document.addEventListener("hoard-proposal-applied", done);
    return () => { live = false; leave(); setStore(null); document.removeEventListener("hoard-proposal-applied", done); };
  }, [uri]);
  return store;
}

export function usePieceChanges(model, reload) {
  const [kept, setKept] = useState(null);
  const [seen, setSeen] = useState(null);
  const [trial, setTrial] = useState(null);          // {edit, view, error, busy}: a change of the person, before making it
  const [mode, setMode] = useState("change");
  const [error, setError] = useState("");
  const source = kept?.model_id || model.id;
  const readKept = useCallback(() => api.edits(model.id).then(setKept).catch(() => setKept({ model_id: model.id, edits: [], output_id: null })), [model.id]);
  useEffect(() => { setKept(null); setSeen(null); setTrial(null); setMode("change"); readKept(); }, [readKept, model.sha256]);
  const store = useProposals(`hoard://vulcan/model/${source}`, () => { readKept(); reload(); });

  const changes = store?.changes || [];
  const pending = changes.filter((c) => c.status === "pending" && isGeometry(c));
  const current = changes.find((c) => c.id === store?.current);
  const alone = current && isGeometry(current) && current.status === "pending" ? current.id : "";
  const key = pending.map((c) => c.id).join();
  useEffect(() => {
    let live = true;
    if (!key) { setSeen(null); setError(""); return undefined; }
    api.partChanges(source).then((value) => { if (live) { setSeen(value); setError(""); } }).catch((problem) => { if (live) { setSeen(null); setError(problem.message); } });
    return () => { live = false; };
  }, [key, source, model.sha256, kept?.edits.length]);

  // Try a change out: the server says what it does; nothing is kept.
  const turn = useRef(0), timer = useRef(0);
  const attempt = useCallback((edit) => {
    clearTimeout(timer.current);
    const mine = ++turn.current;
    if (!edit) { setTrial((old) => (old?.params ? old : null)); return; }
    setTrial((old) => ({ ...old, edit, busy: true }));
    timer.current = setTimeout(() => api.previewEdits(source, { edits: [edit] })
      .then((view) => mine === turn.current && setTrial({ edit, view, error: "", busy: false }))
      .catch((problem) => mine === turn.current && setTrial({ edit, view: null, error: problem.message, busy: false })), 180);
  }, [source]);
  const attemptParams = useCallback((params) => {
    clearTimeout(timer.current);
    const mine = ++turn.current;
    if (!params) { setTrial((old) => (old?.params ? null : old)); return; }
    setTrial((old) => ({ ...old, params, busy: true }));
    timer.current = setTimeout(() => api.previewEdits(source, { params })
      .then((view) => mine === turn.current && setTrial({ params, view, error: "", busy: false }))
      .catch((problem) => mine === turn.current && setTrial({ params, view: null, error: problem.message, busy: false })), 180);
  }, [source]);
  const make = async () => {
    const value = await api.addEdit(source, trial.edit);
    turn.current += 1;
    setTrial(null); setKept(value); reload();
    return value;
  };
  const takeAway = async (id) => { const value = await api.removeEdit(source, id); setKept(value); reload(); return value; };

  const each = useMemo(() => Object.fromEntries((seen?.changes || []).map((c) => [c.id, c])), [seen]);
  const picked = alone && each[alone]?.meshes ? { ...each[alone], digest: `${seen.digest}:${alone}` } : null;
  const view = trial?.view || picked || seen;
  return { kept, source, store, changes, pending, current, each, seen, view: view && { digest: view.digest, meshes: view.meshes }, balance: trial?.view || seen,
    trial, attempt, attemptParams, make, takeAway, mode, setMode, error, keptEdits: kept?.edits || [], outputId: kept?.output_id || null };
}

export const partOf = (change) => {
  const [head, name] = (change.path || "").split("/");
  return head === "listing" ? tr("Ficha", "Listing") : head === "edits" || head === "params" || head === "recipe" ? tr("Pieza", "Part") : name || "";
};
