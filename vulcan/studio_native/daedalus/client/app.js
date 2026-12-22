const $=id=>document.getElementById(id);
const activeStates=new Set(['queued','waiting','running','cancelling']);
const kindNames={generate:'Original',refine:'Refinado',upscale:'Ampliado a 1024',repair:'Reparación',optimize:'Para juegos'};
function versionLabel(job){if(job?.params?.generator==='multiview')return `Multivista · ${job.params.image_ids.length} vistas`;if(job?.kind==='generate')return job.params.generator==='triposr'?`Borrador · ${job.params.draft_resolution}`:`TRELLIS · ${job.params.resolution}${job.params.where==='workshop'?' · taller':''}`;return kindNames[job?.kind]||'Versión'}
const stageNames={encoding_views:'Codificando las vistas',matching_views:'Relacionando las vistas',decoding_structure:'Preparando la estructura',checking_mesh:'Comprobando la malla',simplifying_mesh:'Reduciendo la geometría',repairing_mesh:'Reparando la malla',unwrapping_mesh:'Preparando las texturas',baking_materials:'Conservando los materiales',queued:'En cola',waiting_resources:'Esperando las gráficas',in_workshop:'En el taller',loading_models:'Cargando el motor',preparing_image:'Preparando la imagen',preparing_geometry:'Preparando la geometría',building_structure:'Construyendo la estructura',generating_shape:'Generando la forma',adding_detail:'Añadiendo detalle',generating_materials:'Generando los materiales',decoding_materials:'Preparando los materiales',decoding_mesh:'Construyendo la malla',refining_shape:'Refinando la forma',preparing_export:'Preparando los archivos',smoothing_preview:'Terminando la vista del modelo',complete:'Terminado',cancelled:'Cancelado',cancelling:'Cancelando',error:'No ha terminado',interrupted:'Interrumpido'};
const initialQuery=new URLSearchParams(location.search);
const initialCompare=initialQuery.get('compare')==='1';
const state={jobs:[],selected:initialQuery.get('job'),initialized:false,image:null,multiviewImages:[],multiviewLoading:false,view:'create',clay:initialCompare,compare:initialCompare,full:initialQuery.get('full')==='1',libraryCount:40,status:null,noticeTimer:null};
let orbitSync=false;

