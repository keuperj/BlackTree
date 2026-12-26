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
    token=api('new_key',project=pid,name='Polisher')['token']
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
    api('revoke',project=pid,id=events[1]['actor']['id']); assert rpc('tools/list',{}).status_code==401


def test_permissions(client):
    assert client.post('/api/create',headers={'Origin':'https://elsewhere.test'},json={}).status_code==403
    client.cookies.clear(); assert client.post('/api/overview',json={}).status_code==401
    assert client.post('/mcp',json={}).status_code==401


def mcp_client(client,token):
    def rpc(method,params):
        return client.post('/mcp',headers={'Authorization':'Bearer '+token},json=dict(jsonrpc='2.0',id=1,method=method,params=params))
    def call(tool,**args):return rpc('tools/call',dict(name=tool,arguments=args)).json()['result']
    return rpc,call


def decoded(result):
    assert not result.get('isError'),result
    return json.loads(result['content'][0]['text'])


@pytest.mark.parametrize('anchored',[False,True])
def test_comment_threads(client,anchored):
    def post(endpoint,**args):return client.post('/api/'+endpoint,json=args)
    pid=post('create',name='Discussion').json()['id']
    other=post('create',name='Private').json()['id']
    post('user',id='71').raise_for_status()
    post('member',project=pid,id='71').raise_for_status()
    doc=s.ws.load(pid)['files']['main.tex']
    location=dict(file='main.tex',revision=doc['revision'],anchor=dict(start=0,end=3)) if anchored else {}
    post('comment',project=pid,text='Question',**location).raise_for_status()
    root=len(s.ws.load(pid)['events'])-1
    s.sessions['member']=(time.time()+60,'71');client.cookies.set('__Host-session','member')
    token=post('new_key',project=pid,name='Reviewer').json()['token']
    _,call=mcp_client(client,token)
    args=dict(project=pid,comment_id=root)
    assert call('reply_comment',project=other,comment_id=root,text='Denied')['isError']
    for bad in (-1,True,0,root+1):
        assert post('reply_comment',project=pid,comment_id=bad,text='Invalid').status_code==400
    for text in ('  ','x'*4001):assert call('reply_comment',**args,text=text)['isError']
    for i in range(3):
        post('reply_comment',**args,text=f'Human {i}').raise_for_status()
        reply=decoded(call('reply_comment',**args,text=f'Agent {i}'))
    result=decoded(call('list_comments',project=pid));thread,=result['comments']
    assert thread['id']==root and thread['actor']['id']=='42'
    assert [(r['actor']['kind'],r['text']) for r in thread['replies']]==[
        (kind.lower(),f'{kind} {i}') for i in range(3) for kind in ('Human','Agent')]
    assert thread['replies'][-1]['id']==reply['id']
    assert all(r['time'] and r['comment_id']==root for r in thread['replies'])
    assert call('reply_comment',project=pid,comment_id=reply['id'],text='Nested')['isError']
    delete=dict(project=pid,ids=[root],version=result['version'])
    assert post('delete_comments',**delete).status_code==403
    client.cookies.set('__Host-session','session')
    assert post('delete_comments',**{**delete,'version':root+1}).status_code==409
    post('delete_comments',**delete).raise_for_status()
    assert post('reply_comment',**args,text='Too late').status_code==409
    assert call('reply_comment',**args,text='Too late')['isError']
    assert decoded(call('list_comments',project=pid))['comments']==[]
    saved=s.ws.load(pid)
    assert saved['files']['main.tex']==doc and saved['events'][reply['id']]['text']=='Agent 2'
    assert not s.ws.git(pid,'status','--porcelain')


