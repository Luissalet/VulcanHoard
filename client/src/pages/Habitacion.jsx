import React, { lazy, Suspense, useEffect, useRef, useState } from 'react';
import { api } from '../api.js';
import '../room.css';
import { tr } from "../components/animationI18n.js";

const Viewer = lazy(() => import('../components/Viewer.jsx'));
const MATERIALS = { plaster: tr('Enlucido', 'Plaster'), paint: tr('Pintura salvia', 'Sage paint'), oak: tr('Roble', 'Oak'), tile: tr('Baldosas', 'Tiles'), concrete: tr('Hormigón', 'Concrete'), brick: tr('Ladrillo', 'Brick') };
const FURNITURE = { bed: [tr('Cama', 'Bed'), [1.5, 2, 1]], table: [tr('Mesa', 'Table'), [1.3, .8, .75]], chair: [tr('Silla', 'Chair'), [.48, .5, .9]],
  sofa: [tr('Sofá', 'Sofa'), [2, .9, .85]], shelf: [tr('Estantería', 'Shelves'), [1.2, .35, 1.8]], wardrobe: [tr('Armario', 'Wardrobe'), [1.6, .6, 2.1]], box: ['Volumen libre', [1, .6, .75]] };
const EXAMPLE = { name: tr('Habitación', 'Room'), outline: [[0.5, 0.5], [5.5, 0.5], [5.5, 4.5], [3.5, 4.5], [3.5, 3.5], [0.5, 3.5]], height: 2.7,
  thickness: 0.15, floor_material: 'oak', wall_material: 'plaster', openings: [{ wall: 0, offset: 0.6, width: 0.9, bottom: 0, height: 2.1 }],
  ceiling_material: 'plaster', wall_materials: {}, exterior_material: 'brick', lamp: true, partitions: [], spaces: [],
  blocks: [{ name: tr('Mesa', 'Table'), kind: 'table', center: [4.2, 2.4], size: [1.2, 0.7, 0.75], angle: 0, material: 'oak' }], assumptions: [tr('Ejemplo editable. Sustituye las medidas por las del boceto.', 'An example to edit. Replace its measures with those of the sketch.')] };
const APARTMENT = { ...EXAMPLE, name: tr('Dormitorio y salón', 'Bedroom and living room'), outline: [[.5,.5],[8.5,.5],[8.5,5.5],[.5,5.5]],
  openings: [{wall:0,offset:.5,width:.9,bottom:0,height:2.1,kind:'door',open_angle:65},
    {wall:2,offset:1,width:1.8,bottom:.85,height:1.4,kind:'window'}, {wall:2,offset:5,width:1.8,bottom:.85,height:1.4,kind:'window'}],
  wall_materials: {2:'paint'}, partitions:[{start:[4.5,.5],end:[4.5,5.5],material:'plaster',openings:[{wall:0,offset:.6,width:.9,bottom:0,height:2.1,kind:'door',open_angle:75}]}],
  spaces:[{name:tr('Dormitorio', 'Bedroom'),center:[2,5.1],floor_material:'oak'},{name:tr('Salón', 'Living room'),center:[6.5,5.1],floor_material:'tile'}],
  blocks:[{name:tr('Cama', 'Bed'),kind:'bed',center:[2,3.6],size:[1.5,2,1],angle:0,material:'oak'},
    {name:tr('Armario', 'Wardrobe'),kind:'wardrobe',center:[1.6,1.3],size:[1.6,.6,2.1],angle:180,material:'oak'},
    {name:tr('Sofá', 'Sofa'),kind:'sofa',center:[6.4,4.5],size:[2,.9,.85],angle:0,material:'oak'},
    {name:tr('Mesa', 'Table'),kind:'table',center:[6.4,2.7],size:[1.3,.8,.75],angle:0,material:'oak'},
    {name:tr('Silla', 'Chair'),kind:'chair',center:[6.4,1.8],size:[.48,.5,.9],angle:180,material:'oak'},
    {name:tr('Estantería', 'Shelves'),kind:'shelf',center:[8,2.7],size:[1.2,.35,1.8],angle:90,material:'oak'}] };
const DRAFT = 'vulcan-room-sketch';
const clone = (value) => JSON.parse(JSON.stringify(value));
const displayArea = (value) => new Intl.NumberFormat('es-ES', { maximumFractionDigits: 2 }).format(value);

async function request(path, body) {
  const response = await fetch(path, body ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) } : {});
  const result = await response.json();
  if (!response.ok || result.ok === false) {
    const issues = result.detail || result.issues;
    throw new Error(result.error || (Array.isArray(issues) ? issues.map((issue) => `${issue.loc?.slice(1).join('.') || 'Planta'}: ${issue.msg}`).join('; ') : issues) || `Error ${response.status}`);
  }
  return result;
}

function NumberField({ label, value, onChange, ...props }) {
  return <label><span className="label">{label}</span><input className="field num" type="number" step="0.05" value={value} onChange={(event) => onChange(event.target.value === '' ? '' : Number(event.target.value))} {...props} /></label>;
}
function MaterialField({ label, value, onChange }) {
  return <label><span className="label">{label}</span><select className="field" aria-label={label} value={value} onChange={(event) => onChange(event.target.value)}>{Object.entries(MATERIALS).map(([id, name]) => <option key={id} value={id}>{name}</option>)}</select></label>;
}

