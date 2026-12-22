"""Generating «in the workshop»: the engine runs on a Spark and its working files come back as if it had run here."""
import io
import json
import time

from fastapi.testclient import TestClient
from PIL import Image

from vulcan.hoard_link import workshop
from vulcan.studio_native.daedalus.daedalus import jobs
from vulcan.studio_native.daedalus.daedalus.api import create_app


def wait(client,identity,states,seconds=8):
    end=time.monotonic()+seconds
    while time.monotonic()<end:
        job=client.get('/api/jobs/'+identity).json()
        if job['status'] in states:
            return job
        time.sleep(.03)
    raise AssertionError(job)


def test_a_generation_goes_to_the_workshop_and_comes_back_whole(tmp_path,monkeypatch):
    asked=[]
    def run_kind(kind,files,params,*,out,title,app,tell,cancelled,wanted):
        asked.append((kind,[str(f) for f in files],params,title,app))
        assert wanted('engine/artifacts.json') and not wanted('Caballo.glb')
        if title=='Falla':
            raise workshop.WorkshopError('Sin sitio','failed')
        if title=='Larga':
            while not cancelled():
                time.sleep(.01)
            raise workshop.WorkshopError('Cancelado','cancelled')
        tell(None,'En cola');tell(.4,'Modelando')
        (out/'engine').mkdir()
        (out/'engine'/'model.glb').write_bytes(b'glb');(out/'engine'/'latents.pt').write_bytes(b'x')
        (out/'engine'/'artifacts.json').write_text(json.dumps({'files':{'glb':'model.glb'},'metrics':{'vertices':3,'faces':1},'materials':'generated'}))
        return {'state':'done'}
    monkeypatch.setattr(workshop,'run_kind',run_kind)
    monkeypatch.setattr(workshop,'available',lambda **kw:ready[0])
    monkeypatch.setattr(jobs,'lease',lambda *a,**k:(_ for _ in ()).throw(AssertionError('no GPU of this computer is asked for')))
    ready=[False]
    app=create_app(tmp_path/'app')
    with TestClient(app,base_url='http://127.0.0.1:8830',client=('127.0.0.1',50000)) as client:
        blob=io.BytesIO();Image.new('RGB',(8,8),'red').save(blob,format='PNG')
        image=client.post('/api/images',files={'file':('caballo.png',blob.getvalue(),'image/png')}).json()
        order={'image_id':image['id'],'title':'Caballo','resolution':1024,'where':'workshop'}
        refused=client.post('/api/jobs',json=order)
        assert refused.status_code==409 and 'taller' in refused.json()['detail'] and client.get('/api/models/status').json()['workshop'] is False
        ready[0]=True
        assert client.post('/api/jobs',json={**order,'generator':'triposr','resolution':512}).status_code==400
        job=wait(client,client.post('/api/jobs',json=order).json()['id'],('complete','error'))
        assert job['status']=='complete',job
        folder=app.state.config.jobs/job['id']
        assert (folder/'model.glb').read_bytes()==b'glb' and (folder/'latents.pt').is_file() and not (folder/'engine').exists()
        assert asked[0][0]=='mesh' and asked[0][2]=={'resolution':1024,'seed':42,'remove_background':True,'everything':True} and asked[0][3:]==('Caballo','vulcan')
        failed=wait(client,client.post('/api/jobs',json={**order,'title':'Falla'}).json()['id'],('error','complete'))
        assert failed['status']=='error' and 'Sin sitio' in failed['error']
        long=client.post('/api/jobs',json={**order,'title':'Larga'}).json()['id']
        time.sleep(.2)
        client.post(f'/api/jobs/{long}/cancel')
        assert wait(client,long,('cancelled','error'))['status']=='cancelled'
