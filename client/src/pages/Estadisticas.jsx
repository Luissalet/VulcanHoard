import React, { useEffect, useState } from "react";
import { api } from "../api.js";
import { useApp } from "../App.jsx";
import { PageHeader } from "../components/ui.jsx";
import { FORMAT_LABEL, PHASE_LABEL, bytes, num, when, folder } from "../format.js";
import { useCopilotRefresh } from "../copilot.js";
import { tr } from "../components/animationI18n.js";

function Stat({ label, value, help }) {
  return (
    <div className="dato">
      <dt>{label}</dt>
      <dd className="num">{value}</dd>
      <dd className="help">{help}</dd>
    </div>
  );
}

function Bar({ value, max }) {
  return (
    <div className="bar mt-1" aria-hidden="true">
      <span style={{ width: `${max ? Math.round((value / max) * 100) : 0}%` }} />
    </div>
  );
}

export default function Estadisticas() {
  const { status } = useApp();
  const [stats, setStats] = useState(null);
  useCopilotRefresh(() => api.stats().then(setStats));
  useEffect(() => {
    api.stats().then(setStats).catch(() => {});
  }, [status?.counts?.models, status?.worker?.busy]);
  if (!status || !stats) return <p className="help">{tr("Cargando", "Loading")}</p>;
  const w = status.worker;
  const maxFormat = Math.max(1, ...stats.by_format.map((f) => f.models));
  const maxCollection = Math.max(1, ...stats.by_collection.map((c) => c.models));

  return (
    <div>
      <PageHeader title={tr("Estadísticas", "Statistics")} />
      <dl className="datos">
        <Stat label={tr("Modelos", "Models")} value={num(stats.models)} help={tr(`${num(stats.errors)} con error, ${num(stats.skipped)} sin analizar`, `${num(stats.errors)} with errors, ${num(stats.skipped)} not analysed`)} />
        <Stat label={tr("Triángulos", "Triangles")} value={num(stats.triangles)} help={tr(`${num(stats.thumbs)} miniaturas`, `${num(stats.thumbs)} thumbnails`)} />
        <Stat label={tr("En disco", "On disk")} value={bytes(stats.bytes)} help={tr(`índice ${bytes(stats.db_bytes)}, miniaturas ${bytes(stats.thumbs_bytes)}`, `index ${bytes(stats.db_bytes)}, thumbnails ${bytes(stats.thumbs_bytes)}`)} />
        <Stat label={tr("Fichas", "Listings")} value={num(stats.listings)} help={tr(`${num(stats.models - stats.listings)} modelos sin ficha`, `${num(stats.models - stats.listings)} models with no listing`)} />
        <Stat label={tr("Estancos", "Watertight")} value={num(stats.watertight)} help={tr(`${num(stats.not_watertight)} con agujeros`, `${num(stats.not_watertight)} with holes`)} />
        <Stat label={tr("Duplicados", "Duplicates")} value={num(stats.duplicates)} help={<a className="btn-link" href="#/galeria?dupes=1">{tr("ver en la galería", "see in the gallery")}</a>} />
        <Stat label={tr("Unidades dudosas", "Doubtful units")} value={num(stats.odd_units)} help={tr("probablemente pulgadas o metros", "probably inches or metres")} />
        <Stat label={tr("Cola", "Queue")} value={w.queue_depth + (w.current ? 1 : 0)} help={w.busy ? tr("escaneando ahora", "scanning now") : tr("en reposo", "idle")} />
      </dl>

      <div className="mt-4 grid gap-4 md:grid-cols-2">
        <section className="panel-white">
          <h2 className="text-[length:var(--hoard-f2)] font-semibold">{tr("Por formato", "By format")}</h2>
          {stats.by_format.map((f) => (
            <div key={f.format} className="mt-3 text-[length:var(--hoard-f2)]">
              <div className="flex justify-between"><span className="font-semibold">{FORMAT_LABEL[f.format] || f.format}</span><span className="help num">{num(f.models)}, {bytes(f.bytes)}, {num(f.triangles)} tri</span></div>
              <Bar value={f.models} max={maxFormat} />
            </div>
          ))}
        </section>
        <section className="panel-white">
          <h2 className="text-[length:var(--hoard-f2)] font-semibold">{tr("Carpetas con más modelos", "Folders with most models")}</h2>
          {stats.by_collection.slice(0, 12).map((c) => (
            <div key={c.collection} className="mt-3 text-[length:var(--hoard-f2)]">
              <div className="flex justify-between gap-2"><a className="btn-link truncate" href={`#/galeria?collection=${encodeURIComponent(c.collection)}`}>{folder(c.collection)}</a><span className="help num">{num(c.models)}</span></div>
              <Bar value={c.models} max={maxCollection} />
            </div>
          ))}
        </section>
      </div>

      <section className="panel-white mt-4">
        <h2 className="text-[length:var(--hoard-f2)] font-semibold">{tr("Carpetas raíz", "Root folders")}</h2>
        {stats.by_root.length === 0 && <p className="help mt-2">{tr("Ninguna todavía. ", "None yet. ")}<a className="btn-link" href="#/carpetas">{tr("Añade una carpeta", "Add a folder")}</a>.</p>}
        {stats.by_root.map((r) => {
          const p = w.progress[String(r.id)];
          return (
            <div key={r.id} className="row">
              <div className="min-w-0 flex-1">
                <div className="font-semibold">{folder(r.name)}</div>
                <div className="help num">{num(r.models)}{tr(" modelos, ", " models, ")}{bytes(r.bytes)}, {num(r.triangles)}{tr(" triángulos", " triangles")}{r.errors ? tr(`, ${r.errors} con error`, `, ${r.errors} with errors`) : ""}, {when(r.scanned_at)}</div>
              </div>
              {(p || status.watching.includes(r.id)) && <span className="chip">{p ? PHASE_LABEL[p.phase] || p.phase : "vigilada"}</span>}
            </div>
          );
        })}
      </section>

      <section className="panel-white mt-4">
        <h2 className="text-[length:var(--hoard-f2)] font-semibold">{tr("Modelos más pesados", "Heaviest models")}</h2>
        {stats.largest.map((m) => (
          <a key={m.id} className="row row-link" href={`#/modelo/${m.id}`}>
            <span className="min-w-0 flex-1 truncate font-semibold">{m.name}</span>
            <span className="help num">{num(m.triangles)} tri, {bytes(m.size_bytes)}</span>
          </a>
        ))}
      </section>
    </div>
  );
}
