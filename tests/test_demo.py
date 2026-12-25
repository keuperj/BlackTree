from blacktree.demo import METHOD, seed
from blacktree.store import Workspace


def test_seed_demo(tmp_path):
    ws = Workspace(tmp_path)
    pid = seed(ws)
    p = ws.load(pid)
    spans = p['files'][METHOD]['spans']
    edits = [p['events'][s['event']] for s in spans]
    assert {(e['mode'], e['human_percent']) for e in edits} == {
        ('human', 100), ('polish', 90), ('guided', 55), ('free', 0)}
    assert len({e['actor']['id'] for e in edits if e['actor']['kind']=='agent'}) == 3
    assert len([e for e in p['events'] if e['action']=='comment']) == 4
    assert ws.git(pid,'status','--porcelain') == ''
    assert int(ws.git(pid,'rev-list','--count','HEAD')) == len(p['events'])
    assert seed(ws) != pid and ws.load(pid) == p