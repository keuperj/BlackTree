import base64
import colorsys
import difflib
import hashlib
import json
import os
import re
import secrets
import subprocess
import time
from threading import BoundedSemaphore
from pathlib import Path
from urllib.parse import urlencode, urlsplit

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

from .agent_tools import tools, account_tools, validate
from .agent_views import comments, provenance
from .compiler import Compiler, IMAGE, docker
from .store import splice, LOCK, Problem, Workspace, label, require, stamp, write

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
assets = Path(__file__).parent / 'static'
app.mount('/static', StaticFiles(directory=assets), name='static')
home = Path(os.getenv('BLACKTREE_HOME', '.blacktree')).resolve()
ws = Workspace(home/'projects')
origin = os.getenv('BLACKTREE_ORIGIN', 'https://localhost:8443').rstrip('/')
admin = os.getenv('BLACKTREE_ADMIN_ID', '')
sessions, flows = {}, {}
compiler = Compiler()


def accounts():
    path = home/'accounts.json'
    return json.loads(path.read_text()) if path.exists() else dict(users={}, keys={}, events=[])


def user_color(value):
    require(isinstance(value,str) and re.fullmatch(r'#[0-9a-fA-F]{6}',value), 'Choose a six-digit hex color')
    return value.lower()


def account_color(a, uid):
    saved=a.get('colors',{}).get(uid)
    if saved: return saved
    # Match the existing human contributor hue for accounts without a preference.
    h=0
    for ch in 'human:'+uid: h=(31*h+ord(ch)) & 0xffffffff
    return '#%02x%02x%02x' % tuple(round(c*255) for c in colorsys.hls_to_rgb(h%360/360,.32,.68))


def suggest_color(used):
    def rgb(value): return tuple(int(value[i:i+2],16) for i in (1,3,5))
    existing=[rgb(c) for c in set(used)]
    palette=['#236ba5','#ad452d','#19704b','#8148a3','#906321','#a23772','#197780','#5556aa']
    if all(c in used for c in palette):
        palette.extend('#%02x%02x%02x' % tuple(round(x*255) for x in colorsys.hls_to_rgb(h/360,.34,.65)) for h in range(360))
    def separation(c):
        candidate=rgb(c)
        return min((sum((x-y)**2 for x,y in zip(candidate,v)) for v in existing),default=0)
    return max(palette,key=separation)


def project_colors(p,a):
    ids={owner(p)['id'],*p.get('members',[])} | {e['actor']['id'] for e in p['events'] if e['actor']['kind']=='human'}
    return {i:p.get('user_colors',{}).get(i,account_color(a,i)) for i in ids}


def audit(a, who, action, target):
    a['events'].append(dict(time=stamp(), who=who, action=action, target=target))
    write(home/'accounts.json', a)


def digest(s):
    return hashlib.sha256(s.encode()).hexdigest()


@app.exception_handler(Problem)
async def problem(request, exc):
    return JSONResponse({'error':str(exc)}, status_code=exc.status)


@app.middleware('http')
async def headers(req, call_next):
    if (req.method == 'POST' and req.url.path != '/mcp' and req.headers.get('origin') != origin) or (req.headers.get('origin') not in (None, origin)):
        return JSONResponse({'error':'Unexpected origin'}, status_code=403)
    r = await call_next(req)
    r.headers.update({'Cache-Control':'no-store','X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer','Content-Security-Policy':"default-src 'self'; img-src 'self' blob:; frame-src 'self' blob:; object-src 'none'; frame-ancestors 'self'; base-uri 'none'"})
    return r


@app.get('/')
@app.get('/settings')
def index():
    return FileResponse(assets/'index.html')


def remember(cache, key, value, ttl):
    for k in list(cache):
        if cache[k][0] <= time.time():
            del cache[k]
    cache[key] = (time.time()+ttl, value)


@app.get('/login')
async def login(req: Request):
    # Set the host-only cookie on the host that will receive GitHub's callback.
    if req.url.hostname != urlsplit(origin).hostname:
        return RedirectResponse(origin+'/login', status_code=303)
    client = os.getenv('GITHUB_CLIENT_ID')
    require(admin.isdigit() and client and os.getenv('GITHUB_CLIENT_SECRET'), 'Configure GitHub OAuth and BLACKTREE_ADMIN_ID first.', 503)
    state, verifier = secrets.token_urlsafe(32), secrets.token_urlsafe(48)
    remember(flows, state, verifier, 600)
    params = dict(client_id=client, redirect_uri=origin+'/callback', state=state, code_challenge_method='S256', code_challenge=base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip('='))
    r = RedirectResponse('https://github.com/login/oauth/authorize?'+urlencode(params))
    r.set_cookie('__Host-flow', state, secure=True, httponly=True, samesite='lax', max_age=600)
    return r