def test_agent_review_workflow(client):
    def api(n,**d):return client.post('/api/'+n,json=d).json()
    pid=api('create',name='Draft')['id'];project=dict(project=pid)
    rpc,call=mcp_client(client,api('new_key',**project,name='Reviewer')['token'])
    names={t['name'] for t in rpc('tools/list',{}).json()['result']['tools']}
    assert 'overview' not in names and 'save_picks' in names and call('user',id='7')['isError']
    assert 'BlackTree MCP reference' in decoded(call('agent_guide'))
    file=dict(**project,file='part.tex');edit=dict(**file,mode='guided',human_percent=75)
    decoded(call('edit_file',**edit,revision=0,ops=[dict(start=0,end=0,text='🙂abc')]))
    decoded(call('comment',**file,text='note',revision=1,anchor=dict(start=1,end=3)))
    decoded(call('edit_file',**edit,revision=1,ops=[dict(start=0,end=0,text='\n')]))
    view=decoded(call('inspect_provenance',**file));assert view['lines'][1]['ai_percent']==25
    notes=decoded(call('list_comments',**project));note,=notes['comments'];assert note['line']==2 and note['range']==dict(start=2,end=4)
    args=dict(**file,from_revision=1,revision=2)
    assert decoded(call('file_revision',**args,interactive=True))['changes']
    p=decoded(call('save_picks',**args,version=notes['version'],picks=[0]));assert p['files']['part.tex']['spans']==decoded(call('file_revision',**file,revision=1))['spans']
    assert call('delete_comments',**project,version=notes['version'],ids=[note['id']])['isError']
    decoded(call('delete_comments',**project,version=len(p['events']),ids=[note['id']]))
    assert not decoded(call('list_comments',**project))['comments']
    agent=decoded(call('read_project',**project));human=api('read_project',**project)
    assert set(agent.pop('permissions'))==set(s.KEY_DEFAULT)
    assert set(human.pop('permissions'))==set(s.RIGHTS)
    assert agent==human


def test_permission_defaults(client):
    def post(endpoint,**d):return client.post('/api/'+endpoint,json=d)
    def api(endpoint,**d):
        r=post(endpoint,**d);r.raise_for_status();return r.json()
    pid=api('create',name='Paper')['id']
    api('user',id='71',permissions=['read','comment']);api('user',id='72')
    api('default_permissions',permissions=['read'])
    assert api('overview')['user_defaults']=={'71':['read','comment']}
    for uid in ('71','72'):api('member',project=pid,id=uid,use_defaults=True)
    api('default_permissions',id='71',permissions=[])
    api('default_permissions',permissions=['read','write'])
    assert s.ws.load(pid)['member_permissions']=={'71':['read','comment'],'72':['read']}
    other=api('create',name='Next')['id'];api('member',project=other,id='71')
    assert s.ws.load(other)['member_permissions']['71']==[]
    api('default_permissions',id='71',inherit=True)
    api('member',project=other,id='71',remove=True);api('member',project=other,id='71')
    assert s.ws.load(other)['member_permissions']['71']==['read','write']
    api('member',project=other,id='72',permissions=['read'])
    assert s.ws.load(other)['member_permissions']['72']==['read']
    assert post('default_permissions',permissions=['write']).status_code==400
    s.sessions['member']=(time.time()+60,'71');client.cookies.set('__Host-session','member')
    assert post('default_permissions',permissions=['read']).status_code==403
    assert post('default_permissions',id='71',permissions=['read']).status_code==403


