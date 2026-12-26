"""Saved-state projections corresponding to the editor's comment and AI views."""


def comments(p,d):
    live={}
    for i,e in enumerate(p['events']):
        op=e['action']
        if op=='comment': live[i]={**e,'id':i,'range':e.get('anchor'),'replies':[]};continue
        if op=='reply':
            if e['comment_id'] in live: live[e['comment_id']]['replies'].append({**e,'id':i})
            continue
        if op=='delete comments':
            for idx in e['ids']: live.pop(idx,None)
        if op not in ('edit','delete','rename'): continue
        for c in live.values():
            r=c['range'];f=c.get('file')
            if not r: continue
            if op=='edit' and f==e['file']:
                for edit in e['ops']:
                    a,b,n=edit['start'],edit['end'],len(edit['text']);lo,hi=r['start'],r['end'];delta=n-b+a
                    if b<=lo: lo+=delta;hi+=delta
                    elif a>=hi: continue
                    elif a<=lo and b>=hi: r=None;break
                    else: lo=lo if lo<a else a+n;hi=hi+delta if hi>b else a
                    r=dict(start=lo,end=hi)
                c['range']=r
            elif f==e['file'] or f.startswith(e['file']+'/'):
                if op=='rename': c['file']=e['destination']+f[len(e['file']):]
                elif op=='delete': c['range']=None
    result=[]
    for c in live.values():
        scope='local' if c.get('anchor') else 'global';day=c['time'][:10];a=c['actor']
        if d.get('scope',scope)!=scope or d.get('file',c.get('file'))!=c.get('file'): continue
        if d.get('authors') and a['kind']+':'+a['id'] not in d['authors']:continue
        if d.get('from','')>day or d.get('through',day)<day:continue
        c['line']=p['files'][c['file']]['text'].count('\n',0,c['range']['start'])+1 if c['range'] else None
        result.append(c)
    return dict(version=len(p['events']),comments=sorted(result,key=lambda c:(bool(c.get('anchor')),c['id'])))


def provenance(p,doc):
    rows=[];weight=count=0
    def row():return dict(line=len(rows)+1,ai_percent=(2*weight+count)//(2*count) if count else None)
    for span in doc['spans']:
        e=p['events'][span['event']];kind=e['actor']['kind'];ai=100-e['human_percent'] if kind=='agent' else 0
        for ch in doc['text'][span['start']:span['end']]:
            if ch=='\n':rows.append(row());weight=count=0
            elif kind!='template':weight+=ai;count+=1
    rows.append(row());return dict(**doc,lines=rows,events={s['event']:p['events'][s['event']] for s in doc['spans']})