@app.get('/callback')
async def callback(req: Request, code: str, state: str):
    cookie = req.cookies.get('__Host-flow')
    require(cookie, f'Login cookie missing or expired. Open {origin} in the same browser, allow site cookies, and start sign-in again.', 403)
    require(state == cookie, 'OAuth state mismatch. Start a fresh sign-in in one tab; do not reload an old callback.', 403)
    expiry, verifier = flows.pop(state, (0,None))
    require(expiry > time.time(), 'Login expired', 403)
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            token = await client.post('https://github.com/login/oauth/access_token', headers={'Accept':'application/json'}, data=dict(client_id=os.environ['GITHUB_CLIENT_ID'], client_secret=os.environ['GITHUB_CLIENT_SECRET'], code=code, code_verifier=verifier, redirect_uri=origin+'/callback'))
            user = await client.get('https://api.github.com/user', headers={'Authorization':'Bearer '+token.raise_for_status().json()['access_token']})
            profile = user.raise_for_status().json()
            uid, name = str(profile['id']), profile['login']
    except (httpx.HTTPError, KeyError, ValueError):
        raise Problem(403, 'GitHub authorization failed')
    with LOCK:
        a = accounts()
        require(uid == admin or uid in a['users'], 'Ask the administrator to invite your numeric GitHub ID', 403)
        a['users'][uid] = name
        audit(a, uid, 'login', name)
    key = secrets.token_urlsafe(32)
    remember(sessions, key, uid, 43200)
    r = RedirectResponse('/')
    r.delete_cookie('__Host-flow', secure=True, httponly=True)
    r.set_cookie('__Host-session', key, secure=True, httponly=True, samesite='strict', max_age=43200)
    return r


def human(req, a):
    exp, uid = sessions.get(req.cookies.get('__Host-session'), (0,None))
    require(exp > time.time() and uid in a['users'], 'Sign in with GitHub', 401)
    return dict(kind='human', id=uid, name=a.get('profiles',{}).get(uid,{}).get('display_name') or a['users'][uid])


async def body(req):
    buf = bytearray()
    async for chunk in req.stream():
        buf.extend(chunk)
        require(len(buf) <= 2_000_000, 'Request too large', 413)
    try:
        d = json.loads(buf)
    except ValueError:
        raise Problem(400,'Invalid JSON')
    require(isinstance(d, dict), 'Expected JSON object')
    return d


def owner(p):
    return p.get('owner',p['events'][0]['actor'])


def manager(p, uid):
    return uid in (admin, owner(p)['id'])


RIGHTS = ('read','write','comment','use_agent','add_user')
MEMBER_DEFAULT = RIGHTS[:4]
KEY_DEFAULT = RIGHTS[:3]
ACTION_RIGHT = {**dict.fromkeys(('edit_file','tree','save_picks','revert_revision','clone'),'write'),
                **dict.fromkeys(('comment','reply_comment','delete_comments'),'comment'),
                'new_key':'use_agent', 'member':'add_user'}


def grant(d, ceiling, default=()):
    requested=d.get('permissions',[r for r in default if r in ceiling])
    require(isinstance(requested,list) and all(r in RIGHTS for r in requested) and
            len(requested)==len(set(requested)), 'Invalid project permissions')
    require(not requested or 'read' in requested,'Read is required for other permissions')
    require(set(requested)<=set(ceiling),'Cannot grant permissions you do not have',403)
    return [r for r in RIGHTS if r in requested]


def member_rights(p,uid):
    if manager(p,uid):return set(RIGHTS)
    if uid not in p.get('members',[]):return set()
    return set(p.get('member_permissions',{}).get(uid,MEMBER_DEFAULT))


def rights(p,who):
    permitted=member_rights(p,who.get('owner',who['id']))
    if who['kind']=='agent':
        if 'use_agent' not in permitted:return set()
        if who.get('scope')!='account':
            if who.get('project')!=p['id']:return set()
            permitted.intersection_update(who.get('permissions',KEY_DEFAULT))
    return permitted


def allowed(p,who):
    return 'read' in rights(p,who)


def project(pid, who, action=None):
    p = ws.load(pid)
    permitted=rights(p,who)
    require('read' in permitted, 'Project not available',404)
    needed=ACTION_RIGHT.get(action,'read')
    require(needed in permitted,f'Project permission required: {needed}',403)
    return p


def projects(who):
    rows=[]
    for path in ws.root.glob('*/project.json'):
        p=json.loads(path.read_text())
        if allowed(p,who):
            last=next(e['time'] for e in reversed(p['events']) if e['action'] in ('edit','create project'))
            rows.append(dict(id=p['id'],name=p['name'],owner=owner(p),last_edit=last,permissions=sorted(rights(p,who)),
                             manage=(who['kind']=='human' or who.get('scope')=='account') and manager(p,who.get('owner',who['id']))))
    return sorted(rows,key=lambda row:row['last_edit'],reverse=True)


