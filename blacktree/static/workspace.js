'use strict';
const workspaceIcons={refresh:'M20 6v5h-5 M20 11a8 8 0 1 0-2 7',folder:'M2 6h7l2 3h11l-3 10H2z',comments:'M3 4h16v12H9l-5 4v-4H3z M7 8h8m-8 4h5',branch:'M6 3a2 2 0 1 0 .1 0 M6 7v11m0 0a2 2 0 1 0 .1 0 M17 5a2 2 0 1 0 .1 0 M17 9c0 5-11 3-11 8',file:'M5 2h9l5 5v15H5z M14 2v6h5 M8 13h8m-8 4h6',bib:'M2 4q6-2 10 2 4-4 10-2v15q-6-2-10 2-4-4-10-2z M12 6v15',newfile:'M5 2h9l5 5v15H5z M14 2v6h5 M8 15h8m-4-4v8',upload:'M12 16V3m-6 6 6-6 6 6 M3 16v5h18v-5',comment:'M3 4h18v13H9l-6 4z M8 10h8m-4-4v8',saveFile:'M3 3h15l3 3v15H3z M7 3v6h9V3 M7 21v-8h10v8',inspect:'M2 12q10-15 20 0-10 15-20 0z M12 9a3 3 0 1 0 .1 0',compile:'M6 3l14 9-14 9z'};
let opening=0, previewRequest=null, historyRequest=0;
let compileResult=null,reportKind=null,lastPdf=false;
workspaceIcons.warning='M12 2 2 21h20L12 2z M12 9v5m0 3v.1';workspaceIcons.error='M8 2h8l6 6v8l-6 6H8l-6-6V8z M12 7v7m0 3v.1';
function clearPreview(){
  compileResult=null;reportKind=null;lastPdf=false;renderReport();
  previewRequest?.abort();previewRequest=null;resetPdfViewer();
  if(pdfURL)URL.revokeObjectURL(pdfURL);pdfURL=null;$('compileState').textContent='';$('compile').disabled=false;
}
function leaveWorkspace(){opening++;historyRequest++;clearPreview();show('projectHeading',false);}
async function compilePreview(){
  if(previewRequest)return;
  const task=new AbortController();previewRequest=task;$('compile').disabled=true;$('compileState').textContent='Compiling saved files…';
  const project=p.id;try{
    const paths=Object.keys(drafts).filter(f=>drafts[f].ops.length);if(paths.length){$('compileState').textContent='Saving edits…';await saveFiles(paths);}
    if(task!==previewRequest)return;$('compileState').textContent='Compiling…';
    const r=await fetch('/preview/'+project,{method:'POST',headers:{Accept:'application/json','X-BlackTree-Viewer':'1'},signal:task.signal});const data=await r.json();if(task!==previewRequest)return;
    if(!data.report)throw Error(data.error||'Compilation failed');compileResult=data.report;reportKind=null;
    if(data.pdf){const bytes=Uint8Array.from(atob(data.pdf),ch=>ch.charCodeAt(0));if(pdfURL)URL.revokeObjectURL(pdfURL);pdfURL=URL.createObjectURL(new Blob([bytes],{type:'application/pdf'}));loadPdfViewer(data.viewer,data.report.revisions);lastPdf=true;}
    $('compileState').textContent=data.pdf?'':('Compilation failed. Open the error report.'+(lastPdf?' Showing the previous PDF.':''));renderReport();
  }catch(e){if(previewRequest===task)$('compileState').textContent=e.message;}
  finally{if(previewRequest===task){previewRequest=null;$('compile').disabled=false;}}
}
function renderReport(){const issues=compileResult?.diagnostics||[],panel=$('compileReport');panel.replaceChildren();
  for(const [kind,id] of [['warning','compileWarning'],['error','compileError']]){const n=issues.filter(x=>x.severity===kind).length,b=$(id);b.hidden=!n;b.title=`${n} compile ${kind}(s)`;b.setAttribute('aria-pressed',String(kind===reportKind));}
  show('compileReport',!!reportKind);show('pdf',!reportKind);if(!reportKind)return;const list=node('ol','');panel.append(node('h3',reportKind==='error'?'Compile errors':'Compile warnings'),list);
  for(const issue of issues.filter(x=>x.severity===reportKind)){const li=node('li',''),loc=issue.file?issue.file+(issue.line?':'+issue.line:''):'Project';const text=`${loc} — ${issue.message}`;
    li.append(issue.file&&issue.line?button(text,()=>jumpDiagnostic(issue)):node('span',text));list.append(li);}
}
for(const [kind,id] of [['warning','compileWarning'],['error','compileError']])bind(id,()=>{reportKind=reportKind===kind?null:kind;renderReport();});
function jumpDiagnostic(issue){const f=issue.file,doc=p.files[f];if(!doc||doc.revision!==compileResult.revisions[f]||drafts[f]?.ops.length){$('status').textContent='This file has changed since compilation. Compile again to locate this message.';return;}
  show('inspectPanel',false);select(f);const lines=ed.value.split('\n');if(issue.line>lines.length)return;const start=lines.slice(0,issue.line-1).reduce((n,s)=>n+s.length+1,0),end=start+lines.slice(issue.line-1,issue.end_line||issue.line).join('\n').length;
  ed.focus();ed.setSelectionRange(start,end);ed.scrollTop=Math.max(0,(issue.line-1)*parseFloat(getComputedStyle(ed).lineHeight)-ed.clientHeight/3);syncCodeScroll();
}
async function loadHistory(){const request=++historyRequest;const id=p.id;const r=await api('git',{project:id});if(request===historyRequest&&p.id===id)$('log').textContent=r.log;}
function selectSide(id){for(const b of $('sideTabs').children){const active=b.id===id;b.setAttribute('aria-selected',String(active));b.tabIndex=active?0:-1;show(b.getAttribute('aria-controls'),active);}}
for(const b of $('sideTabs').children)bind(b.id,async()=>{selectSide(b.id);if(b.id==='commentsTab')renderComments();if(b.id==='historyTab')await loadHistory();});
bind('uploadPick',()=>$('upload').click());
bind('git',loadHistory);bind('compile',compilePreview);
function renderFileControls(){
  function fileButton(f){const b=button(f,()=>select(f));decorate(b,f.endsWith('.bib')?'bib':'file',f);b.classList.add('file-label');return b;}
  renderTree();
  $('tabs').replaceChildren(...tabs.map((f,i)=>{const b=fileButton(f),active=f===file;b.id='docTab'+i;b.setAttribute('role','tab');b.setAttribute('aria-controls','documentPanel');b.setAttribute('aria-selected',String(active));b.tabIndex=active?0:-1;if(active)$('documentPanel').setAttribute('aria-labelledby',b.id);return b;}));
}
for(const group of [$('sideTabs'),$('tabs')]){
  group.addEventListener('keydown',e=>{const list=[...group.children],i=list.indexOf(e.target);if(i<0)return;
    const pos={ArrowLeft:(i+list.length-1)%list.length,ArrowRight:(i+1)%list.length,Home:0,End:list.length-1}[e.key];
    if(pos===undefined)return;e.preventDefault();list[pos].click();group.children[pos].focus();
  });
}
const panes=$('panes'),minLeft=150,minEditor=240,minRight=190,clamp=(n,a,b)=>Math.max(a,Math.min(b,n));
let ratios=[.2,.37];try{const saved=JSON.parse(localStorage.getItem('blacktree.panes'));if(Array.isArray(saved)&&saved.length===2&&saved.every(x=>Number.isFinite(x)&&x>0&&x<1))ratios=saved;}catch{}
function sizes(){const width=panes.clientWidth-16,left=clamp(width*ratios[0],minLeft,width-minEditor-minRight),right=clamp(width*ratios[1],minRight,width-left-minEditor);return {width,left,right};}
function applyLayout(){if($('work').hidden||matchMedia('(max-width:680px)').matches)return;
  const {width,left,right}=sizes();panes.style.gridTemplateColumns=`${left}px 8px minmax(0,1fr) 8px ${right}px`;
  for(const [id,value,min,max] of [['leftDivider',left,minLeft,width-right-minEditor],['rightDivider',width-left-right,minEditor,width-left-minRight]]){
    const el=$(id);for(const [attr,v] of [['now',value],['min',min],['max',max]])el.setAttribute('aria-value'+attr,Math.round(v));el.setAttribute('aria-valuetext',Math.round(value)+' pixels');
  }
}
function moveDivider(first,delta){const {width,left,right}=sizes();ratios=first?[clamp(left+delta,minLeft,width-right-minEditor)/width,right/width]:[left/width,clamp(right-delta,minRight,width-left-minEditor)/width];applyLayout();}
function rememberLayout(){try{localStorage.setItem('blacktree.panes',JSON.stringify(ratios));}catch{}}
for(const el of [$('leftDivider'),$('rightDivider')]){
  const first=el.id==='leftDivider';let last=null;
  el.onpointerdown=e=>{if(e.button!==0)return;last=e.clientX;el.setPointerCapture(e.pointerId);panes.classList.add('resizing');};
  el.onpointermove=e=>{if(last===null)return;moveDivider(first,e.clientX-last);last=e.clientX;};
  el.onlostpointercapture=()=>{last=null;panes.classList.remove('resizing');rememberLayout();};
  el.onkeydown=e=>{if(!['ArrowLeft','ArrowRight','Home','End'].includes(e.key))return;e.preventDefault();moveDivider(first,({ArrowLeft:-16,ArrowRight:16,Home:-panes.clientWidth,End:panes.clientWidth})[e.key]);rememberLayout();};
}
new ResizeObserver(applyLayout).observe(panes);