def test_fine_grained_member_rights(client,monkeypatch):
    def post(endpoint,**d):return client.post('/api/'+endpoint,json=d)
    pid=post('create',name='Paper').json()['id'];project=dict(project=pid)
    for uid in ('71','72'):post('user',id=uid).raise_for_status()
    s.sessions['member']=(time.time()+60,'71')
    def as_user(session):client.cookies.set('__Host-session',session)
    def change(*permissions):
        as_user('session');post('member_permissions',**project,id='71',permissions=list(permissions)).raise_for_status();as_user('member')
    for invalid in (['write'],['read','admin'],['read','read'],'read',None):
        assert post('member',**project,id='71',permissions=invalid).status_code==400
    post('member',**project,id='71',permissions=['read','comment']).raise_for_status()
    as_user('member');assert post('read_project',**project).is_success
    post('comment',**project,text='Please review').raise_for_status()
    for op in ('edit_file','tree','save_picks','revert_revision','clone','member','new_key','member_permissions'):
        assert post(op,**project,id='71',permissions=list(s.RIGHTS)).status_code==403
    delegated=post('new_account_key',name='Account',confirm=True).json()['token']
    _,call=mcp_client(client,delegated)
    assert decoded(call('list_projects'))==[] and call('read_project',**project)['isError']
    change('read','write','use_agent')
    post('edit_file',**project,file='part.tex',revision=0,ops=[dict(start=0,end=0,text='Intro')]).raise_for_status()
    for op in ('comment','reply_comment','delete_comments'):
        assert post(op,**project,text='No').status_code==403
    assert call('comment',**project,text='Denied')['isError']
    assert post('new_key',**project,name='Escalation',permissions=['read','comment']).status_code==403
    key=post('new_key',**project,name='Editor',permissions=['read','write']).json()
    _,editor=mcp_client(client,key['token'])
    assert 'write' in decoded(editor('read_project',**project))['permissions']
    assert post('key_permissions',**project,id=key['id'],permissions=['read']).status_code==403
    change('read','use_agent');assert decoded(editor('read_project',**project))['permissions']==['read']
    change('read','add_user');assert editor('read_project',**project)['isError']
    monkeypatch.setattr(s,'github_user',lambda username:('72','Guest'))
    assert post('member',**project,id='72').status_code==403
    assert post('member',**project,username='Guest',permissions=['read','write']).status_code==403
    post('member',**project,username='Guest',permissions=['read']).raise_for_status()
    assert post('member',**project,id='72',remove=True).status_code==403
    change();assert post('list_projects').json()==[] and post('read_project',**project).status_code==404
    assert client.post('/preview/'+pid).status_code==404


def test_project_key_delegation_limits(client,monkeypatch):
    def api(endpoint,**d):
        r=client.post('/api/'+endpoint,json=d);r.raise_for_status();return r.json()
    pid=api('create',name='Agents')['id'];project=dict(project=pid)
    other=api('create',name='Private')['id'];api('user',id='71')
    parent=api('new_key',**project,name='Parent',permissions=['read','comment','add_user','use_agent'])
    rpc,call=mcp_client(client,parent['token'])
    names={t['name'] for t in rpc('tools/list',{}).json()['result']['tools']}
    assert {'member','new_key','reply_comment'}<=names and not {'edit_file','tree','key_permissions','user'}&names
    monkeypatch.setattr(s,'github_user',lambda username:('71','Writer'))
    assert call('member',project=other,username='Writer')['isError']
    assert call('member',**project,username='Writer',permissions=['read','write'])['isError']
    decoded(call('member',**project,username='Writer',permissions=['read']))
    assert call('member',**project,id='71',remove=True)['isError']
    assert call('new_key',**project,name='Bad',permissions=['read','write'])['isError']
    child=decoded(call('new_key',**project,name='Child',permissions=['read','comment']))
    child_rpc,answer=mcp_client(client,child['token'])
    decoded(answer('comment',**project,text='Before restriction'))
    api('key_permissions',**project,id=parent['id'],permissions=['read','use_agent'])
    assert answer('comment',**project,text='After restriction')['isError']
    info=api('access',**project,include_permissions=True)
    assert info['member_permissions']['71']==['read']
    assert all(k['effective_permissions']==['read'] for k in info['keys'] if k['id']==child['id'])
    api('key_permissions',**project,id=parent['id'],permissions=[])
    assert decoded(answer('list_projects'))==[] and call('read_project',**project)['isError']
    api('revoke',**project,id=parent['id']);assert child_rpc('tools/list',{}).status_code==401