def operation(name, d, who):
    if name == 'list_projects':
        return projects(who)
    p = project(d['project'],who,name)
    if name=='get_compile_diagnostics': return latest_report(p['id'])
    if name == 'read_project':
        return p
    if name == 'edit_file':
        return ws.edit(p, d, who)
    if name == 'tree':
        return ws.tree(p,d,who)
    if name == 'comment':
        event=dict(action='comment',actor=who,text=label(d['text'],4000))
        if 'file' in d:
            require(d['file'] in p['files'],'Unknown file')
            doc=p['files'][d['file']];event.update(file=d['file'],revision=doc['revision'])
        if 'anchor' in d:
            require('file' in event and d.get('revision')==doc['revision'],'File changed; refresh before anchoring a comment',409)
            anchor=d['anchor'];require(isinstance(anchor,dict),'Invalid selection')
            start,end=anchor.get('start'),anchor.get('end')
            require(type(start) is int and type(end) is int and 0<=start<end<=len(doc['text']),'Invalid selection')
            event['anchor']=dict(start=start,end=end)
        ws.persist(p,event)
        return {'ok':True}
    if name=='reply_comment':
        root=d['comment_id'];events=p['events']
        require(type(root) is int and 0<=root<len(events) and events[root]['action']=='comment',
                'Choose an original comment')
        require(not any(e['action']=='delete comments' and root in e['ids'] for e in events),
                'This discussion is closed. Refresh the project to see current comments.',409)
        ws.persist(p,dict(action='reply',comment_id=root,actor=who,text=label(d['text'],4000)))
        return dict(ok=True,id=len(events)-1)
    if name=='delete_comments':
        uid=who.get('owner',who['id'])
        require(d.get('version')==len(p['events']),'Comments or document changed. Refresh and review the selection again.',409)
        ids=d.get('ids');require(isinstance(ids,list) and ids and all(type(i) is int and 0<=i<len(p['events']) for i in ids),'Select comments to delete')
        removed={i for e in p['events'] if e['action']=='delete comments' for i in e['ids']}
        for i in set(ids):
            e=p['events'][i];require(e['action']=='comment' and i not in removed,'Comment no longer available',409)
            a=e['actor'];can_delete=(manager(p,uid) or uid==a.get('owner',a.get('id'))) if who['kind']=='human' or who.get('scope')=='account' else a['kind']=='agent' and a['id']==who['id']
            require(can_delete,'Cannot delete another contributor’s comments',403)
        ws.persist(p,dict(action='delete comments',actor=who,ids=sorted(set(ids))))
        return {'ok':True}
    raise Problem(404, 'Unknown operation')


def github_user(value):
    username = label(value,40).removeprefix('@')
    require(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,38}',username),'Enter a valid GitHub username')
    try:
        r = httpx.get('https://api.github.com/users/'+username,timeout=6,
                      headers={'Accept':'application/vnd.github+json','User-Agent':'BlackTree'})
        require(r.status_code!=404,'No GitHub user found with that username',404)
        require(r.status_code not in (403,429),'GitHub lookup is rate-limited or unavailable; try later',503)
        r.raise_for_status()
        profile=r.json()
        require(profile['type']=='User','Choose a personal GitHub account, not an organization or bot')
        require(type(profile['id']) is int and profile['id']>0 and profile['login'].lower()==username.lower(),
                'GitHub could not confirm this account',502)
        return str(profile['id']),profile['login']
    except (httpx.HTTPError,ValueError,TypeError,AttributeError,KeyError) as exc:
        raise Problem(502,'GitHub could not verify the username; try again later') from exc


def revision_edits(p,path):
    edits=[]
    for index in range(len(p['events'])-1,-1,-1):
        event=p['events'][index]
        if event['action']=='rename':
            dest=event['destination']
            if path==dest or path.startswith(dest+'/'): path=event['file']+path[len(dest):]
        elif event['action']=='edit' and path==event['file']:
            edits.append((index,event))
            if event['base']==0: break
    return reversed(edits)


def revert_revision(p,d,who):
    path=d['file'];require(path in p['files'],'File not found',404)
    current=p['files'][path];target=d['revision']
    require(d.get('version')==len(p['events']),'Project changed. Refresh and review the revision before reverting.',409)
    require(type(target) is int and 1<=target<current['revision'],'Choose a prior revision')
    doc=revision_docs(p,path,[target])[target]
    write_restored(p,path,doc,who)


def revision_docs(p,path,wanted):
    require(path in p['files'],'File not found',404)
    require(all(type(r) is int and 1<=r<=p['files'][path]['revision'] for r in wanted),'Unknown file revision')
    docs={};doc=dict(text='',revision=0,spans=[])
    for index,event in revision_edits(p,path):
        doc=splice(doc,event['ops'],index)
        if 'restored_spans' in event: doc['spans']=event['restored_spans']
        if doc['revision'] in wanted: docs[doc['revision']]=doc
        if doc['revision']==max(wanted): break
    require(all(r in docs for r in wanted),'Revision history incomplete',409)
    return docs


