import React, { useEffect, useState } from "react";
import { api } from "../api.js";
import { useApp } from "../App.jsx";
import { PageHeader } from "../components/ui.jsx";
import { forgetSlicers } from "../components/SlicerButton.jsx";
import { bytes, when } from "../format.js";
import { tr } from "../components/animationI18n.js";

function Slicers() {
  const { act } = useApp();
  const [info, setInfo] = useState(null);
  const [paths, setPaths] = useState({});
  const [fallback, setFallback] = useState("");
  const receive = (r) => {
    setInfo(r);
    setPaths(Object.fromEntries(r.slicers.map((s) => [s.id, s.configured_path || ""])));
    setFallback(r.saved_default || "");
  };
  useEffect(() => { api.slicers().then(receive).catch(() => {}); }, []);
  if (!info) return null;
  const save = async () => {
    const r = await act(() => api.saveSlicers({ paths, default: fallback }), "Laminadores guardados.");
    if (r) { forgetSlicers(); receive(r); }
  };
  return (
    <section className="panel-white mt-4" data-slicers-settings>
      <h2 className="text-[length:var(--hoard-f2)] font-semibold">{tr("Laminadores", "Slicers")}</h2>
      
      <div className="mt-2">
        {info.slicers.map((s) => (
          <div key={s.id} className="row flex-wrap">
            <div className="min-w-[140px] text-[length:var(--hoard-f2)] font-semibold">{s.name}</div>
            <input className="field min-w-0 flex-1 font-mono text-[length:var(--hoard-f1)]" value={paths[s.id] || ""} placeholder={s.detected_path || tr("no encontrado", "not found")} aria-label={tr(`Ruta de ${s.name}`, `Path of ${s.name}`)}
              onChange={(e) => setPaths({ ...paths, [s.id]: e.target.value })} />
            <span className={`chip ${s.available ? "chip-ok" : ""}`}>{s.source === "configured" ? "configurado" : s.source === "detected" ? "detectado" : tr("no instalado", "not installed")}</span>
          </div>
        ))}
      </div>
      <div className="mt-3 flex flex-wrap items-center gap-2 text-[length:var(--hoard-f2)]">
        <label className="inline-flex items-center gap-2">{tr("Por defecto", "Default")}
          <select className="field" style={{ width: "auto" }} value={fallback} onChange={(e) => setFallback(e.target.value)}>
            <option value="">{tr("el primero disponible (", "the first available (")}{info.slicers.find((s) => s.id === info.default)?.name || tr("ninguno", "none")})</option>
            {info.slicers.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
          </select>
        </label>
        <button type="button" className="btn btn-sm btn-primary" onClick={save}>{tr("Guardar laminadores", "Save slicers")}</button>
      </div>
    </section>
  );
}

function Row({ name, value, help }) {
  return (
    <div className="row">
      <div className="min-w-0 flex-1">
        <div className="font-mono text-[length:var(--hoard-f1)]">{name}</div>
        {help && <div className="help">{help}</div>}
      </div>
      <div className="text-[length:var(--hoard-f2)]">{value}</div>
    </div>
  );
}

