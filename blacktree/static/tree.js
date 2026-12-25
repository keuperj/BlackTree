'use strict';
Object.assign(workspaceIcons,{newfolder:'M2 5h8l2 3h10v12H2z M8 14h8m-4-4v8',rename:'M4 16 16 4l4 4L8 20l-5 1z M13 7l4 4'});
let treeSelection='',collapsed=new Set();
const parentPath=path=>path.split('/').slice(0,-1).join('/');
const inside=(path,base)=>path===base||path?.startsWith(base+'/');
function resetTree(){treeSelection='';collapsed.clear();}
function revealTree(path){for(let dir=parentPath(path);dir;dir=parentPath(dir))collapsed.delete(dir);}
function inFolder(name){const folder=Object.hasOwn(p.files,treeSelection)?parentPath(treeSelection):treeSelection;return folder?folder+'/'+name:name;}
function renderTree(){
  const dirs=new Set(p.folders||[]),children=new Map();
  for(const path of [...dirs,...Object.keys(p.files)])for(let dir=parentPath(path);dir;dir=parentPath(dir))dirs.add(dir);
  for(const path of [...dirs,...Object.keys(p.files)]){const parent=parentPath(path);if(!children.has(parent))children.set(parent,[]);children.get(parent).push(path);}
  function branch(parent){const list=node('ul','');const names=children.get(parent)||[];
    names.sort((a,b)=>Number(dirs.has(b))-Number(dirs.has(a))||a.localeCompare(b));
    for(const path of names){const folder=dirs.has(path),li=node('li',''),b=button(path.split('/').pop(),()=>{
      if(!folder){select(path);return;}treeSelection=path;if(collapsed.has(path))collapsed.delete(path);else collapsed.add(path);renderTree();
    });decorate(b,folder?'folder':path.endsWith('.bib')?'bib':'file',path);b.classList.add('file-label');b.setAttribute('aria-pressed',String(path===treeSelection));li.append(b);
    if(folder){b.setAttribute('aria-expanded',String(!collapsed.has(path)));if(!collapsed.has(path))li.append(branch(path));}list.append(li);}return list;
  }
  const root=button('Project root',()=>{treeSelection='';renderTree();});decorate(root,'folder','Project root');root.classList.add('file-label');root.setAttribute('aria-pressed',String(!treeSelection));
  $('files').replaceChildren(root,branch(''));for(const id of ['renameEntry','deleteEntry'])show(id,!!treeSelection);
}
// Walk the immutable ledger backwards, translating historical names until this
// file's creation. A later file reusing a deleted name has a different history.
function fileHistory(){let path=file;const history=[];
  for(let i=p.events.length-1;i>=0;i--){const e=p.events[i];
    if(e.action==='rename'&&inside(path,e.destination))path=e.file+path.slice(e.destination.length);
    else if(e.file===path&&(e.action==='comment'||e.action==='edit')){history.push(e);if(e.action==='edit'&&e.base===0)break;}
  }return history.reverse();
}
async function changeTree(action,path,name){
  const id=p.id,updated=await api('tree',{project:id,version:p.events.length,action,path,name});if(p.id!==id||$('work').hidden)return;
  const dest=parentPath(path)?parentPath(path)+'/'+name:name;
  function map(f){if(!inside(f,path))return f;return action==='rename'?dest+f.slice(path.length):null;}
  if(action!=='create folder'){
    drafts=Object.fromEntries(Object.entries(drafts).map(([f,d])=>[map(f),d]).filter(([f])=>f));
    tabs=tabs.map(map).filter(Boolean);collapsed=new Set([...collapsed].map(map).filter(Boolean));file=map(file);
  }
  p=updated;select(file??tabs[0]??Object.keys(p.files)[0]);
  treeSelection=action==='create folder'?path:action==='rename'?dest:parentPath(path);revealTree(treeSelection);collapsed.delete(treeSelection);renderTree();
}
bind('newfolder',()=>{const name=prompt('New folder name');if(name)return changeTree('create folder',inFolder(name));});
bind('renameEntry',()=>{
  const path=treeSelection;if(!path)return;
  const kind=Object.hasOwn(p.files,path)?'file':'folder',current=path.split('/').pop();
  modal(`Rename ${kind}`);panel.append(node('p',`Rename “${path}” in its current folder.`));
  const input=fieldForm(panel,'New name','rename',async name=>{
    if(name!==current)await changeTree('rename',path,name);
    dialog.close();
  },200,`Rename ${kind}`);
  input.value=current;input.focus();input.select();
});
bind('deleteEntry',()=>{
  const path=treeSelection;if(!path)return;
  const folder=!Object.hasOwn(p.files,path),kind=folder?'folder':'file',current=path.split('/').pop();
  const unsaved=Object.entries(drafts).some(([f,d])=>inside(f,path)&&d.ops.length);
  modal(`Delete ${kind}?`);
  panel.append(node('p',`Delete “${path}”${folder?' and everything inside it':''}?${unsaved?' Unsaved edits in this selection will be lost.':''} Type “${current}” to confirm.`));
  fieldForm(panel,`Confirm ${kind} name`,'delete',async name=>{
    if(name!==current)throw Error(`Type the exact ${kind} name to confirm deletion.`);
    await changeTree('delete',path);dialog.close();
  },200,`Delete ${kind}`).focus();
});