def write_restored(p,path,doc,who):
    current=p['files'][path]
    # Keep common edges intact for comment anchors. Attribute the restored text
    # to its historical contributors, not to the user who clicked Revert.
    old,new=current['text'],doc['text'];start=0;a=len(old);b=len(new)
    while start<min(a,b) and old[start]==new[start]: start+=1
    while a>start and b>start and old[a-1]==new[b-1]: a-=1;b-=1
    ws.edit(p,dict(file=path,revision=current['revision'],mode='free',human_percent=0,ops=[dict(start=start,end=a,text=new[start:b])]),who,restored=doc)


def revision_view(p,d):
    path=d['file'];target=d['revision'];base=d.get('from_revision')
    docs=revision_docs(p,path,[target] if base is None else [target,base])
    if base is None: return docs[target]
    snapshots={r:doc['text'] for r,doc in docs.items()}
    if d.get('interactive'): return dict(changes=revision_changes(snapshots[base],snapshots[target]),target=snapshots[target])
    lines=difflib.unified_diff(snapshots[base].splitlines(True),snapshots[target].splitlines(True),
                               fromfile=f'Revision {base}',tofile=f'Revision {target}')
    return dict(diff=''.join(line if line.endswith('\n') else line+'\n\\ No newline at end of file\n' for line in lines))


def revision_changes(source,target):
    from itertools import accumulate
    a=source.splitlines(True);b=target.splitlines(True)
    apos=list(accumulate(map(len,a),initial=0));bpos=list(accumulate(map(len,b),initial=0))
    return [dict(a=apos[i],end_a=apos[j],b=bpos[k],end_b=bpos[l],before=''.join(a[i:j]),after=''.join(b[k:l]),
                 source_line=i+1,target_line=k+1) for tag,i,j,k,l in difflib.SequenceMatcher(None,a,b).get_opcodes() if tag!='equal']


def save_picks(p,d,who):
    require(d.get('version')==len(p['events']),'Project changed. Refresh and review the diff before saving.',409)
    path=d['file'];base=d['from_revision'];target=d['revision'];docs=revision_docs(p,path,[base,target]);a,b=docs[base],docs[target]
    changes=revision_changes(a['text'],b['text']);ids=d.get('picks')
    require(isinstance(ids,list) and ids and all(type(i) is int and 0<=i<len(changes) for i in ids) and len(ids)==len(set(ids)),'Invalid change selection')
    # Assemble forward-only slices from the two snapshots, preserving event IDs.
    spans=[];parts=[];length=0;cursors=[0,0]
    def append(doc,side,start,end):
        nonlocal length
        if start==end: return
        parts.append(doc['text'][start:end]);runs=doc['spans'];i=cursors[side]
        while i<len(runs) and runs[i]['end']<=start: i+=1
        while i<len(runs) and runs[i]['start']<end:
            run=runs[i];stop=length+min(run['end'],end)-start
            if spans and spans[-1]['event']==run['event']: spans[-1]['end']=stop
            else: spans.append(dict(start=length+max(run['start'],start)-start,end=stop,event=run['event']))
            if run['end']>end: break
            i+=1
        cursors[side]=i;length+=end-start
    pos=0
    for i in sorted(ids):
        c=changes[i];append(b,1,pos,c['b']);append(a,0,c['a'],c['end_a']);pos=c['end_b']
    append(b,1,pos,len(b['text']))
    write_restored(p,path,dict(text=''.join(parts),spans=spans,revision=target,picks=dict(source=base,target=target,changes=sorted(ids))),who)


def agent_identity(req,a):
    auth=req.headers.get('authorization','');key=a['keys'].get(digest(auth[7:])) if auth.startswith('Bearer ') else None
    require(key and (key.get('project') or key.get('scope')=='account') and key['owner'] in a['users'],'Valid agent key required',401)
    if key.get('scope')=='account':return dict(kind='agent',**key)
    permitted=key_rights(key,project_keys(a,key['project']))
    return {**key,'kind':'agent','permissions':sorted(permitted)}


def project_keys(a,pid):
    return {k['id']:k for k in a['keys'].values() if k.get('project')==pid}


def key_rights(key,keys):
    # A descendant cannot outlive or exceed an issuing project key.
    permitted=set(key.get('permissions',KEY_DEFAULT));issuer=key
    while issuer.get('parent'):
        issuer=keys.get(issuer['parent'])
        if not issuer or issuer['owner']!=key['owner'] or 'use_agent' not in issuer['permissions']:
            return set()
        permitted.intersection_update(issuer['permissions'])
    return permitted


def revoke_branch(a,pid,kid):
    children={}
    for key in project_keys(a,pid).values():
        children.setdefault(key.get('parent'),[]).append(key['id'])
    revoked=set();pending=[kid]
    while pending:
        current=pending.pop();revoked.add(current);pending.extend(children.get(current,[]))
    a['keys']={k:v for k,v in a['keys'].items() if v['id'] not in revoked}


