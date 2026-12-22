import React, { useEffect, useMemo, useState } from "react";
import { api } from "../api.js";
import { useApp } from "../App.jsx";
import { tr } from "../components/animationI18n.js";
import { PageHeader } from "../components/ui.jsx";

const NUM = (v) => (v === "" || v === null || v === undefined ? null : Number(v));

const LAYER_STYLE = {
  input_exclusions: { label: tr("Zona restringida", "Restricted area"), fill: "rgba(196,70,58,.22)", stroke: "#c4463a" },
  input_obstacles: { label: tr("Obstáculo (río)", "Obstacle (river)"), fill: "rgba(70,130,200,.30)", stroke: "#4682c8" },
  input_parcels: { label: tr("Parcelas", "Plots"), fill: "rgba(150,150,150,.10)", stroke: "#8a8a8a" },
  accepted_parcels: { label: tr("Parcelas aceptadas", "Accepted plots"), fill: "rgba(74,158,109,.35)", stroke: "#4a9e6d" },
  rejected_parcels: { label: tr("Parcelas rechazadas", "Rejected plots"), fill: "rgba(196,70,58,.30)", stroke: "#c4463a" },
  input_network: { label: tr("Red viaria", "Road network"), stroke: "#999", width: 1.6 },
  network_catchments: { label: tr("Áreas por red", "Areas by road"), stroke: "#2b8a6e", width: 3 },
  straight_line_catchments: { label: tr("Líneas rectas (cota optimista)", "Straight lines (optimistic)"), stroke: "#d4a843", width: 1.4, dash: "5 4" },
  network_demand: { label: tr("Demanda (red)", "Demand (by road)"), point: "demand" },
  network_sites: { label: tr("Sedes elegidas (red)", "Chosen sites (by road)"), point: "site", stroke: "#2b8a6e" },
  straight_line_sites: { label: tr("Sedes elegidas (recta)", "Chosen sites (straight)"), point: "site", stroke: "#d4a843" },
  input_candidates: { label: tr("Candidatas", "Candidates"), point: "cand" },
};
const ORDER = ["input_exclusions", "input_obstacles", "input_parcels", "accepted_parcels", "rejected_parcels", "input_network", "straight_line_catchments", "network_catchments", "input_candidates", "network_demand", "straight_line_sites", "network_sites"];

function coordsOf(geom) {
  if (!geom) return [];
  const t = geom.type;
  if (t === "Point") return [geom.coordinates];
  if (t === "LineString" || t === "MultiPoint") return geom.coordinates;
  if (t === "Polygon" || t === "MultiLineString") return geom.coordinates.flat();
  if (t === "MultiPolygon") return geom.coordinates.flat(2);
  return [];
}

