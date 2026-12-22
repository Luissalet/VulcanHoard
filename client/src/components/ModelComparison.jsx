import React, { lazy, Suspense, useEffect, useRef, useState } from 'react';
import { api } from '../api.js';
import { formatComparisonNumber as number } from '../comparison-format.js';
import { useCopilotContext } from '../copilot.js';
import { tr } from "./animationI18n.js";

const ComparisonViewer = lazy(() => import('./ComparisonViewer.jsx'));
const units = [['auto', 'Del archivo; si faltan, asumir mm'], ['mm', tr('Milímetros', 'Millimetres')], ['cm', tr('Centímetros', 'Centimetres')], ['m', tr('Metros', 'Metres')], ['in', tr('Pulgadas', 'Inches')]];
const initial = { model_b: '', units_a: 'auto', units_b: 'auto', alignment: 'rigid', tolerance_mm: '.1', samples: '2048', seed: '7' };
const controlStyle = { borderColor: 'var(--hoard-text-dim)', minHeight: 44 };
const viewStyle = pressed => ({ minHeight: 44, ...(pressed ? { background: 'var(--accent)', borderColor: 'var(--accent)', color: 'var(--hoard-accent-ink)' } : {}) });

function UnitSelect({ id, label, value, onChange }) {
  return <div><label className="label" htmlFor={id}>{label}</label><select className="field" style={controlStyle} id={id} value={value} onChange={e => onChange(e.target.value)}>{units.map(([v, title]) => <option key={v} value={v}>{title}</option>)}</select></div>;
}