def test_delegation_permissions(client):
    def api(n,**d):return client.post('/api/'+n,json=d)
    assert api('new_account_key',name='Agent').status_code==403
    key=api('new_account_key',name='Dashboard',confirm=True).json();rpc,call=mcp_client(client,key['token'])
    assert decoded(call('overview'))['admin']
    pid=decoded(call('create',name='Delegated'))['id'];p=decoded(call('read_project',project=pid))
    assert p['owner']['id']=='42' and p['events'][0]['actor']['id']==key['id']
    decoded(call('user',id='71'));decoded(call('member',project=pid,id='71'))
    s.sessions['member']=(time.time()+60,'71');client.cookies.set('__Host-session','member')
    other=api('new_account_key',name='Member',confirm=True).json();_,member=mcp_client(client,other['token'])
    assert member('user',id='72')['isError'] and member('rename_project',project=pid,name='X')['isError']
    assert not decoded(member('overview'))['users']
    decoded(call('member',project=pid,id='71',remove=True));assert member('read_project',project=pid)['isError']
    decoded(call('revoke_account_key',id=key['id']));assert rpc('tools/list',{}).status_code==401


def test_mcp_viewer(client,monkeypatch):
    from types import SimpleNamespace
    pid=client.post('/api/create',json={'name':'PDF'}).json()['id'];project=dict(project=pid)
    _,call=mcp_client(client,client.post('/api/new_key',json=dict(**project,name='Viewer')).json()['token'])
    meta=dict(pages=[[600,800]],boxes=[[1,'main.tex',3,20,40,90,12]])
    monkeypatch.setattr(s.compiler,'compile',lambda who,files,viewer:(b'%PDF-test',[],meta))
    monkeypatch.setattr(s,'viewer_cache',{})
    view=json.loads(call('compile_project',**project,viewer=True)['content'][1]['text'])['viewer'];assert view['boxes']==meta['boxes']
    def docker(*cmd,**kwargs):
        assert '160' in cmd and kwargs['data']==b'%PDF-test';return SimpleNamespace(returncode=0,stdout=b'\x89PNG')
    monkeypatch.setattr(s,'docker',docker)
    assert call('render_page',**project,token=view['token'],page=2)['isError']
    assert call('render_page',**project,token=view['token'],page=1,thumbnail=True)['content'][0]['type']=='image'


def test_web_actions_have_documented_mcp_tools():
    import re
    actions=set().union(*(set(re.findall(r"api\('([^']+)'",p.read_text())) for p in s.assets.glob('*.js')))
    assert actions-{'logout','new_account_key'}<=s.tools.keys()
    reference=(s.assets.parent.parent/'MCP.md').read_text()
    assert all(f'`{name}`' in reference for name in s.tools)


def test_authenticated_compile_routes(client,monkeypatch):
    actors=[]
    def compile(who,files):
        assert 'main.tex' in files
        actors.append((who['kind'],who['id']))
        return b'%PDF-test',[]
    monkeypatch.setattr(s.compiler,'compile',compile)
    pid=client.post('/api/create',json={'name':'Compile test'}).json()['id']
    assert client.post('/preview/'+pid).content==b'%PDF-test'
    token=client.post('/api/new_key',json={'project':pid,'name':'editor'}).json()['token']
    agent=client.post('/api/overview',json={}).json()['keys'][0]['id']
    msg=dict(jsonrpc='2.0',id=1,method='tools/call',params=dict(name='compile_project',arguments={'project':pid}))
    result=client.post('/mcp',json=msg,headers={'Authorization':'Bearer '+token}).json()['result']
    assert result['content'][0]['resource']['blob']=='JVBERi10ZXN0'
    assert actors==[('human','42'),('agent',agent)]


