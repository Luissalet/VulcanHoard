"""One studio, independently activated native engines and shared project links."""
from __future__ import annotations

import asyncio
import json
import math
import os
from contextlib import AsyncExitStack, asynccontextmanager
from pathlib import Path

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, StrictBool

from ..hoard_link.atomic import write_json_atomic
from ..hoard_link.copilot import install_copilot
from ..hoard_link.guard import install_guard
from ..hoard_link import fam_gestures, fam_materials, fam_open, family
from ..hoard_link.fam_proposals import COMMON_TOOLS
from ..hoard_link.tokens import check_bearer, read_or_create_token
from ..mesh_index import mesh_index_status
from . import family_materials, family_tools
from .pieces_link import PiecesLink
from .native_response import NativeResponse
from .projects import Projects, TOOLS as PROJECT_TOOLS
from .specs import SPECS
from .catalog import LINK_HEALTH, native_catalog, tool_catalog
from .cancellation import join_tasks

ROOT = Path(__file__).resolve().parent
MANIFEST = ROOT.parents[1] / 'faustus-plugin.json'


class Toggle(BaseModel):
    enabled: StrictBool
    automatic: StrictBool | None = None


class Module:
    def __init__(self, spec, data_dir, factory):
        self.spec, self.data_dir, self.factory = spec, Path(data_dir), factory
        self.app = self.stack = None
        self.context_exited = False
        self.lock = asyncio.Lock()
        self.configuration_lock = asyncio.Lock()
        self.requests = {}
        self.transitions = set()
        self.desired = self.automatic = self.stopping = False
        self.error = ''

    def status(self):
        return {**self.spec, 'enabled': self.app is not None and not self.stopping,
                'phase': 'stopping' if self.stopping else 'on' if self.app is not None else 'off', 'automatic': self.automatic,
                'data_dir': str(self.data_dir), 'error': self.error}

    async def set_enabled(self, enabled):
        # An HTTP disconnect cannot abandon a factory still executing in a
        # thread. Keep its entire transition owned and join it before returning.
        transition = asyncio.create_task(self._set_enabled(enabled))
        self.transitions.add(transition)
        cancelled = False
        try:
            while True:
                try:
                    result = await asyncio.shield(transition)
                    break
                except asyncio.CancelledError:
                    cancelled = True
                    if transition.done():
                        result = transition.result()
                        break
            if cancelled:
                raise asyncio.CancelledError
            return result
        finally:
            self.transitions.discard(transition)

    async def _set_enabled(self, enabled):
        async with self.lock:
            if enabled and self.stopping:
                raise RuntimeError('Retry module shutdown before enabling it again.')
            if enabled == (self.app is not None):
                return self.status()
            self.error = ''
            if enabled:
                stack = AsyncExitStack()
                try:
                    app = await asyncio.to_thread(self.factory, self.spec['id'], self.data_dir, self.automatic)
                    await stack.enter_async_context(app.router.lifespan_context(app))
                except Exception as exc:
                    await stack.aclose()
                    self.error = f'{type(exc).__name__}: {exc}'
                    raise
                self.app, self.stack = app, stack
                self.context_exited = False
            else:
                self.stopping = True
                try:
                    pending = list(self.requests)
                    await join_tasks([task for task in pending if self.requests.get(task)], cancel=True)
                    if pending:
                        await join_tasks(pending)
                    if self.context_exited:
                        retry = getattr(self.app.state, 'retry_shutdown', None)
                        if retry is None:
                            raise RuntimeError('Native cleanup failed and has no retry callback; resources remain owned.')
                        await retry()
                    else:
                        self.context_exited = True
                        await self.stack.aclose()
                    self.app = self.stack = None
                except BaseException as exc:
                    self.error = f'{type(exc).__name__}: {exc}'
                    raise
                else:
                    self.stopping = False
                    self.automatic = False
            return self.status()

    async def request(self, method, path, **kwargs):
        task = asyncio.current_task()
        async with self.lock:
            if self.app is None or self.stopping:
                raise HTTPException(409, detail={'error': 'module_disabled', 'module': self.spec['id']})
            native = self.app
            self.requests[task] = False
        try:
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=native), base_url='http://127.0.0.1') as client:
                return await client.request(method, path, **kwargs)
        finally:
            self.requests.pop(task, None)