function MapView({ layers, visible }) {
  const all = Object.values(layers).flatMap((fc) => fc.features.flatMap((f) => coordsOf(f.geometry)));
  if (!all.length) return null;
  const lons = all.map((c) => c[0]);
  const lats = all.map((c) => c[1]);
  const [x0, x1, y0, y1] = [Math.min(...lons), Math.max(...lons), Math.min(...lats), Math.max(...lats)];
  const k = Math.cos(((y0 + y1) / 2) * Math.PI / 180);
  const W = 760;
  const spanX = Math.max((x1 - x0) * k, 1e-9);
  const spanY = Math.max(y1 - y0, 1e-9);
  const scale = (W - 40) / spanX;
  const H = Math.min(Math.max(spanY * scale + 40, 200), 560);
  const s = Math.min(scale, (H - 40) / spanY);
  const px = (c) => [20 + (c[0] - x0) * k * s, H - 20 - (c[1] - y0) * s];
  const path = (rings, close) => rings.map((r) => "M" + r.map((c) => px(c).map((v) => v.toFixed(1)).join(",")).join("L") + (close ? "Z" : "")).join("");
  const draw = (name, f, i) => {
    const st = LAYER_STYLE[name] || { stroke: "#888" };
    const g = f.geometry;
    const p = f.properties || {};
    if (g.type === "Point") {
      const [cx, cy] = px(g.coordinates);
      if (st.point === "demand") return <circle key={i} cx={cx} cy={cy} r={3 + Math.sqrt(p.weight || 1)} fill={p.covered ? "#2b8a6e" : "#c4463a"} fillOpacity=".75"><title>{`${p.name}, peso ${p.weight}, ${p.covered ? `servida desde ${p.site}` : p.reason}`}</title></circle>;
      if (st.point === "site") return <g key={i}><rect x={cx - 7} y={cy - 7} width="14" height="14" fill="none" stroke={st.stroke} strokeWidth="2.5" transform={`rotate(45 ${cx} ${cy})`} /><text x={cx + 10} y={cy - 8} fontSize="11" fill="currentColor">{p.id}</text></g>;
      return <circle key={i} cx={cx} cy={cy} r="2.5" fill="none" stroke="#888"><title>{p.name}</title></circle>;
    }
    const polys = g.type === "Polygon" ? [g.coordinates] : g.type === "MultiPolygon" ? g.coordinates : null;
    if (polys) return <path key={i} d={polys.map((rings) => path(rings, true)).join("")} fill={st.fill} stroke={st.stroke} strokeWidth="1.2" fillRule="evenodd"><title>{p.name ? `${p.name}${p.reasons?.length ? ", " + p.reasons.map((r) => r.label).join(", ") : ""}` : ""}</title></path>;
    const lines = g.type === "LineString" ? [g.coordinates] : g.coordinates;
    return <path key={i} d={path(lines, false)} fill="none" stroke={st.stroke} strokeWidth={st.width || 2} strokeDasharray={st.dash} strokeLinecap="round" strokeLinejoin="round" />;
  };
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="w-full rounded-[var(--hoard-r2)] border" style={{ borderColor: "var(--line)", background: "var(--white)", color: "var(--hoard-text)" }} role="img" aria-label={tr("Mapa esquemático de las capas, sin teselas externas", "Sketch map of the layers")}>
      {ORDER.filter((n) => layers[n] && visible[n] !== false).map((n) => <g key={n}>{layers[n].features.map((f, i) => draw(n, f, i))}</g>)}
    </svg>
  );
}

function Num({ label, value, onChange, step = "any", help }) {
  return (
    <label className="block text-[length:var(--hoard-f1)]">
      <span className="help">{label}</span>
      <input className="field mt-1" type="number" step={step} value={value ?? ""} onChange={(e) => onChange(NUM(e.target.value))} />
      {help && <span className="help block text-[length:var(--hoard-f0)]">{help}</span>}
    </label>
  );
}

const SOL_NAME = { network: tr("Tiempo por red", "Time by road"), straight_line: tr("Línea recta (optimista)", "Straight line (optimistic)") };