def test_shared_compile_report(client,monkeypatch):
    pid=client.post('/api/create',json={'name':'Report'}).json()['id']
    other=client.post('/api/create',json={'name':'Private'}).json()['id']
    token=client.post('/api/new_key',json={'project':pid,'name':'Fixer'}).json()['token']
    def rpc(name,project):
        return client.post('/mcp',headers={'Authorization':'Bearer '+token},json=dict(jsonrpc='2.0',id=1,method='tools/call',params=dict(name=name,arguments=dict(project=project)))).json()['result']
    def read():return json.loads(rpc('get_compile_diagnostics',pid)['content'][0]['text'])
    assert read()['status']=='not_compiled' and rpc('get_compile_diagnostics',other)['isError']
    issues=[dict(severity=k,message=k,file='main.tex',line=i,end_line=i) for i,k in enumerate(['warning','error','error'],1)]
    monkeypatch.setattr(s.compiler,'compile',lambda who,files:(None,issues))
    r=client.post('/preview/'+pid,headers={'Accept':'application/json'});assert r.status_code==422
    report=read();assert report==r.json()['report'] and report['diagnostics']==issues and report['revisions']=={'main.tex':1}
    result=rpc('compile_project',pid);assert result['isError'] and json.loads(result['content'][0]['text'])==read()
    monkeypatch.setattr(s.compiler,'compile',lambda who,files:(b'%PDF-test',[]))
    assert rpc('compile_project',pid)['content'][0]['type']=='resource' and read()['diagnostics']==[]


def test_pdf_page_access(client,monkeypatch):
    pid=client.post('/api/create',json={'name':'Viewer'}).json()['id']
    other=client.post('/api/create',json={'name':'Other'}).json()['id']
    meta=dict(pages=[[600,800]],boxes=[])
    monkeypatch.setattr(s.compiler,'compile',lambda who,files,viewer:(b'%PDF-test',[],meta))
    monkeypatch.setattr(s,'viewer_cache',{})
    token=client.post('/preview/'+pid,headers={'X-BlackTree-Viewer':'1'}).json()['viewer']['token']
    def page(project,n):return client.post(f'/preview/{project}/page/{token}/{n}')
    assert page(other,1).status_code==404 and page(pid,2).status_code==404
    client.cookies.clear();assert page(pid,1).status_code==401


def test_pages(client):
    for path in ['/','/settings','/static/app.js','/static/dashboard.js','/static/app.css']:
        assert client.get(path).status_code==200


def test_project_dashboard_permissions(client):
    def post(endpoint,**d): return client.post('/api/'+endpoint,json=d)
    pid=post('create',name='Shared').json()['id']; other=post('create',name='Private').json()['id']
    assert post('user',id='71').is_success
    s.sessions['member']=(time.time()+60,'71')
    client.cookies.set('__Host-session','member')
    assert post('overview').json()['projects']==[]
    assert post('settings',github_id='42',display_name='Editor',sort='name').is_success
    assert not post('overview').json()['admin']
    for name in ['read_project','git','new_key','member','edit_file','comment','access','delete_project']:
        assert post(name,project=pid).status_code==404
    assert client.post('/preview/'+pid).status_code==404
    client.cookies.set('__Host-session','session'); assert post('member',project=pid,id='71').is_success
    client.cookies.set('__Host-session','member'); row,=post('overview').json()['projects']
    assert row['id']==pid and row['owner']['id']=='42' and row['last_edit'] and not row['manage']
    assert post('delete_project',project=pid,confirm='Shared').status_code==403
    token=post('new_key',project=pid,name='Writer').json()['token']
    def rpc(tool,args):
        return client.post('/mcp',headers={'Authorization':'Bearer '+token},json=dict(jsonrpc='2.0',id=1,method='tools/call',params=dict(name=tool,arguments=args)))
    assert rpc('read_project',{'project':other}).json()['result']['isError']
    assert rpc('compile_project',{'project':other}).json()['result']['isError']
    assert [r['id'] for r in json.loads(rpc('list_projects',{}).json()['result']['content'][0]['text'])]==[pid]
    client.cookies.set('__Host-session','session'); assert post('member',project=pid,id='71',remove=True).is_success
    assert rpc('list_projects',{}).status_code==401
    assert post('delete_project',project=pid,confirm='wrong').status_code==400
    assert post('delete_project',project=pid,confirm='Shared').is_success
    assert post('read_project',project=pid).status_code==404 and (s.home/'deleted-projects'/pid/'.git').is_dir()