async function api(path,options={}){
  const response=await fetch(path,options);
  const body=await response.json();
  if(!response.ok){const detail=body.detail||body.error||'No se ha podido completar la operación.';throw new Error(typeof detail==='string'?detail:detail.map?.(x=>x.msg).join('. ')||'Revisa los datos del formulario.')}
  return body;
}
const json=(method,body)=>({method,headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
function notice(message,error=false){$('notice').textContent=message;$('notice').dataset.error=String(error);$('notice').hidden=false;clearTimeout(state.noticeTimer);state.noticeTimer=setTimeout(()=>{$('notice').hidden=true},6000)}
const jobById=id=>state.jobs.find(job=>job.id===id);
$('export-size').addEventListener('input',updateExport);
const currentJob=()=>jobById(state.selected);
const statusName=job=>stageNames[job.stage]||stageNames[job.status]||'Preparando';
const number=value=>new Intl.NumberFormat('es').format(value);
function rootJob(job){const seen=new Set();while(job?.parent_id&&!seen.has(job.id)){seen.add(job.id);const parent=jobById(job.parent_id);if(!parent)break;job=parent}return job}
function generationJob(job){const seen=new Set();while(job?.parent_id&&['refine','repair','optimize'].includes(job.kind)&&!seen.has(job.id)){seen.add(job.id);const parent=jobById(job.parent_id);if(!parent)break;job=parent}return job}
function showView(view){state.view=view;$('create-view').hidden=view!=='create';$('library-view').hidden=view!=='library';$('nav-create').classList.toggle('active',view==='create');$('nav-library').classList.toggle('active',view==='library');$('nav-create').setAttribute('aria-current',view==='create'?'page':'false');$('nav-library').setAttribute('aria-current',view==='library'?'page':'false');if(view==='library')renderLibrary()}
function startNew(){state.initialized=true;state.full=false;state.selected=null;state.image=null;state.multiviewImages=[];renderMultiviewInputs();state.compare=false;$('image-file').value='';$('model-title').value='';$('input-preview').hidden=true;$('upload-copy').hidden=false;$('image-info').textContent='Una sola pieza, bien visible, con fondo limpio o transparente.';$('generate').disabled=true;showView('create');renderSelected();$('upload-zone').scrollIntoView({block:'center',behavior:'instant'})}
async function importFile(file){if(!file)return;const form=new FormData();form.append('file',file);$('generate').disabled=true;$('image-info').textContent='Importando imagen…';try{const image=await api('/api/images',{method:'POST',body:form});state.image=image;$('input-preview').src=`/api/images/${image.id}/file`;$('input-preview').hidden=false;$('upload-copy').hidden=true;$('image-info').textContent=`${image.width} × ${image.height} · ${image.name}`;if(!$('model-title').value)$('model-title').value=image.name.replace(/\.[^.]+$/,'');$('generate').disabled=false}catch(error){notice(error.message,true);$('image-info').textContent='Elige otra imagen para continuar.';$('generate').disabled=!state.image}}
async function selectJob(identity){state.initialized=true;state.selected=identity;state.compare=false;showView('create');renderSelected();window.dispatchEvent(new CustomEvent('hoard:copilot-context-changed'))}
function modelSource(viewer,job,clay){const url=job?.result?.urls?.[state.full?(clay?'full_clay':'full_glb'):(clay?'clay':'glb')];if(!url){viewer.removeAttribute('src');return}if(viewer.getAttribute('src')!==url){viewer.dataset.jobId=job.id;viewer.setAttribute('src',url)}}
function renderSelected(){
  const job=currentJob();
  const address=new URL(location.href);
  if(job)address.searchParams.set('job',job.id);else address.searchParams.delete('job');
  if(job?.parent_id&&state.compare)address.searchParams.set('compare','1');else address.searchParams.delete('compare');
  if(job&&state.full)address.searchParams.set('full','1');else address.searchParams.delete('full');
  if(address.href!==location.href)history.replaceState(null,'',address);
  const pending=job&&activeStates.has(job.status);
  const display=job?.status==='complete'?job:job?.parent_id?jobById(job.parent_id):null;
  const ready=display?.status==='complete';
  const compare=!!(ready&&state.compare&&job?.status==='complete'&&job?.parent_id);
  $('current-title').textContent=job?.title||'Vista del modelo';
  $('current-version').textContent=job?(kindNames[job.kind]||'Versión'):'';
  $('empty-viewer').hidden=!!ready;$('models').hidden=!ready;
  $('job-progress').hidden=!pending;
  if(pending){$('stage-label').textContent=statusName(job);$('progress').value=job.progress;$('cancel-job').disabled=job.status==='cancelling';updateElapsed()}
  const issue=job&&['error','cancelled','interrupted'].includes(job.status);
  $('job-error').hidden=!issue;
  if(issue)$('job-error-message').textContent=job.error||({cancelled:'Trabajo cancelado. Puedes crear otra versión.',interrupted:'El trabajo se interrumpió al cerrar la aplicación. Puedes volver a generarlo.'}[job.status]||'El trabajo no ha podido terminar.');
  $('material-toggle').disabled=!ready;
  $('material-toggle').textContent=state.clay?(state.full?'Ver color':'Ver materiales'):'Ver geometría';
  $('full-toggle').disabled=!ready;$('full-toggle').textContent=state.full?'Vista ligera':'Vista completa';$('full-toggle').setAttribute('aria-pressed',String(state.full));
  $('material-toggle').setAttribute('aria-pressed',String(state.clay));
  $('compare-toggle').disabled=!(job?.status==='complete'&&job.parent_id);
  $('compare-toggle').textContent=compare?'Una sola versión':'Comparar original';
  $('compare-toggle').setAttribute('aria-pressed',String(compare));
  $('baseline-wrap').hidden=!compare;$('model-label').hidden=!compare;$('model-label').textContent=versionLabel(job);$('baseline-label').textContent=versionLabel(rootJob(job));
  if(ready){modelSource($('model'),display,state.clay);if(compare)modelSource($('baseline'),rootJob(job),state.clay);const metrics=display.result.metrics;$('geometry-info').textContent=state.full?`${number(metrics.faces)} caras · geometría completa`:`${number(metrics.faces)} caras · vista de ${number(metrics.preview_faces)} caras`;$('mesh-state').textContent=metrics.watertight?'Malla cerrada':'Malla abierta';}
  else{$('geometry-info').textContent='Gira con el ratón y acerca con la rueda.';$('mesh-state').textContent='';$('model').removeAttribute('src')}
  $('refinement-section').hidden=job?.status!=='complete';const draftSource=['triposr','multiview'].includes(generationJob(job)?.params.generator);const transfer=$('transfer-materials');if(draftSource&&!transfer.disabled)state.transferPreference=transfer.checked;if(!draftSource&&transfer.disabled)transfer.checked=state.transferPreference??true;transfer.disabled=draftSource;if(draftSource)transfer.checked=false;$('draft-refine-note').hidden=!draftSource;$('upscale-controls').hidden=!(job?.status==='complete'&&job.kind==='generate'&&job.params.resolution===512&&!['triposr','multiview'].includes(job.params.generator));$('export-section').hidden=job?.status!=='complete';
  $('preparation-section').hidden=job?.status!=='complete';
  $('draft-refine-note').textContent=generationJob(job)?.params.generator==='multiview'?'Esta reconstrucción contiene geometría sin materiales. El refinado se guarda como otra versión.':'El refinador creará un aspecto nuevo para este borrador. La versión Para juegos permite hornear sus colores.';
  const report=job?.status==='complete'?job.result.processing:null;$('processing-summary').hidden=!report;$('processing-report').hidden=!report;if(report)$('processing-report').href=job.result.urls.processing_report;
  if(report){$('processing-summary').textContent=job.kind==='repair'?`${report.closure_verified?'Cierre comprobado':'Revisar el cierre'} · ${number(report.after.components)} piezas · ${number(report.after.boundary_edges)} bordes abiertos`:`${number(report.result_faces)} caras · ${(report.glb_bytes/1000000).toFixed(1)} MB · texturas ${number(report.texture_size)} px${report.budget_met?'':' · no alcanza el límite solicitado'}`;$('processing-summary').dataset.issue=String(job.kind==='repair'&&!report.closure_verified||job.kind==='optimize'&&!report.budget_met)}
  renderSavedViews(job);renderVersions(job);updateExport();
}
function updateElapsed(){const job=currentJob();if(!job||!activeStates.has(job.status))return;const seconds=Math.max(0,Math.floor(Date.now()/1000-job.created));const minutes=Math.floor(seconds/60);$('elapsed').textContent=minutes?`${minutes} min ${String(seconds%60).padStart(2,'0')} s`:`${seconds} s`}
function renderVersions(job){const list=$('versions');list.replaceChildren();const versions=job?state.jobs.filter(item=>item.image_id===job.image_id).sort((a,b)=>a.created-b.created):[];$('versions-empty').hidden=versions.length>0;versions.forEach((item,index)=>{const button=document.createElement('button');button.className='version'+(item.id===state.selected?' active':'');button.setAttribute('aria-pressed',String(item.id===state.selected));const label=document.createElement('span');label.textContent=item.kind==='generate'?(versions.filter(x=>x.kind==='generate').length>1?`Original · ${index+1}`:'Original'):`${kindNames[item.kind]||'Versión'} · ${index+1}`;const detail=document.createElement('small');detail.textContent=item.status==='complete'?`${item.kind==='repair'?'Impresión':item.kind==='optimize'?`${number(item.result.metrics.faces)} caras`:['generate','upscale'].includes(item.kind)?item.params.generator==='triposr'?`Borrador · ${item.params.draft_resolution}`:item.params.resolution: `${item.params.backend==='ultra'?'UltraShape':'DetailGen'} · ${number(item.params.tokens)}`} · ${statusName(item)}`:statusName(item);button.append(label,detail);button.addEventListener('click',()=>selectJob(item.id));list.append(button)})}
function updateExport(){const job=currentJob();if(job?.status!=='complete')return;const format=$('export-format').value;const size=$('export-size').value;$('full-export-row').hidden=format!=='glb';$('download-model').href=`/api/jobs/${job.id}/export?format=${encodeURIComponent(format)}&size_mm=${encodeURIComponent(size)}&full=${$('full-export').checked}`}
function addRecent(job){const button=document.createElement('button');button.className='recent-item';const img=document.createElement('img');img.src=job.reference_url;img.alt='Referencia';const copy=document.createElement('span');const title=document.createElement('strong');title.textContent=job.title;const detail=document.createElement('small');detail.textContent=statusName(job);copy.append(title,detail);button.append(img,copy);button.addEventListener('click',()=>selectJob(job.id));return button}
function renderRecent(){const list=$('recent-jobs');list.replaceChildren();state.jobs.slice(0,4).forEach(job=>list.append(addRecent(job)));if(!state.jobs.length){const p=document.createElement('p');p.className='small muted';p.textContent='Tus últimas piezas aparecerán aquí.';list.append(p)}}
function renderLibrary(){const search=$('search-models').value.toLocaleLowerCase('es');const filter=$('filter-status').value;const jobs=state.jobs.filter(job=>job.title.toLocaleLowerCase('es').includes(search)&&(filter==='all'||(filter==='active'?activeStates.has(job.status):filter==='error'?['error','interrupted'].includes(job.status):job.status===filter)));const list=$('library-grid');list.replaceChildren();jobs.slice(0,state.libraryCount).forEach(job=>{const button=document.createElement('button');button.className='library-card';const thumbnail=document.createElement('div');thumbnail.className='library-thumb';const image=document.createElement('img');image.src=job.reference_url;image.alt=`Imagen de referencia de ${job.title}`;if(job.status==='complete'){const render=new Image();render.onload=()=>{image.src=render.src;image.alt=`Vista del modelo ${job.title}`};render.src=`/api/jobs/${job.id}/thumbnail`;}const badge=document.createElement('span');badge.className='badge';badge.textContent=statusName(job);thumbnail.append(image,badge);const title=document.createElement('h2');title.textContent=job.title;const details=document.createElement('p');const kind=document.createElement('span');kind.textContent=job.kind==='generate'?job.params.generator==='triposr'?`Borrador · ${job.params.draft_resolution}`:`Original · ${job.params.resolution}`:kindNames[job.kind]||'Versión';const date=document.createElement('span');date.textContent=new Intl.DateTimeFormat('es',{day:'numeric',month:'short'}).format(new Date(job.created*1000));details.append(kind,date);button.append(thumbnail,title,details);button.addEventListener('click',()=>selectJob(job.id));list.append(button)});$('library-empty').hidden=jobs.length>0;$('load-more').hidden=jobs.length<=state.libraryCount}
async function refresh(){try{const data=await api('/api/jobs');state.jobs=data.jobs;if(!state.initialized){if(!jobById(state.selected))state.selected=state.jobs[0]?.id??null;state.initialized=true}renderRecent();renderSelected();if(state.view==='library')renderLibrary()}catch(error){notice(error.message,true)}}
async function refreshHardware(){try{state.status=await api('/api/models/status');const selected=$('draft-gpu').value;const options=(state.status.devices||[]).map(device=>{const option=document.createElement('option');option.value=String(device.index);option.textContent=`GPU ${device.index} · ${device.name.replace('NVIDIA GeForce ','')}`;return option});if(options.length){$('draft-gpu').replaceChildren(...options);if(options.some(option=>option.value===selected))$('draft-gpu').value=selected;}const chosen=$('multiview-gpu').value;const multiOptions=options.map(option=>option.cloneNode(true));if(multiOptions.length){$('multiview-gpu').replaceChildren(...multiOptions);if(multiOptions.some(option=>option.value===chosen))$('multiview-gpu').value=chosen;}updateGenerator();$('hardware-label').textContent=`${state.status.devices.length} gráficas`;$('engine-settings').classList.toggle('ready',state.status.models.generator.ready)}catch{ $('hardware-label').textContent='Motor no disponible';$('engine-settings').classList.remove('ready')}}
async function generate(event){event.preventDefault();if($('generator').value==='multiview'){await generateMultiview();return;}if(!state.image)return;$('generate').disabled=true;try{const job=await api('/api/jobs',json('POST',{image_id:state.image.id,title:$('model-title').value,resolution:$('generator').value==='triposr'?512:Number(document.querySelector('input[name=resolution]:checked').value),generator:$('generator').value,draft_resolution:Number($('draft-resolution').value),draft_gpu:Number($('draft-gpu').value),where:$('generator').value==='trellis'&&!$('where-field').hidden?$('where').value:'here',source_job_id:currentJob()?.status==='complete'&&currentJob()?.image_id===state.image.id?currentJob().id:null,seed:Number($('seed').value),remove_background:$('remove-background').checked}));state.selected=job.id;state.compare=false;await refresh();$('model-field').scrollIntoView({block:'center',behavior:'instant'});notice('Generación añadida a la cola.')}catch(error){notice(error.message,true)}finally{$('generate').disabled=!state.image}}
async function refine(){const job=currentJob();if(job?.status!=='complete')return;const button=$('refine-model');button.disabled=true;try{const created=await api(`/api/jobs/${job.id}/refine`,json('POST',{backend:$('refine-backend').value,tokens:Number($('refine-quality').value),alignment_degrees:Number($('refine-alignment').value),steps:Number($('refine-steps').value),transfer_materials:$('transfer-materials').checked,seed:job.params.seed??42}));state.selected=created.id;state.compare=false;await refresh();notice('La nueva versión está en cola. El original se conserva.')}catch(error){notice(error.message,true)}finally{button.disabled=false}}
async function retry(){const job=currentJob();if(!job)return;if(job.params.generator==='multiview'){try{const created=await api('/api/multiview',json('POST',{image_ids:job.params.image_ids,title:job.title,seed:job.params.seed,gpu:job.params.gpu}));state.selected=created.id;await refresh()}catch(error){notice(error.message,true)}return;}try{const created=job.kind==='refine'?await api(`/api/jobs/${job.parent_id}/refine`,json('POST',job.params)):['upscale','repair','optimize'].includes(job.kind)?await api(`/api/jobs/${job.parent_id}/${job.kind}`,json('POST',{...(job.kind==='repair'?{method:'surface'}:{}),...job.params})):await api('/api/jobs',json('POST',{...job.params,image_id:job.image_id,title:job.title}));state.selected=created.id;await refresh()}catch(error){notice(error.message,true)}}
async function showSettings(){try{const settings=await api('/api/settings');$('model-folder').value=settings.model_dir;$('draft-python').value=settings.draft_python||'';$('multiview-python').value=settings.multiview_python||'';await refreshHardware();const list=$('device-list');list.replaceChildren();for(const device of state.status?.devices||[]){const row=document.createElement('p');const name=document.createElement('span');name.textContent=`GPU ${device.index} · ${device.name.replace('NVIDIA GeForce ','')}`;const memory=document.createElement('span');memory.textContent=`${(device.total_mib/1024).toFixed(0)} GB`;row.append(name,memory);list.append(row)}$('weights-status').textContent=`Generador: ${settings.models.generator.ready?'disponible':'faltan pesos'}. DetailGen: ${settings.models.refiner.ready?'disponible':'faltan pesos'}. UltraShape: ${settings.models.ultra?.ready?'disponible':'faltan pesos'}. Borrador: ${settings.models.draft?.ready?'pesos disponibles':'faltan pesos'}. Multivista: ${settings.models.multiview?.ready?'pesos disponibles':'faltan pesos'}.`;$('settings-dialog').showModal()}catch(error){notice(error.message,true)}}
for(const viewer of [$('model'),$('baseline')]){viewer.addEventListener('camera-change',event=>{if(orbitSync||!state.compare||event.detail.source!=='user-interaction')return;orbitSync=true;const other=viewer===$('model')?$('baseline'):$('model');const orbit=viewer.getCameraOrbit();other.cameraOrbit=`${orbit.theta}rad ${orbit.phi}rad ${orbit.radius}m`;other.cameraTarget=viewer.cameraTarget;other.jumpCameraToGoal();orbitSync=false})}
$('model').addEventListener('load',async()=>{const identity=$('model').dataset.jobId;const source=$('model').getAttribute('src');if(!identity||state.clay)return;try{const blob=await $('model').toBlob({mimeType:'image/webp',quality:.85,idealAspect:true});if($('model').dataset.jobId!==identity||$('model').getAttribute('src')!==source)return;await fetch(`/api/jobs/${identity}/thumbnail`,{method:'POST',body:blob})}catch{ /* A thumbnail is a cache; the model remains available. */ }});
$('model').addEventListener('error',()=>notice('No se ha podido cargar la vista 3D. Puedes descargar el modelo terminado.',true));
$('nav-create').addEventListener('click',()=>showView('create'));$('nav-library').addEventListener('click',()=>showView('library'));$('all-models').addEventListener('click',()=>showView('library'));for(const id of ['library-new','empty-new'])$(id).addEventListener('click',startNew);
$('generation-form').addEventListener('submit',generate);$('image-file').addEventListener('change',event=>importFile(event.target.files[0]));
for(const event of ['dragenter','dragover'])$('upload-zone').addEventListener(event,e=>{e.preventDefault();$('upload-zone').classList.add('drag')});for(const event of ['dragleave','drop'])$('upload-zone').addEventListener(event,e=>{e.preventDefault();$('upload-zone').classList.remove('drag')});$('upload-zone').addEventListener('drop',event=>importFile(event.dataTransfer.files[0]));
$('full-toggle').addEventListener('click',()=>{state.full=!state.full;if(state.full)state.clay=true;renderSelected()});
$('material-toggle').addEventListener('click',()=>{state.clay=!state.clay;renderSelected()});$('compare-toggle').addEventListener('click',()=>{state.compare=!state.compare;if(state.compare)state.clay=true;renderSelected()});$('reset-camera').addEventListener('click',()=>{for(const viewer of [$('model'),$('baseline')]){viewer.cameraOrbit='-90deg 75deg 2.3m';viewer.cameraTarget='0m 0m 0m';viewer.jumpCameraToGoal()}});
$('cancel-job').addEventListener('click',async()=>{if(!state.selected)return;try{await api(`/api/jobs/${state.selected}/cancel`,{method:'POST'});await refresh()}catch(error){notice(error.message,true)}});$('refine-model').addEventListener('click',refine);$('retry-job').addEventListener('click',retry);
for(const id of ['export-format','export-size','full-export'])$(id).addEventListener('change',updateExport);$('download-model').addEventListener('click',event=>{if(!Number.isFinite(Number($('export-size').value))||Number($('export-size').value)<=0){event.preventDefault();notice('Indica un tamaño positivo en milímetros.',true)}});
for(const id of ['search-models','filter-status'])$(id).addEventListener('input',()=>{state.libraryCount=40;renderLibrary()});$('load-more').addEventListener('click',()=>{state.libraryCount+=40;renderLibrary()});$('engine-settings').addEventListener('click',showSettings);$('settings-form').addEventListener('submit',async event=>{event.preventDefault();try{await api('/api/settings',json('PATCH',{model_dir:$('model-folder').value,draft_python:$('draft-python').value||null,multiview_python:$('multiview-python').value||null}));$('settings-dialog').close();await refreshHardware();notice('Carpeta de modelos guardada.')}catch(error){notice(error.message,true)}});
window.hoardCopilot={context:async()=>({origin:{app_id:'daedalus',app_name:'Daedalus’s Hoard'},view:state.view,active_objects:currentJob()?[{type:'3d_generation',id:state.selected,title:currentJob().title,status:currentJob().status}]:[],draft:{image_ids:state.multiviewImages.map(image=>image.id),multiview_gpu:Number($('multiview-gpu').value),title:$('model-title').value,image_id:state.image?.id,generator:$('generator').value,draft_resolution:Number($('draft-resolution').value),draft_gpu:Number($('draft-gpu').value),resolution:$('generator').value==='triposr'?512:Number(document.querySelector('input[name=resolution]:checked').value)},notes:'Las versiones refinadas no sustituyen el original. El tamaño de exportación es explícito.'}),onTurnEnd:refresh};

$('refine-backend').addEventListener('change',()=>{const ultra=$('refine-backend').value==='ultra';const maximum=$('refine-quality').querySelector('[value="32768"]');maximum.disabled=!ultra;if(!ultra&&$('refine-quality').value==='32768')$('refine-quality').value='8192'});

$('upscale-model').addEventListener('click',async()=>{const job=currentJob();if(!job)return;const button=$('upscale-model');button.disabled=true;try{const created=await api(`/api/jobs/${job.id}/upscale`,json('POST',{seed:job.params.seed??42}));state.selected=created.id;state.compare=false;await refresh();notice('Ampliación añadida a la cola. El original se conserva.')}catch(error){notice(error.message,true)}finally{button.disabled=false}});

function updatePreparation(){const repair=document.querySelector('input[name=prepare-kind]:checked').value==='repair';$('repair-options').hidden=!repair;$('volume-options').hidden=$('repair-method').value!=='volume';$('game-options').hidden=repair;$('prepare-model').textContent=repair?'Crear versión reparada':'Crear versión para juegos'}
for(const radio of document.querySelectorAll('input[name=prepare-kind]'))radio.addEventListener('change',updatePreparation);
$('prepare-model').addEventListener('click',async()=>{const job=currentJob();if(job?.status!=='complete')return;const kind=document.querySelector('input[name=prepare-kind]:checked').value;const button=$('prepare-model');button.disabled=true;try{const body=kind==='repair'?{method:$('repair-method').value,voxel_resolution:Number($('voxel-resolution').value),detail_faces:Number($('repair-detail').value)||null,remove_small_components:$('remove-small-components').checked}:{target_faces:Number($('game-faces').value),texture_size:Number($('game-texture').value)};const created=await api(`/api/jobs/${job.id}/${kind}`,json('POST',body));state.selected=created.id;state.compare=false;$('export-format').value=kind==='repair'?'stl':'glb';await refresh();notice('Nueva pasada en cola. La versión de partida se conserva.')}catch(error){notice(error.message,true)}finally{button.disabled=false}});

$('repair-method').addEventListener('change',updatePreparation);

updatePreparation();
await Promise.all([refresh(),refreshHardware()]);setInterval(refresh,2500);setInterval(refreshHardware,30000);setInterval(updateElapsed,1000);

function updateGenerator(){
  const draft=$('generator').value==='triposr';
  const multiview=$('generator').value==='multiview';
  $('draft-options').hidden=!draft;
  $('multiview-options').hidden=!multiview;
  $('trellis-resolution').hidden=draft||multiview;
  $('trellis-resolution').disabled=draft||multiview;
  for(const id of ['upload-zone','image-file','image-info'])$(id).hidden=multiview;
  $('remove-background').closest('label').hidden=multiview;
  $('where-field').hidden=draft||multiview||!state.status?.workshop;
  const away=!$('where-field').hidden&&$('where').value==='workshop';
  document.querySelector('.intro').textContent=multiview?'Reconstruye una pieza a partir de varias vistas.':'Parte de una imagen de referencia.';
  document.querySelector('#empty-viewer p').textContent=multiview?'Añade las vistas del objeto y pulsa «Generar modelo».':'Elige una imagen y pulsa «Generar modelo».';
  const ready=state.status?.models?.draft?.ready&&state.status?.draft_runtime_configured;
  const multiReady=state.status?.models?.multiview?.ready&&state.status?.multiview_runtime_configured;
  $('generation-hint').textContent=multiview?(multiReady?'Se reservará solo la gráfica elegida. Las vistas se procesan juntas en este equipo.':'Faltan pesos o el entorno multivista. Configúralos en Motores locales.'):draft?(ready?'El borrador reservará solo la gráfica elegida. Su forma y colores pueden diferir de TRELLIS.':'Faltan pesos o el entorno del borrador. Configúralos en Motores locales.'):away?'Lo hace una Spark y no usa las gráficas de este equipo. El resultado llega aquí como los demás.':'El trabajo usará las cuatro gráficas. Puedes seguir utilizando la aplicación.';
  $('generate').disabled=multiview?(state.multiviewLoading||state.multiviewImages.length<2):!state.image;
}
$('generator').addEventListener('change',updateGenerator);$('where').addEventListener('change',updateGenerator);

function renderMultiviewInputs(){
  const list=$('multiview-inputs');list.replaceChildren();
  state.multiviewImages.forEach((image,index)=>{
    const row=document.createElement('div');row.className='reference-view';
    const preview=document.createElement('img');preview.src=`/api/images/${image.id}/file`;preview.alt=`Vista ${index+1}: ${image.name}`;
    const content=document.createElement('div');const name=document.createElement('span');name.textContent=`${index===0?'Primera vista: ':''}${image.name}`;
    const actions=document.createElement('div');actions.className='reference-actions';
    if(index){const first=document.createElement('button');first.type='button';first.className='text-button';first.textContent='Poner primera';first.setAttribute('aria-label',`Usar ${image.name} como primera vista`);first.addEventListener('click',()=>{state.multiviewImages.splice(index,1);state.multiviewImages.unshift(image);renderMultiviewInputs()});actions.append(first)}
    const remove=document.createElement('button');remove.type='button';remove.className='text-button';remove.textContent='Quitar';remove.setAttribute('aria-label',`Quitar vista ${index+1}: ${image.name}`);remove.addEventListener('click',()=>{state.multiviewImages.splice(index,1);renderMultiviewInputs();updateGenerator()});actions.append(remove);
    content.append(name,actions);row.append(preview,content);list.append(row);
  });
  const count=state.multiviewImages.length;
  $('multiview-count').textContent=count?`${count} ${count===1?'vista añadida; falta al menos otra':'vistas añadidas'}.`:'Todavía no has añadido vistas.';
}

async function importMultiviewFiles(files){
  if(!files.length||state.multiviewLoading)return;
  state.multiviewLoading=true;updateGenerator();
  try{
    for(const file of files){
      const form=new FormData();form.append('file',file);
      state.multiviewImages.push(await api('/api/images',{method:'POST',body:form}));
      renderMultiviewInputs();
    }
    if(!$('model-title').value)$('model-title').value=files[0].name.replace(/\.[^.]+$/,'');
  }catch(error){notice(error.message,true)}
  finally{state.multiviewLoading=false;$('multiview-files').value='';updateGenerator()}
}
$('multiview-files').addEventListener('change',event=>importMultiviewFiles(Array.from(event.target.files)));

async function generateMultiview(){
  if(state.multiviewImages.length<2||state.multiviewLoading)return;
  $('generate').disabled=true;
  try{
    const job=await api('/api/multiview',json('POST',{image_ids:state.multiviewImages.map(image=>image.id),title:$('model-title').value,seed:Number($('seed').value),gpu:Number($('multiview-gpu').value)}));
    state.selected=job.id;state.compare=false;await refresh();
    $('model-field').scrollIntoView({block:'center',behavior:'instant'});notice('Reconstrucción multivista añadida a la cola.');
  }catch(error){notice(error.message,true)}
  finally{updateGenerator()}
}

function renderSavedViews(job){
  const original=generationJob(job);
  const multiview=original?.params.generator==='multiview';
  $('saved-views').hidden=!multiview;
  const list=$('saved-view-list');list.replaceChildren();
  if(!multiview)return;
  for(const [index,url] of (original.reference_urls||[]).entries()){
    const link=document.createElement('a');link.href=url;link.target='_blank';link.rel='noopener';link.className='saved-reference';
    const image=document.createElement('img');image.src=url;image.alt=`Vista utilizada ${index+1}`;
    const label=document.createElement('span');label.textContent=index===0?'Primera vista':`Vista ${index+1}`;link.append(image,label);list.append(link);
  }
  const report=original.result?.urls?.multiview;
  $('multiview-report').hidden=!report;
  if(report)$('multiview-report').href=report;
}