let revisionSession=null;
function renderRevisionMode(){const h=revisionSession,active=!!h;
  ed.readOnly=active||!can('write');$('save').disabled=ed.readOnly;$('inspect').disabled=!!h?.diff;
  $('rev').classList.toggle('historical',active);show('returnLatest',active);show('revisionSource',!!h?.diff);show('savePicks',!!h?.diff&&can('write'));
  show('revertRevision',can('write')&&active&&h.to<p.files[file].revision);if(!active)return false;
  $('rev').textContent=(h.diff?`Diff r${h.from} → r${h.to}`:`Revision ${h.to}`)+' · read-only';
  if(!h.diff)return false;
  show('inspectPanel',false);show('codeView',false);show('colorLegend',false);show('selectionComment',false);$('colorMode').disabled=true;
  return true;
}
function resumeEditing(){revisionSession=null;ed.value=drafts[file].value;show('inspectPanel',false);render();ed.focus();}
bind('returnLatest',resumeEditing);
bind('rev',()=>{
  const project=p.id,path=file,edits=fileHistory().filter(e=>e.action==='edit').reverse();
  modal(`Saved revisions · ${path}`);panel.append(node('p','Open saved source or a comparison in the editor. Your draft is kept until you explicitly revert.'));
  const picks=node('div','');picks.className='revision-picks';panel.append(picks);
  function picker(title,entries){const label=node('label',title),select=node('select','');for(const [value,text] of entries){const opt=node('option',text);opt.value=value;select.append(opt);}label.append(select);picks.append(label);return select;}
  const options=edits.map(e=>[e.base+1,`r${e.base+1} · ${e.actor.name} · ${new Date(e.time).toLocaleString()}`]);
  const mode=picker('Display',[['source','Saved source'],['diff','Compare revisions']]),from=picker('From revision',options),to=picker('View revision',options);
  mode.value=revisionSession?.diff?'diff':'source';from.value=revisionSession?.from??options[Math.min(1,options.length-1)][0];to.value=revisionSession?.to??options[0][0];
  function labels(){const diff=mode.value==='diff';from.parentNode.hidden=!diff;to.parentNode.firstChild.textContent=diff?'To revision':'View revision';}mode.onchange=labels;labels();
  const open=button('Open in editor',local(async()=>{
    const h={to:Number(to.value),from:Number(from.value),diff:mode.value==='diff',version:p.events.length};open.disabled=true;
    try{const result=await api('file_revision',{project,file:path,revision:h.to,...(h.diff?{from_revision:h.from,interactive:true}:{})});
      if(!dialog.open||!open.isConnected||project!==p.id||path!==file)return;
      revisionSession=h;show('inspectPanel',false);
      if(h.diff){h.changes=result.changes;h.target=result.target;h.picks=new Set();drawPickDiff(h);}else{h.doc=result;ed.value=result.text;}
      dialog.close();render();const output=h.diff?$('revisionSource'):ed;output.scrollTop=output.scrollLeft=0;output.focus();
    }finally{open.disabled=false;}
  }));panel.append(open);
});
bind('revertRevision',()=>{
  const h=revisionSession;if(!h)return;const project=p.id,path=file;
  modal('Revert to this version?');panel.append(node('p',`Replace ${path} with revision ${h.to} as a new saved revision? Earlier revisions will remain available.`));
  if(drafts[path].ops.length)panel.append(node('p','Your unsaved edits to this file will be discarded. Other drafts are kept.'));
  const confirm=button(`Revert to revision ${h.to}`,local(async()=>{confirm.disabled=true;
    try{const next=await api('revert_revision',{project,file:path,revision:h.to,version:h.version});
      if(project!==p?.id||$('work').hidden)return;p=next;delete drafts[path];if(dialog.open&&confirm.isConnected)dialog.close();select(file);ed.focus();$('status').textContent=`Restored revision ${h.to} as revision ${next.files[path].revision}.`;
    }finally{confirm.disabled=false;}
  }));panel.append(confirm);
});

