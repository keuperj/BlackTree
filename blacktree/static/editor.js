'use strict';
workspaceIcons.colors='M3 4h18v16H3z M9 4v16 M15 4v16';
let authorship=false, omitted=new Set(), choiceSignature='', escapeTab=false;
const codeLength=s=>Array.from(s).length;
function resetColors(){omitted.clear();choiceSignature='';escapeTab=false;}
function applyDraftSpan(spans,op){
  const {start:a,end:b,text}=op,n=codeLength(text),shift=n-(b-a),left=[],right=[];
  for(const s of spans){if(s.start<a)left.push({...s,end:Math.min(a,s.end)});if(s.end>b)right.push({...s,start:Math.max(b,s.start)+shift,end:s.end+shift});}
  if(n)left.push({start:a,end:a+n,event:-1});
  const out=[];for(const s of left.concat(right)){const prev=out.at(-1);if(prev&&prev.event===s.event)prev.end=s.end;else out.push(s);}return out;
}
function recordEdit(d,op){d.spans=applyDraftSpan(d.spans,op);d.ops.push(op);}

// Render plain text nodes, never HTML from the paper or a contributor profile.
function syntax(line,dest){
  const pattern=/\\(?:[A-Za-z@]+\*?|.)|%.*|\${1,2}|[{}\[\]&_^#]|\b\d+(?:\.\d+)?\b/g;
  let pos=0;for(const m of line.matchAll(pattern)){dest.append(line.slice(pos,m.index));const t=m[0],n=node('span',t);
    n.className=t[0]==='\\'?'tex-command':t[0]==='%'?'tex-comment':t[0]==='$'?'tex-math':/^\d/.test(t)?'tex-number':'tex-symbol';dest.append(n);pos=m.index+t.length;
  }dest.append(line.slice(pos));
}
function identity(a){return a.kind+':'+(a.id??a.name);}
function actorColor(key){if(key.startsWith('human:')){const color=p?.display_colors?.[key.slice(6)]||overview?.colors?.[key.slice(6)];if(color)return color;}let h=0;for(const c of key)h=(Math.imul(h,31)+c.codePointAt(0))>>>0;return `hsl(${h%360} 68% 32%)`;}
function legendFor(actors){
  const sig=JSON.stringify([...actors].map(([key,a])=>[key,a.name]));if(sig===choiceSignature)return;choiceSignature=sig;
  const items=[];for(const [key,a] of actors){const label=node('label',''),input=node('input','');input.type='checkbox';input.checked=!omitted.has(key);
    input.onchange=()=>{if(input.checked)omitted.delete(key);else omitted.add(key);paintEditor();};
    const swatch=node('i','');swatch.className='swatch';swatch.style.backgroundColor=actorColor(key);
    label.append(input,swatch,document.createTextNode(`${a.name} · ${a.kind}${a.id?' '+a.id:''}`));items.push(label);
  }$('actorChoices').replaceChildren(...items);
}
function syncCodeScroll(){const paint=$('paint');paint.scrollTop=ed.scrollTop;paint.scrollLeft=ed.scrollLeft;$('gutter').scrollTop=ed.scrollTop;}
function sizePaint(){if(!ed.clientWidth)return;const paint=$('paint');paint.style.width=ed.clientWidth+'px';paint.style.height=ed.clientHeight+'px';$('gutter').style.height=ed.clientHeight+'px';syncCodeScroll();}
ed.addEventListener('scroll',syncCodeScroll);new ResizeObserver(sizePaint).observe(ed);
function declaredAI(e){return e.actor.kind==='template'?null:e.actor.kind==='agent'?100-e.human_percent:0;}
function lineIndicator(i,weight,count){
  const pct=count?Math.round(weight/count):null, row=node('div',''),meter=node('span',''),fill=node('i','');
    row.title=`Line ${i+1}: ${pct===null?'no attributed text':pct+'% declared AI'}`;row.setAttribute('aria-label',row.title);meter.className='ai-meter';meter.classList.toggle('no-data',pct===null);fill.style.width=(pct??0)+'%';meter.append(fill);row.append(meter,document.createTextNode(String(i+1)));return row;
}
function paintEditor(){
  const visible=$('inspectPanel').hidden;show('colorLegend',visible&&authorship);$('colorMode').setAttribute('aria-pressed',String(authorship));$('colorMode').disabled=!visible;if(!visible)return;
  const d=revisionSession?.doc??drafts[file],lines=(d.value??d.text).split('\n'),spans=d.spans,actors=new Map(),paint=document.createDocumentFragment(),rows=document.createDocumentFragment();
  const draft={actor:overview.user,human_percent:100};let offset=0,index=0;
  for(let i=0;i<lines.length;i++){
    const line=lines[i],chars=Array.from(line),end=offset+chars.length;let weight=0,count=0;
    if(!authorship)syntax(line,paint);
    while(index<spans.length&&spans[index].end<=offset)index++;
    for(let j=index;j<spans.length&&spans[j].start<end;j++){
      const s=spans[j],e=s.event===-1?draft:p.events[s.event],a=e.actor,key=identity(a),start=Math.max(s.start,offset),stop=Math.min(end,s.end),len=stop-start;
      const ai=declaredAI(e);actors.set(key,a);
      if(ai!==null){weight+=len*ai;count+=len;}
      if(authorship){const n=node('span',chars.slice(start-offset,stop-offset).join(''));n.className=omitted.has(key)?'unselected-author':'auth-run '+(ai===null?'template-run':'heat'+Math.ceil(ai/25));n.style.borderBottomColor=actorColor(key);paint.append(n);}
    }
    rows.append(lineIndicator(i,weight,count));
    paint.append('\n');offset=end+1;
  }
  $('paint').replaceChildren(paint);$('gutterRows').replaceChildren(rows);if(authorship)legendFor(actors);sizePaint();refreshCommentPositions();
}
bind('colorMode',()=>{authorship=!authorship;paintEditor();});
ed.addEventListener('blur',()=>{escapeTab=false;});
ed.addEventListener('keydown',e=>{
  if(ed.readOnly)return;
  if(e.key==='Escape'){escapeTab=true;return;}if(e.key!=='Tab'){escapeTab=false;return;}
  if(escapeTab||e.ctrlKey||e.altKey||e.metaKey){escapeTab=false;return;}e.preventDefault();
  const d=drafts[file],text=ed.value,a=ed.selectionStart,b=ed.selectionEnd,dir=ed.selectionDirection;
  const first=text.lastIndexOf('\n',a-1)+1;let positions=[a];
  if(a!==b||e.shiftKey){positions=[a===0?0:first];for(let i=text.indexOf('\n',a);i!==-1&&i+1<b;i=text.indexOf('\n',i+1))positions.push(i+1);}
  let lo=a,hi=b;for(const at of positions.reverse()){
    const remove=e.shiftKey?(/^ {0,4}/.exec(text.slice(at))[0].length):0,ins=e.shiftKey?'':'    ';if(!remove&&!ins)continue;
    const start=codeLength(text.slice(0,at));recordEdit(d,{start,end:start+remove,text:ins});ed.setRangeText(ins,at,at+remove,'preserve');
    const adjust=x=>x<at?x:Math.max(at,x-remove)+ins.length;lo=adjust(lo);hi=adjust(hi);
  }
  ed.setSelectionRange(lo,hi,dir);d.value=ed.value;before=null;$('rev').textContent=`Revision ${d.revision}${d.ops.length?' · unsaved':''}`;paintEditor();
});