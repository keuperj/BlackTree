import base64
import hashlib
import json
import os
import re
import secrets
import subprocess
import tempfile
import time
from pathlib import Path
from threading import BoundedSemaphore
from urllib.parse import urlencode, urlsplit

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

from .store import LOCK, Problem, Workspace, label, require, stamp, write

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
assets = Path(__file__).parent / 'static'
app.mount('/static', StaticFiles(directory=assets), name='static')
home = Path(os.getenv('BLACKTREE_HOME', '.blacktree')).resolve()
ws = Workspace(home/'projects')
origin = os.getenv('BLACKTREE_ORIGIN', 'https://localhost:8443').rstrip('/')
admin = os.getenv('BLACKTREE_ADMIN_ID', '')
sessions, flows = {}, {}
slots = BoundedSemaphore(2)


def accounts():
    path = home/'accounts.json'
    return json.loads(path.read_text()) if path.exists() else dict(users={}, keys={}, events=[])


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
    r.headers.update({'Cache-Control':'no-store','X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer','Content-Security-Policy':"default-src 'self'; frame-src 'self' blob:; object-src 'none'; frame-ancestors 'self'; base-uri 'none'"})
    return r


@app.get('/')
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
    return dict(kind='human', id=uid, name=a['users'][uid])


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


def operation(name, d, who):
    if name == 'list_projects':
        return ws.list()
    p = ws.load(d['project'])
    if name == 'read_project':
        return p
    if name == 'edit_file':
        return ws.edit(p, d, who)
    if name == 'comment':
        require(d['file'] in p['files'], 'Unknown file')
        ws.persist(p, dict(action='comment', actor=who, file=d['file'], text=label(d['text'],4000), revision=p['files'][d['file']]['revision']))
        return {'ok':True}
    raise Problem(404, 'Unknown operation')


def browser(req, name, d):
    with LOCK:
        a = accounts()
        who = human(req, a)
        uid = who['id']
        if name == 'overview':
            return dict(user=who, admin=uid==admin, users=a['users'] if uid==admin else {}, projects=ws.list(), keys=[v for v in a['keys'].values() if v['owner']==uid])
        if name == 'logout':
            sessions.pop(req.cookies['__Host-session'], None)
            audit(a, uid, 'logout', uid)
        elif name == 'user':
            require(uid == admin, 'Administrator required', 403)
            target = d['id']; require(re.fullmatch('[1-9][0-9]{0,19}', target) and target != admin, 'Invalid user ID')
            if d.get('remove'):
                a['users'].pop(target,None)
                a['keys'] = {k:v for k,v in a['keys'].items() if v['owner'] != target}
                for k,v in list(sessions.items()):
                    if v[1]==target: sessions.pop(k,None)
            else:
                a['users'].setdefault(target,'Invited')
            audit(a,uid,'remove user' if d.get('remove') else 'invite user',target)
        elif name == 'new_key':
            raw = 'bt_'+secrets.token_urlsafe(32)
            item = dict(id=secrets.token_hex(12), name=label(d['name']), owner=uid)
            a['keys'][digest(raw)] = item
            audit(a,uid,'create key',item['id'])
            return {'token':raw}
        elif name == 'revoke':
            a['keys'] = {k:v for k,v in a['keys'].items() if not (v['owner']==uid and v['id']==d['id'])}
            audit(a,uid,'revoke key',d['id'])
        elif name == 'create':
            return {'id':ws.create(d['name'],who)}
        elif name == 'git':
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
            audit(a,uid,'push to GitHub',pid)
        else:
            return operation(name,d,who)
        return {'ok':True}


@app.post('/api/{name}')
async def api(name: str, req: Request):
    try:
        return await run_in_threadpool(browser,req,name,await body(req))
    except (KeyError, TypeError, ValueError):
        raise Problem(400,'Missing or invalid argument')


