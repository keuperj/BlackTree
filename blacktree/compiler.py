"""Per-principal Docker workers. No project, credentials or Docker socket mounts."""
import io
import os
import subprocess
import tarfile
import time
from dataclasses import dataclass
from pathlib import Path
from threading import Lock, Timer

from .store import Problem, filename, require

ROOT = Path(__file__).resolve().parent.parent
# Version the image so installations with the former minimal image rebuild once.
IMAGE = 'blacktree-tex:workspace-v1'
JOB = '''set -eu
dir=$(mktemp -d)
trap 'rm -rf "$dir"' EXIT
cd "$dir"
export HOME="$dir" TEXMFVAR="$dir/.tex-cache" openin_any=p openout_any=p
tar -xf -
latexmk -norc -pdf -no-shell-escape -interaction=nonstopmode -halt-on-error main.tex >compile.log 2>&1 || {
    if grep -Fqx 'No pages of output.' main.log && ! grep -q '^!' main.log; then
        echo 'No pages to preview. Add visible text to the document body in main.tex, save your edits, then compile again.' >&2
    else
        tail -c 3000 compile.log >&2
    fi
    exit 42
}
test -s main.pdf || { echo 'No PDF pages produced' >&2; exit 42; }
test "$(wc -c <main.pdf)" -le 16777216 || { echo 'PDF exceeds 16 MiB' >&2; exit 42; }
cat main.pdf
'''


def docker(*args, timeout=15, data=None):
    try:
        return subprocess.run(['docker', *args], input=data, capture_output=True, timeout=timeout)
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

    def compile(self,who,files):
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
            result = docker('exec','-i',w.cid,'sh','-c',JOB,data=data,timeout=self.timeout)
            reusable = result.returncode in (0,42)
            if result.returncode == 42:
                raise Problem(422,result.stderr[-3000:].decode(errors='replace') or 'Compile failed')
            require(result.returncode==0 and result.stdout.startswith(b'%PDF-'),'TeX worker stopped or returned invalid output',503)
            return result.stdout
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