export default function Ajustes() {
  const { status, act } = useApp();
  if (!status) return <p className="help">{tr("Cargando", "Loading")}</p>;
  const run = (action, message) => act(() => api.maintenance(action), message);

  return (
    <div>
      <PageHeader title={tr("Ajustes", "Settings")} />

      <section className="panel-white">
        <h2 className="text-[length:var(--hoard-f2)] font-semibold">{tr("Mantenimiento", "Maintenance")}</h2>
        <div className="mt-3 flex flex-wrap gap-2">
          <button type="button" className="btn" onClick={() => run("rescan-all", tr("Todas las carpetas en cola.", "All the folders are queued."))}>{tr("Reescanear todas las carpetas", "Scan all the folders again")}</button>
          <button type="button" className="btn" onClick={() => run("rebuild-fts", tr("Índice de búsqueda reconstruido.", "Search index rebuilt."))}>{tr("Reconstruir el índice de búsqueda", "Rebuild the search index")}</button>
          <button type="button" className="btn" onClick={() => run("refresh-dupes", tr("Duplicados recalculados.", "Duplicates found again."))}>{tr("Recalcular duplicados", "Find the duplicates again")}</button>
        </div>
        <p className="help mt-2">{tr("Reescanear no vuelve a leer los archivos que no han cambiado; si borras la carpeta de miniaturas, se regeneran en el siguiente escaneo.", "Scanning does not read again the files that have not changed; if you delete the thumbnails folder, they are made again in the next scan.")}</p>
      </section>

      <Slicers />

      <section className="panel-white mt-4">
        <h2 className="text-[length:var(--hoard-f2)] font-semibold">{tr("Valores en uso", "Values in use")}</h2>
        <div className="mt-2">
          <Row name="VULCAN_DATA_DIR" value={<code>{status.data_dir}</code>} help={tr("Base de datos, token del asistente y miniaturas.", "Database, token of the assistant and thumbnails.")} />
          <Row name="VULCAN_THUMBS" value={status.thumbnails ? tr("1 (se generan)", "1 (they are made)") : tr("0 (desactivadas)", "0 (off)")} help={tr(`Miniaturas en ${status.thumbs_dir}, ${bytes(status.thumbs_bytes)}`, `Thumbnails in ${status.thumbs_dir}, ${bytes(status.thumbs_bytes)}`)} />
          <Row name="VULCAN_MAX_FILE_MB" value={`${status.max_file_mb} MB`} help={tr("Los archivos más grandes se listan pero no se analizan.", "Larger files are listed but not analysed.")} />
          <Row name="VULCAN_SCAN_WORKERS" value={tr(`${status.scan_workers} proceso${status.scan_workers === 1 ? "" : "s"}`, `${status.scan_workers} process${status.scan_workers === 1 ? "" : "es"}`)} help={tr("Procesos que leen, miden y renderizan en paralelo (por defecto: núcleos − 2). La base de datos la escribe siempre un solo hilo.", "Processes that read, measure and render in parallel (default: cores − 2). A single thread always writes the database.")} />
          <Row name="VULCAN_SKIP_SMALL_BYTES" value={status.skip_small_bytes ? bytes(status.skip_small_bytes) : tr("0 (se listan todos)", "0 (all are listed)")} help={tr("Tamaño mínimo por defecto para las carpetas nuevas; cada carpeta puede cambiarlo.", "Default minimum size for new folders; each folder can change it.")} />
          <Row name="VULCAN_WATCH" value={status.watching.length ? tr(`vigilando ${status.watching.length} carpeta(s)`, `watching ${status.watching.length} folder(s)`) : tr("sin carpetas vigiladas", "no watched folders")} help={status.watch_error ? tr(`Aviso: ${status.watch_error}`, `Warning: ${status.watch_error}`) : tr("Se activa por carpeta en Carpetas.", "It is turned on for each folder in Folders.")} />
          <Row name="VULCAN_ALLOWED_HOSTS" value={tr("ver README", "see README")} help={tr("Nombres de host adicionales para entrar desde el móvil a través de un túnel.", "More host names, to come in from the phone through a tunnel.")} />
        </div>
      </section>

      <section className="panel-white mt-4 text-[length:var(--hoard-f2)]">
        <h2 className="text-[length:var(--hoard-f2)] font-semibold">Asistente (MCP)</h2>
        <p className="help mt-2">
          {tr("Mientras esta aplicación está en marcha, el asistente se conecta con ", "While this application is running, the assistant connects with ")}<code>python mcp_server.py</code>{tr(", que usa el token de ", ", which uses the token of ")}<code>{status.data_dir}/mcp-token</code>{tr(" y reenvía cada llamada a la API local. Nunca abre la base de datos. Faustus detecta la aplicación por ", " and forwards every call to the local API. It never opens the database. Faustus finds the application through ")}<code>/api/health</code>.
        </p>
        
      </section>

      <section className="panel-white mt-4 text-[length:var(--hoard-f2)]">
        <h2 className="text-[length:var(--hoard-f2)] font-semibold">{tr("Estado", "Status")}</h2>
        <p className="help mt-2">{tr("Versión ", "Version ")}{status.version}{tr(", en marcha desde ", ", running since ")}{when(status.started_at)}{tr(", índice ", ", index ")}{bytes(status.db_bytes)}{tr(", libres ", ", free ")}{bytes(status.disk_free_bytes)}</p>
        {status.worker.last_error && <p className="mt-2" style={{ color: "var(--danger-ink)" }}>{tr("Último error del escáner: ", "Last error of the scanner: ")}{status.worker.last_error}</p>}
      </section>
    </div>
  );
}
