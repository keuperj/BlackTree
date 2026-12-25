"""Single-process workspace store. All offsets are Unicode code points."""
import json
import os
import re
import subprocess
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock

LOCK = RLock()


class Problem(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def require(ok, message, status=400):
    if not ok:
        raise Problem(status, message)


def stamp():
    return datetime.now(timezone.utc).isoformat()


def write(path, obj):
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
    os.replace(tmp, path)


def label(value, limit=120):
    require(isinstance(value, str) and 0 < len(value.strip()) <= limit, 'Invalid or missing text')
    return value.strip()


def filename(value):
    require(isinstance(value, str) and len(value) < 201 and all(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*', p) for p in value.split('/')) and value.endswith(('.tex', '.bib', '.txt', '.sty', '.cls')), 'Use a relative LaTeX/text file path')
    return value


def splice(doc, ops, tag):
    require(isinstance(ops, list) and 0 < len(ops) <= 2000, 'Expected 1–2000 ordered edits')
    text, spans = doc['text'], doc['spans']
    for op in ops:
        a, b, ins = op['start'], op['end'], op['text']
        require(type(a) is int and type(b) is int and 0 <= a <= b <= len(text) and isinstance(ins, str), 'Invalid edit range')
        require(len(text) - (b-a) + len(ins) <= 250000, 'File too large')
        left, right = [], []
        for s in spans:
            if s['start'] < a:
                left.append({**s, 'end': min(a, s['end'])})
            if s['end'] > b:
                shift = len(ins) - (b-a)
                right.append({**s, 'start': max(b, s['start']) + shift, 'end': s['end'] + shift})
        spans = left + ([dict(start=a, end=a+len(ins), event=tag)] if ins else []) + right
        merged = []
        for s in spans:
            if merged and merged[-1]['event'] == s['event']:
                merged[-1]['end'] = s['end']
            else:
                merged.append(dict(s))
        spans = merged
        text = text[:a] + ins + text[b:]
    return dict(text=text, spans=spans, revision=doc['revision']+1)


class Workspace:
    def __init__(self, root):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def repo(self, pid):
        require(isinstance(pid, str) and re.fullmatch('[0-9a-f]{32}', pid), 'Unknown project', 404)
        return self.root / pid

    def load(self, pid):
        p = self.repo(pid) / 'project.json'
        require(p.is_file(), 'Unknown project', 404)
        return json.loads(p.read_text())

    def list(self):
        return [dict(id=p.parent.name, name=json.loads(p.read_text())['name']) for p in sorted(self.root.glob('*/project.json'))]

    def git(self, pid, *args):
        return subprocess.check_output(['git', '-c', 'user.name=BlackTree', '-c', 'user.email=workspace@localhost', '-C', self.repo(pid), *args], stderr=subprocess.PIPE, text=True, timeout=15)

    def persist(self, p, event):
        p['events'].append(dict(event, time=stamp()))
        write(self.repo(p['id'])/'project.json', p)
        self.git(p['id'], 'add', '--all')
        self.git(p['id'], 'commit', '-qm', f"{event['actor']['name']}: {event['action']} {event.get('file','')}")

    def create(self, name, actor):
        p = dict(id=uuid.uuid4().hex, name=label(name), files={}, events=[])
        self.repo(p['id']).mkdir()
        self.git(p['id'], 'init', '-q')
        self.persist(p, dict(action='create project', actor=actor))
        self.edit(p, dict(file='main.tex', revision=0, ops=[dict(start=0,end=0,text='\\documentclass{article}\n\\begin{document}\nStart writing here.\n\\end{document}\n')]), dict(kind='template', name='Starter template'))
        return p['id']

    def clone(self, source, name, actor):
        name = label(name)
        require(name != source['name'], 'Choose a new name for the copy')
        pid = uuid.uuid4().hex
        with tempfile.TemporaryDirectory(dir=self.root) as tmp:
            stage = Workspace(tmp)
            subprocess.run(['git','clone','--quiet','--no-local','--single-branch','--',
                            self.repo(source['id']),stage.repo(pid)],check=True,timeout=60)
            stage.git(pid,'remote','remove','origin')
            p = stage.load(pid)
            p.update(id=pid,name=name,owner=actor,members=[])
            stage.persist(p,dict(action='clone project',actor=actor,source=source['id']))
            stage.repo(pid).rename(self.repo(pid))
        return pid

    def edit(self, p, data, actor):
        f = filename(data['file'])
        doc = p['files'].get(f, dict(text='', spans=[], revision=0))
        require(type(data['revision']) is int and data['revision'] == doc['revision'], 'File changed; read the latest revision and rebase your edits.', 409)
        kind = actor['kind']
        mode, pct = kind, 100 if kind == 'human' else 0
        if kind == 'agent':
            mode, pct = data['mode'], data['human_percent']
            require(mode in ('polish','guided','free') and type(pct) is int and 0 <= pct <= 100 and (mode != 'free' or pct == 0), 'Invalid contribution declaration')
        event = dict(action='edit', file=f, actor=actor, mode=mode, human_percent=pct, ops=data['ops'], base=doc['revision'])
        new = splice(doc, data['ops'], len(p['events']))
        path = self.repo(p['id']) / 'source' / f
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(new['text'], encoding='utf8')
        p['files'][f] = new
        self.persist(p, event)
        return new