def compile_pdf(files):
    require(slots.acquire(blocking=False), 'Compiler busy', 429)
    try:
        with tempfile.TemporaryDirectory() as temp:
            os.chmod(temp, 0o755)
            for f, doc in files.items():
                path = Path(temp)/f
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(doc['text']); path.chmod(0o644)
                for parent in path.parents:
                    if parent == Path(temp): break
                    parent.chmod(0o755)
            cmd = ['docker','run','--rm','--pull=never','--network=none','--read-only','--cap-drop=ALL','--security-opt=no-new-privileges','--user=65534:65534','--memory=384m','--cpus=1','--pids-limit=64','--ulimit','cpu=20','--tmpfs','/tmp:rw,noexec,nosuid,size=32m,mode=1777','-v',temp+':/src:ro','-w','/src','--entrypoint','sh','blacktree-tex','-c','export HOME=/tmp; pdflatex -no-shell-escape -halt-on-error -interaction=batchmode -output-directory=/tmp main.tex >/dev/null && pdflatex -no-shell-escape -halt-on-error -interaction=batchmode -output-directory=/tmp main.tex >/dev/null && cat /tmp/main.pdf || { tail -c 2000 /tmp/main.log >&2; exit 1; }']
            proc = subprocess.run(cmd, capture_output=True, timeout=50)
            require(proc.returncode==0, proc.stderr[-2500:].decode(errors='replace') or 'Compile failed',422)
            return Response(proc.stdout, media_type='application/pdf')
    except (OSError,subprocess.TimeoutExpired):
        raise Problem(503,'Isolated compiler unavailable or timed out')
    finally:
        slots.release()


@app.post('/preview/{pid}')
def preview(pid: str, req: Request):
    with LOCK:
        human(req,accounts())
        files = ws.load(pid)['files']
    return compile_pdf(files)


def schema(props):
    return dict(type='object',properties=props,required=list(props),additionalProperties=False)


S, I = {'type':'string'}, {'type':'integer'}
tools = {name:dict(name=name,description=desc,inputSchema=schema(props)) for name,desc,props in [
    ('list_projects','List shared projects.',{}),
    ('read_project','Read files, revisions, provenance spans and chronological events.',dict(project=S)),
    ('comment','Add a file comment.',dict(project=S,file=S,text=S)),
    ('edit_file','Apply sequential Unicode code-point replacements. Revision 0 creates a file. Declare human input; free generation requires zero.',dict(project=S,file=S,revision=I,ops=dict(type='array',items=schema(dict(start=I,end=I,text=S))),mode=dict(enum=['polish','guided','free']),human_percent=dict(type='integer',minimum=0,maximum=100)))
]}


@app.post('/mcp')
async def mcp(req: Request):
    d = await body(req)
    def dispatch():
        with LOCK:
            a = accounts(); auth = req.headers.get('authorization','')
            key = a['keys'].get(digest(auth[7:])) if auth.startswith('Bearer ') else None
            require(key and key['owner'] in a['users'], 'Valid agent bearer key required',401)
            who = dict(kind='agent',**key)
            method, ident = d.get('method'), d.get('id'); envelope = dict(jsonrpc='2.0',id=ident)
            if d.get('jsonrpc')!='2.0' or not isinstance(method,str):
                return dict(**envelope,error=dict(code=-32600,message='Invalid request'))
            if 'id' not in d: return Response(status_code=202)
            if method == 'initialize':
                result = dict(protocolVersion='2025-06-18',capabilities={'tools':{}},serverInfo=dict(name='blacktree',version='0.1.0'))
            elif method == 'ping': result = {}
            elif method == 'tools/list': result = dict(tools=list(tools.values()))
            elif method == 'tools/call':
                try:
                    params=d['params']; name=params['name']; require(name in tools,'Unknown tool')
                    out=operation(name,params.get('arguments',{}),who)
                    result=dict(content=[dict(type='text',text=json.dumps(out,ensure_ascii=False))])
                except (Problem,KeyError,TypeError,ValueError) as exc:
                    result=dict(isError=True,content=[dict(type='text',text=str(exc))])
            else: return dict(**envelope,error=dict(code=-32601,message='Unknown method'))
            return dict(**envelope,result=result)
    return await run_in_threadpool(dispatch)