def test_clone_project(client):
    def post(endpoint,**d): return client.post('/api/'+endpoint,json=d)
    pid=post('create',name='Original').json()['id']
    post('comment',project=pid,file='main.tex',text='Keep this note.').raise_for_status()
    post('new_key',project=pid,name='Original agent').raise_for_status()
    post('user',id='71').raise_for_status()
    s.sessions['member']=(time.time()+60,'71'); client.cookies.set('__Host-session','member')
    assert post('clone',project=pid,name='Forbidden').status_code==404
    client.cookies.set('__Host-session','session');post('member',project=pid,id='71').raise_for_status()
    original=s.ws.load(pid); head=s.ws.git(pid,'rev-parse','HEAD').strip()
    client.cookies.set('__Host-session','member')
    assert post('clone',project=pid,name='Original').status_code==400
    copy=post('clone',project=pid,name='Independent copy').json()['id']; result=s.ws.load(copy)
    assert result['owner']['id']=='71' and result['name']=='Independent copy'
    assert result['events'][:-1]==original['events'] and result['files']==original['files']
    assert s.ws.git(copy,'rev-parse','HEAD^').strip()==head and not s.ws.git(copy,'remote').strip()
    assert post('access',project=copy).json()==dict(keys=[],members=[])
    post('edit_file',project=copy,file='main.tex',revision=result['files']['main.tex']['revision'],ops=[dict(start=0,end=0,text='% copy only\n')]).raise_for_status()
    assert s.ws.load(pid)==original and s.ws.git(pid,'rev-parse','HEAD').strip()==head


def test_rename_and_contributor_colors(client):
    def post(endpoint,**d): return client.post('/api/'+endpoint,json=d)
    pid=post('create',name='Draft').json()['id'];other=post('create',name='Other').json()['id']
    before=s.ws.load(pid)
    assert post('rename_project',project=pid,name=' ').status_code==400
    post('rename_project',project=pid,name='  Final draft  ').raise_for_status()
    after=s.ws.load(pid)
    assert after['name']=='Final draft' and after['files']==before['files'] and after['events'][:-1]==before['events']
    info=post('overview').json();color=info['suggested_color'];assert color not in info['colors'].values()
    post('user',id='71',color=color).raise_for_status()
    for project in [pid,other]: post('member',project=project,id='71').raise_for_status()
    post('member_color',project=pid,id='71',color='#123ABC').raise_for_status()
    assert post('member_color',project=pid,id='71',color='red').status_code==400
    assert post('member_color',project=pid,id='99',color=color).status_code==400
    assert post('read_project',project=other).json()['display_colors']['71']==color
    s.sessions['member']=(time.time()+60,'71');client.cookies.set('__Host-session','member')
    assert post('rename_project',project=pid,name='Not allowed').status_code==403
    assert post('member_color',project=pid,id='42',color=color).status_code==403
    assert post('user_color',id='42',color=color).status_code==403
    post('user_color',id='71',color='#881155').raise_for_status()
    assert post('read_project',project=pid).json()['display_colors']['71']=='#123abc'
    assert post('read_project',project=other).json()['display_colors']['71']=='#881155'


def test_verified_usernames(client,monkeypatch):
    def post(endpoint,**d): return client.post('/api/'+endpoint,json=d)
    pid=post('create',name='Paper').json()['id']; lookups=[]
    def github(url,**kwargs):
        login=url.rsplit('/',1)[1];lookups.append(login)
        status={'absent':404,'limited':429}.get(login,200)
        return s.httpx.Response(status,request=s.httpx.Request('GET',url),json=dict(id=71 if login=='writer' else 72,login=login,type='Organization' if login=='org' else 'User'))
    monkeypatch.setattr(s.httpx,'get',github)
    for login,code in [('absent',404),('limited',503),('org',400),('bad/name',400)]:
        assert post('member',project=pid,username=login).status_code==code
    assert not post('access',project=pid).json()['members']
    assert post('member',project=pid,username='@writer',id='999').is_success
    assert post('access',project=pid).json()['members']==[dict(id='71',name='writer')]
    assert post('user',username='reviewer').is_success and s.accounts()['users']['72']=='reviewer'
    s.sessions['member']=(time.time()+60,'71');client.cookies.set('__Host-session','member')
    assert post('member',project=pid,username='forbidden').status_code==403
    assert 'bad/name' not in lookups and 'forbidden' not in lookups


