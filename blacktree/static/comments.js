'use strict';
let cachedPaper=null, notes=[], positioned=[], railFrame=0;
// Outside-edge insertions stay outside the selection. A fully removed passage
// is detached rather than silently attached to replacement text.
function moveAnchor(r,op){if(!r)return null;const a=op.start,b=op.end,n=codeLength(op.text),delta=n-(b-a);
  if(b<=r.start)return {start:r.start+delta,end:r.end+delta};if(a>=r.end)return r;
  if(a<=r.start&&b>=r.end)return null;
  return {start:r.start<a?r.start:a+n,end:r.end>b?r.end+delta:a};
}
const replyDrafts=new Map();
function commentIndex(){if(cachedPaper===p)return;if(cachedPaper?.id!==p.id){criteria=blankCriteria();selectedNote=null;replyDrafts.clear();}cachedPaper=p;const live=new Map();
  p.events.forEach((e,id)=>{
    if(e.action==='comment'){live.set(id,{...e,id,range:e.anchor||null,replies:[]});return;}
    if(e.action==='reply'){live.get(e.comment_id)?.replies.push(e);return;}
    if(e.action==='delete comments'){for(const i of e.ids)live.delete(i);return;}
    if(!['edit','rename','delete'].includes(e.action))return;
    for(const c of live.values()){if(!c.anchor||!c.range)continue;
      if(e.action==='edit'&&c.file===e.file)c.range=e.ops.reduce(moveAnchor,c.range);
      else if(inside(c.file,e.file)){if(e.action==='rename')c.file=e.destination+c.file.slice(e.file.length);if(e.action==='delete')c.range=null;}
    }
  });notes=[...live.values()];
  for(const id of replyDrafts.keys())if(!live.has(id))replyDrafts.delete(id);
}
const blankCriteria=()=>({authors:[],from:'',to:'',scope:'all'});
let criteria=blankCriteria(),selectedNote=null,sortBy='time',syncPoints=[],layoutFrame=0;
Object.assign(workspaceIcons,{clock:'M12 2a10 10 0 1 0 .1 0 M12 6v6l4 2',filter:'M2 4h20l-8 9v6l-4 2v-8z',resolved:'M3 12l6 6L21 5'});
function matches(c,q){const day=c.time.slice(0,10);return (!q.authors.length||q.authors.includes(identity(c.actor)))&&(!q.from||day>=q.from)&&(!q.to||day<=q.to)&&(q.scope==='all'||q.scope===(c.anchor?'local':'global'));}
function limited(q){return !!(q.authors.length||q.from||q.to||q.scope!=='all');}
function compare(a,b){return (sortBy==='author'?a.actor.name.localeCompare(b.actor.name):0)||a.id-b.id;}
function mayDelete(c){return overview.admin||overview.projects.find(x=>x.id===p.id)?.manage||overview.user.id===(c.actor.kind==='agent'?c.actor.owner:c.actor.id);}
function thread(c,box){
  const project=p.id,session=drafts;
  const state=replyDrafts.get(c.id)??{text:'',sending:false};
  replyDrafts.set(c.id,state);
  if(c.replies.length){
    const list=node('ol','');list.className='comment-replies';list.setAttribute('aria-label','Replies');list.tabIndex=0;
    for(const reply of c.replies){
      const item=node('li',''),author=node('strong',reply.actor.name);
      author.title=identity(reply.actor);author.style.color=actorColor(author.title);
      item.append(author,node('time',new Date(reply.time).toLocaleString()),node('p',reply.text));list.append(item);
    }
    box.append(list);requestAnimationFrame(()=>{list.scrollTop=list.scrollHeight;});
  }
  if(!can('comment'))return;
  const form=node('form',''),input=node('textarea',''),send=node('button','Reply');
  form.className='reply-form';input.rows=2;input.required=true;input.maxLength=4000;
  input.placeholder='Write a reply…';input.setAttribute('aria-label','Write a reply');input.value=state.text;
  input.oninput=()=>{state.text=input.value;};input.disabled=send.disabled=state.sending;
  form.append(input,send);box.append(form);
  form.onsubmit=e=>{
    e.preventDefault();if(state.sending||!input.value.trim())return;
    state.sending=input.disabled=send.disabled=true;
    action(async()=>{
      try{
        await api('reply_comment',{project,comment_id:c.id,text:input.value});
        state.text='';
        const next=await api('read_project',{project});
        if(session===drafts&&next.events.length>=p.events.length)p=next;
      }finally{
        state.sending=false;
        if(session===drafts){renderComments();if(selectedNote===c.id)revealReply(c.id);}
      }
    })();
  };
}
function revealReply(id){
  requestAnimationFrame(()=>{
    const form=$('commentRail').querySelector(`[data-note="${id}"] .reply-form`);
    if(form){form.scrollIntoView({block:'nearest'});form.querySelector('textarea').focus({preventScroll:true});}
  });
}
function card(c,line){const box=node('div',''),name=node('strong',c.actor.name),color=actorColor(identity(c.actor));box.className='comment-card';box.dataset.note=c.id;box.style.borderLeftColor=color;name.style.color=color;name.title=identity(c.actor);
  const pick=button('',()=>pickNote(c));pick.className='pick-note';pick.setAttribute('aria-pressed',String(c.id===selectedNote));pick.append(name,node('small',line==null?'Global':`Line ${line+1}`),node('time',new Date(c.time).toLocaleString()),node('span',c.text));box.append(pick);
  if(c.replies.length)pick.append(node('small',`${c.replies.length} ${c.replies.length===1?'reply':'replies'}`));
  if(c.id===selectedNote)thread(c,box);
  if(c.id===selectedNote&&can('comment')&&mayDelete(c)){box.append(control('resolved','Resolve comment',()=>removeNotes([c.id],p.events.length)),control('delete','Delete comment by '+c.actor.name,()=>deleteDialogFor(c)));}return box;
}
function pickNote(c){selectedNote=c.id;const pos=positioned.find(v=>v.c.id===c.id);
  if(pos){const lh=parseFloat(getComputedStyle(ed).lineHeight),top=pos.line*lh;if(top<ed.scrollTop||top+lh>ed.scrollTop+ed.clientHeight)ed.scrollTop=Math.max(0,top-ed.clientHeight/3);}
  renderComments();revealReply(c.id);
}
function markPassage(range){const paint=$('paint');for(const m of paint.querySelectorAll('mark.note-passage'))m.replaceWith(document.createTextNode(m.textContent));
  if(!range)return;const chars=Array.from(ed.value),start=chars.slice(0,range.start).join('').length,end=start+chars.slice(range.start,range.end).join('').length;
  const walker=document.createTreeWalker(paint,NodeFilter.SHOW_TEXT),runs=[];let n,offset=0;
  while((n=walker.nextNode())&&offset<end){const stop=offset+n.length;if(stop>start&&offset<end&&n.length)runs.push([n,Math.max(0,start-offset),Math.min(n.length,end-offset)]);offset=stop;}
  for(const [text,a,b] of runs){if(b<text.length)text.splitText(b);const part=a?text.splitText(a):text,m=node('mark',part.data);m.className='note-passage';part.replaceWith(m);}
}
function renderComments(){if(!p)return;commentIndex();refreshCommentPositions();}
function refreshCommentPositions(){if(!p)return;commentIndex();if($('commentsPanel').hidden){markPassage(null);return;}
  const d=drafts[file],starts=[0];let i=0;for(const ch of d?.value||''){i++;if(ch==='\n')starts.push(i);}
  positioned=[];const globals=[];for(const c of notes){if(!matches(c,criteria))continue;if(!c.anchor){globals.push(c);continue;}if(revisionSession||!d||!c.range||c.file!==file)continue;
    const r=d.ops.reduce(moveAnchor,c.range);if(!r)continue;let l=0,h=starts.length;while(l+1<h){const mid=(l+h)>>1;if(starts[mid]<=r.start)l=mid;else h=mid;}positioned.push({c,line:l,r});}
  positioned.sort((a,b)=>a.line-b.line||compare(a.c,b.c));if(!globals.some(c=>c.id===selectedNote)&&!positioned.some(x=>x.c.id===selectedNote))selectedNote=null;
  $('comments').replaceChildren(...globals.sort(compare).map(c=>card(c,null)));$('railMarks').replaceChildren(...positioned.map(x=>card(x.c,x.line)));
  if(!globals.length&&!positioned.length)$('comments').append(node('p',limited(criteria)?'No matching comments.':'No comments here yet.'));
  $('filterComments').setAttribute('aria-pressed',String(limited(criteria)));markPassage(positioned.find(x=>x.c.id===selectedNote)?.r);queueLayout();
}
function queueLayout(){if(!layoutFrame)layoutFrame=requestAnimationFrame(()=>{layoutFrame=0;layoutNotes();});}
function layoutNotes(){const rail=$('commentRail'),marks=$('railMarks');if(!rail.clientHeight)return;
  const lh=parseFloat(getComputedStyle(ed).lineHeight),offset=marks.offsetTop,head=ed.getBoundingClientRect().top-rail.getBoundingClientRect().top+8;
  let bottom=0;syncPoints=[[0,0]];for(let i=0;i<positioned.length;i++){const el=marks.children[i];if(!el)continue;const y=positioned[i].line*lh,top=Math.max(bottom,y+head-offset);el.style.top=top+'px';bottom=top+el.offsetHeight+3;
    if(y>syncPoints.at(-1)[0])syncPoints.push([y,Math.max(syncPoints.at(-1)[1],offset+top-head)]);}
  marks.style.height=(positioned.length?Math.max(bottom,ed.scrollHeight-offset):0)+'px';syncColumn();
}
function syncColumn(){if(!positioned.length||!syncPoints.length||$('commentsPanel').hidden)return;const y=ed.scrollTop;let last=syncPoints[0],target=y;
  for(const next of syncPoints.slice(1)){if(next[0]>y){target=last[1]+(y-last[0])*(next[1]-last[1])/(next[0]-last[0]);break;}last=next;target=last[1]+y-last[0];}$('commentRail').scrollTop=target;
}
function scheduleRail(){if(!railFrame)railFrame=requestAnimationFrame(()=>{railFrame=0;selectionButton();});}
function selectionButton(){const b=$('selectionComment');if(revisionSession||!file||!p||!can('comment')||$('work').hidden||$('codeView').hidden||ed.selectionStart===ed.selectionEnd||![ed,b].includes(document.activeElement)){b.hidden=true;return;}
  const at=ed.selectionDirection==='backward'?ed.selectionStart:ed.selectionEnd,style=getComputedStyle(ed),lh=parseFloat(style.lineHeight),prefix=ed.value.slice(0,at),line=prefix.split('\n').length-1;
  const y=line*lh+parseFloat(style.paddingTop)-ed.scrollTop;if(y+lh<0||y>=ed.clientHeight){b.hidden=true;return;}b.hidden=false;
  b.style.top=clamp(y+lh,0,Math.max(0,ed.clientHeight-b.offsetHeight))+'px';b.style.right='1rem';
}
for(const name of ['scroll','select','selectionchange','pointerup','keyup'])ed.addEventListener(name,scheduleRail);
document.addEventListener('selectionchange',scheduleRail);document.addEventListener('focusin',scheduleRail);new ResizeObserver(scheduleRail).observe($('commentRail'));
ed.addEventListener('scroll',syncColumn);new ResizeObserver(queueLayout).observe($('commentRail'));
for(const [id,mode] of [['sortAuthor','author'],['sortTime','time']])bind(id,()=>{sortBy=mode;$('sortAuthor').setAttribute('aria-pressed',String(mode==='author'));$('sortTime').setAttribute('aria-pressed',String(mode==='time'));renderComments();});
function commentDialog(){const f=file,id=p.id,d=drafts[f],selected=!revisionSession&&f&&!$('codeView').hidden&&ed.selectionStart!==ed.selectionEnd;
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
async function removeNotes(ids,version){await api('delete_comments',{project:p.id,ids,version});p=await api('read_project',{project:p.id});if(dialog.open)dialog.close();render();}
function deleteDialogFor(c){const version=p.events.length;modal('Delete comment?');panel.append(node('p',`${c.actor.name}: ${c.text}`),control('delete','Confirm delete comment',local(()=>removeNotes([c.id],version))));}
function criteriaDialog(deleting){
  commentIndex();const version=p.events.length,available=deleting?notes.filter(mayDelete):notes;
  const q={...criteria,authors:[...criteria.authors]};modal(deleting?'Manage comment deletion':'Filter comments');
  panel.append(node('p',deleting?'Project-wide deletion. Review the matching comments before confirming.':'Show project-wide comments and anchored comments for the open file. Criteria are combined.'));
  const scopeLabel=node('label','Comment scope'),scope=node('select','');for(const [v,t] of [['all','Global and local'],['global','Global only'],['local','Local only']]){const opt=node('option',t);opt.value=v;scope.append(opt);}scope.value=q.scope;scopeLabel.append(scope);panel.append(scopeLabel);
  const set=node('fieldset','');set.className='comment-authors';set.append(node('legend','Authors (none selected means all)'));const checks=[];
  for(const [id,a] of new Map(available.map(c=>[identity(c.actor),c.actor]))){const l=node('label',''),input=node('input','');input.type='checkbox';input.value=id;input.checked=q.authors.includes(id);const sw=node('i','');sw.className='author-dot';sw.style.backgroundColor=actorColor(id);l.append(input,sw,document.createTextNode(`${a.name} · ${id}`));set.append(l);checks.push(input);}panel.append(set);
  function date(title,value){const l=node('label',title),i=node('input','');i.type='date';i.value=value;l.append(i);panel.append(l);return i;}
  const from=date('From (UTC)',q.from),to=date('Through (UTC)',q.to),summary=node('p',''),preview=node('div','');summary.setAttribute('role','status');preview.className='bulk-preview';panel.append(summary,preview);let ids=[];
  const apply=control(deleting?'delete':'filter',deleting?'Review deletion':'Apply filter',()=>{
    if(!deleting){criteria=q;dialog.close();renderComments();return;}
    const chosen=[...ids];modal('Confirm bulk deletion');panel.append(node('p',`Delete ${chosen.length} matching comment(s) from this project? Their audit history is retained.`),control('delete','Confirm bulk deletion',local(()=>removeNotes(chosen,version))));
  });panel.append(apply);
  if(!deleting)panel.append(control('refresh','Clear filters',()=>{criteria=blankCriteria();dialog.close();renderComments();}));
  function update(){q.scope=scope.value;q.authors=checks.filter(i=>i.checked).map(i=>i.value);q.from=from.value;q.to=to.value;const valid=!q.from||!q.to||q.from<=q.to;
    const result=valid?available.filter(c=>matches(c,q)&&(deleting?limited(q):!c.anchor||(c.file===file&&c.range&&drafts[file]?.ops.reduce(moveAnchor,c.range)))).sort(compare):[];
    ids=result.map(c=>c.id);summary.textContent=valid?`${ids.length} matching comment(s)`:'Start date must not follow end date.';apply.disabled=!valid||(deleting&&!ids.length);
    preview.replaceChildren(...result.map(c=>{const el=node('p',`${c.anchor?'Local':'Global'} · ${c.time.slice(0,10)} · ${c.actor.name}: ${c.text}`);el.style.borderLeftColor=actorColor(identity(c.actor));return el;}));
  }
  for(const input of [scope,...checks,from,to])input.oninput=update;update();
}
bind('manageComments',()=>criteriaDialog(true));bind('filterComments',()=>criteriaDialog(false));