function drawPickDiff(h){const out=$('revisionSource');out.replaceChildren();const save=$('savePicks');
  function update(){save.disabled=!h.picks.size;save.textContent=`Save picks (${h.picks.size})`;}
  update();out.append(node('p',h.changes.length?`Select changes to undo in target r${h.to}. Unselected changes stay as shown.`:'No differences.'));
  const grid=node('div','');grid.className='diff-grid';const target=Array.from(h.target);let pos=0;
  function row(){const gutter=node('div',''),code=node('div','');gutter.className='diff-gutter';code.className='diff-code';grid.append(gutter,code);return {gutter,code};}
  function context(end){if(end>pos)row().code.append(node('pre',target.slice(pos,end).join('')));}
  h.changes.forEach((c,i)=>{context(c.b);const {gutter,code}=row();
    const pick=control('undo',`Undo change ${i+1}`,()=>{if(h.picks.has(i))h.picks.delete(i);else h.picks.add(i);pick.setAttribute('aria-pressed',String(h.picks.has(i)));update();});
    pick.disabled=!can("write");pick.setAttribute('aria-pressed','false');pick.title=`Undo change ${i+1} · r${h.from} line ${c.source_line} → r${h.to} line ${c.target_line}`;gutter.append(pick);
    for(const [text,sign,kind] of [[c.before,'−','diff-remove'],[c.after,'+','diff-add']]){if(!text)continue;const block=node('pre',text.replace(/[^\n]*\n|[^\n]+$/g,line=>sign+' '+line));block.className=kind;code.append(block);}pos=c.end_b;
  });context(target.length);out.append(grid);
}
workspaceIcons.undo='M9 4 3 10l6 6 M3 10h11a6 6 0 0 1 6 6v3';
bind('savePicks',()=>{const h=revisionSession;if(!h?.picks.size)return;const project=p.id,path=file,ids=[...h.picks].sort((a,b)=>a-b);
  const target=Array.from(h.target),parts=[];let pos=0;for(const i of ids){const c=h.changes[i];parts.push(target.slice(pos,c.b).join(''),c.before);pos=c.end_b;}parts.push(target.slice(pos).join(''));
  modal('Save selected changes?');panel.append(node('p',`Undo ${ids.length} change(s) in target r${h.to} and save the result as a new revision of ${path}.`));
  if(h.to!==p.files[path].revision)panel.append(node('p',`The target is older than the current revision (r${p.files[path].revision}). Later edits are not included in this result. Earlier revisions remain available.`));
  if(drafts[path].ops.length)panel.append(node('p','Unsaved edits to this file will be discarded. Other drafts are kept.'));
  const preview=node('pre',parts.join(''));preview.className='pick-preview';panel.append(node('h3','Resulting source'),preview);
  const commit=button('Confirm save picks',local(async()=>{commit.disabled=true;try{const next=await api('save_picks',{project,file:path,revision:h.to,from_revision:h.from,picks:ids,version:h.version});
    if(p.id!==project||$('work').hidden)return;p=next;delete drafts[path];if(dialog.open&&commit.isConnected)dialog.close();select(file);ed.focus();$('status').textContent=`Saved picks as revision ${next.files[path].revision}.`;
  }finally{commit.disabled=false;}}));panel.append(commit);
});