def test_comments_scopes_and_deletion(client):
    def post(endpoint,**d):return client.post('/api/'+endpoint,json=d)
    pid=post('create',name='Review').json()['id']; f='main.tex'
    doc=s.ws.load(pid)['files'][f];r=doc['revision']
    assert post('comment',project=pid,text='Global').is_success
    assert post('comment',project=pid,file=f,text='Local',revision=r,anchor=dict(start=0,end=3)).is_success
    assert post('comment',project=pid,file=f,text='Bad',revision=r,anchor=dict(start=0,end=9999)).status_code==400
    assert post('comment',project=pid,file=f,text='Stale',revision=r+1,anchor=dict(start=0,end=1)).status_code==409
    events=s.ws.load(pid)['events'];gid,lid=len(events)-2,len(events)-1
    assert 'file' not in events[gid] and events[lid]['anchor']=={'start':0,'end':3}
    post('user',id='71');post('member',project=pid,id='71');s.sessions['member']=(time.time()+60,'71');client.cookies.set('__Host-session','member')
    assert post('comment',project=pid,text='Mine').is_success
    n=len(s.ws.load(pid)['events']);mine=n-1
    assert post('delete_comments',project=pid,version=n,ids=[mine,lid]).status_code==403
    assert post('delete_comments',project=pid,version=n,ids=[mine]).is_success
    client.cookies.set('__Host-session','session')
    assert post('delete_comments',project=pid,version=n,ids=[gid,lid]).status_code==409
    assert post('delete_comments',project=pid,version=n+1,ids=[gid,lid]).is_success
    assert s.ws.load(pid)['events'][-1]['ids']==[gid,lid]


def test_file_revision_history(client):
    def post(endpoint,**d): return client.post('/api/'+endpoint,json=d)
    pid=post('create',name='History').json()['id']
    def edit(path,rev,start,end,text):
        post('edit_file',project=pid,file=path,revision=rev,ops=[dict(start=start,end=end,text=text)]).raise_for_status()
    def tree(action,path,**extra):
        post('tree',project=pid,version=len(s.ws.load(pid)['events']),action=action,path=path,**extra).raise_for_status()
    edit('a/one.tex',0,0,0,'🙂α\n');tree('rename','a',name='b');tree('rename','b/one.tex',name='two.tex')
    f='b/two.tex';edit(f,1,1,3,'β')
    def view(r,**extra): return post('file_revision',project=pid,file=f,revision=r,**extra)
    assert view(1).json()['text']=='🙂α\n' and view(2).json()['text']=='🙂β'
    diff=view(2,from_revision=1).json()['diff'];assert '-🙂α\n+🙂β\n' in diff and 'No newline' in diff
    assert view(1,from_revision=2).json()['diff'].startswith('--- Revision 2\n+++ Revision 1')
    assert not view(1,from_revision=1).json()['diff'];assert view(3).status_code==400
    tree('delete',f);edit(f,0,0,0,'new file');assert view(1).json()['text']=='new file' and view(2).status_code==400
    post('user',id='71');s.sessions['other']=(time.time()+60,'71');client.cookies.set('__Host-session','other');assert view(1).status_code==404


def test_revert_revision(client):
    def post(endpoint,**d): return client.post('/api/'+endpoint,json=d)
    pid=post('create',name='Revert').json()['id'];f='main.tex'
    first=s.ws.load(pid)['files'][f]
    post('edit_file',project=pid,file=f,revision=1,ops=[dict(start=0,end=0,text='🙂')]).raise_for_status()
    second=s.ws.load(pid)['files'][f];version=len(s.ws.load(pid)['events'])
    def revert(revision,version): return post('revert_revision',project=pid,file=f,revision=revision,version=version)
    assert revert(1,version-1).status_code==409 and revert(2,version).status_code==400
    result=revert(1,version).json();assert result['files'][f]=={**first,'revision':3}
    assert result['events'][-1]['restored_revision']==1
    assert revert(2,version+1).json()['files'][f]=={**second,'revision':4}
    assert revert(3,version+2).json()['files'][f]=={**first,'revision':5}
    assert post('file_revision',project=pid,file=f,revision=2).json()['text']==second['text']
    post('user',id='71');s.sessions['other']=(time.time()+60,'71');client.cookies.set('__Host-session','other')
    assert revert(1,version+3).status_code==404