export default function Espacial() {
  const { notify } = useApp();
  const [scenario, setScenario] = useState(null);
  const [saved, setSaved] = useState([]);
  const [result, setResult] = useState(null);
  const [check, setCheck] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [visible, setVisible] = useState({});
  const [saveId, setSaveId] = useState("");

  const load = async () => {
    try {
      const example = await api.spatialExample("EPSG:4326");
      setScenario(example);
      setSaved((await api.spatialScenarios()).scenarios);
      return example;
    } catch (e) {
      setError(e.message);
      return null;
    }
  };
  useEffect(() => {                                        // the map is in sight from the start, with the example worked out
    load().then((example) => example && api.spatialCoverage(example)).then((r) => r && setResult((now) => now || r)).catch((e) => setError(e.message));
  }, []);

  const set = (section, key, value) => setScenario((s) => ({ ...s, [section]: { ...s[section], [key]: value } }));
  const run = async (fn) => {
    setBusy(true);
    setError(null);
    try {
      return await fn();
    } catch (e) {
      setError(e.message);
      return null;
    } finally {
      setBusy(false);
    }
  };
  const doCheck = async () => setCheck(await run(() => api.spatialCheck(scenario)));
  const doCoverage = async () => {
    const r = await run(() => api.spatialCoverage(scenario));
    if (r) setResult(r);
  };
  const doScreen = async () => {
    const r = await run(() => api.spatialScreening(scenario));
    if (r) setResult(r);
  };
  const save = async () => {
    const id = saveId.trim().toLowerCase();
    const r = await run(() => api.spatialSaveScenario(id, scenario, true));
    if (r) {
      notify(tr(`Escenario «${id}» guardado`, `Scenario “${id}” saved`));
      setSaved((await api.spatialScenarios()).scenarios);
    }
  };
  const open = async (id) => {
    const sc = await run(() => api.spatialScenario(id));
    if (sc) {
      setScenario(sc);
      setSaveId(id);
    }
  };

  const layers = result?.layers || {};
  const names = useMemo(() => ORDER.filter((n) => layers[n]), [result]);
  if (!scenario) return <div><PageHeader title={tr("Análisis espacial", "Spatial analysis")} />{error ? <p role="alert" className="text-[length:var(--hoard-f2)]">{error}</p> : <p className="help">{tr("Cargando", "Loading")}</p>}</div>;
  const c = scenario.coverage;
  const sc = scenario.screening;
  const st = scenario.settings;

  return (
    <div>
      <PageHeader title={tr("Análisis espacial", "Spatial analysis")} />
      {error && <div className="mb-4 rounded-[var(--hoard-r2)] border p-4 text-[length:var(--hoard-f2)]" style={{ background: "var(--danger-bg)", color: "var(--danger-ink)", borderColor: "var(--danger-line)" }} role="alert">{error}</div>}
      <div className="dos-lados">
        <section className="space-y-3">
          <label className="block text-[length:var(--hoard-f1)]"><span className="help">{tr("Escenario guardado", "Saved scenario")}</span>
            <select className="field mt-1" value="" onChange={(e) => e.target.value && open(e.target.value)}>
              <option value="">{tr("Ejemplo inventado", "Made-up example")}</option>
              {saved.map((x) => <option key={x.id} value={x.id}>{x.name || x.id}</option>)}
            </select>
          </label>
          <label className="block text-[length:var(--hoard-f1)]"><span className="help">{tr("CRS de trabajo (métrico)", "Working CRS (metric)")}</span>
            <input className="field mt-1" value={st.work_crs || ""} onChange={(e) => set("settings", "work_crs", e.target.value)} />
          </label>
          <label className="flex items-center gap-2 text-[length:var(--hoard-f1)]"><input type="checkbox" className="h-cas" checked={!!st.allow_distorted} onChange={(e) => set("settings", "allow_distorted", e.target.checked)} /> {tr("Aceptar un CRS que deforma", "Accept a CRS that distorts")}</label>
          <h3 className="pt-1 text-[length:var(--hoard-f2)] font-semibold">{tr("Cobertura", "Coverage")}</h3>
          <label className="block text-[length:var(--hoard-f1)]"><span className="help">{tr("Objetivo", "Goal")}</span>
            <select className="field mt-1" value={c.objective} onChange={(e) => set("coverage", "objective", e.target.value)}>
              <option value="max_coverage">{tr("Máxima cobertura con k sedes", "Most coverage with k sites")}</option>
              <option value="min_sites">{tr("Mínimas sedes para cubrir X %", "Fewest sites to cover X %")}</option>
            </select>
          </label>
          {c.objective === "max_coverage" ? <Num label={tr("k (sedes)", "k (sites)")} step="1" value={c.k} onChange={(v) => set("coverage", "k", v)} /> : <Num label={tr("Cubrir al menos (%)", "Cover at least (%)")} value={c.target_pct} onChange={(v) => set("coverage", "target_pct", v)} />}
          <Num label={tr("Tiempo máximo (min)", "Longest time (min)")} value={c.max_time_min} onChange={(v) => set("coverage", "max_time_min", v)} />
          <Num label={tr("Velocidad por defecto de la red (km/h)", "Usual road speed (km/h)")} value={c.default_speed_kmh} onChange={(v) => set("coverage", "default_speed_kmh", v)} />
          <label className="block text-[length:var(--hoard-f1)]"><span className="help">{tr("Base de cálculo", "Reckoned by")}</span>
            <select className="field mt-1" value={c.mode} onChange={(e) => set("coverage", "mode", e.target.value)}>
              <option value="both">{tr("Red y línea recta (comparar)", "Road and straight line (compare)")}</option>
              <option value="network">{tr("Sólo red", "Road only")}</option>
              <option value="straight_line">{tr("Sólo línea recta", "Straight line only")}</option>
            </select>
          </label>
          <label className="block text-[length:var(--hoard-f1)]"><span className="help">{tr("Método", "Method")}</span>
            <select className="field mt-1" value={c.method} onChange={(e) => set("coverage", "method", e.target.value)}>
              <option value="auto">{tr("Automático (exacto si cabe)", "Automatic (exact when it fits)")}</option>
              <option value="exact">{tr("Exacto (MILP)", "Exact (MILP)")}</option>
              <option value="greedy">{tr("Voraz (heurístico, con cota)", "Greedy (heuristic, with a bound)")}</option>
            </select>
          </label>
          <h3 className="pt-1 text-[length:var(--hoard-f2)] font-semibold">{tr("Preselección de parcelas", "Plot screening")}</h3>
          <Num label={tr("Pendiente máxima (%)", "Steepest slope (%)")} value={sc.max_slope_pct} onChange={(v) => set("screening", "max_slope_pct", v)} />
          <label className="block text-[length:var(--hoard-f1)]"><span className="help">{tr("Estadístico de pendiente", "Slope statistic")}</span>
            <select className="field mt-1" value={sc.slope_stat} onChange={(e) => set("screening", "slope_stat", e.target.value)}>
              <option value="p90">{tr("Percentil 90", "90th percentile")}</option><option value="max">{tr("Máximo", "Maximum")}</option><option value="mean">{tr("Media", "Mean")}</option>
            </select>
          </label>
          <Num label={tr("Distancia máxima al acceso viario (m)", "Farthest from a road (m)")} value={sc.max_access_distance_m} onChange={(v) => set("screening", "max_access_distance_m", v)} />
          <Num label={tr("Superficie mínima (m²)", "Smallest area (m²)")} value={sc.min_area_m2} onChange={(v) => set("screening", "min_area_m2", v)} />
          <Num label={tr("Solape máximo con zona restringida (%)", "Largest overlap with restricted areas (%)")} value={sc.exclusion_max_overlap_pct} onChange={(v) => set("screening", "exclusion_max_overlap_pct", v)} />
          <div className="flex flex-wrap gap-2 pt-2">
            <button type="button" className="btn btn-primary" disabled={busy} onClick={doCoverage}>{tr("Calcular cobertura", "Work out coverage")}</button>
            <button type="button" className="btn" disabled={busy} onClick={doScreen}>{tr("Preseleccionar parcelas", "Screen plots")}</button>
            <button type="button" className="btn" disabled={busy} onClick={doCheck}>{tr("Comprobar capas", "Check layers")}</button>
            <button type="button" className="btn" disabled={busy} onClick={load}>{tr("Recargar", "Reload")}</button>
          </div>
          <div className="flex gap-2 pt-1">
            <input className="field" placeholder={tr("id para guardar (a-z, 0-9, -)", "id to save it (a-z, 0-9, -)")} value={saveId} onChange={(e) => setSaveId(e.target.value)} aria-label={tr("Identificador del escenario", "Scenario id")} />
            <button type="button" className="btn" disabled={busy || !saveId.trim()} onClick={save}>{tr("Guardar", "Save")}</button>
          </div>
        </section>

        <div className="min-w-0 space-y-4">
          {check && (
            <section className="panel-white text-[length:var(--hoard-f2)]">
              <h2 className="text-[length:var(--hoard-f2)] font-semibold">{tr("Capas y referencia", "Layers and reference")}</h2>
              <p className="mt-1">{tr("Trabajo en ", "Working in ")}<b>{check.crs.work_crs}</b>{tr(" (error de escala ", " (scale error ")}{check.crs.scale_error_pct}{tr(" %), salida en ", " %), output in ")}{check.crs.output_crs}.</p>
              <DataTable data={check.data} />
              {check.warnings.length > 0 && <ul className="mt-2 list-disc pl-5">{check.warnings.map((w) => <li key={w}>{w}</li>)}</ul>}
            </section>
          )}
          {result ? (
            <>
              <section className="panel-white">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h2 className="text-[length:var(--hoard-f2)] font-semibold">{result.kind === "coverage" ? tr("Mapa de cobertura", "Coverage map") : tr("Mapa de parcelas", "Plot map")}</h2>
                  <div className="flex flex-wrap gap-3 text-[length:var(--hoard-f1)]">
                    {names.map((n) => <label key={n} className="flex items-center gap-1"><input type="checkbox" className="h-cas" checked={visible[n] !== false} onChange={(e) => setVisible((v) => ({ ...v, [n]: e.target.checked }))} />{LAYER_STYLE[n]?.label || n}</label>)}
                  </div>
                </div>
                <div className="mt-3"><MapView layers={layers} visible={visible} /></div>
              </section>
              {result.kind === "coverage" ? <CoverageResult r={result} /> : <ScreeningResult r={result} />}
              <section className="panel-white text-[length:var(--hoard-f2)]">
                <h2 className="text-[length:var(--hoard-f2)] font-semibold">{tr("Datos de entrada", "Input data")}</h2>
                <DataTable data={result.data} />
                <h2 className="mt-4 text-[length:var(--hoard-f2)] font-semibold">{tr("Descargas", "Downloads")}</h2>
                <ul className="mt-1 flex flex-wrap gap-3">
                  {result.run_id && Object.keys(layers).filter((n) => !n.startsWith("input_")).map((n) => <li key={n}><a className="btn-link" href={`/api/spatial/runs/${result.run_id}/layers/${n}`} download={`${n}.geojson`}>{n}.geojson</a></li>)}
                  {result.run_id && <li><a className="btn-link" href={`/api/spatial/runs/${result.run_id}/export`}>{tr("exportación para Dantzig/Nightingale (JSON)", "export as JSON")}</a></li>}
                </ul>
              </section>
              <section className="panel-white">
                <h2 className="text-[length:var(--hoard-f2)] font-semibold">{tr("Informe", "Report")}</h2>
                <pre className="mt-2 max-h-[420px] overflow-auto whitespace-pre-wrap text-[length:var(--hoard-f1)]">{result.report.markdown}</pre>
              </section>
            </>
          ) : (
            <p className="h-carga mt-4">{tr("Calculando el ejemplo", "Working out the example")}</p>
          )}
        </div>
      </div>
    </div>
  );
}

