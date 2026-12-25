'use strict';
let cachedPaper=null, notes=[], positioned=[], railFrame=0;
// Outside-edge insertions stay outside the selection. A fully removed passage
// is detached rather than silently attached to replacement text.
function moveAnchor(r,op){if(!r)return null;const a=op.start,b=op.end,n=codeLength(op.text),delta=n-(b-a);
  if(b<=r.start)return {start:r.start+delta,end:r.end+delta};if(a>=r.end)return r;
  if(a<=r.start&&b>=r.end)return null;
  return {start:r.start<a?r.start:a+n,end:r.end>b?r.end+delta:a};
}
function commentIndex(){if(cachedPaper===p)return;cachedPaper=p;const live=new Map();
  p.events.forEach((e,id)=>{
    if(e.action==='comment'){live.set(id,{...e,id,range:e.anchor||null});return;}
    if(e.action==='delete comments'){for(const i of e.ids)live.delete(i);return;}
    if(!['edit','rename','delete'].includes(e.action))return;
    for(const c of live.values()){if(!c.anchor||!c.range)continue;
      if(e.action==='edit'&&c.file===e.file)c.range=e.ops.reduce(moveAnchor,c.range);
      else if(inside(c.file,e.file)){if(e.action==='rename')c.file=e.destination+c.file.slice(e.file.length);if(e.action==='delete')c.range=null;}
    }
  });notes=[...live.values()];
}
function sortNotes(list){return [...list].sort((a,b)=>($('commentSort').value==='author'?a.actor.name.localeCompare(b.actor.name):0)||a.id-b.id);}
function mayDelete(c){return overview.admin||overview.projects.find(x=>x.id===p.id)?.manage||overview.user.id===(c.actor.kind==='agent'?c.actor.owner:c.actor.id);}
function card(c){const box=node('div','');box.className='comment-card';box.append(node('strong',c.actor.name),node('time',new Date(c.time).toLocaleString()),node('p',c.text));if(mayDelete(c))box.append(control('delete','Delete comment by '+c.actor.name,()=>deleteDialogFor(c)));return box;}
function renderComments(){if(!p)return;commentIndex();const globals=sortNotes(notes.filter(c=>!c.anchor));$('comments').replaceChildren(...(globals.length?globals.map(card):[node('p','No global comments.')]));refreshCommentPositions();}
function refreshCommentPositions(){if(!file||!drafts[file]||$('commentsPanel').hidden){positioned=[];scheduleRail();return;}
  const d=drafts[file],starts=[0];let i=0;for(const ch of d.value){i++;if(ch==='\n')starts.push(i);}
  positioned=[];for(const c of notes){if(!c.range||c.file!==file)continue;const r=d.ops.reduce(moveAnchor,c.range);if(!r)continue;
    let l=0,h=starts.length;while(l+1<h){const mid=(l+h)>>1;if(starts[mid]<=r.start)l=mid;else h=mid;}positioned.push({c,line:l});
  }scheduleRail();
}
function scheduleRail(){if(!railFrame)railFrame=requestAnimationFrame(()=>{railFrame=0;alignCommentPanes();drawRail();selectionButton();});}
function alignCommentPanes(){const view=$('codeView'),rail=$('commentRail');let gap=0;
  if(p&&!$('work').hidden&&!view.hidden&&rail.offsetHeight&&!matchMedia('(max-width:680px)').matches){
    gap=Math.max(0,Math.ceil(rail.getBoundingClientRect().top-ed.getBoundingClientRect().top+(parseFloat(view.style.marginTop)||0)));
  }if((parseFloat(view.style.marginTop)||0)!==gap)view.style.marginTop=gap+'px';
}
function drawRail(){const rail=$('commentRail'),marks=$('railMarks');if(!p||rail.offsetHeight===0||$('inspectPanel').hidden===false){marks.replaceChildren();return;}
  const groups=new Map(),lh=parseFloat(getComputedStyle(ed).lineHeight),padding=parseFloat(getComputedStyle(ed).paddingTop);
  const desktop=!matchMedia('(max-width:680px)').matches;
  // Align to the actual editor top on desktop; pin lines to the rail on mobile.
  const base=(desktop?ed.getBoundingClientRect().top-rail.getBoundingClientRect().top:0)+padding-ed.scrollTop;
  const children=[];for(const {c,line} of positioned){if(!groups.has(line))groups.set(line,[]);groups.get(line).push(c);}
  for(const [line,list] of groups){const top=base+line*lh;if(top+lh<=0||top>=rail.clientHeight)continue;const sorted=sortNotes(list),first=sorted[0];
    const b=button(`L${line+1} · ${first.actor.name}: ${first.text}${list.length>1?' (+'+(list.length-1)+')':''}`,()=>{modal(`Comments · ${file} · line ${line+1}`);sorted.forEach(c=>panel.append(card(c)));});b.className='line-note';b.style.top=top+'px';b.title=sorted.map(c=>c.actor.name+': '+c.text).join('\n');children.push(b);
  }marks.replaceChildren(...children);
}
function selectionButton(){const b=$('selectionComment');if(!file||!p||$('work').hidden||$('codeView').hidden||ed.selectionStart===ed.selectionEnd||![ed,b].includes(document.activeElement)){b.hidden=true;return;}
  const at=ed.selectionDirection==='backward'?ed.selectionStart:ed.selectionEnd,style=getComputedStyle(ed),lh=parseFloat(style.lineHeight),prefix=ed.value.slice(0,at),line=prefix.split('\n').length-1;
  const y=line*lh+parseFloat(style.paddingTop)-ed.scrollTop;if(y+lh<0||y>=ed.clientHeight){b.hidden=true;return;}b.hidden=false;
  b.style.top=clamp(y+lh,0,Math.max(0,ed.clientHeight-b.offsetHeight))+'px';b.style.right='1rem';
}
for(const name of ['scroll','select','selectionchange','pointerup','keyup'])ed.addEventListener(name,scheduleRail);
document.addEventListener('selectionchange',scheduleRail);document.addEventListener('focusin',scheduleRail);new ResizeObserver(scheduleRail).observe($('commentRail'));
$('commentRail').addEventListener('wheel',e=>{if(e.deltaY){ed.scrollTop+=e.deltaY*(e.deltaMode===1?22:1);e.preventDefault();}},{passive:false});
$('commentSort').onchange=renderComments;
function commentDialog(){const f=file,id=p.id,d=drafts[f],selected=f&&!$('codeView').hidden&&ed.selectionStart!==ed.selectionEnd;
  const anchor=selected?{start:codeLength(ed.value.slice(0,ed.selectionStart)),end:codeLength(ed.value.slice(0,ed.selectionEnd))}:null;
  modal(anchor?'Comment on selected text':'Add global comment');
  panel.append(node('p',anchor?`${f} · “${ed.value.slice(ed.selectionStart,ed.selectionEnd).slice(0,150)}”`:'This comment applies to the whole project.'));
  if(anchor&&d.ops.length)panel.append(node('p','Posting this comment also saves your edits to this file.'));
  const form=node('form',''),label=node('label','Comment'),text=node('textarea','');text.required=true;text.maxLength=4000;text.rows=4;label.append(text);const send=decorate(node('button',''),'comment','Post comment');form.className='inline-action';form.append(label,send);panel.append(form);text.focus();
  form.onsubmit=e=>{e.preventDefault();if(send.disabled)return;send.disabled=true;local(async()=>{try{
    if(anchor&&d.ops.length)await saveActive();await api('comment',anchor?{project:id,file:f,anchor,revision:d.revision,text:text.value}:{project:id,text:text.value});
    p=await api('read_project',{project:id});dialog.close();selectSide('commentsTab');render();
  }finally{send.disabled=false;}})();};
}
bind('comment',commentDialog);bind('selectionComment',commentDialog);
async function removeNotes(ids,version){await api('delete_comments',{project:p.id,ids,version});p=await api('read_project',{project:p.id});dialog.close();render();}
function deleteDialogFor(c){const version=p.events.length;modal('Delete comment?');panel.append(node('p',`${c.actor.name}: ${c.text}`),control('delete','Confirm delete comment',local(()=>removeNotes([c.id],version))));}
function bulkDialog(){commentIndex();const permitted=notes.filter(mayDelete),version=p.events.length;modal('Manage comment deletion');panel.append(node('p','Across this project, select authors or an inclusive UTC date range. If both are set, both must match. Only comments you can delete are counted.'));
  const set=node('fieldset','');set.append(node('legend','Authors'));const check=[];for(const [id,a] of new Map(permitted.map(c=>[identity(c.actor),c.actor]))){const l=node('label',''),input=node('input','');input.type='checkbox';input.value=id;l.append(input,document.createTextNode(`${a.name} · ${id}`));set.append(l);check.push(input);}set.className='comment-authors';panel.append(set);
  function date(title){const l=node('label',title),i=node('input','');i.type='date';l.append(i);panel.append(l);return i;}
  const from=date('From (UTC)'),to=date('Through (UTC)'),summary=node('p',''),preview=node('div','');preview.className='bulk-preview';panel.append(summary,preview);let ids=[];
  const del=control('delete','Review deletion',()=>{const chosen=[...ids];modal('Confirm bulk deletion');panel.append(node('p',`Delete ${chosen.length} matching comment(s) from this project? Their audit history is retained.`),control('delete','Confirm bulk deletion',local(()=>removeNotes(chosen,version))));});panel.append(del);
  function update(){const authors=new Set(check.filter(i=>i.checked).map(i=>i.value)),valid=!from.value||!to.value||from.value<=to.value;
    const matches=sortNotes(permitted.filter(c=>{const day=c.time.slice(0,10);return valid&&(authors.size||from.value||to.value)&&(!authors.size||authors.has(identity(c.actor)))&&(!from.value||day>=from.value)&&(!to.value||day<=to.value);}));ids=matches.map(c=>c.id);summary.textContent=valid?`${ids.length} matching comment(s)`:'Start date must not follow end date.';del.disabled=!ids.length;preview.replaceChildren(...matches.map(c=>node('p',`${c.time.slice(0,10)} · ${c.actor.name} · ${c.text}`)));}
  for(const i of [...check,from,to])i.oninput=update;update();
}
bind('manageComments',bulkDialog);