function OpeningFields({ opening, onChange, walls }) {
  return <div className="room-field-pair">
    {walls && <label><span className="label">{tr("Pared", "Wall")}</span><select className="field" value={opening.wall} onChange={(e) => onChange({wall:Number(e.target.value)})}>{walls.map((_,n) => <option key={n} value={n}>P{n+1}</option>)}</select></label>}
    <label><span className="label">{tr("Tipo de hueco", "Kind of opening")}</span><select className="field" value={opening.kind || 'auto'} onChange={(e) => onChange({kind:e.target.value})}>
      <option value="auto">{tr("Según base", "As the base")}</option><option value="door">{tr("Puerta", "Door")}</option><option value="window">{tr("Ventana", "Window")}</option><option value="passage">{tr("Paso abierto", "Open passage")}</option></select></label>
    {Object.entries({offset:'Distancia (m)',width:'Anchura (m)',bottom:'Base (m)',height:tr('Altura del hueco (m)', 'Height of the opening (m)')}).map(([key,label]) => <NumberField key={key} label={label} value={opening[key]} min="0" onChange={(value) => onChange({[key]:value})} />)}
    <MaterialField label={tr("Material del marco y hoja", "Material of the frame and leaf")} value={opening.frame_material || 'oak'} onChange={(value) => onChange({frame_material:value})} />
    <NumberField label={tr("Apertura de puerta (°)", "Door opening (°)")} value={opening.open_angle ?? 65} min="0" max="120" onChange={(value) => onChange({open_angle:value})} />
  </div>;
}

function PartitionDimension({ plan, busy, preview, setPreview, apply, undo }) {
  const [index, setIndex] = useState(0);
  const [input, setInput] = useState('');
  const [pending, setPending] = useState(false);
  const [failure, setFailure] = useState(null);
  const selected = Math.min(index, plan.partitions.length - 1);
  const part = plan.partitions[selected];
  const axis = [0, 1].find((n) => Math.abs(part.start[n] - part.end[n]) < 1e-8);
  const current = axis == null ? null : part.start[axis] - Math.min(...plan.outline.map((p) => p[axis]));
  const clear = () => { setPreview(null); setFailure(null); };
  const inspect = async (event) => {
    event.preventDefault();
    clear();
    setPending(true);
    try {
      const report = await request('/api/rooms/resize', { plan, partition: selected, offset_m: Number(input) });
      setPreview({ source: plan, ...report });
    } catch (error) {
      setFailure({ source: plan, message: error.message });
    } finally { setPending(false); }
  };
  return <form className="room-dimension" onSubmit={inspect} aria-label={tr("Corregir cota de tabique", "Correct a partition dimension")}>
    <h3>{tr("Corregir cota de tabique", "Correct a partition dimension")}</h3>
    <div className="room-field-pair">
      <label><span className="label">{tr("Tabique", "Partition")}</span>
        <select className="field" disabled={pending || busy} value={selected} onChange={(e) => {
          clear(); setIndex(Number(e.target.value)); setInput('');
        }}>
          {plan.partitions.map((p, i) => <option key={i} value={i}>T{i + 1}</option>)}
        </select>
      </label>
      {axis != null && <NumberField label={tr("Nueva cota (m)", "New dimension (m)")} min="0" step="any" value={input} disabled={pending || busy}
        placeholder={String(Number(current.toFixed(4)))} onChange={(value) => { clear(); setInput(value); }} />}
    </div>
    {axis == null ? <p className="help">{tr("Tabique oblicuo. Edita sus extremos en «Estancias y tabiques».", "Slanted partition. Edit its ends in \"Rooms and partitions\".")}</p>
      : <p className="help">{tr("Ahora mide ", "It now measures ")}{displayArea(current)}{tr(" m desde el borde ", " m from the edge ")}{axis === 0 ? 'izquierdo' : 'inferior'}{tr(" de la planta hasta el eje de T", " of the plan to the axis of T")}{selected + 1}.</p>}
    {failure?.source === plan && <p className="room-error" role="alert">{failure.message}</p>}
    {preview && <div role="status">
      <p className="help">{tr("La línea discontinua indica la nueva posición. La planta sigue sin cambios.", "The dashed line shows the new position. The plan has not changed.")}</p>
      <table><thead><tr><th>{tr("Estancia", "Room")}</th><th>{tr("Actual", "Current")}</th><th>{tr("Propuesta", "Proposed")}</th></tr></thead>
        <tbody>{preview.rooms.map((room) => <tr key={room.before_index}>
          <th scope="row">{room.name}</th><td>{displayArea(room.before_m2)} m²</td><td>{displayArea(room.after_m2)} m²</td>
        </tr>)}</tbody>
      </table>
      {!!preview.adjusted_partitions.length && <p className="help">{tr("Se ajustarán las uniones de ", "These joins will be adjusted: ")}{preview.adjusted_partitions.map((n) => 'T' + (n + 1)).join(', ')}.</p>}
    </div>}
    <div className="room-actions">
      {preview ? <>
        <button type="button" className="btn btn-primary" disabled={busy} onClick={() => { apply(); setInput(''); }}>{tr("Aplicar cota", "Apply the dimension")}</button>
        <button type="button" className="btn" onClick={clear}>{tr("Descartar", "Discard")}</button>
      </> : <>
        {axis != null && <button className="btn" type="submit" disabled={busy || pending || !input || input <= 0 || Math.abs(current - input) < 1e-8}>
          {pending ? tr('Calculando', 'Working out') : 'Comparar superficies'}
        </button>}
        {undo && <button type="button" className="btn-link" disabled={busy || pending} onClick={() => { undo(); setInput(''); }}>{tr("Deshacer cota", "Undo the dimension")}</button>}
      </>}
    </div>
  </form>;
}