def browser(req,name,d):
    return workspace_action(req,name,d,human)


def workspace_action(req,name,d,identify):
    if name=='file_revision':
        with LOCK:
            p=project(d['project'],identify(req,accounts()))
        return revision_view(p,d)
    verified = None
    if name in ('member','user') and 'username' in d and not d.get('remove'):
        with LOCK:
            who=identify(req,accounts());uid=who.get('owner',who['id'])
            if name=='user': require(uid==admin,'Not allowed to add users',403)
            else: project(d['project'],who,'member')
        # Do not hold the workspace lock during network I/O; check access again below.
        target,verified=github_user(d['username'])
        d={**d,'id':target}
    with LOCK:
        a = accounts()
        who = identify(req, a)
        uid = who.get('owner',who['id'])
        principal=dict(kind='human',id=uid,name=a.get('profiles',{}).get(uid,{}).get('display_name') or a['users'][uid])
        if name == 'overview':
            colors={i:account_color(a,i) for i in (a['users'] if uid==admin else [uid])}
            return dict(user=who, login=a['users'][uid], profile=a.get('profiles',{}).get(uid,{}), admin=uid==admin,
                        default_permissions=a.get('default_permissions',RIGHTS[:3]),
                        user_defaults=a.get('user_defaults',{}) if uid==admin else {},
                        users=a['users'] if uid==admin else {}, colors=colors,suggested_color=suggest_color(list(colors.values())),projects=projects(who), keys=[v for v in a['keys'].values() if v['owner']==uid])
        if name in ('read_project','tree','revert_revision','save_picks'):
            p=project(d['project'],who,name)
            if name=='tree': p=ws.tree(p,d,who)
            elif name=='revert_revision': revert_revision(p,d,who)
            elif name=='save_picks': save_picks(p,d,who)
            return {**p,'display_colors':project_colors(p,a),'permissions':sorted(rights(p,who))}
        if name=='new_account_key':
            require(who['kind']=='human' and d.get('confirm') is True,'Explicit browser authorization required',403)
            raw='bt_'+secrets.token_urlsafe(32);kid=secrets.token_hex(12)
            a['keys'][digest(raw)]=dict(scope='account',owner=uid,id=kid,name=label(d['name']))
            audit(a,uid,'delegate account key',kid);return dict(token=raw,id=kid)
        if name=='revoke_account_key':
            token=next((k for k,v in a['keys'].items() if v.get('scope')=='account' and v['owner']==uid and v['id']==d['id']),None)
            require(token,'Key not available',404);del a['keys'][token];audit(a,who['id'],'revoke account key',d['id']);return {'ok':True}
        if name == 'logout':
            sessions.pop(req.cookies['__Host-session'], None)
            audit(a, who['id'], 'logout', uid)
        elif name=='default_permissions':
            require(uid==admin,'Administrator required',403)
            target=d.get('id')
            if target is not None:
                require(target in a['users'] and target!=admin,'Choose a workspace member')
                defaults=a.setdefault('user_defaults',{})
                if d.get('inherit') is True:defaults.pop(target,None)
                else:
                    require('permissions' in d,'Choose permissions')
                    defaults[target]=grant(d,RIGHTS)
            else:
                require('permissions' in d and not d.get('inherit'),'Choose workspace permissions')
                a['default_permissions']=grant(d,RIGHTS)
            audit(a,who['id'],'change default permissions',dict(user=target,permissions=d.get('permissions')))
        elif name == 'user':
            require(uid == admin, 'Administrator required', 403)
            target = d['id']; require(re.fullmatch('[1-9][0-9]{0,19}', target) and target != admin, 'Invalid user ID')
            if d.get('remove'):
                a['users'].pop(target,None)
                a.get('user_defaults',{}).pop(target,None)
                a['keys'] = {k:v for k,v in a['keys'].items() if v['owner'] != target}
                for k,v in list(sessions.items()):
                    if v[1]==target: sessions.pop(k,None)
            else:
                if 'permissions' in d:
                    require(target not in a['users'],'Already invited; edit defaults in Settings')
                    a.setdefault('user_defaults',{})[target]=grant(d,RIGHTS)
                if target not in a['users']:
                    a.setdefault('colors',{})[target]=user_color(d['color']) if 'color' in d else suggest_color([account_color(a,i) for i in a['users']])
                if verified: a['users'][target]=verified
                else: a['users'].setdefault(target,'Invited')
            audit(a,who['id'],'remove user' if d.get('remove') else 'invite user',target)
        elif name=='user_color':
            target=d['id'];require(uid==admin or uid==target,'Administrator required',403)
            require(target in a['users'],'Unknown account');a.setdefault('colors',{})[target]=user_color(d.get('color'))
            audit(a,who['id'],'change user color',target)
        elif name == 'settings':
            github=d['github_id'].strip(); display=d['display_name'].strip(); sort=d['sort']
            require(not github or re.fullmatch('[1-9][0-9]{0,19}',github),'Enter a numeric GitHub contact ID')
            require(len(display)<=80 and sort in ('recent','name'),'Invalid profile settings')
            a.setdefault('profiles',{})[uid]=dict(github_id=github,display_name=display,sort=sort)
            audit(a,who['id'],'update profile',uid)
        elif name in ('access','member','rename_project','member_color','delete_project','new_key','revoke','member_permissions','key_permissions'):
            p=project(d['project'],who,name); pid=p['id']; manage=manager(p,uid) and (who['kind']=='human' or who.get('scope')=='account')
            if name=='access':
                appearance={}
                if d.get('include_permissions'):
                    appearance.update(permissions=sorted(rights(p,who)),manage=manage,
                        default_permissions=grant({},rights(p,who),a.get('default_permissions',RIGHTS[:3])),
                        member_permissions={k:sorted(member_rights(p,k)) for k in p.get('members',[])})
                if d.get('include_colors'):
                    colors=project_colors(p,a);appearance.update(colors=colors,suggested_color=suggest_color(list(colors.values())))
                keys=project_keys(a,pid);visible=[]
                for key in keys.values():
                    if not manage and not (key['id']==who['id'] if who.get('project') else key['owner']==uid):continue
                    if d.get('include_permissions'):
                        agent={**key,'kind':'agent','permissions':key_rights(key,keys)}
                        key={**key,'permissions':key.get('permissions',KEY_DEFAULT),
                             'effective_permissions':sorted(rights(p,agent))}
                    visible.append(key)
                return dict(members=[dict(id=k,name=a['users'].get(k,k)) for k in p.get('members',[])],
                            keys=visible,**appearance)
            if name=='member_permissions':
                require(manage,'Owner or administrator required',403)
                target=d['id'];require(target in p.get('members',[]) and not manager(p,target),'Not an editable member')
                require('permissions' in d,'Choose permissions')
                selected=grant(d,RIGHTS);p.setdefault('member_permissions',{})[target]=selected
                ws.persist(p,dict(action='change member permissions',actor=who,target=target,permissions=selected))
            elif name=='member':
                require(manage or (verified and not d.get('remove')),'Only managers can remove members or add by ID',403)
                target=d['id']; members=p.setdefault('members',[])
                require(target not in (owner(p)['id'],admin),'Owner and admin access is permanent')
                if d.get('remove'):
                    require(target in members,'Not a project member'); members.remove(target)
                    p.get('member_permissions',{}).pop(target,None)
                    a['keys']={k:v for k,v in a['keys'].items() if not (v.get('project')==pid and v['owner']==target)}
                    audit(a,who['id'],'remove project member and keys',dict(project=pid,user=target))
                else:
                    fallback=RIGHTS[:3] if d.get('use_defaults') else MEMBER_DEFAULT
                    defaults=a.get('user_defaults',{}).get(target,a.get('default_permissions',fallback))
                    selected=grant(d,rights(p,who),defaults)
                    if 'color' in d: color=user_color(d['color'])
                    if verified and manage and uid==admin and target not in a['users']:
                        a.setdefault('colors',{})[target]=color if 'color' in d else suggest_color([account_color(a,i) for i in a['users']])
                        a['users'][target]=verified
                        audit(a,who['id'],'invite user',target)
                    require(target in a['users'],'Ask the administrator to invite that GitHub ID to the workspace first')
                    require(target not in members,'Already a member'); members.append(target)
                    p.setdefault('member_permissions',{})[target]=selected
                    if 'color' in d: p.setdefault('user_colors',{})[target]=color
                    if verified and a['users'][target]!=verified:
                        a['users'][target]=verified
                        audit(a,who['id'],'verify GitHub username',target)
                ws.persist(p,dict(action='remove member' if d.get('remove') else 'add member',actor=who,target=target,permissions=p.get('member_permissions',{}).get(target,[])))
            elif name=='member_color':
                require(manage,'Owner or administrator required',403);target=d['id']
                require(target in [owner(p)['id'],*p.get('members',[])],'Not a project user')
                color=user_color(d.get('color'));p.setdefault('user_colors',{})[target]=color
                ws.persist(p,dict(action='change member color',actor=who,target=target,color=color))
            elif name=='rename_project':
                require(manage,'Owner or administrator required',403)
                old=p['name'];p['name']=label(d['name'])
                if old!=p['name']: ws.persist(p,dict(action='rename project',actor=who,previous=old,name=p['name']))
            elif name=='delete_project':
                require(manage,'Owner or administrator required',403)
                require(d.get('confirm')==p['name'],'Type the exact project name to confirm deletion')
                trash=home/'deleted-projects'; trash.mkdir(exist_ok=True)
                ws.repo(pid).rename(trash/pid)
                a['keys']={k:v for k,v in a['keys'].items() if v.get('project')!=pid}
                audit(a,who['id'],'delete project',pid)
            elif name=='new_key':
                raw='bt_'+secrets.token_urlsafe(32)
                item=dict(id=secrets.token_hex(12),name=label(d['name']),owner=uid,project=pid,
                          permissions=grant(d,rights(p,who),KEY_DEFAULT))
                if who.get('project'):item['parent']=who['id']
                a['keys'][digest(raw)]=item
                audit(a,who['id'],'create project key',dict(project=pid,key=item['id']))
                return {'token':raw,'id':item['id']}
            elif name=='key_permissions':
                require(manage,'Owner or administrator required',403)
                item=next((v for v in a['keys'].values() if v.get('project')==pid and v['id']==d['id']),None)
                require(item,'Key not available',404);require('permissions' in d,'Choose permissions')
                item['permissions']=grant(d,member_rights(p,item['owner']))
                audit(a,who['id'],'change key permissions',dict(project=pid,key=item['id'],permissions=item['permissions']))
            else:
                token=next((k for k,v in a['keys'].items() if v['id']==d['id'] and v.get('project')==pid and (manage or v['owner']==uid)),None)
                require(token,'Key not available',404);revoke_branch(a,pid,d['id'])
                audit(a,who['id'],'revoke key',d['id'])
        elif name == 'create':
            return {'id':ws.create(d['name'],who,principal=principal)}
        elif name == 'clone':
            source=project(d['project'],who,name)
            try:
                return {'id':ws.clone(source,d['name'],who,principal=principal)}
            except (OSError,subprocess.SubprocessError) as exc:
                raise Problem(503,'Could not copy the repository; the original is unchanged') from exc
        elif name == 'git':
            project(d['project'],who)
            return {'log':ws.git(d['project'],'log','-40','--format=%h %as %s')}
        elif name == 'push':
            require(uid == admin, 'Administrator required', 403)
            pid = d['project']; ws.load(pid)
            try:
                remote = ws.git(pid,'remote','get-url','--push','origin').strip()
                require(re.fullmatch(r'(https://github\.com/|git@github\.com:)[\w.-]+/[\w.-]+',remote), 'Configure a GitHub origin on the server first')
                subprocess.run(['git','-C',ws.repo(pid),'push','origin','HEAD:refs/heads/main'], env={**os.environ,'GIT_TERMINAL_PROMPT':'0','GIT_SSH_COMMAND':'ssh -o BatchMode=yes -o StrictHostKeyChecking=yes'},check=True,capture_output=True,timeout=30)
            except (subprocess.SubprocessError,OSError):
                raise Problem(422,'Push failed. Check the configured GitHub origin, server credential and branch history.')
            audit(a,who['id'],'push to GitHub',pid)
        else:
            return operation(name,d,who)
        return {'ok':True}


