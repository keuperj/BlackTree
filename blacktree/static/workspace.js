'use strict';
const workspaceIcons={refresh:'M20 6v5h-5 M20 11a8 8 0 1 0-2 7',folder:'M2 6h7l2 3h11l-3 10H2z',comments:'M3 4h16v12H9l-5 4v-4H3z M7 8h8m-8 4h5',branch:'M6 3a2 2 0 1 0 .1 0 M6 7v11m0 0a2 2 0 1 0 .1 0 M17 5a2 2 0 1 0 .1 0 M17 9c0 5-11 3-11 8',file:'M5 2h9l5 5v15H5z M14 2v6h5 M8 13h8m-8 4h6',bib:'M2 4q6-2 10 2 4-4 10-2v15q-6-2-10 2-4-4-10-2z M12 6v15',newfile:'M5 2h9l5 5v15H5z M14 2v6h5 M8 15h8m-4-4v8',upload:'M12 16V3m-6 6 6-6 6 6 M3 16v5h18v-5',comment:'M3 4h18v13H9l-6 4z M8 10h8m-4-4v8',saveFile:'M3 3h15l3 3v15H3z M7 3v6h9V3 M7 21v-8h10v8',inspect:'M2 12q10-15 20 0-10 15-20 0z M12 9a3 3 0 1 0 .1 0',compile:'M6 3l14 9-14 9z'};
let opening=0, previewRequest=null, historyRequest=0;
function clearPreview(){
  previewRequest?.abort();previewRequest=null;$('pdf').removeAttribute('src');
  if(pdfURL)URL.revokeObjectURL(pdfURL);pdfURL=null;$('compileState').textContent='';$('compile').disabled=false;
}
function leaveWorkspace(){opening++;historyRequest++;clearPreview();show('projectHeading',false);}
async function compilePreview(){
  if(previewRequest)return;
  const task=new AbortController();previewRequest=task;$('compile').disabled=true;$('compileState').textContent='Compiling saved files…';
  try{
    const r=await fetch('/preview/'+p.id,{method:'POST',signal:task.signal});
    if(!r.ok)throw Error((await r.json()).error||'Compilation failed');
    const blob=await r.blob();if(previewRequest!==task)return;
    if(pdfURL)URL.revokeObjectURL(pdfURL);pdfURL=URL.createObjectURL(blob);$('pdf').src=pdfURL;$('compileState').textContent='';
  }catch(e){if(previewRequest===task)$('compileState').textContent=e.message;}
  finally{if(previewRequest===task){previewRequest=null;$('compile').disabled=false;}}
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

bind('rev',()=>{
  const project=p.id,path=file,edits=fileHistory().filter(e=>e.action==='edit').reverse();
  modal(`Saved revisions · ${path}`);panel.append(node('p','Read-only history. Unsaved edits are not included or changed.'));
  const picks=node('div','');picks.className='revision-picks';panel.append(picks);
  function picker(title,entries){const label=node('label',title),select=node('select','');for(const [value,text] of entries){const opt=node('option',text);opt.value=value;select.append(opt);}label.append(select);picks.append(label);return select;}
  const options=edits.map(e=>[e.base+1,`r${e.base+1} · ${e.actor.name} · ${new Date(e.time).toLocaleString()}`]);
  const mode=picker('Display',[['source','Saved source'],['diff','Compare revisions']]),from=picker('From revision',options),to=picker('View revision',options);
  from.selectedIndex=Math.min(1,options.length-1);const output=node('pre','');output.className='revision-output';output.tabIndex=0;panel.append(output);let request=0;
  async function update(){const id=++request,diff=mode.value==='diff';from.parentNode.hidden=!diff;to.parentNode.firstChild.textContent=diff?'To revision':'View revision';output.textContent='Loading…';$('dialogError').textContent='';
    try{const result=await api('file_revision',{project,file:path,revision:Number(to.value),...(diff?{from_revision:Number(from.value)}:{})});
      if(id===request&&output.isConnected)output.textContent=diff?(result.diff||'No differences.'):(result.text||'(Empty file)');
    }catch(e){if(id===request&&output.isConnected){output.textContent='';$('dialogError').textContent=e.message;}}
  }
  for(const select of [mode,from,to])select.onchange=update;update();
});