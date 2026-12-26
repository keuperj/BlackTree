"""Per-principal Docker workers. No project, credentials or Docker socket mounts."""
import io
import json
import os
import re
import subprocess
import tarfile
import time
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from threading import Lock, Timer

from .pdfviewer import source_boxes
from .diagnostics import parse_log
from .store import Problem, filename, require

ROOT = Path(__file__).resolve().parent.parent
# Version the image so installations with the former minimal image rebuild once.
IMAGE = 'blacktree-tex:viewer-v2'
JOB = '''set -eu
dir=$(mktemp -d)
trap 'rm -rf "$dir"' EXIT
cd "$dir"
export HOME="$dir" TEXMFVAR="$dir/.tex-cache" openin_any=p openout_any=p
tar -xf -
rc=0
latexmk -norc -synctex=-1 -pdf -no-shell-escape -interaction=nonstopmode -file-line-error main.tex >compile.log 2>&1 || rc=$?
if test -f main.log; then cat main.log >&2; else cat compile.log >&2; fi
if test -f main.blg; then cat main.blg >&2; fi
if test "$rc" != 0; then tail -n 12 compile.log >&2; exit 42; fi
test -s main.pdf || { echo 'No PDF pages produced' >&2; exit 42; }
test "$(wc -c <main.pdf)" -le 16777216 || { echo 'PDF exceeds 16 MiB' >&2; exit 42; }
if test "${1:-}" = viewer; then
  pages=$(pdfinfo main.pdf | awk '/^Pages:/ {print $2}')
  pdfinfo -f 1 -l "$pages" main.pdf | grep -E '^Page +[0-9]+ size:' > sizes.txt
  test -f main.synctex || : >main.synctex
  test "$(wc -c <main.synctex)" -le 16777216 || : >main.synctex
  printf '%s %s\\n' "$(wc -c <main.pdf)" "$(wc -c <sizes.txt)"
  cat main.pdf sizes.txt main.synctex
else cat main.pdf; fi
'''


@lru_cache(maxsize=1)
def docker_command():
    mode=os.getenv('BLACKTREE_DOCKER_MODE','default')
    require(mode in ('default','rootless'),'BLACKTREE_DOCKER_MODE must be default or rootless',503)
    if mode=='default': return ('docker',)
    # Pin every command, including idle cleanup and PDF rendering, to the
    # selected endpoint. Do not retry on the system daemon if it is down.
    if context:=os.getenv('DOCKER_CONTEXT'):
        command=('docker','--context',context)
    else:
        host=os.getenv('DOCKER_HOST')
        if not host:
            runtime=Path(os.getenv('XDG_RUNTIME_DIR') or f'/run/user/{os.getuid()}')
            require(runtime.is_absolute(),'XDG_RUNTIME_DIR must be absolute',503)
            host='unix://'+str(runtime/'docker.sock')
        command=('docker','--host',host)
    info=subprocess.run([*command,'info','--format','{{json .}}'],capture_output=True,timeout=15)
    checked(info,'Cannot reach rootless Docker; start the user daemon or check DOCKER_CONTEXT / DOCKER_HOST')
    try: caps=json.loads(info.stdout)
    except ValueError as exc: raise Problem(503,'Cannot read rootless Docker capabilities') from exc
    require('name=rootless' in caps.get('SecurityOptions',[]),'Selected Docker daemon is not rootless',503)
    require(str(caps.get('CgroupVersion'))=='2' and caps.get('CgroupDriver')=='systemd'
            and all(caps.get(key) for key in ('MemoryLimit','PidsLimit','CpuCfsQuota','CpuCfsPeriod')),
            'Rootless Docker requires cgroup v2 with systemd and delegated memory, pids and cpu controllers',503)
    return command


def docker(*args, timeout=15, data=None):
    try:
        return subprocess.run([*docker_command(), *args], input=data, capture_output=True, timeout=timeout)
    except OSError as exc:
        raise Problem(503,'Docker CLI unavailable to the BlackTree server') from exc


def checked(result, message):
    require(result.returncode == 0, message + ': ' + result.stderr[-2500:].decode(errors='replace'),503)
    return result.stdout.decode().strip()


def snapshot(files):
    require('main.tex' in files, 'Project needs a main.tex',422)
    out = io.BytesIO()
    with tarfile.open(fileobj=out,mode='w') as archive:
        for name,doc in files.items():
            item = tarfile.TarInfo(filename(name)); data = doc['text'].encode()
            require(out.tell()+len(data) < 16*1024**2,'Project exceeds compile input limit',413)
            item.size = len(data); archive.addfile(item,io.BytesIO(data))
    return out.getvalue()


