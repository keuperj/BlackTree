'use strict';
const $=id=>document.getElementById(id), show=(id,on)=>$(id).hidden=!on;
let p,file,tabs=[],drafts={},before=null,pdfURL=null,overview;
const dirty=()=>Object.values(drafts).some(d=>d.ops.length);
window.onbeforeunload=e=>{if(dirty()){e.preventDefault();e.returnValue='';}};
function node(tag,text){const n=document.createElement(tag);n.textContent=text;return n;}
function action(fn){return async()=>{try{$('status').textContent='';await fn();}catch(e){$('status').textContent=e.message;}};}
function button(text,fn){const b=node('button',text);b.onclick=action(fn);return b;}
function bind(id,fn){$(id).onclick=action(fn);}
async function api(name,data={}){const r=await fetch('/api/'+name,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});if(!r.ok){const e=new Error((await r.json()).error||r.statusText);e.status=r.status;throw e;}return r.json();}
function row(parent,text,b){const r=node('div',text);r.className='row';if(b)r.append(b);$(parent).append(r);}
async function openProject(id){
  const request=++opening;const next=await api('read_project',{project:id});if(request!==opening)return;
  p=next;drafts={};tabs=[];resetColors();show('landing',false);show('work',true);show('home',true);show('projectHeading',true);
  $('title').textContent=$('title').title=p.name;clearPreview();$('log').textContent='';show('inspectPanel',false);
  selectSide('filesTab');select('main.tex');applyLayout();void compilePreview();
}
function select(f){file=f;if(!tabs.includes(f))tabs.push(f);const doc=p.files[f];drafts[f]??={value:doc.text,ops:[],spans:doc.spans,revision:doc.revision};$('editor').value=drafts[f].value;before=null;render();}
function render(){const doc=p.files[file];$('rev').textContent=`Revision ${doc.revision}${drafts[file].ops.length?' · unsaved':''}`;renderFileControls();$('inspect').setAttribute('aria-pressed',String(!$('inspectPanel').hidden));$('comments').replaceChildren();for(const e of p.events.filter(e=>e.action==='comment'&&e.file===file))row('comments',`${e.actor.name} (r${e.revision}): ${e.text}`);show('codeView',$('inspectPanel').hidden);paintEditor();attribution();}
function desc(e){return `${e.actor.name} · ${e.mode} · ${e.human_percent}% human${e.actor.kind==='agent'?' (declared; agent '+e.actor.id+')':''}`;}
function attribution(){if($('inspectPanel').hidden)return;const doc=p.files[file], chars=Array.from(doc.text);$('legend').replaceChildren();$('attribution').replaceChildren();const seen=new Set();for(const s of doc.spans){const e=p.events[s.event],info=desc(e);const n=node('span',chars.slice(s.start,s.end).join(''));n.className=e.actor.kind;n.title=info;n.tabIndex=0;n.onclick=n.onfocus=()=>{$('status').textContent=info;};$('attribution').append(n);if(!seen.has(info)){$('legend').append(node('div',info));seen.add(info);}}$('timeline').replaceChildren();for(const e of p.events.filter(e=>e.file===file&&e.action==='edit').reverse()){const d=node('details','');d.append(node('summary',`r${e.base+1} · ${desc(e)}`),node('pre',e.time+'\n'+JSON.stringify(e.ops,null,2)));$('timeline').append(d);}}
bind('inspect',()=>{show('inspectPanel',$('inspectPanel').hidden);render();});
const ed=$('editor');ed.onbeforeinput=()=>{before=ed.selectionStart;};ed.oninput=()=>{const d=drafts[file],old=d.value,v=ed.value;let a=0,b=old.length,c=v.length;const boundary=Math.min(before??ed.selectionStart,ed.selectionStart);while(a<boundary&&a<b&&a<c&&old[a]===v[a])a++;while(b>a&&c>a&&old[b-1]===v[c-1]){b--;c--;}if(a>0&&/[\uDC00-\uDFFF]/.test(old[a]||''))a--;if(b<old.length&&/[\uDC00-\uDFFF]/.test(old[b])){b++;c++;}recordEdit(d,{start:Array.from(old.slice(0,a)).length,end:Array.from(old.slice(0,b)).length,text:v.slice(a,c)});d.value=v;before=null;$('rev').textContent=`Revision ${d.revision} · unsaved`;paintEditor();};
bind('save',async()=>{const f=file,d=drafts[f],count=d.ops.length;if(!count)return;const result=await api('edit_file',{project:p.id,file:f,revision:d.revision,ops:d.ops.slice()});d.ops.splice(0,count);d.revision=result.revision;d.spans=d.ops.reduce(applyDraftSpan,result.spans);p=await api('read_project',{project:p.id});render();});
bind('refresh',async()=>{if(!dirty()||confirm('Discard drafts and load the latest project?'))await openProject(p.id);});
async function add(f,text){if(!f)return;if(Object.hasOwn(p.files,f))throw Error('File already exists');await api('edit_file',{project:p.id,file:f,revision:0,ops:[{start:0,end:0,text}]});p=await api('read_project',{project:p.id});select(f);}
bind('newfile',()=>add(prompt('Relative filename, e.g. sections/intro.tex'),''));$('upload').onchange=action(async()=>{const u=$('upload').files[0];if(u){if(u.size>1000000)throw Error('File too large');await add(u.name,await u.text());}$('upload').value='';});
bind('comment',async()=>{const text=prompt('File comment');if(text){await api('comment',{project:p.id,file,text});p=await api('read_project',{project:p.id});render();}});
const push=$('push');bind('push',async()=>{if(confirm('Push saved source and full project history to the configured GitHub origin?')){await api('push',{project:p.id});$('status').textContent='Pushed to GitHub.';}});