@app.post('/api/{name}')
async def api(name: str, req: Request):
    try:
        return await run_in_threadpool(browser,req,name,await body(req))
    except (KeyError, TypeError, ValueError):
        raise Problem(400,'Missing or invalid argument')


def report_path(pid):
    return home/'compile-reports'/(pid+'.json')


def latest_report(pid):
    path=report_path(pid)
    return json.loads(path.read_text()) if path.exists() else dict(status='not_compiled',diagnostics=[],revisions={})


viewer_cache={}
render_slots=BoundedSemaphore(2)


def build_project(pid,who,viewer=False):
    with LOCK:
        files=project(pid,who)['files']
    status=200;view=None
    try:
        if viewer: pdf,issues,view=compiler.compile(who,files,viewer=True)
        else: pdf,issues=compiler.compile(who,files)
        if pdf is None: status=422
    except Problem as exc:
        pdf=None;status=exc.status;issues=[dict(severity='error',message=str(exc),file=None,line=None,end_line=None)]
    report=dict(status='success' if pdf else 'failed',completed=stamp(),diagnostics=issues,revisions={f:v['revision'] for f,v in files.items()})
    with LOCK:
        path=report_path(pid);path.parent.mkdir(exist_ok=True);write(path,report)
        if view:
            token=secrets.token_urlsafe(24);view['token']=token
            if len(viewer_cache)>=16: viewer_cache.pop(next(iter(viewer_cache)))
            viewer_cache[token]=(pid,pdf,len(view['pages']))
    return (pdf,report,status,view) if viewer else (pdf,report,status)


