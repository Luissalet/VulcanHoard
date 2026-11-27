import asyncio
import json
from pathlib import Path

import httpx
import pytest

from vulcan import compat_mcp
from vulcan.studio.app import create_app


ROOT = Path(__file__).resolve().parents[1]
PORT = 64853
TOKEN = 'synthetic-owner-token-never-from-a-real-profile'


def forbidden(*args, **kwargs):
    raise AssertionError('A health request reached native work')


async def no_dispatch(*args, **kwargs):
    forbidden()


@pytest.mark.parametrize('module,app_id', compat_mcp.LINK_HEALTH_IDS.items())
def test_compat_link_health_stays_cold(tmp_path, monkeypatch, module, app_id):
    manifest = json.loads((ROOT / 'compatibility' / app_id / 'faustus-plugin.json').read_text(encoding='utf-8'))
    tool = manifest['x-family']['link_check']['health_tool']
    assert tool == f'{app_id}_link_health'
    assert manifest['defaults']['APP_URL'].endswith(f'/compat/{module}')
    (tmp_path / 'mcp-token').write_text(TOKEN, encoding='utf-8')
    app = create_app(tmp_path, port=PORT, factory=forbidden)
    modules = app.state.modules
    from vulcan.studio import dispatch

    monkeypatch.setattr(dispatch, 'dispatch', no_dispatch)
    files_before = {path.relative_to(tmp_path): path.read_bytes() for path in tmp_path.rglob('*') if path.is_file()}
    prefix = f'/compat/{module}'
    call = prefix + '/api/agent/call'
    headers = {'authorization': f'Bearer {TOKEN}'}

    async def verify():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url=f'http://127.0.0.1:{PORT}'
        ) as client:
            catalogue = await client.get(prefix + '/api/agent/tools')
            assert catalogue.status_code == 200
            published = [row for row in catalogue.json()['tools'] if row['name'] == tool]
            assert len(published) == 1
            assert published[0]['annotations']['readOnlyHint'] is True
            assert not published[0]['inputSchema'].get('required')
            assert published[0]['inputSchema']['properties'] == {}

            for path, key in [(call, 'name'), (call + '?check=1', 'tool'), (call[:-1] + '%6c', 'name')]:
                response = await client.post(path, headers=headers, json={key: tool, 'arguments': {}})
                assert response.status_code == 200, response.text
                assert response.json() == {
                    'ok': True, 'app': app_id, 'module': module,
                    'service': compat_mcp.SERVICE, 'owner': compat_mcp.OWNER,
                }

            for path in (call + '/', call.replace('/call', '/CALL'), call.replace('/compat/', '/COMPAT/'),
                         call.replace('/compat/', '/compat//'), call.replace('/compat/', '/compat%252f'),
                         call.replace('/compat/', '/compat%5c')):
                response = await client.post(path, headers=headers, json={'name': tool})
                assert response.status_code == 404, (path, response.text)
            assert (await client.get(call)).status_code == 404
            assert (await client.post(call, json={'name': tool})).status_code == 401
            assert (await client.post(call, headers={'authorization': 'Bearer wrong'},
                                      json={'name': tool})).status_code == 401
            for untrusted in ({'host': 'untrusted.invalid'}, {'origin': 'https://untrusted.invalid'}):
                request_headers = {**headers, **untrusted}
                assert (await client.get(prefix + '/api/agent/tools', headers=request_headers)).status_code == 403
                assert (await client.post(call, headers=request_headers, json={'name': tool})).status_code == 403
            for other_id in set(compat_mcp.LINK_HEALTH_IDS.values()) - {app_id}:
                response = await client.post(call, headers=headers, json={'name': f'{other_id}_link_health'})
                assert response.status_code == 404
            rejected = await client.post(call, headers=headers, json={'name': tool, 'arguments': {'work': True}})
            assert rejected.status_code == 400

    asyncio.run(verify())
    assert all(entry.status()['phase'] == 'off' for entry in modules.values())
    assert {path.relative_to(tmp_path): path.read_bytes() for path in tmp_path.rglob('*') if path.is_file()} == files_before