def test_save_selected_diff_changes(client):
    def post(endpoint,**d): return client.post('/api/'+endpoint,json=d)
    pid=post('create',name='Picks').json()['id'];args=dict(project=pid,file='parts.tex')
    def edit(rev,text,end=0):post('edit_file',**args,revision=rev,ops=[dict(start=0,end=end,text=text)]).raise_for_status()
    src='old🙂\nkeep\nremove\nlast\n';target='new🙂\nkeep\nlast\nadded';edit(0,src);edit(1,target,len(src));edit(2,'latest',len(target))
    req=dict(**args,revision=2,from_revision=1);changes=post('file_revision',**req,interactive=True).json()['changes'];assert len(changes)==3
    version=len(s.ws.load(pid)['events']);save=lambda picks,v:post('save_picks',**req,picks=picks,version=v)
    for ids in [[],[3],[0,0],[True]]: assert save(ids,version).status_code==400
    assert save([0],version-1).status_code==409
    old=post('file_revision',**args,revision=1).json();new=post('file_revision',**args,revision=2).json()
    result=save([0,2],version).json();doc=result['files']['parts.tex'];assert doc['text']=='old🙂\nkeep\nlast\n' and doc['revision']==4
    assert [s['event'] for s in doc['spans']]==[old['spans'][0]['event'],new['spans'][0]['event']]
    assert post('file_revision',**args,revision=4).json()==doc and post('file_revision',**args,revision=3).json()['text']=='latest'
    assert result['events'][-1]['picks']==dict(source=1,target=2,changes=[0,2])
    post('user',id='71');s.sessions['other']=(time.time()+60,'71');client.cookies.set('__Host-session','other');assert save([0],version+1).status_code==404


def test_project_tree(client):
    pid=client.post('/api/create',json={'name':'Tree'}).json()['id']
    def tree(action,path,**extra):
        return client.post('/api/tree',json={'project':pid,'version':len(s.ws.load(pid)['events']),'action':action,'path':path,**extra})
    assert tree('create folder','../bad').status_code==400
    assert tree('create folder','main.tex/nested').status_code==409
    assert tree('create folder','chapters/empty').is_success
    assert tree('create folder','chapters').status_code==409
    def add(f):return client.post('/api/edit_file',json=dict(project=pid,file=f,revision=0,ops=[dict(start=0,end=0,text='Example')]))
    assert add('chapters/one.tex').is_success and add('chapters/two.tex').is_success
    assert tree('rename','chapters/one.tex',name='two.tex').status_code==409
    assert tree('rename','chapters/one.tex',name='../one.tex').status_code==400
    before=s.ws.load(pid); copy=s.ws.clone(before,'Copy',{'kind':'human','name':'Writer','id':'42'})
    assert 'chapters/empty' in s.ws.load(copy)['folders']
    p=tree('rename','chapters',name='sections').json();assert p['files']['sections/one.tex']==before['files']['chapters/one.tex']
    assert 'sections/empty' in p['folders'] and p['events'][:-1]==before['events']
    assert tree('delete','sections',version=len(before['events'])).status_code==409
    assert tree('rename','sections/one.tex',name='first.tex').is_success
    assert tree('delete','sections/first.tex').is_success
    after=tree('delete','sections').json();assert set(after['files'])=={'main.tex'} and not after['folders']
    assert not (s.ws.repo(pid)/'source/sections').exists() and not s.ws.git(pid,'status','--porcelain')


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