@dataclass
class Worker:
    cid: str
    expires: float
    timer: Timer | None = None


class Compiler:
    def __init__(self):
        self.timeout = max(1,int(os.getenv('BLACKTREE_COMPILE_TIMEOUT','90')))
        self.idle = max(1,int(os.getenv('BLACKTREE_COMPILER_IDLE','300')))
        self.lock, self.build_lock = Lock(), Lock()
        self.workers, self.active = {}, set()

    def image(self):
        with self.build_lock:
            image = docker('image','inspect',IMAGE)
            if image.returncode:
                checked(docker('info','--format','{{.ServerVersion}}'), 'Cannot reach Docker daemon')
                # Empty build context: never send workspace data to the daemon.
                checked(docker('build','-q','-t',IMAGE,'-',data=(ROOT/'Dockerfile.tex').read_bytes(),timeout=3600), 'Could not build TeX image')

    def remove(self, key):
        worker = self.workers.pop(key,None)
        if worker:
            if worker.timer: worker.timer.cancel()
            docker('rm','-f',worker.cid)

    def expire(self,key,token):
        with self.lock:
            worker = self.workers.get(key)
            if worker and worker.timer is token and key not in self.active:
                self.remove(key)

    def worker(self,key):
        with self.lock:
            w = self.workers.get(key)
            if w and w.expires > time.monotonic()+self.timeout+20:
                if docker('inspect','--format','{{.State.Running}}',w.cid).stdout.strip()==b'true':
                    return w
            self.remove(key)
            if len(self.workers)>=16:
                spare = next((k for k in self.workers if k not in self.active),None)
                if spare: self.remove(spare)
            # PID 1 also expires if BlackTree is killed before its idle timer runs.
            lifetime = max(self.idle*4,self.timeout*2+60)
            start = time.monotonic()
            cid = checked(docker('run','-d','--rm','--pull=never','--label','blacktree.role=compiler',
                '--network=none','--read-only','--cap-drop=ALL','--security-opt=no-new-privileges',
                '--user=65534:65534','--memory=768m','--cpus=1','--pids-limit=64',
                '--tmpfs','/tmp:rw,noexec,nosuid,nodev,size=128m,mode=1777',IMAGE,'sleep',str(lifetime)), 'Could not start TeX worker')
            w = self.workers[key] = Worker(cid,start+lifetime)
            return w

    def compile(self,who,files,*,viewer=False):
        key = (who['kind'],who['id'])
        with self.lock:
            require(key not in self.active and len(self.active)<2, 'Compiler busy; retry shortly',429)
            self.active.add(key)
            if key in self.workers and self.workers[key].timer: self.workers[key].timer.cancel()
        reusable = False
        try:
            data = snapshot(files)
            self.image()
            w = self.worker(key)
            result = docker('exec','-i',w.cid,'sh','-c',JOB,'job',*(['viewer'] if viewer else []),data=data,timeout=self.timeout)
            reusable = result.returncode in (0,42)
            require(result.returncode in (0,42),'TeX worker stopped unexpectedly',503)
            log=result.stderr.decode(errors='replace');issues=parse_log(log,files)
            if result.returncode==42:
                if not any(x['severity']=='error' for x in issues):
                    message='No pages to preview.' if 'No pages of output.' in log else (log.strip().splitlines() or ['Compilation failed'])[-1]
                    issues.append(dict(severity='error',message=message,file=None,line=None,end_line=None))
                return (None,issues,None) if viewer else (None,issues)
            if viewer:
                header,body=result.stdout.split(b'\n',1);size,meta=map(int,header.split());pdf=body[:size]
                require(pdf.startswith(b'%PDF-'),'Invalid compiled PDF',503)
                pages=[[float(w),float(h)] for w,h in re.findall(rb'Page +\d+ size:\s+([\d.]+) x ([\d.]+)',body[size:size+meta])]
                require(pages,'Missing PDF page dimensions',503)
                return pdf,issues,dict(pages=pages,boxes=source_boxes(body[size+meta:],files))
            require(result.stdout.startswith(b'%PDF-'),'TeX worker returned invalid output',503)
            return result.stdout,issues
        except subprocess.TimeoutExpired as exc:
            raise Problem(504,'TeX image build timed out' if 'build' in exc.cmd else 'TeX worker timed out; retry with a fresh worker') from exc
        finally:
            with self.lock:
                self.active.remove(key)
                w = self.workers.get(key)
                if w and reusable:
                    timer = Timer(self.idle,lambda:self.expire(key,timer)); timer.daemon=True
                    w.timer = timer; timer.start()
                else:
                    self.remove(key)