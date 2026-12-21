import { useState } from 'react';
import { tr, locale } from './i18n';
import { api } from './types';
import './relief-comparison.css';

const labels = {
  inverted: tr('Invertida', 'Inverted'),
  flat: tr('Sin relieve', 'Flat'),
  missing: tr('Falta una medida', 'Missing measurement'),
  below_target: tr('Bajo el objetivo', 'Below target'),
  reference: tr('Revisar el origen', 'Review reference'),
  kept: tr('Orden conservado', 'Order preserved'),
};
type Row = {
  name: string;
  status: keyof typeof labels;
  before_mm: number | null;
  after_mm: number | null;
  change_mm: number | null;
};
function mm(n: number | null) {
  if (n === null) return '—';
  if (n !== 0 && Math.abs(n) < 0.001)
    return n.toLocaleString(locale, { notation: 'scientific', maximumSignificantDigits: 3 });
  return n.toLocaleString(locale, {
    minimumFractionDigits: 3,
    maximumFractionDigits: 3,
  });
}
async function load(file: File) {
  const { plan, ref, unit, delta, estimated_mm_per_BU, passed } = JSON.parse(await file.text());
  return { plan, ref, unit, delta, estimated_mm_per_BU, passed };
}
export default function ReliefComparison() {
  const [files, setFiles] = useState<(File | null)[]>([null, null]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [rows, setRows] = useState<Row[]>([]);
  const [issues, setIssues] = useState(false);
  const count = rows.filter((r) => r.status !== 'kept').length;
  async function run() {
    if (!files[0] || !files[1]) return;
    setBusy(true);
    setError('');
    setRows([]);
    setIssues(false);
    try {
      const [before, after] = await Promise.all([load(files[0]), load(files[1])]);
      const result = await api<{ rows: Row[] }>('/relief/compare', {
        method: 'POST',
        body: JSON.stringify({ before, after }),
      });
      setRows(result.rows);
    } catch (e) {
      setError(
        String(e).includes('reference_mismatch')
          ? tr(
              'Los informes usan referencias o planes distintos.',
              'The reports use different references or plans.',
            )
          : tr(
              'Revisa los dos JSON de medidas y su escala en milímetros.',
              'Check both measurement JSON files and their millimeter scale.',
            ),
      );
    } finally {
      setBusy(false);
    }
  }
  return (
    <details className="relief-compare">
      <summary>{tr('Comparar alturas en mm', 'Compare relief in mm')}</summary>
      <p>
        {tr(
          'Elige dos informes JSON del mismo plan. Un valor positivo indica que la primera superficie sobresale sobre la segunda. La comparación conserva tus mapas.',
          'Choose two JSON reports for the same plan. Positive values mean the first surface sits above the second. Comparison leaves your maps unchanged.',
        )}
      </p>
      {[tr('Referencia', 'Reference'), tr('Resultado', 'Result')].map((label, i) => (
        <label key={label}>
          <span>{label}</span>
          <span className="source-name">
            {files[i]?.name || tr('Elegir JSON…', 'Choose JSON…')}
          </span>
          <input
            aria-label={label}
            type="file"
            accept=".json,application/json"
            disabled={busy}
            onChange={(e) => {
              const next = files.slice();
              next[i] = e.target.files?.[0] || null;
              setFiles(next);
              setRows([]);
              setError('');
            }}
          />
        </label>
      ))}
      <button type="button" disabled={busy || !files[0] || !files[1]} onClick={run}>
        {tr('Comparar mediciones', 'Compare measurements')}
      </button>
      {error && <p role="alert">{error}</p>}
      {!!rows.length && (
        <>
          <p role="status">
            {rows.length} {tr('relaciones', 'relationships')} · {count}{' '}
            {tr('para revisar', 'to review')}
          </p>
          {count > 0 && (
            <label className="filter-issues">
              <input
                type="checkbox"
                checked={issues}
                onChange={(e) => setIssues(e.target.checked)}
              />
              {tr('Solo para revisar', 'Show issues only')}
            </label>
          )}
          <ol>
            {rows
              .filter((r) => !issues || r.status !== 'kept')
              .map((r) => (
                <li key={r.name} data-status={r.status}>
                  <strong>{r.name}</strong>
                  <span>{labels[r.status]}</span>
                  <div>
                    {mm(r.before_mm)} → {mm(r.after_mm)} mm · Δ {mm(r.change_mm)}
                  </div>
                </li>
              ))}
          </ol>
        </>
      )}
    </details>
  );
}