@app.post('/preview/{pid}')
def preview(pid: str, req: Request):
    with LOCK: who=human(req,accounts())
    if req.headers.get('x-blacktree-viewer')=='1':
        pdf,report,status,view=build_project(pid,who,viewer=True)
        return JSONResponse(dict(report=report,pdf=base64.b64encode(pdf).decode() if pdf else None,viewer=view),status_code=status)
    pdf,report,status=build_project(pid,who)
    if req.headers.get('accept')=='application/json':
        return JSONResponse(dict(report=report,pdf=base64.b64encode(pdf).decode() if pdf else None),status_code=status)
    if not pdf: return JSONResponse(dict(error=next(x['message'] for x in report['diagnostics'] if x['severity']=='error'),report=report),status_code=status)
    return Response(pdf,media_type='application/pdf')


@app.post('/preview/{pid}/page/{token}/{page}')
def preview_page(pid:str,token:str,page:int,req:Request,thumbnail:bool=False):
    with LOCK:
        who=human(req,accounts())
    return render_page(pid,token,page,who,thumbnail)


def render_page(pid,token,page,who,thumbnail=False):
    with LOCK:
        project(pid,who);entry=viewer_cache.get(token)
        require(entry and entry[0]==pid,'Preview expired. Compile again.',404)
        _,pdf,count=entry;require(1<=page<=count,'Unknown PDF page',404)
    require(render_slots.acquire(blocking=False),'Viewer busy. Retry shortly.',429)
    try:
        result=docker('run','--rm','-i','--network=none','--read-only','--cap-drop=ALL','--security-opt=no-new-privileges',
                      '--user=65534:65534','--memory=384m','--cpus=1','--pids-limit=32','--tmpfs','/tmp:rw,noexec,nosuid,nodev,size=32m',
                      IMAGE,'timeout','20','pdftoppm','-png','-scale-to','160' if thumbnail else '1800','-singlefile','-f',str(page),'-l',str(page),'-',data=pdf,timeout=30)
        require(result.returncode==0 and result.stdout.startswith(b'\x89PNG'),'Could not render PDF page',422)
        return Response(result.stdout,media_type='image/png')
    except subprocess.TimeoutExpired as exc: raise Problem(504,'PDF page rendering timed out') from exc
    finally: render_slots.release()


