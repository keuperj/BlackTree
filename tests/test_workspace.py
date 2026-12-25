import json
import time
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient

from blacktree import server as s
from blacktree.store import Workspace, write


@pytest.fixture
def client(tmp_path,monkeypatch):
    for k,v in dict(home=tmp_path,ws=Workspace(tmp_path/'projects'),sessions={'session':(time.time()+60,'42')},admin='42').items():
        monkeypatch.setattr(s,k,v)
    a=s.accounts(); a['users']['42']='writer'; write(tmp_path/'accounts.json',a)
    with TestClient(s.app,base_url=s.origin,headers={'Origin':s.origin}) as c:
        c.cookies.set('__Host-session','session'); yield c


def test_collaboration(client):
    def api(n,**d):
        r=client.post('/api/'+n,json=d); r.raise_for_status(); return r.json()
    pid=api('create',name='Paper')['id']
    def edit(rev,a,b,text):
        return dict(project=pid,file='intro.tex',revision=rev,ops=[dict(start=a,end=b,text=text)])
    api('edit_file',**edit(0,0,0,'α🙂β'))
    token=api('new_key',name='Polisher')['token']
    def rpc(method,params):
        return client.post('/mcp',headers={'Authorization':'Bearer '+token},json=dict(jsonrpc='2.0',id=1,method=method,params=params))
    assert rpc('initialize',{}).json()['result']['capabilities']=={'tools':{}}
    assert 'compile_project' in {t['name'] for t in rpc('tools/list',{}).json()['result']['tools']}
    payload=dict(**edit(1,1,2,'X'),mode='polish',human_percent=90)
    r=rpc('tools/call',dict(name='edit_file',arguments=payload)); doc=json.loads(r.json()['result']['content'][0]['text'])
    assert doc['text']=='αXβ'
    p=api('read_project',project=pid)
    events=[p['events'][span['event']] for span in doc['spans']]
    assert [e['actor']['kind'] for e in events]==['human','agent','human']
    assert events[1]['human_percent']==90 and events[1]['actor']['owner']=='42'
    assert client.post('/api/edit_file',json=edit(1,0,1,'bad')).status_code==409
    assert client.post('/api/edit_file',json={**edit(0,0,0,''),'file':'../evil.tex'}).status_code==400
    api('comment',project=pid,file='intro.tex',text='Review this.')
    assert 'comment intro.tex' in api('git',project=pid)['log']
    assert not s.ws.git(pid,'status','--porcelain')
    assert token not in (s.home/'accounts.json').read_text()
    api('revoke',id=events[1]['actor']['id']); assert rpc('tools/list',{}).status_code==401


def test_permissions(client):
    assert client.post('/api/create',headers={'Origin':'https://elsewhere.test'},json={}).status_code==403
    client.cookies.clear(); assert client.post('/api/overview',json={}).status_code==401
    assert client.post('/mcp',json={}).status_code==401


def test_authenticated_compile_routes(client,monkeypatch):
    actors=[]
    def compile(who,files):
        assert 'main.tex' in files
        actors.append((who['kind'],who['id']))
        return b'%PDF-test'
    monkeypatch.setattr(s.compiler,'compile',compile)
    pid=client.post('/api/create',json={'name':'Compile test'}).json()['id']
    assert client.post('/preview/'+pid).content==b'%PDF-test'
    token=client.post('/api/new_key',json={'name':'editor'}).json()['token']
    agent=client.post('/api/overview',json={}).json()['keys'][0]['id']
    msg=dict(jsonrpc='2.0',id=1,method='tools/call',params=dict(name='compile_project',arguments={'project':pid}))
    result=client.post('/mcp',json=msg,headers={'Authorization':'Bearer '+token}).json()['result']
    assert result['content'][0]['resource']['blob']=='JVBERi10ZXN0'
    assert actors==[('human','42'),('agent',agent)]


def test_pages(client):
    for path in ['/','/static/app.js','/static/app.css']:
        assert client.get(path).status_code==200


def test_login_host_and_state(client, monkeypatch):
    monkeypatch.setattr(s,'origin','https://localhost:8443')
    monkeypatch.setattr(s,'flows',{})
    monkeypatch.setenv('GITHUB_CLIENT_ID','test-client')
    monkeypatch.setenv('GITHUB_CLIENT_SECRET','test-secret')
    client.headers.pop('origin')
    alias=client.get('https://127.0.0.1:8443/login',follow_redirects=False)
    assert alias.status_code==303 and alias.headers['location']==s.origin+'/login'
    assert 'set-cookie' not in alias.headers and not s.flows
    login=client.get(alias.headers['location'],follow_redirects=False)
    params=parse_qs(urlsplit(login.headers['location']).query)
    state=params['state'][0]
    assert client.cookies.get('__Host-flow')==state and state in s.flows
    assert params['redirect_uri']==[s.origin+'/callback']
    cb=s.origin+'/callback'
    assert client.get(cb,params={'state':'different','code':'test'}).status_code==403
    client.cookies.clear()
    assert 'cookie missing' in client.get(cb,params={'state':state,'code':'test'}).json()['error']
    assert state in s.flows