function DataTable({ data }) {
  return (
    <div className="mt-2 overflow-x-auto">
      <table className="w-full text-left text-[length:var(--hoard-f1)]">
        <thead className="help"><tr><th className="pr-3">{tr("Capa", "Layer")}</th><th className="pr-3">CRS</th><th className="pr-3">{tr("Procedencia", "Source")}</th><th className="pr-3">{tr("Fecha", "Date")}</th><th className="pr-3">{tr("Resolución", "Resolution")}</th><th>{tr("Edad", "Age")}</th></tr></thead>
        <tbody>{data.map((d) => <tr key={d.role}><td className="pr-3 font-semibold">{d.role}</td><td className="pr-3">{d.crs}</td><td className="pr-3">{d.source || ""}</td><td className="pr-3">{d.date || ""}</td><td className="pr-3">{d.resolution || ""}</td><td>{d.age_days == null ? "—" : `${d.age_days} d`}</td></tr>)}</tbody>
      </table>
    </div>
  );
}

function CoverageResult({ r }) {
  const x = r.cross_check;
  return (
    <section className="panel-white text-[length:var(--hoard-f2)]">
      <h2 className="text-[length:var(--hoard-f2)] font-semibold">{tr("Resultado", "Result")}</h2>
      {x && <p className="mt-2 rounded-[var(--hoard-r2)] border p-3" style={{ borderColor: "var(--line)" }}>{tr("La línea recta promete ", "The straight line promises ")}<b>{x.straight_line_claims_pct.toFixed(1)} %</b>{tr(", pero esas mismas sedes sólo sirven ", ", but those same sites only serve ")}<b>{x.same_sites_really_serve_by_network_pct.toFixed(1)} %</b>{tr(" por la red real (", " on the real network (")}{x.overestimate_points.toFixed(1)}{tr(" puntos de sobreestimación).", " points of overestimate).")}</p>}
      <div className="mt-3 grid gap-3 md:grid-cols-2">
        {Object.entries(r.solutions).map(([mode, s]) => (
          <div key={mode} className="rounded-[var(--hoard-r2)] border p-3" style={{ borderColor: "var(--line)" }}>
            <div className="flex items-center justify-between"><b>{SOL_NAME[mode]}</b><span className={`chip ${s.optimal ? "chip-ok" : "chip-warn"}`}>{s.optimal ? tr("óptimo exacto", "exact optimum") : tr("heurístico", "heuristic")}</span></div>
            <p className="mt-1"><span className="num text-[length:var(--hoard-f4)] font-semibold">{s.served_pct.toFixed(1)} %</span>{tr(" de la demanda (", " of the demand (")}{s.served_weight}/{s.total_weight}) con {s.chosen.length} sedes: {s.chosen.join(", ")}</p>
            <p className="help text-[length:var(--hoard-f0)]">{s.method}{s.bound != null ? `, cota ${Number(s.bound).toFixed(2)}` : ""}</p>
            <p className="help mt-1 text-[length:var(--hoard-f0)]">{s.meaning}</p>
            {s.sites.map((t) => <p key={t.id} className="mt-1">{t.id}: {t.demand_ids.join(", ")}{tr(", peso ", ", weight ")}{t.covered_weight}, {t.cost_unit === "s" ? tr(`máx. ${(t.max_cost / 60).toFixed(1)} min`, `max. ${(t.max_cost / 60).toFixed(1)} min`) : tr(`máx. ${Math.round(t.max_cost)} m`, `max. ${Math.round(t.max_cost)} m`)}</p>)}
            {s.uncovered.length > 0 && <><p className="mt-2 font-semibold">{tr("Sin cubrir", "Not covered")}</p>{s.uncovered.map((u) => <p key={u.id} className="help">{u.id}{tr(" (peso ", " (weight ")}{u.weight}): {u.reason}</p>)}</>}
          </div>
        ))}
      </div>
    </section>
  );
}

