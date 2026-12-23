import React, { useEffect, useState } from "react";
import { api } from "../api.js";
import { useApp } from "../App.jsx";
import { num } from "../format.js";
import { tr } from "./animationI18n.js";

const PRESETS = [0.1, 0.15, 0.2, 0.3, 0.5, 1];

/** What the part weighs printed, as rows of the geometry list. The choice is the same for the whole library. */
export default function PrintWeight({ model, onChange }) {
  const { notify } = useApp();
  const [data, setData] = useState(null);
  const [open, setOpen] = useState(false);
  useEffect(() => { if (open && !data) api.printWeight().then(setData).catch((error) => notify(error.message)); }, [open]); // eslint-disable-line react-hooks/exhaustive-deps
  const weight = model.print_weight;
  if (!weight) return null;
  const choose = async (change) => {
    try {
      const kept = await api.setPrintWeight(change);
      setData((old) => ({ ...old, ...kept }));
      onChange();
    } catch (error) { notify(error.message); }
  };
  const settings = data?.settings || weight;
  return (
    <>
      <dt>{tr("Peso impreso", "Printed weight")}</dt>
      <dd className="num" data-print-weight>
        <button type="button" className="btn-link" aria-expanded={open} onClick={() => setOpen(!open)}>{num(weight.grams, 1)} g</button>
        <span className="help"> · {weight.name}, {Math.round(weight.infill * 100)} %</span>
      </dd>
      {open && data && (
        <div className="col-span-2 grid grid-cols-3 gap-2 pb-2">
          <label><span className="label">Material</span>
            <select className="field" value={settings.material} onChange={(e) => choose({ material: e.target.value })}>
              {data.materials.map((m) => <option key={m.id} value={m.id}>{m.id === "resin" ? tr("Resina", "Resin") : m.name}</option>)}
            </select></label>
          <label><span className="label">{tr("Relleno", "Infill")}</span>
            <select className="field" value={settings.infill} onChange={(e) => choose({ infill: Number(e.target.value) })}>
              {[...new Set([...PRESETS, settings.infill])].sort((a, b) => a - b).map((v) => <option key={v} value={v}>{Math.round(v * 100)} %</option>)}
            </select></label>
          <label><span className="label">{tr("Paredes", "Walls")}</span>
            <select className="field" value={settings.walls} onChange={(e) => choose({ walls: Number(e.target.value) })}>
              {[...new Set([1, 2, 3, 4, 5, 6, settings.walls])].sort((a, b) => a - b).map((v) => <option key={v} value={v}>{v}</option>)}
            </select></label>
        </div>
      )}
    </>
  );
}