export default function Habitacion({ param }) {
  const [draft] = useState(() => { try { return JSON.parse(sessionStorage.getItem(DRAFT)) || {}; } catch { return {}; } });
  const [plan, setPlan] = useState(draft.plan || clone(EXAMPLE));
  const [image, setImage] = useState(draft.image || '');
  const [ratio, setRatio] = useState(draft.ratio || 0.8);
  const [width, setWidth] = useState(draft.width || 6);
  const [description, setDescription] = useState('');
  const [tracing, setTracing] = useState(false);
  const [result, setResult] = useState(null);
  const [model, setModel] = useState(null);
  const [busy, setBusy] = useState('');
  const [error, setError] = useState('');
  const [draftNote, setDraftNote] = useState('');
  const [changed, setChanged] = useState(false);
  const [texturePrompt, setTexturePrompt] = useState('');
  const [textureJob, setTextureJob] = useState(null);
  const [placement, setPlacement] = useState('');
  const [partitionStart, setPartitionStart] = useState(null);
  const [rectifying, setRectifying] = useState(false);
  const [comparison, setComparison] = useState(null);
  const [lastMove, setLastMove] = useState(null);
  const preview = comparison?.source === plan && !placement && !tracing && !rectifying ? comparison : null;
  const proposed = preview?.plan.partitions[preview.partition];
  const [corners, setCorners] = useState([]);
  const [aspect, setAspect] = useState(1.414);
  const [originalImage, setOriginalImage] = useState(null);
  const svg = useRef(null);
  const resultSection = useRef(null);
  const revision = useRef(0);

  useEffect(() => {
    try { sessionStorage.setItem(DRAFT, JSON.stringify({ plan, image, ratio, width })); setDraftNote(tr('Borrador conservado en esta pestaña.', 'Draft kept in this tab.')); }
    catch { setDraftNote(tr('El boceto es demasiado grande para conservar el borrador al cerrar. Descarga la planta para guardarla.', 'The sketch is too large to keep the draft after closing. Download the plan to save it.')); }
  }, [plan, image, ratio, width]);
  useEffect(() => {
    let active = true;
    if (!param) return undefined;
    setBusy('load');
    Promise.all([request(`/api/rooms/${param}`), api.model(param)]).then(([record, row]) => {
      if (!active) return;
      setPlan(record.plan); setResult(record); setModel(row); setChanged(false); setImage('');
      const maxX = Math.max(...record.plan.outline.map((p) => p[0]));
      const maxY = Math.max(...record.plan.outline.map((p) => p[1]));
      setWidth(Math.max(1, maxX + 0.5)); setRatio(Math.max(0.4, (maxY + 0.5) / (maxX + 0.5)));
      if (record.sketch) {
        fetch(`/api/rooms/${param}/files/sketch`).then((response) => response.blob()).then((blob) => {
          const reader = new FileReader(); reader.onload = () => {
            const picture = new Image(); picture.onload = () => {
              if (active) { setImage(String(reader.result)); setRatio(picture.height / picture.width); setWidth(record.sketch_width_m || maxX + 0.5); }
            }; picture.src = String(reader.result);
          }; reader.readAsDataURL(blob);
        }).catch(() => {});
      }
    }).catch((failure) => { if (active) setError(failure.message); }).finally(() => { if (active) setBusy(''); });
    return () => { active = false; };
  }, [param]);
  useEffect(() => {
    if (!textureJob?.job_id || ['done', 'failed', 'cancelled'].includes(textureJob.status)) return undefined;
    const timer = setTimeout(() => api.textureJob(textureJob.job_id).then(setTextureJob).catch((failure) => setError(failure.message)), 1500);
    return () => clearTimeout(timer);
  }, [textureJob]);

  const edit = (patch) => { revision.current += 1; setPlan((value) => ({ ...value, ...patch })); setChanged(true); setError(''); };
  const usePlan = (next, previous) => {
    revision.current += 1;
    setComparison(null);
    setLastMove(previous);
    setPlan(next);
    setChanged(true);
    setError('');
  };
  const editItem = (key, index, patch) => edit({ [key]: plan[key].map((item, i) => i === index ? { ...item, ...patch } : item) });
  const place = (kind) => { setPlacement(kind); setPartitionStart(null); setRectifying(false); setTracing(false); svg.current?.scrollIntoView({block:'center'}); };
  const perform = async (kind, callback) => {
    setBusy(kind); setError('');
    try { await callback(); } catch (failure) { setError(String(failure.message)); } finally { setBusy(''); }
  };
  const upload = (event) => {
    const file = event.target.files?.[0];
    if (!file) return;
    if (file.size > 20_000_000) { setError(tr('La imagen supera los 20 MB. Reduce su tamaño y vuelve a cargarla.', 'The picture is over 20 MB. Make it smaller and load it again.')); return; }
    const reader = new FileReader();
    reader.onload = () => {
      const picture = new Image();
      picture.onload = () => { setImage(String(reader.result)); setRatio(picture.height / picture.width); setChanged(true); setTracing(false); setPlacement(''); setRectifying(false); setCorners([]); setOriginalImage(null); setError(''); };
      picture.onerror = () => setError(tr('No se pudo leer la imagen. Usa un PNG, JPEG o WebP.', 'The picture could not be read. Use a PNG, JPEG or WebP.'));
      picture.src = String(reader.result);
    };
    reader.readAsDataURL(file);
  };
  const addPoint = (event) => {
    if ((!tracing && !placement && !rectifying) || busy) return;
    const point = svg.current.createSVGPoint(); point.x = event.clientX; point.y = event.clientY;
    const mapped = point.matrixTransform(svg.current.getScreenCTM().inverse());
    if (rectifying) { if (corners.length < 4) setCorners([...corners, [mapped.x/1000, mapped.y/(ratio*1000)]]); return; }
    const x = mapped.x / 1000 * width;
    const y = (ratio - mapped.y / 1000) * width;
    const center = [Math.round(x*100)/100, Math.round(y*100)/100];
    if (placement === 'partition') {
      let best = center, nearest = width*.035;
      const segments = [...plan.outline.map((a,i) => [a,plan.outline[(i+1)%plan.outline.length]]), ...(plan.partitions || []).map((p) => [p.start,p.end])];
      for (const [a,b] of segments) {
        const dx=b[0]-a[0], dy=b[1]-a[1], length=dx*dx+dy*dy;
        if (!length) continue;
        const t=Math.max(0,Math.min(1,((x-a[0])*dx+(y-a[1])*dy)/length));
        const candidate=[a[0]+dx*t,a[1]+dy*t], distance=Math.hypot(x-candidate[0],y-candidate[1]);
        if (distance < nearest) { best=candidate; nearest=distance; }
      }
      if (!partitionStart) setPartitionStart(best);
      else { edit({partitions:[...(plan.partitions || []), {start:partitionStart,end:best,material:'plaster',openings:[]}]}); setPartitionStart(null); setPlacement(''); }
      return;
    }
    if (placement === 'space') { edit({spaces:[...(plan.spaces || []),{name:`Estancia ${(plan.spaces || []).length+1}`,center}]}); setPlacement(''); return; }
    if (placement) {
      edit({blocks:[...plan.blocks,{name:FURNITURE[placement][0],kind:placement,center,size:[...FURNITURE[placement][1]],angle:0,material:'oak'}]});
      setPlacement(''); return;
    }
    edit({ outline: [...plan.outline, [Math.round(x * 100) / 100, Math.round(y * 100) / 100]] });
  };
  const rectify = () => perform('rectify', async () => {
    const record = await request('/api/rooms/rectify', {image_base64:image,corners,aspect});
    setOriginalImage({image,ratio}); setImage(record.image_base64); setRatio(record.height/record.width); setRectifying(false); setCorners([]); setChanged(true);
  });
  const build = () => { const submittedRevision = revision.current; return perform('build', async () => {
    const record = await request('/api/rooms/build', { plan, image_base64: image || undefined, sketch_width_m: width });
    setResult(record); setModel(await api.model(record.id)); setChanged(revision.current !== submittedRevision);
    window.history.replaceState(null, '', `#/habitacion/${record.id}`);
    setTimeout(() => resultSection.current?.scrollIntoView({ behavior: 'instant', block: 'start' }), 100);
  }); };
  const interpret = () => { const submittedRevision = revision.current; return perform('plan', async () => {
    const record = await request('/api/rooms/plan', { image_base64: image, width_m: width, description });
    if (revision.current !== submittedRevision) throw new Error(tr('La planta ha cambiado durante la interpretación. Conservamos tus cambios; vuelve a interpretar si quieres sustituirlos.', 'The plan changed while the sketch was read. Your changes stay; read it again to replace them.'));
    edit(record.plan); setTracing(false);
  }); };
  const download = () => {
    const url = URL.createObjectURL(new Blob([JSON.stringify(plan, null, 2)], { type: 'application/json' }));
    const link = document.createElement('a'); link.href = url; link.download = 'room-plan.json'; link.click(); setTimeout(() => URL.revokeObjectURL(url), 1000);
  };
  const importPlan = (event) => {
    const file = event.target.files?.[0]; if (!file) return;
    file.text().then((text) => {
      const value = JSON.parse(text);
      if (!Array.isArray(value.outline) || value.outline.length < 3 || !value.outline.every((p) => Array.isArray(p) && p.length === 2 && p.every(Number.isFinite))) throw new Error(tr('La planta necesita al menos tres puntos con coordenadas numéricas.', 'The plan needs at least three points with numeric coordinates.'));
      edit({ ...clone(EXAMPLE), ...value }); setTracing(false);
    }).catch((failure) => setError(tr(`No se pudo abrir la planta: ${failure.message}`, `The plan could not be opened: ${failure.message}`)));
  };
  const points = plan.outline.map(([x, y]) => `${x / width * 1000},${(width * ratio - y) / width * 1000}`).join(' ');
  return <div className="room-workspace">
    <header className="cabecera"><h1>{tr("Habitación", "Room")}</h1>
      <div className="room-actions"><button className="btn" disabled={!!busy} onClick={() => { edit(clone(EXAMPLE)); setImage(''); setWidth(6); setRatio(0.8); setTracing(false); setPlacement(''); setRectifying(false); }}>{tr("Cargar ejemplo", "Load an example")}</button>
      <button className="btn" disabled={!!busy} onClick={() => { edit(clone(APARTMENT)); setImage(''); setWidth(9); setRatio(6/9); setTracing(false); setPlacement(''); setRectifying(false); }}>{tr("Ejemplo de dos estancias", "Example with two rooms")}</button></div></header>
    {error && <div className="room-error" role="alert">{error}</div>}
    {busy && <p role="status" aria-live="polite">{({ load: tr('Abriendo la habitación', 'Opening the room'), plan: tr('Interpretando el boceto con el modelo global', 'Reading the sketch with the global model'), build: tr('Construyendo la geometría y sus materiales', 'Building the shape and its materials'), texture: tr('Preparando el texturizado', 'Preparing the texturing'), rectify:tr('Rectificando la perspectiva', 'Straightening the perspective') })[busy]}</p>}
    <div className="room-columns" aria-busy={!!busy}>
      <section className="room-plan" aria-labelledby="room-plan-title">
        <h2 id="room-plan-title">{tr("Boceto y planta", "Sketch and plan")}</h2>
        <div className="room-actions"><label className="btn room-file">{tr("Cargar boceto", "Load a sketch")}<input type="file" accept="image/png,image/jpeg,image/webp" onChange={upload} disabled={!!busy} /></label>
          <label className="btn room-file">{tr("Abrir planta JSON", "Open a plan (JSON)")}<input type="file" accept="application/json,.json" onChange={importPlan} disabled={!!busy} /></label>
          <button className="btn" onClick={download}>{tr("Descargar planta", "Download the plan")}</button></div>
        <p className="help">{rectifying ? tr('Marca las cuatro esquinas del papel: superior izquierda, superior derecha, inferior derecha e inferior izquierda.', 'Mark the four corners of the paper: top left, top right, bottom right and bottom left.') : placement ? placement === 'partition' ? partitionStart ? tr('Pulsa el otro extremo del tabique sobre una pared.', 'Click the other end of the partition on a wall.') : tr('Pulsa el primer extremo del tabique sobre una pared.', 'Click the first end of the partition on a wall.') : placement === 'space' ? tr('Pulsa dentro de la estancia para colocar su etiqueta.', 'Click inside the room to place its label.') : tr(`Pulsa la etiqueta del boceto donde colocar ${FURNITURE[placement][0].toLowerCase()}.`, `Click the label on the sketch where this goes: ${FURNITURE[placement][0].toLowerCase()}.`) : image ? tr('El boceto queda debajo del trazado. Rectifica la foto antes de empezar a medir.', 'The sketch stays under the drawing. Straighten the photo before you measure.') : tr('Planta de ejemplo. Carga tu boceto o edita sus vértices y medidas.', 'Example plan. Load your sketch or edit its vertices and measures.')}</p>
        <div className={`room-drawing ${tracing || placement || rectifying ? 'is-tracing' : ''}`}>
          <svg ref={svg} viewBox={`0 0 1000 ${1000 * ratio}`} role="img" aria-label={tr("Planta de la habitación con paredes numeradas", "Plan of the room with numbered walls")} onClick={addPoint}>
            {image && <image href={image} x="0" y="0" width="1000" height={1000 * ratio} preserveAspectRatio="none" opacity="0.65" />}
            {!rectifying && <polygon points={points} fill="var(--accent-soft)" fillOpacity="0.65" stroke="var(--accent)" strokeWidth="5" />}
            {rectifying && corners.map(([x,y],i) => <g key={i}><circle cx={x*1000} cy={y*ratio*1000} r="12" fill="var(--accent)"/><text x={x*1000+18} y={y*ratio*1000-12}>{i+1}</text></g>)}
            {rectifying && <polyline points={corners.map(([x,y]) => `${x*1000},${y*ratio*1000}`).join(' ')} fill="none" stroke="var(--accent)" strokeWidth="4" />}
            <g visibility={rectifying ? 'hidden' : undefined}>
            {(plan.partitions || []).map((p,i) => <g key={`partition-${i}`}><line x1={p.start[0]/width*1000} y1={(width*ratio-p.start[1])/width*1000} x2={p.end[0]/width*1000} y2={(width*ratio-p.end[1])/width*1000} stroke="var(--ink)" strokeWidth="8"/><text x={(p.start[0]+p.end[0])/2/width*1000+16} y={(width*ratio-(p.start[1]+p.end[1])/2)/width*1000}>T{i+1}</text>
              {p.openings.map((o,n) => {const length=Math.hypot(p.end[0]-p.start[0],p.end[1]-p.start[1]); if (!length) return null;
                const at=(v) => [(p.start[0]+(p.end[0]-p.start[0])*v/length)/width*1000,(width*ratio-p.start[1]-(p.end[1]-p.start[1])*v/length)/width*1000];
                const a=at(o.offset),b=at(o.offset+o.width);return <line key={n} x1={a[0]} y1={a[1]} x2={b[0]} y2={b[1]} stroke="var(--white)" strokeWidth="12"/>;})}</g>)}
            {(plan.spaces || []).map((s,i) => <text key={`space-${i}`} textAnchor="middle" x={s.center[0]/width*1000} y={(width*ratio-s.center[1])/width*1000}>{s.name}</text>)}
            {plan.blocks.map((block, i) => <g key={`block-${i}`} transform={`translate(${block.center[0] / width * 1000},${(width * ratio - block.center[1]) / width * 1000}) rotate(${-block.angle})`}>
              <rect x={-block.size[0] / width * 500} y={-block.size[1] / width * 500} width={block.size[0] / width * 1000} height={block.size[1] / width * 1000} fill="var(--white)" stroke="var(--supporting-ink)" strokeWidth="3" />
              <text transform={`rotate(${block.angle})`} textAnchor="middle" dominantBaseline="middle">{block.name}</text></g>)}
            {plan.openings.map((opening, i) => {
              const a = plan.outline[opening.wall], b = plan.outline[(opening.wall + 1) % plan.outline.length];
              if (!a || !b) return null;
              const distance = Math.hypot(b[0] - a[0], b[1] - a[1]); if (!distance) return null;
              const at = (offset) => [(a[0] + (b[0] - a[0]) * offset / distance) / width * 1000, (width * ratio - a[1] - (b[1] - a[1]) * offset / distance) / width * 1000];
              const start = at(opening.offset), end = at(opening.offset + opening.width);
              return <g key={`opening-${i}`}><line x1={start[0]} y1={start[1]} x2={end[0]} y2={end[1]} stroke="var(--white)" strokeWidth="11" /><line x1={start[0]} y1={start[1]} x2={end[0]} y2={end[1]} stroke="var(--ink)" strokeWidth="3" strokeDasharray={opening.bottom > 0 ? '8 6' : undefined} /></g>;
            })}
            {plan.outline.map(([x, y], i) => {
              const next = plan.outline[(i + 1) % plan.outline.length];
              const vertical = Math.abs(next[1]-y)>Math.abs(next[0]-x);
              const left = (x+next[0])/2 < width/2;
              return <g key={i}><circle cx={x / width * 1000} cy={(width * ratio - y) / width * 1000} r="8" fill="var(--accent)" />
                <text x={(x + next[0]) / 2 / width * 1000 + (vertical ? left ? 14 : -14 : 0)} y={(width * ratio - (y + next[1]) / 2) / width * 1000 - 12} textAnchor={vertical ? left ? 'start' : 'end' : 'middle'}>P{i + 1}, {Math.hypot(next[0] - x, next[1] - y).toFixed(2)} m</text></g>;
            })}
            {proposed && <line x1={proposed.start[0] / width * 1000} y1={(ratio - proposed.start[1] / width) * 1000}
              x2={proposed.end[0] / width * 1000} y2={(ratio - proposed.end[1] / width) * 1000}
              stroke="var(--accent)" strokeWidth="9" strokeDasharray="18 10" />}
            </g>
          </svg>
        </div>
        {!!plan.partitions?.length && <div hidden={!!(tracing || rectifying || placement)}>
          <PartitionDimension plan={plan} busy={!!busy} preview={preview} setPreview={setComparison}
            apply={() => usePlan(preview.plan, preview)}
            undo={lastMove?.plan === plan ? () => usePlan(lastMove.source, null) : null} />
        </div>}
        {image && <details className="room-details"><summary>{tr("Corregir perspectiva de la foto", "Correct the perspective of the photo")}</summary>
          <p className="help">Rectifica el plano del papel antes de trazar. Introduce su proporción real para conservar las medidas; después, el ancho de imagen corresponde al papel recortado. La imagen rectificada se guarda con la planta.</p>
          <NumberField label={tr("Proporción del papel (ancho / alto)", "Paper ratio (width / height)")} value={aspect} min="0.1" max="10" onChange={setAspect}/>
          <div className="room-actions"><button className="btn" disabled={!!busy} onClick={() => {setRectifying(true);setCorners([]);setPlacement('');setTracing(false);svg.current?.scrollIntoView({block:'center'});}}>{tr("Marcar cuatro esquinas", "Mark four corners")}</button>
            {rectifying && <><button className="btn" disabled={!!busy || corners.length !== 4} onClick={rectify}>{tr("Rectificar foto", "Straighten the photo")}</button><button className="btn" onClick={() => {setRectifying(false);setCorners([]);}}>{tr("Cancelar rectificación", "Cancel straightening")}</button></>}
            {originalImage && <button className="btn" onClick={() => {setImage(originalImage.image);setRatio(originalImage.ratio);setOriginalImage(null);}}>{tr("Deshacer rectificación", "Undo straightening")}</button>}</div>
          {rectifying && <p role="status">{corners.length}{tr(" de 4 esquinas marcadas. La planta existente conserva sus coordenadas.", " of 4 corners marked. The current plan keeps its coordinates.")}</p>}</details>}
        <div className="room-actions"><button className="btn" disabled={!!busy} onClick={() => { edit({ outline: [], openings: [], blocks: [], partitions:[], spaces:[], wall_materials:{}, assumptions: [] }); setTracing(true); setPlacement(''); setRectifying(false); }}>{tr("Empezar trazado", "Start drawing")}</button>
          {tracing && <><button className="btn" disabled={!plan.outline.length} onClick={() => edit({ outline: plan.outline.slice(0, -1) })}>{tr("Deshacer punto", "Undo the point")}</button><button className="btn btn-primary" disabled={plan.outline.length < 3} onClick={() => setTracing(false)}>{tr("Cerrar planta", "Close the plan")}</button></>}</div>
        <p className="help">{tracing ? tr('Pulsa las esquinas del contorno en orden; después cierra la planta. También puedes introducir las coordenadas con el teclado.', 'Click the corners of the outline in order, then close the plan. You can also type the coordinates.') : tr('Los números P1, P2… identifican las paredes para colocar puertas y ventanas.', 'The numbers P1, P2… name the walls to place doors and windows.')}</p>
        <div className="room-actions"><button className="btn" disabled={!!busy || tracing || plan.outline.length<3} onClick={() => place('partition')}>{tr("Trazar tabique", "Draw a partition")}</button>
          <button className="btn" disabled={!!busy || tracing || plan.outline.length<3} onClick={() => place('space')}>{tr("Etiquetar estancia", "Label a room")}</button>
          {placement && <button className="btn" onClick={() => {setPlacement('');setPartitionStart(null);}}>{tr("Cancelar colocación", "Cancel placing")}</button>}</div>
        <div className="room-palette" aria-label={tr("Colocar mobiliario", "Place furniture")}>{Object.entries(FURNITURE).map(([kind,[name]]) => <button key={kind} className="btn" aria-pressed={placement===kind} disabled={!!busy || tracing || plan.outline.length<3} onClick={() => place(kind)}>{name}</button>)}</div>
        <p className="help">{tr("Elige un mueble y pulsa su etiqueta en el boceto. Ajusta después centro, tamaño y giro.", "Choose a piece of furniture and click its label on the sketch. Then set its centre, size and turn.")}</p>
        <NumberField label={tr("Ancho de toda la imagen o área de dibujo (m)", "Width of the whole picture or drawing area (m)")} value={width} min="0.1" max="200" onChange={(value) => { if (value > 0) setWidth(value); }} />
        <details className="room-details"><summary>{tr("Interpretar el boceto con el modelo global", "Read the sketch with the global model")}</summary>
          <label><span className="label">{tr("Indicaciones y medidas conocidas", "Directions and known measures")}</span><textarea className="field" rows="3" value={description} onChange={(event) => setDescription(event.target.value)} placeholder={tr("Altura 2,7 m; la puerta está en la pared inferior.", "Height 2.7 m; the door is in the lower wall.")} /></label>
          <p className="help">Requiere visión en el modelo global configurado. Los supuestos se muestran para revisarlos; puedes continuar con un trazado manual.</p>
          <button className="btn" disabled={!image || !!busy} onClick={interpret}>{tr("Interpretar boceto", "Read the sketch")}</button></details>
        <details className="room-details"><summary>{tr("Vértices de la planta (", "Vertices of the plan (")}{plan.outline.length})</summary>
          {plan.outline.map((point, i) => <div className="room-vertex" key={i}><span>{i + 1}</span>{point.map((value, axis) => <NumberField key={axis} label={`${axis ? 'Y' : 'X'} ${i + 1} (m)`} value={value} onChange={(next) => edit({ outline: plan.outline.map((p, n) => n === i ? p.map((v, a) => a === axis ? next : v) : p) })} />)}
            <button className="btn" aria-label={tr(`Quitar vértice ${i + 1}`, `Remove vertex ${i + 1}`)} onClick={() => edit({ outline: plan.outline.filter((_, n) => n !== i), openings: [], wall_materials:{} })}>{tr("Quitar", "Remove")}</button></div>)}
          <button className="btn" onClick={() => edit({ outline: [...plan.outline, [0, 0]] })}>{tr("Añadir vértice", "Add a vertex")}</button></details>
      </section>
      <section className="room-spec" aria-labelledby="room-spec-title">
        <h2 id="room-spec-title">{tr("Estancias y materiales", "Rooms and materials")}</h2>
        <label><span className="label">{tr("Nombre", "Name")}</span><input className="field" value={plan.name} maxLength="80" onChange={(event) => edit({ name: event.target.value })} /></label>
        <div className="room-field-pair"><NumberField label={tr("Altura (m)", "Height (m)")} value={plan.height} min="0.5" max="20" onChange={(value) => edit({ height: value })} /><NumberField label={tr("Grosor de pared (m)", "Wall thickness (m)")} value={plan.thickness} min="0.03" max="1" onChange={(value) => edit({ thickness: value })} /></div>
        <div className="room-field-pair"><MaterialField label={tr("Suelo", "Floor")} value={plan.floor_material} onChange={(value) => edit({ floor_material: value })} /><MaterialField label={tr("Paredes", "Walls")} value={plan.wall_material} onChange={(value) => edit({ wall_material: value })} /></div>
        <div className="room-field-pair"><MaterialField label={tr("Techo", "Ceiling")} value={plan.ceiling_material || 'plaster'} onChange={(value) => edit({ceiling_material:value})}/>
          <MaterialField label={tr("Exterior", "Outside")} value={plan.exterior_material || plan.wall_material} onChange={(value) => edit({exterior_material:value})}/></div>
        <label className="room-check"><input type="checkbox" className="h-cas" checked={plan.lamp ?? true} onChange={(e) => edit({lamp:e.target.checked})}/>{tr(" Lámpara interior en cada estancia", " A lamp in every room")}</label>
        <details className="room-details"><summary>{tr("Acabado interior por pared", "Inner finish of each wall")}</summary>
          {plan.outline.map((_,i) => <label className="room-wall-material" key={i}><span className="label">{tr("Pared P", "Wall P")}{i+1}</span><select className="field" value={plan.wall_materials?.[i] || ''} onChange={(e) => {const next={...plan.wall_materials}; if(e.target.value) next[i]=e.target.value; else delete next[i]; edit({wall_materials:next});}}><option value="">General ({MATERIALS[plan.wall_material]})</option>{Object.entries(MATERIALS).map(([key,name]) => <option key={key} value={key}>{name}</option>)}</select></label>)}</details>
        <details className="room-details"><summary>{tr("Estancias y tabiques (", "Rooms and partitions (")}{(plan.partitions || []).length})</summary>
          
          {(plan.spaces || []).map((s,i) => <fieldset className="room-item" key={`space-${i}`}><legend>{tr("Estancia ", "Room ")}{i+1}</legend>
            <label><span className="label">{tr("Nombre de estancia", "Name of the room")}</span><input className="field" value={s.name} onChange={(e) => editItem('spaces',i,{name:e.target.value})}/></label>
            <div className="room-field-pair">{['X','Y'].map((axis,n) => <NumberField key={axis} label={`Etiqueta ${axis} (m)`} value={s.center[n]} onChange={(value) => editItem('spaces',i,{center:s.center.map((v,a) => a===n?value:v)})}/>)}
              <MaterialField label={tr("Suelo de estancia", "Floor of the room")} value={s.floor_material || plan.floor_material} onChange={(value) => editItem('spaces',i,{floor_material:value})}/></div>
            <button className="btn-link" onClick={() => edit({spaces:plan.spaces.filter((_,n) => n!==i)})}>{tr("Quitar etiqueta ", "Remove the label ")}{i+1}</button></fieldset>)}
          {(plan.partitions || []).map((part,i) => <fieldset className="room-item" key={i}><legend>{tr("Tabique T", "Partition T")}{i+1}</legend><div className="room-field-pair">
            {['start','end'].flatMap((key) => ['X','Y'].map((axis,n) => <NumberField key={`${key}-${axis}`} label={`${key==='start'?tr('Inicio', 'Start'):'Fin'} ${axis} (m)`} value={part[key][n]} onChange={(value) => editItem('partitions',i,{[key]:part[key].map((v,a) => a===n?value:v)})}/>))}
            <MaterialField label={tr("Material de tabique", "Material of the partition")} value={part.material} onChange={(value) => editItem('partitions',i,{material:value})}/></div>
            {part.openings.map((o,n) => <fieldset className="room-item" key={n}><legend>{tr("Paso ", "Passage ")}{n+1}{tr(" de T", " of T")}{i+1}</legend><OpeningFields opening={o} onChange={(patch) => editItem('partitions',i,{openings:part.openings.map((v,j) => j===n?{...v,...patch}:v)})}/>
              <button className="btn-link" onClick={() => editItem('partitions',i,{openings:part.openings.filter((_,j) => j!==n)})}>{tr("Quitar paso ", "Remove the passage ")}{n+1}</button></fieldset>)}
            <div className="room-actions"><button className="btn" onClick={() => editItem('partitions',i,{openings:[...part.openings,{wall:0,offset:.2,width:.9,bottom:0,height:Math.min(2.1,plan.height),kind:'door'}]})}>{tr("Añadir puerta al tabique T", "Add a door to partition T")}{i+1}</button>
              <button className="btn-link" onClick={() => edit({partitions:plan.partitions.filter((_,n) => n!==i)})}>{tr("Quitar tabique T", "Remove partition T")}{i+1}</button></div></fieldset>)}</details>
        <h3>{tr("Puertas y ventanas", "Doors and windows")}</h3><p className="help">{tr("Distancia desde el primer vértice de la pared. Base 0 para una puerta; base elevada para una ventana.", "Distance from the first vertex of the wall. Base 0 for a door; a raised base for a window.")}</p>
        {plan.openings.map((opening, i) => <details className="room-details" key={i}><summary>{tr("Hueco ", "Opening ")}{i+1}, P{opening.wall+1}, {(opening.kind || 'auto')==='auto' ? opening.bottom>0?tr('Ventana', 'Window'):tr('Puerta', 'Door') : ({door:tr('Puerta', 'Door'),window:tr('Ventana', 'Window'),passage:'Paso abierto'})[opening.kind]}</summary>
          <OpeningFields opening={opening} walls={plan.outline} onChange={(patch) => editItem('openings',i,patch)}/><button className="btn-link" onClick={() => edit({ openings: plan.openings.filter((_, n) => n !== i) })}>{tr("Quitar hueco ", "Remove the opening ")}{i + 1}</button></details>)}
        <button className="btn" disabled={plan.outline.length < 3} onClick={() => edit({ openings: [...plan.openings, { wall: 0, offset: 0.2, width: 0.9, bottom: 0, height: Math.min(plan.height, 2.1) }] })}>{tr("Añadir hueco", "Add an opening")}</button>
        <h3>{tr("Mobiliario paramétrico", "Parametric furniture")}</h3>
        {plan.blocks.map((block, i) => <details className="room-details" key={i}><summary>{block.name}, {FURNITURE[block.kind || 'box'][0]}</summary><label><span className="label">{tr("Nombre del volumen", "Name of the volume")}</span><input className="field" value={block.name} onChange={(event) => editItem('blocks', i, { name: event.target.value })} /></label>
          <label><span className="label">{tr("Tipo de mueble", "Kind of furniture")}</span><select className="field" value={block.kind || 'box'} onChange={(e) => editItem('blocks',i,{kind:e.target.value})}>{Object.entries(FURNITURE).map(([key,[name]]) => <option key={key} value={key}>{name}</option>)}</select></label><div className="room-field-pair">
          {['X', 'Y'].map((axis, n) => <NumberField key={axis} label={`Centro ${axis} (m)`} value={block.center[n]} onChange={(value) => editItem('blocks', i, { center: block.center.map((v, a) => a === n ? value : v) })} />)}
          {[tr('Ancho', 'Width'), tr('Fondo', 'Depth'), tr('Altura', 'Height')].map((axis, n) => <NumberField key={axis} label={`${axis} (m)`} value={block.size[n]} min="0.05" onChange={(value) => editItem('blocks', i, { size: block.size.map((v, a) => a === n ? value : v) })} />)}
          <NumberField label={tr("Giro (°)", "Turn (°)")} value={block.angle} onChange={(value) => editItem('blocks', i, { angle: value })} /><MaterialField label={tr("Material del volumen", "Material of the volume")} value={block.material} onChange={(value) => editItem('blocks', i, { material: value })} /></div><button className="btn-link" onClick={() => edit({ blocks: plan.blocks.filter((_, n) => n !== i) })}>{tr("Quitar volumen ", "Remove the volume ")}{i + 1}</button></details>)}
        <button className="btn" onClick={() => edit({ blocks: [...plan.blocks, { name: tr('Mueble', 'Piece of furniture'), center: [Math.round(width * 500) / 1000, Math.round(width * ratio * 500) / 1000], size: [1, 0.6, 0.75], angle: 0, material: 'oak' }] })}>{tr("Añadir volumen", "Add a volume")}</button>
        {plan.assumptions?.length > 0 && <div className="room-assumptions"><h3>{tr("Supuestos de la planta", "Assumptions of the plan")}</h3><ul>{plan.assumptions.map((text, i) => <li key={i}>{text}</li>)}</ul></div>}
        <div className="room-build"><button className="btn btn-primary" disabled={!!busy || tracing || plan.outline.length < 3} onClick={build}>{busy === 'build' ? tr('Construyendo', 'Building') : result ? 'Construir nueva variante' : tr('Construir habitación', 'Build the room')}</button><p className="help">{tr("Guarda un modelo nuevo en la biblioteca, con planta y programa editables. ", "Saves a new model in the library, with an editable plan and program. ")}{draftNote}</p></div>
      </section>
    </div>
    {result && model && <section ref={resultSection} className="room-result" aria-labelledby="room-result-title"><h2 id="room-result-title">{result.plan.name}{tr(", modelo ", ", model ")}{result.id}</h2>
      {changed && <p className="room-assumptions" role="status">La planta tiene cambios. El visor muestra la última habitación construida; construye una variante para verlos.</p>}
      <Suspense fallback={<p>{tr("Cargando visor", "Loading the viewer")}</p>}><Viewer key={model.id} model={model} roomView roomLighting={result.report.lighting} /></Suspense>
      <p className="help">{displayArea(result.report.floor_area_m2)}{tr(" m² de suelo, ", " m² of floor, ")}{result.report.height_m}{tr(" m de altura, ", " m high, ")}{result.report.walls}{tr(" paredes, ", " walls, ")}{result.report.openings}{tr(" huecos, ", " openings, ")}{result.report.furniture_volumes}{tr(" muebles. Luz de ventanas y lámparas con sombras suaves.", " pieces of furniture. Light from windows and lamps with soft shadows.")}</p>
      {result.report.rooms && <p className="help">{result.report.rooms.map((s) => `${s.name}: ${displayArea(s.area_m2)} m²`).join(', ')}, {result.report.connections.length}{tr(" conexiones interiores.", " inner connections.")}</p>}
      <div className="room-actions"><a className="btn" href={result.downloads.glb}>{tr("Descargar GLB con materiales", "Download the GLB with materials")}</a><a className="btn" href={result.downloads.plan}>{tr("Planta guardada", "Saved plan")}</a><a className="btn" href={result.downloads.code}>{tr("Programa", "Program")}</a><a className="btn" href={result.model_url}>{tr("Abrir en biblioteca", "Open in the library")}</a></div>
      <details className="room-details"><summary>{tr("Texturizar otra variante por proyección", "Texture another variant by projection")}</summary><label><span className="label">{tr("Aspecto de los materiales", "Look of the materials")}</span><input className="field" value={texturePrompt} maxLength="400" onChange={(event) => setTexturePrompt(event.target.value)} /></label>
        <button className="btn" disabled={!texturePrompt.trim() || !!busy || (textureJob && !['done', 'failed', 'cancelled'].includes(textureJob.status))} onClick={() => perform('texture', async () => { const job = await api.texture(result.id, { prompt: texturePrompt }); if (job.ok === false) throw new Error(job.error); setTextureJob(job); })}>{tr("Texturizar variante", "Texture the variant")}</button>
        {textureJob && <p role="status">{textureJob.status}, {textureJob.stage}{textureJob.error ? `, ${textureJob.error}` : ''}{textureJob.result?.id && <a className="btn-link" href={`#/modelo/${textureJob.result.id}`}>{tr("Abrir variante texturizada", "Open the textured variant")}</a>}</p>}</details>
    </section>}
  </div>;
}