function ScreeningResult({ r }) {
  return (
    <section className="panel-white text-[length:var(--hoard-f2)]">
      <h2 className="text-[length:var(--hoard-f2)] font-semibold">Parcelas: {r.summary.accepted}{tr(" aceptadas, ", " accepted, ")}{r.summary.rejected}{tr(" rechazadas", " rejected")}</h2>
      <div className="mt-2 overflow-x-auto">
        <table className="w-full text-left text-[length:var(--hoard-f1)]">
          <thead className="help"><tr><th className="pr-3">{tr("Parcela", "Plot")}</th><th className="pr-3">{tr("Decisión", "Decision")}</th><th>{tr("Motivo (regla, valor medido, umbral)", "Reason (rule, measured, limit)")}</th></tr></thead>
          <tbody>
            {r.accepted.map((a) => <tr key={a.id}><td className="pr-3 font-semibold">{a.id}</td><td className="pr-3"><span className="chip chip-ok">{tr("aceptada", "accepted")}</span></td><td>{tr("pendiente ", "slope ")}{a.measures.slope_pct ?? ""}{tr(" %, acceso ", " %, access ")}{a.measures.access_distance_m ?? ""} m, {Math.round(a.measures.area_m2)} m²</td></tr>)}
            {r.rejected.map((a) => <tr key={a.id}><td className="pr-3 font-semibold">{a.id}</td><td className="pr-3"><span className="chip chip-danger">{tr("rechazada", "rejected")}</span></td><td>{a.reasons.map((q) => <div key={q.rule}>{q.label}: {q.measured ?? tr("sin dato", "no data")}{q.unit}{tr(" frente a ", " against ")}{Array.isArray(q.threshold) ? q.threshold.join("/") : q.threshold}{q.unit}{q.detail ? ` — ${q.detail}` : ""}</div>)}</td></tr>)}
          </tbody>
        </table>
      </div>
    </section>
  );
}