def non_finite_argument(value, path='arguments'):
    """Path of the first NaN/Infinity number inside a tool call's arguments, or None. JSON from Python clients can carry them
    but the tools' REST routes cannot, so the call is refused up front instead of failing with a 500."""
    if isinstance(value, float) and not math.isfinite(value):
        return path
    if isinstance(value, dict):
        children = ((f'{path}.{key}', item) for key, item in value.items())
    elif isinstance(value, list):
        children = ((f'{path}[{index}]', item) for index, item in enumerate(value))
    else:
        return None
    for child_path, item in children:
        found = non_finite_argument(item, child_path)
        if found:
            return found
    return None


def create_app(data_dir=None, port=None, factory=None, catalog=None):
    data_dir = Path(data_dir or os.environ.get('VULCAN_DATA_DIR') or ROOT.parents[1] / 'data')
    port = port or int(os.environ.get('VULCAN_PORT', '5186'))
    token = read_or_create_token(data_dir / 'mcp-token')
    family.configure('vulcan', str(data_dir), token_file=str(data_dir / 'mcp-token'))
    settings_path = data_dir / 'studio-modules.json'
    saved = json.loads(settings_path.read_text(encoding='utf-8')) if settings_path.exists() else {}
    paths = saved.get('data_paths', {})
    if factory is None:
        from .native import create_native
        factory = lambda key, path, automatic: create_native(key, path, port=port, automatic=automatic, library=Path(paths.get('library', data_dir)),
                                                             chat=lambda *args, **kwargs: link.chat(*args, **kwargs))

    def joined(key, path, automatic):
        native = factory(key, path, automatic)
        link.attach(key, native)
        return native

    modules = {spec['id']: Module(spec, paths.get(spec['id'], data_dir if spec['id'] == 'library' else data_dir / 'native' / spec['id'] / 'data'), joined) for spec in SPECS}
    for key, module in modules.items():
        module.desired = key in saved.get('enabled', [])
        module.automatic = bool(module.spec.get('automation')) and key in saved.get('automatic', [])
    projects = Projects(data_dir)
    if catalog is None:
        catalog = native_catalog()
    by_name = {tool['name']: tool for tool in catalog}
    if len(by_name) != len(catalog):
        raise ValueError('Duplicate studio tool name')
    link = PiecesLink(modules, lambda key: wake(key), port, token, set(by_name))

    def persist():
        write_json_atomic(settings_path, {'schema': 1, 'enabled': [key for key, module in modules.items() if module.desired],
            'automatic': [key for key, module in modules.items() if module.automatic], 'data_paths': paths})

    @asynccontextmanager
    async def lifespan(app):
        link.app, link.loop = app, asyncio.get_running_loop()
        try:
            for module in modules.values():
                if module.desired:
                    try:
                        await module.set_enabled(True)
                    except Exception:
                        module.desired = False
                        persist()
            yield
        finally:
            for module in reversed(list(modules.values())):
                await module.set_enabled(False)
            await asyncio.to_thread(link.close)

    app = FastAPI(title="Vulcan's Hoard", lifespan=lifespan)
    from ..compat_mcp import install
    install(app)
    app.state.modules, app.state.projects, app.state.token, app.state.data_dir = modules, projects, token, data_dir
    install_guard(app, port_getter=lambda: port, allowed_env='VULCAN_ALLOWED_HOSTS')
    fam_open.install_fastapi(app)
    install_copilot(app, 'vulcan', data_dir, app_name="Vulcan's Hoard", inject=False)
    family_materials.install(app, data_dir, lambda key: modules[key].data_dir, projects)
    fam_gestures.install_fastapi(app, root=ROOT / 'web')

    def module_for(key):
        if key not in modules:
            raise HTTPException(404, 'Unknown studio module')
        return modules[key]

    # What another app of the family asks for (the tools of x-family.materials, and the two that measure a file) turns its
    # module on for as long as the studio runs; the person's own choice of modules does not change.
    declared = fam_materials.read_declaration(json.loads(MANIFEST.read_text(encoding='utf-8'))) if MANIFEST.is_file() else {}
    shared_tools = {name for entry in (*declared.get('accepts', []), *declared.get('delivers', []))
                    for name in (entry['tool'], (entry.get('wait') or {}).get('tool')) if name} | {'product_check', 'asset_inspect'}

    async def wake(key):
        module = module_for(key)
        async with module.configuration_lock:
            if module.app is None and not module.stopping:
                await module.set_enabled(True)
                if module.spec.get('on_demand'):                # it stays on: what it started has to be followed
                    module.desired = True
                    persist()

    @app.get('/api/health')
    async def health():
        return {'service': 'vulcan-hoard', 'name': "Vulcan's Hoard", 'version': '1.0.0', 'status': 'healthy',
                'dataDirConfigured': True, 'mesh_index': mesh_index_status(),
                'modules': [module.status() for module in modules.values()]}

    @app.get('/api/modules')
    async def module_list():
        return {'name': "Vulcan's Hoard", 'modules': [module.status() for module in modules.values()]}

    @app.put('/api/modules/{key}')
    async def toggle(key: str, body: Toggle):
        module = module_for(key)
        async with module.configuration_lock:
            restart = body.automatic is not None and body.automatic != module.automatic
            if body.automatic is not None:
                if body.automatic and not module.spec.get('automation'):
                    raise HTTPException(400, 'This module has no automatic background operation')
                module.automatic = body.automatic
            module.desired = body.enabled
            persist()
            try:
                if restart:
                    await module.set_enabled(False)
                result = await module.set_enabled(body.enabled)
            except Exception as exc:
                module.desired = False
                persist()
                raise HTTPException(503, f'No se pudo cambiar el módulo: {exc}') from exc
            persist()
            return result

    @app.post('/api/modules/stop-all')
    async def stop_all():
        for key in modules:
            await toggle(key, Toggle(enabled=False))
        return await module_list()

    @app.get('/api/agent/tools')
    async def tools():
        return {'service': 'vulcan-hoard', 'tools': tool_catalog(catalog),
                'instructions': 'All engines initially OFF. Listing tools never imports engines. Enable only a requested module. Keep native formats, object IDs and source revisions.'}

    async def project_call(name, args):
        try:
            from .objects import list_objects, object_url, index_artifact
            if name == 'vulcan_studio_objects':
                return await list_objects(module_for(args['module']), port)
            if name == 'vulcan_studio_index_artifact':
                return await index_artifact(projects, modules, args['id'], args['artifact_index'], port)
            if name == 'vulcan_studio_projects':
                return projects.get(args['id']) if args.get('id') else {'projects': projects.list()}
            if name == 'vulcan_studio_create':
                return projects.create(args['title'])
            module_for(args['module'])
            if name == 'vulcan_studio_link':
                return projects.link(args['id'], args['module'], args['native_id'], args.get('revision'), args.get('title'), object_url(args['module'],args['native_id']))
            return await asyncio.to_thread(projects.artifact, args['id'], args['module'], args['native_id'], args['path'], args.get('revision'))
        except KeyError as exc:
            raise HTTPException(404, str(exc)) from exc
        except (ValueError, OSError) as exc:
            raise HTTPException(400, str(exc)) from exc

    @app.get('/api/studio/projects')
    async def list_projects():
        return {'projects': projects.list()}

    @app.post('/api/studio/projects')
    async def create_project(body: dict):
        return await project_call('vulcan_studio_create', body)

    @app.get('/api/studio/objects/{key}')
    async def objects(key: str):
        return await project_call('vulcan_studio_objects', {'module':key})

    @app.post('/api/studio/projects/{identity}/links')
    async def link_object(identity: str, body: dict):
        return await project_call('vulcan_studio_link', {**body,'id':identity})

    @app.post('/api/studio/projects/{identity}/artifacts')
    async def retain_artifact(identity: str, body: dict):
        return await project_call('vulcan_studio_artifact', {**body,'id':identity})

    @app.post('/api/studio/projects/{identity}/index-artifact')
    async def index_artifact(identity: str, body: dict):
        return await project_call('vulcan_studio_index_artifact', {**body,'id':identity})

    @app.get('/api/studio/projects/{identity}/artifacts/{index}/file')
    async def artifact_file(identity: str, index: int):
        try:
            if index < 0:
                raise IndexError
            row = projects.get(identity)['artifacts'][index]
            path = Path(row['path'])
            if not path.is_file():
                raise FileNotFoundError
        except (KeyError, IndexError, FileNotFoundError):
            raise HTTPException(404, 'El archivo de esta referencia ya no está disponible en su ubicación registrada.')
        from .retained_file import RetainedResponse
        return RetainedResponse(row)

    @app.post('/api/agent/call')
    async def call(request: Request):
        if not check_bearer(request.headers.get('authorization', ''), token):
            raise HTTPException(401, 'Invalid token')
        payload = await request.json()
        name, args = payload.get('name') or payload.get('tool'), payload.get('arguments') or {}
        bad = non_finite_argument(args)
        if bad:
            raise HTTPException(400, f'{bad}: Input should be a finite number (NaN and Infinity are not valid values).')
        if name == LINK_HEALTH:
            if payload.get('arguments') not in (None, {}):
                raise HTTPException(400, 'Link health takes no arguments.')
            return {'ok': True, 'app': 'vulcan', 'status': 'ready'}
        if name == 'vulcan_modules':
            return await module_list()
        if name == 'vulcan_set_module':
            return await toggle(args.get('module'), Toggle(enabled=args.get('enabled'), automatic=args.get('automatic')))
        if name in {tool['name'] for tool in PROJECT_TOOLS}:
            return await project_call(name, args)
        if name in family_tools.NAMES:
            await wake(family_tools.NAMES[name])
            return await family_tools.run(name, modules, args, port)
        spec = by_name.get(name)
        extra = {key: payload[key] for key in ('mode', 'proposal', 'reason', 'agent', 'session') if payload.get(key)}
        if spec is None and name in COMMON_TOOLS:               # proposal_open, proposal_add...: the library keeps them
            spec = {'module': 'library', 'name': name}
            await wake('library')
        if spec is None:
            raise HTTPException(404, 'Unknown studio tool')
        module = modules[spec['module']]
        apart = str(args.get('_mode') or extra.get('mode') or request.headers.get('x-hoard-mode') or '').lower() == 'propose'
        if apart and name == 'heron_piece_set':                 # its own way of leaving a change apart
            args = {**{key: value for key, value in args.items() if key != '_mode'}, 'propose': True}
        elif apart and spec['module'] != 'library' and not (spec.get('annotations') or {}).get('readOnlyHint'):
            raise HTTPException(409, {'error': f"{module.spec['name']} does not keep proposals yet, so {name} was not run.", 'code': 'proposals_unsupported'})
        if name in shared_tools or name.startswith(('product_', 'heron_piece_')) or module.spec.get('on_demand'):     # asked for from outside with their table closed
            await wake(spec['module'])
        from .dispatch import dispatch
        return await dispatch(module, spec, args, port=port, headers=request.headers, extra=extra if spec['module'] == 'library' else None)

    @app.api_route('/api/family/proposals', methods=['GET', 'POST'])
    @app.api_route('/api/family/proposals/{rest:path}', methods=['GET', 'POST'])
    @app.get('/api/family/proposals.js')
    @app.api_route('/heron/api/family/proposals', methods=['GET', 'POST'])
    @app.api_route('/heron/api/family/proposals/{rest:path}', methods=['GET', 'POST'])
    async def proposals(request: Request, rest: str = ''):
        """The library keeps the proposals; the Hub asks for them at the studio's own address and the pieces at theirs."""
        await wake('library')
        from .objects import headers
        module = modules['library']
        response = await module.request(request.method, request.url.path.removeprefix('/heron'), params=dict(request.query_params), content=await request.body(),
                                        headers={**headers(module, port), 'Content-Type': request.headers.get('content-type') or 'application/json'})
        kept = {key: value for key, value in response.headers.items() if key in ('cache-control', 'x-content-type-options', 'content-security-policy')}
        return Response(response.content, status_code=response.status_code, media_type=response.headers.get('content-type'), headers=kept)

    @app.get('/')
    async def index(request: Request):
        # The parts are the first thing to see. Without the library, or when a shared project is asked for, the studio is.
        if modules['library'].app is not None and not request.query_params:
            return RedirectResponse('/library/', status_code=307)
        return await studio()

    @app.get('/estudio')
    async def studio():
        return FileResponse(ROOT / 'web/index.html', headers={'Cache-Control': 'no-store'})

    app.mount('/fusion-static', StaticFiles(directory=ROOT / 'web'), name='studio-static')

    @app.api_route('/{key}/{path:path}', methods=['GET', 'POST', 'PUT', 'PATCH', 'DELETE', 'HEAD', 'OPTIONS'])
    async def native_page(key: str, path: str, request: Request):
        module = module_for(key)
        page = not path or (key, path.rstrip('/')) == ('heron', 'piezas')
        if module.app is None and not module.stopping and (module.spec.get('on_demand') or page and request.method == 'GET'):
            # Opening a table is asking for it. It is not remembered: the switch of the studio is what makes it stay.
            try:
                await wake(key)
            except Exception:
                if path.startswith('api/'):
                    raise
                return RedirectResponse('/estudio#' + key, status_code=303)
        return NativeResponse(module, path, name="Vulcan's Hoard", product='vulcan', on_quit=persist)

    try:
        from ..hoard_link.fast import install as install_shrink
        install_shrink(app)                 # text goes compressed to a phone
    except ImportError:                     # a copy of the common package from before it had it
        pass
    return app