@app.post('/mcp')
async def mcp(req: Request):
    d = await body(req)
    def dispatch():
        with LOCK:
            who=agent_identity(req,accounts())
            if who.get('scope')=='account':available=tools
            else:
                permitted=rights(ws.load(who['project']),who)
                available={n:t for n,t in tools.items() if n not in account_tools and
                           (n in ('list_projects','agent_guide') or ACTION_RIGHT.get(n,'read') in permitted)}
        method, ident = d.get('method'), d.get('id'); envelope = dict(jsonrpc='2.0',id=ident)
        if d.get('jsonrpc')!='2.0' or not isinstance(method,str):
            return dict(**envelope,error=dict(code=-32600,message='Invalid request'))
        if 'id' not in d: return Response(status_code=202)
        if method == 'initialize':
            result = dict(protocolVersion='2025-06-18',capabilities={'tools':{}},instructions='Call tools/list and agent_guide first. Project keys are scoped; account delegation is explicit.',serverInfo=dict(name='blacktree',version='0.1.0'))
        elif method == 'ping': result = {}
        elif method == 'tools/list': result = dict(tools=list(available.values()))
        elif method == 'tools/call':
            try:
                params=d['params']; name=params['name']; require(name in available,'Unknown or unauthorized tool')
                args=params.get('arguments',{})
                validate(args,tools[name]['inputSchema'])
                if name == 'compile_project':
                    pid=args['project']
                    if args.get('viewer'):
                        pdf,report,_,view=build_project(pid,who,viewer=True);report={**report,'viewer':view}
                    else: pdf,report,_=build_project(pid,who)
                    content=[dict(type='text',text=json.dumps(report,ensure_ascii=False))]
                    if pdf: content.insert(0,dict(type='resource',resource=dict(uri=f'blacktree://projects/{pid}/main.pdf',mimeType='application/pdf',blob=base64.b64encode(pdf).decode())))
                    result=dict(content=content,isError=not bool(pdf))
                elif name=='render_page':
                    png=render_page(args['project'],args['token'],args['page'],who,args.get('thumbnail',False)).body
                    result=dict(content=[dict(type='image',mimeType='image/png',data=base64.b64encode(png).decode())])
                else:
                    if name=='agent_guide': out=(Path(__file__).parent.parent/args.get('document','MCP.md')).read_text()
                    elif name in ('list_comments','inspect_provenance'):
                        with LOCK: p=project(args['project'],who)
                        if name=='list_comments': out=comments(p,args)
                        else:
                            doc=p['files'][args['file']] if 'revision' not in args else revision_view(p,args)
                            out=provenance(p,doc)
                    else: out=workspace_action(req,name,args,agent_identity)
                    result=dict(content=[dict(type='text',text=json.dumps(out,ensure_ascii=False))])
            except (Problem,KeyError,TypeError,ValueError) as exc:
                result=dict(isError=True,content=[dict(type='text',text=str(exc))])
        else: return dict(**envelope,error=dict(code=-32601,message='Unknown method'))
        return dict(**envelope,result=result)
    return await run_in_threadpool(dispatch)