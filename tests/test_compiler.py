import io
import subprocess
import tarfile

import pytest

from blacktree import compiler as c
from blacktree.store import Problem


def test_diagnostic_locations():
    log='''(./main.tex
(./chapters/one.tex
Package demo Warning: Something changed
(demo) on input line 3.
Overfull \\hbox (2.0pt too wide) in paragraph at lines 4--6
./chapters/one.tex:7: Undefined control sequence.
./chapters/one.tex:9: Missing $ inserted.
)
LaTeX Warning: There were undefined references.
Warning--empty year in sample
'''
    issues=c.parse_log(log,{'main.tex':{},'chapters/one.tex':{}})
    assert [x['severity'] for x in issues]==['warning','warning','error','error','warning','warning']
    assert [(x['line'],x['end_line']) for x in issues]==[(3,3),(4,6),(7,7),(9,9),(None,None),(None,None)]
    assert all(x['file']=='chapters/one.tex' for x in issues[:4])


def test_synctex_project_locations():
    from blacktree.pdfviewer import source_boxes
    files={'parts/text.tex':{'text':'one\ntwo'}}
    raw=b'Input:7:/tmp/job/./parts/text.tex\nInput:8:/usr/share/base.cls\n{2\n(7,2:657818,6578180:100,100,0\nx7,2:1315636,6578180\nx8,2:1315636,6578180\nx7,99:1315636,6578180\n}2\n'
    assert source_boxes(raw,files)==[[2,'parts/text.tex',2,10,91,10,12]]


def test_workers(monkeypatch):
    calls=[]; images=set(); live=set(); jobs=[]
    def fake(*args,timeout=15,data=None):
        calls.append(args); rc=0; output=b''
        if args[:2]==('image','inspect'): rc=int(not images)
        elif args[0]=='build': images.add(args[-2]); assert data.startswith(b'FROM ')
        elif args[0]=='run':
            cid=str(len(calls)); live.add(cid); output=cid.encode()
        elif args[0]=='inspect': output=b'true' if args[-1] in live else b'false'
        elif args[0]=='exec':
            cid=args[2]; assert cid in live
            with tarfile.open(fileobj=io.BytesIO(data)) as archive:
                text=archive.extractfile('main.tex').read(); jobs.append((cid,text))
            if text==b'slow': raise subprocess.TimeoutExpired(args,timeout)
            output=b'%PDF-test'
        elif args[0]=='rm': live.discard(args[-1])
        return subprocess.CompletedProcess(args,rc,output,b'')
    monkeypatch.setattr(c,'docker',fake); pool=c.Compiler()
    human=dict(kind='human',id='42'); agent=dict(kind='agent',id='42'); other=dict(kind='agent',id='43')
    def compile(who,text):return pool.compile(who,{'main.tex':{'text':text}})
    for who,text in [(human,'one'),(human,'two'),(agent,'three'),(other,'four')]:
        assert compile(who,text)==(b'%PDF-test',[])
    assert jobs[0][0]==jobs[1][0] and len(live)==3
    assert sum(a[0]=='build' for a in calls)==1
    with pytest.raises(Problem,match='timed out'): compile(human,'slow')
    assert jobs[0][0] not in live
    for key,w in list(pool.workers.items()): pool.expire(key,w.timer)
    assert not live and not pool.workers