export default function ModelComparison({ model }) {
  const [open, setOpen] = useState(false), [fields, setFields] = useState(initial);
  const [query, setQuery] = useState(''), [matches, setMatches] = useState([]), [total, setTotal] = useState(0);
  const [searching, setSearching] = useState(false), [searchError, setSearchError] = useState('');
  const [result, setResult] = useState(null), [busy, setBusy] = useState(false), [error, setError] = useState('');
  const [lastCompleted, setLastCompleted] = useState(null);
  const [aligned, setAligned] = useState(true), [notice, setNotice] = useState('');
  const request = useRef(0), searchRequest = useRef(0), selected = useRef(null);
  const region = `compare-${model.id}`;
  const referenceSha = useRef(model.sha256);
  useCopilotContext({ model_id: model.id, editor: { kind: 'model-comparison',
    fields: { model_a: model.id, ...fields }, dirty_fields: Object.keys(fields).filter(key => fields[key] !== initial[key]),
    phase: busy ? 'running' : error ? 'error' : result ? 'done' : 'draft', last_error: error || null,
    last_operation: lastCompleted ? { source_a: lastCompleted.source_a, source_b: lastCompleted.source_b, tolerance_mm: lastCompleted.tolerance_mm,
      samples_per_direction: lastCompleted.samples_per_direction, seed: lastCompleted.seed, alignment: lastCompleted.alignment,
      raw_max_sampled_mm: lastCompleted.raw.max_sampled_mm, aligned_max_sampled_mm: lastCompleted.aligned.max_sampled_mm,
      outside_count: lastCompleted.aligned.outside_count, within_sampled_tolerance: lastCompleted.aligned.within_sampled_tolerance,
      limits: lastCompleted.limits } : null } }, `comparison:${model.id}`, true);
  useEffect(() => {
    if (referenceSha.current === model.sha256) return;
    referenceSha.current = model.sha256; request.current++; setResult(null); setBusy(false); setError('');
    setNotice(tr('La referencia cambió. Vuelve a comparar.', 'The reference changed. Compare again.'));
  }, [model.sha256]);
  useEffect(() => () => { request.current++; searchRequest.current++; }, []);
  const edit = patch => { request.current++; setFields(previous => ({ ...previous, ...patch })); setResult(null); setError(''); setNotice('Parámetros modificados. Vuelve a comparar.'); };
  const search = async (text = query) => {
    const token = ++searchRequest.current; setSearching(true); setSearchError('');
    try { const response = await api.models({ q: text, limit: 30 }); if (token === searchRequest.current) { setMatches(response.models.filter(m => m.id !== model.id)); setTotal(response.total); } }
    catch (e) { if (token === searchRequest.current) { setMatches([]); setSearchError(e.message); } }
    finally { if (token === searchRequest.current) setSearching(false); }
  };
  const toggle = () => { if (!open) search(''); setOpen(!open); };
  const compare = async event => {
    event.preventDefault();
    const token = ++request.current; setBusy(true); setError(''); setResult(null); setNotice('Comparando superficies');
    try {
      const data = await api.compareModels({ model_a: model.id, model_b: Number(fields.model_b), units_a: fields.units_a, units_b: fields.units_b,
        alignment: fields.alignment, tolerance_mm: Number(fields.tolerance_mm), samples: Number(fields.samples), seed: Number(fields.seed) });
      if (token === request.current) { setResult(data); setLastCompleted(data); setAligned(data.alignment.requested === 'rigid'); setNotice(tr('Comparación terminada.', 'Comparison finished.')); }
    } catch (e) { if (token === request.current) { setError(e.message); setNotice(tr('No hay una comparación actualizada.', 'There is no current comparison.')); } }
    finally { if (token === request.current) setBusy(false); }
  };
  const options = selected.current && !matches.some(m => m.id === selected.current.id) ? [selected.current, ...matches] : matches;
  return <section data-copilot-editor={`comparison:${model.id}`} className="mb-5 border-y py-4" style={{ borderColor: 'var(--line)' }} aria-labelledby={`${region}-title`}>
    <div className="flex flex-wrap items-center justify-between gap-3">
      <h2 id={`${region}-title`} className="text-[length:var(--hoard-f2)] font-semibold">{tr("Comparar revisiones", "Compare revisions")}</h2>
      <button type="button" className="btn" style={{ minHeight: 44 }} aria-expanded={open} aria-controls={region} onClick={toggle}>{open ? 'Cerrar comparador' : tr('Elegir revisión', 'Choose a revision')}</button>
    </div>
    {open && <div id={region} className="mt-4">
      <p className="mb-4 max-w-[72ch] text-[length:var(--hoard-f2)]">{tr("A es ", "A is ")}{model.name}{tr(". Elige B para medir diferencias de posición y de superficie. Las unidades y la tolerancia se aplican a estas dos lecturas.", ". Choose B to measure the differences in position and surface. The units and the tolerance apply to both readings.")}</p>
      <div className="mb-4 flex flex-wrap items-end gap-2">
        <div className="min-w-0 flex-1"><label className="label" htmlFor={`${region}-search`}>{tr("Buscar revisión B", "Find revision B")}</label><input type="search" id={`${region}-search`} className="field" style={controlStyle} value={query} onChange={e => setQuery(e.target.value)} onKeyDown={e => { if (e.key === 'Enter') search(); }} /></div>
        <button type="button" className="btn" style={{ minHeight: 44 }} disabled={searching} onClick={() => search()}>{searching ? tr('Buscando', 'Searching') : tr('Buscar', 'Search')}</button>
      </div>
      {searchError && <p role="alert" className="mb-3 text-[length:var(--hoard-f2)]" style={{ color: 'var(--danger-ink)' }}>{searchError}{tr(", Puedes volver a buscar.", ". You can search again.")}</p>}
      <form onSubmit={compare}>
        <fieldset disabled={busy} className="m-0 min-w-0 border-0 p-0">
          <div className="grid min-w-0 gap-3 md:grid-cols-2">
            <div className="min-w-0"><label className="label" htmlFor={`${region}-target`}>{tr("Revisión B", "Revision B")}</label><select id={`${region}-target`} className="field" style={controlStyle} required value={fields.model_b} onChange={e => { selected.current = options.find(m => String(m.id) === e.target.value) || null; edit({ model_b: e.target.value }); }}>
              <option value="">{tr("Selecciona un modelo", "Choose a model")}</option>{options.map(m => <option key={m.id} value={m.id}>{m.name}, #{m.id}</option>)}
            </select><p className="help mt-1">{matches.length}{tr(" opciones cargadas", " options loaded")}{total > 30 ? tr('. Afina la búsqueda para ver otras revisiones.', '. Narrow the search to see other revisions.') : '.'}</p></div>
            <div><label className="label" htmlFor={`${region}-alignment`}>{tr("Colocación de B", "Placement of B")}</label><select id={`${region}-alignment`} className="field" style={controlStyle} value={fields.alignment} onChange={e => edit({ alignment: e.target.value })}><option value="rigid">{tr("Estimar rotación y traslación", "Estimate rotation and translation")}</option><option value="none">{tr("Mantener colocación original", "Keep the original placement")}</option></select></div>
            <UnitSelect id={`${region}-ua`} label={tr("Unidades A", "Units A")} value={fields.units_a} onChange={value => edit({ units_a: value })} />
            <UnitSelect id={`${region}-ub`} label={tr("Unidades B", "Units B")} value={fields.units_b} onChange={value => edit({ units_b: value })} />
            <div><label className="label" htmlFor={`${region}-tolerance`}>Tolerancia de comparación (mm)</label><input id={`${region}-tolerance`} className="field" style={controlStyle} type="number" required min="0.000001" step="any" value={fields.tolerance_mm} onChange={e => edit({ tolerance_mm: e.target.value })} /></div>
            <div><label className="label" htmlFor={`${region}-samples`}>{tr("Muestras por dirección", "Samples per direction")}</label><input id={`${region}-samples`} className="field" style={controlStyle} type="number" required min="64" max="20000" value={fields.samples} onChange={e => edit({ samples: e.target.value })} /></div>
          </div>
          <details className="mt-3 text-[length:var(--hoard-f2)]"><summary className="cursor-pointer">{tr("Repetibilidad", "Repeatability")}</summary><label className="label mt-2" htmlFor={`${region}-seed`}>{tr("Semilla", "Seed")}</label><input id={`${region}-seed`} className="field max-w-48" style={controlStyle} type="number" required min="0" max="2147483647" value={fields.seed} onChange={e => edit({ seed: e.target.value })} /></details>
          <button type="submit" className="btn btn-primary mt-4" style={{ minHeight: 44 }} disabled={!fields.model_b || busy}>{busy ? tr('Comparando', 'Comparing') : 'Comparar superficies'}</button>
        </fieldset>
      </form>
      <p role="status" className="help mt-3">{notice}</p>
      {error && <p role="alert" className="mt-2 text-[length:var(--hoard-f2)]" style={{ color: 'var(--danger-ink)' }}>{error}{tr(", Revisa el modelo y sus unidades y vuelve a comparar.", ". Check the model and its units and compare again.")}</p>}
      {result && <div className="mt-6 min-w-0">
        <h3 className="text-[length:var(--hoard-f2)] font-semibold">{result.source_a.name} / {result.source_b.name}</h3>
        {(result.source_a.units_assumed || result.source_b.units_assumed) && <p className="mt-2 text-[length:var(--hoard-f2)]" style={{ color: 'var(--warn-ink)' }}>{tr("Unidades asumidas en ", "Units assumed in ")}{result.source_a.units_assumed && result.source_b.units_assumed ? 'A y B' : result.source_a.units_assumed ? 'A' : 'B'}{tr(": lectura en milímetros porque el archivo no declara unidades.", ": read in millimetres because the file declares no units.")}</p>}
        {result.alignment.outcome === 'kept_original_better_fit' && <p className="help mt-2">{tr("Se conserva la colocación original: el registro estimado no mejoró las distancias de las muestras.", "The original placement stays: the estimated registration did not improve the sample distances.")}</p>}
        <div className="my-4 flex flex-wrap gap-2" aria-label={tr("Vista de la comparación", "View of the comparison")}>
          <button type="button" className="btn" style={viewStyle(!aligned)} aria-pressed={!aligned} onClick={() => setAligned(false)}>{tr("Colocación original", "Original placement")}</button>
          <button type="button" className="btn" style={viewStyle(aligned)} aria-pressed={aligned} disabled={result.alignment.requested !== 'rigid'} onClick={() => setAligned(true)}>{tr("Alineación estimada", "Estimated alignment")}</button>
        </div>
        <Suspense fallback={<p className="help">{tr("Cargando visor de comparación", "Loading the comparison viewer")}</p>}><ComparisonViewer result={result} aligned={aligned} /></Suspense>
        <div className="mt-4 overflow-x-auto"><table className="w-full text-[length:var(--hoard-f2)]"><caption className="mb-2 text-left font-semibold">{tr("Distancias entre las muestras y la superficie opuesta, mm", "Distances between the samples and the opposite surface, mm")}</caption><thead><tr><th className="p-2 text-left">{tr("Colocación", "Placement")}</th><th className="p-2 text-right">{tr("Máximo muestreado", "Sampled maximum")}</th><th className="p-2 text-right">{tr("Muestras fuera", "Samples outside")}</th></tr></thead><tbody>
          {[['Original', result.raw], ...(result.alignment.requested === 'rigid' ? [[tr('Alineada', 'Aligned'), result.aligned]] : [])].map(([title, value]) => <tr key={title} className="border-t" style={{ borderColor: 'var(--line)' }}><th scope="row" className="p-2 text-left font-normal">{title}</th><td className="num p-2 text-right">{number(value.max_sampled_mm)}</td><td className="num p-2 text-right">{number(value.outside_count)} / {number(value.a_to_b.samples + value.b_to_a.samples)}</td></tr>)}
        </tbody></table></div>
        <p className="mt-3 text-[length:var(--hoard-f2)]">Tolerancia: {number(result.tolerance_mm)} mm. {result.alignment.requested === 'rigid' ? <>{tr("Rotación estimada: ", "Estimated rotation: ")}{number(result.alignment.rotation_degrees)}{tr("°. Traslación B → A: ", "°. Translation B → A: ")}{result.alignment.translation_mm.map(number).join(' / ')} mm.</> : tr('No se solicitó alineación; se conserva la colocación original.', 'No alignment was asked for; the original placement stays.')}</p>
        <dl className="meta mt-3"><dt>{tr("Volumen A", "Volume A")}</dt><dd className="num">{number(result.reference.volume_mm3)} mm³</dd><dt>{tr("Volumen B", "Volume B")}</dt><dd className="num">{number(result.candidate.volume_mm3)} mm³</dd></dl>
        {(result.reference.volume_mm3 == null || result.candidate.volume_mm3 == null) && <p className="help mt-2">{tr("Volumen omitido en mallas abiertas o con orientación inconsistente.", "Volume left out for open meshes or inconsistent orientation.")}</p>}
        <details className="mt-4 text-[length:var(--hoard-f2)]"><summary className="cursor-pointer">{tr("Puntos seleccionados fuera de tolerancia", "Chosen points out of tolerance")}</summary>
          {['a_to_b', 'b_to_a'].map(direction => <div key={direction} className="mt-3"><h4 className="font-semibold">{direction === 'a_to_b' ? 'A hacia B' : 'B hacia A'}{tr(", marco ", ", frame ")}{aligned ? 'alineado' : 'original'}</h4>
            <ul className="mt-1 list-inside list-disc">{(aligned ? result.aligned : result.raw)[direction].locations.map((p, i) => <li key={i} className="num break-words">{p.point_mm.map(number).join(' / ')}{tr(" mm, distancia ", " mm, distance ")}{number(p.distance_mm)} mm</li>)}</ul>
            {!(aligned ? result.aligned : result.raw)[direction].locations.length && <p className="help">{tr("Ninguna muestra de esta dirección supera la tolerancia.", "No sample in this direction is out of tolerance.")}</p>}
          </div>)}
        </details>
        <ul className="help mt-4 max-w-[72ch] list-inside list-disc space-y-1">{result.limits.map(limit => <li key={limit}>{limit}</li>)}</ul>
      </div>}
    </div>}
  </section>;
}
