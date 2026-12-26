'use strict';
const paths={home:'M3 10 12 3l9 7 M5 9v12h14V9 M10 21v-7h4v7',settings:'M4 6h16M4 12h16M4 18h16 M8 3v6M16 9v6M10 15v6',login:'M14 3h7v18h-7 M2 12h14m-5-5 5 5-5 5',logout:'M10 3H3v18h7 M9 12h12m-5-5 5 5-5 5',add:'M12 4v16M4 12h16',open:'M3 19V5h7l2 3h8v3 M3 19l3-8h16l-3 8z',members:'M3 21v-2a6 6 0 0 1 12 0v2 M9 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8 M17 5a4 4 0 0 1 0 7m0 3c3 0 5 2 5 5',keys:'M8 14a5 5 0 1 1 4-2l9 0v4h-3v3h-4v-5z',delete:'M3 6h18M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7m4-7v7',close:'M5 5l14 14M19 5 5 19',save:'M3 12l6 6L21 5'};
paths.clone='M8 8h13v13H8z M16 5V2H2v14h3';
Object.assign(paths,workspaceIcons);
function decorate(el,kind,label){
  el.title=label;el.setAttribute('aria-label',label);el.classList.add('icon');
  const ns='http://www.w3.org/2000/svg',svg=document.createElementNS(ns,'svg'),path=document.createElementNS(ns,'path');
  svg.setAttribute('viewBox','0 0 24 24');svg.setAttribute('aria-hidden','true');path.setAttribute('d',paths[kind]);svg.append(path);el.prepend(svg);return el;
}
function control(kind,label,fn){return decorate(button('',fn),kind,label);}
document.querySelectorAll('[data-icon]').forEach(el=>decorate(el,el.dataset.icon,el.getAttribute('aria-label')));
const dialog=$('manage'), panel=$('dialogBody');
function modal(title){$('dialogTitle').textContent=title;$('dialogError').textContent='';panel.replaceChildren();if(!dialog.open)dialog.showModal();}
dialog.addEventListener('close',()=>panel.replaceChildren());bind('closeDialog',()=>dialog.close());
function local(fn){return async()=>{try{$('dialogError').textContent='';await fn();}catch(e){$('dialogError').textContent=e.message;}};}
function fieldForm(parent,title,kind,submit,limit=120,actionLabel=title){
  const f=node('form',''),label=node('label',title),i=node('input','');i.required=true;i.maxLength=limit;label.append(i);
  const b=decorate(node('button',''),kind,actionLabel);f.className='inline-action';f.append(label,b);parent.append(f);
  f.onsubmit=e=>{e.preventDefault();if(b.disabled)return;b.disabled=true;local(async()=>{try{await submit(i.value);}finally{b.disabled=false;}})();};return i;
}
function colorPicker(title,value){const input=node('input','');input.type='color';input.value=value;input.title=title;input.setAttribute('aria-label',title);return input;}
function usernameForm(submit,suggestion){
  const status=node('p','Enter the exact GitHub username. BlackTree checks GitHub when you add it.');status.setAttribute('role','status');panel.append(status);
  const color=colorPicker('New user color',suggestion),label=node('label','New user color');label.append(color);panel.append(label);
  fieldForm(panel,'GitHub username','add',async username=>{status.textContent='Checking GitHub…';try{await submit(username,color.value);}finally{status.textContent='';}},40,'Add GitHub user');
}
function managementRow(text,remove){const r=node('div','');r.className='row';r.append(node('span',text));if(remove)r.append(control('delete','Remove '+text,local(remove)));panel.append(r);return r;}
const projectRights={read:'Read',write:'Write',comment:'Comment',use_agent:'Use agent',add_user:'Add user'};
let pendingRights=Promise.resolve();
function permissionsForm(title,current,ceiling,save,parent=panel){
  const set=node('fieldset',''),boxes={};set.className='permissions';set.append(node('legend',title));
  for(const [key,text] of Object.entries(projectRights)){
    const label=node('label',''),input=node('input','');input.type='checkbox';input.checked=current.includes(key);
    boxes[key]=input;label.append(input,document.createTextNode(text));set.append(label);
  }
  function sync(){for(const [key,b] of Object.entries(boxes)){
    b.disabled=!ceiling.includes(key)||(key!=='read'&&!boxes.read.checked);
    if(b.disabled)b.checked=false;
  }}
  sync();
  const selected=()=>Object.keys(boxes).filter(k=>boxes[k].checked);
  const status=node('small','');status.setAttribute('role','status');set.append(status);
  let saved=selected(),version=0,custom=false,saving=false;
  function display(values){for(const [k,b] of Object.entries(boxes))b.checked=values.includes(k);sync();}
  set.onchange=()=>{
    sync();custom=true;
    if(!save){status.textContent='Custom permissions';return;}
    const values=selected(),request=++version;saving=true;status.textContent='Saving…';
    pendingRights=pendingRights.then(async()=>{
      try{
        await save(values);saved=values;
        if(request===version)status.textContent='Saved';
      }catch(e){
        if(request===version){display(saved);status.textContent='Not saved: '+e.message;}
        if(!set.isConnected)$('status').textContent='Not saved: '+e.message;
      }finally{if(request===version)saving=false;}
    });
  };
  parent.append(set);
  return {set,selected,custom:()=>custom,inherit(values){saved=values;if(!saving)display(values);}};
}
async function accessDialog(x,type){
  await pendingRights;
  const members=type==='members',project=x.id,a=await api('access',{project,include_colors:members,include_permissions:true});
  modal(`${members?'Project users':'Agent keys'} — ${x.name}`);
  const refresh=()=>accessDialog(x,type);
  const effective=new Map();
  const saveRights=(item,method)=>async permissions=>{
    await api(method,{project,id:item.id,permissions});
    if(!members){
      try{const updated=await api('access',{project,include_permissions:true});for(const key of updated.keys)effective.get(key.id)?.(key);}
      catch{for(const update of effective.values())update(null);}
    }
  };
  panel.append(node('p','Read allows viewing and compiling. Write and Comment are separate. Use agent allows issuing keys. Add user allows adding invited GitHub accounts. Clear Read to suspend access.'));
  if(members){
    for(const m of [x.owner,...a.members]){
      const isOwner=m.id===x.owner.id,r=managementRow(`${m.name} · ${isOwner?'owner':m.id}`,!isOwner&&a.manage&&asyncRemoveMember(m));
      const color=colorPicker(`Project color for ${m.name}`,a.colors[m.id]);color.disabled=!a.manage;r.append(color);
      if(a.manage){
        r.append(control('save',`Save color for ${m.name}`,local(async()=>{await api('member_color',{project,id:m.id,color:color.value});await refresh();})));
        if(!isOwner)permissionsForm(`permissions for ${m.name}`,a.member_permissions[m.id],a.permissions,saveRights(m,'member_permissions'));
      }else if(!isOwner)panel.append(node('p',a.member_permissions[m.id].map(k=>projectRights[k]).join(' · ')||'Suspended'));
    }
    function asyncRemoveMember(m){return async()=>{if(confirm(`Remove ${m.name} and revoke their keys for this project?`)){await api('member',{project,id:m.id,remove:true});await refresh();}};}
    if(a.permissions.includes('add_user')){
      panel.append(node('p','Account defaults override the workspace defaults below. Change a checkbox to choose custom permissions instead.'));
      const form=permissionsForm('New member permissions',a.default_permissions,a.permissions);
      usernameForm(async (username,color)=>{await api('member',{project,username,color,...(form.custom()?{permissions:form.selected()}:{use_defaults:true})});await refresh();},a.suggested_color);
    }
  }else{
    panel.append(node('p',a.manage?'Keys for this project. New keys belong to you.':'Your keys for this project.'));
    for(const k of a.keys){
      managementRow(`${k.name} · owner ${k.owner}`,async()=>{if(confirm(`Revoke ${k.name} and its dependent keys?`)){await api('revoke',{project,id:k.id});await refresh();}});
      const granted=k.permissions??['read','write','comment'];
      if(a.manage)permissionsForm(`permissions for ${k.name}`,granted,a.member_permissions[k.owner]??a.permissions,saveRights(k,'key_permissions'));
      const line=node('p','');panel.append(line);
      effective.set(k.id,key=>{line.textContent=key?'Effective: '+(key.effective_permissions.map(r=>projectRights[r]).join(' · ')||'Suspended'):'Refresh to see effective permissions.';});
      effective.get(k.id)(k);
    }
    if(!a.permissions.includes('use_agent'))return;
    const {selected}=permissionsForm('New key permissions',['read','write','comment'],a.permissions);
    fieldForm(panel,'New agent name','add',async name=>{const r=await api('new_key',{project,name,permissions:selected()});await refresh();const label=node('label','Copy this secret now. It will not be shown again.');const input=node('input','');input.readOnly=true;input.value=r.token;label.append(input);panel.append(label);input.focus();input.select();},120,'Create agent key');
  }
}
function deleteDialog(x){modal('Delete project?');panel.append(node('p',`Remove “${x.name}” from the workspace and revoke its agent keys? Type the exact project name to confirm.`));fieldForm(panel,'Confirm project name','delete',async confirm=>{await api('delete_project',{project:x.id,confirm});dialog.close();await landing();});}
function cloneDialog(x){modal('Clone project');panel.append(node('p',`Copy “${x.name}” with its files, comments, and history. Members, agent keys, and Git remotes are not copied.`));const input=fieldForm(panel,'New project name','clone',async name=>{await api('clone',{project:x.id,name});dialog.close();await landing();$('status').textContent=`Created “${name.trim()}”.`;},120,'Clone project');input.value=`${x.name.slice(0,113)} (copy)`;input.focus();input.select();}
function renderProjects(){
  const rows=[...overview.projects];if(overview.profile.sort==='name')rows.sort((a,b)=>a.name.localeCompare(b.name));
  $('projects').replaceChildren();for(const x of rows){const tr=node('tr',''),td=node('td',''),bar=node('div','');bar.className='actions';
    bar.append(control('open',`Open ${x.name}`,()=>openProject(x.id)),control('members',`Manage users for ${x.name}`,()=>accessDialog(x,'members')),control('keys',`Manage agent keys for ${x.name}`,()=>accessDialog(x,'keys')));
    if(x.permissions.includes('write'))bar.append(control('clone',`Clone ${x.name}`,()=>cloneDialog(x)));if(x.manage)bar.append(control('rename',`Rename ${x.name}`,()=>renameDialog(x)),control('delete',`Delete ${x.name}`,()=>deleteDialog(x)));td.append(bar);
    const time=node('time',new Date(x.last_edit).toLocaleString());time.dateTime=x.last_edit;const date=node('td','');date.append(time);
    tr.append(node('td',x.name),node('td',x.owner.name),date,td);$('projects').append(tr);
  }
  if(!rows.length){const td=node('td','No projects yet. Use the plus icon to create one.');td.colSpan=4;const tr=node('tr','');tr.append(td);$('projects').append(tr);}
}
function renameDialog(x){modal('Rename project');const input=fieldForm(panel,'Project name','save',async name=>{await api('rename_project',{project:x.id,name});dialog.close();await landing();},120,'Save project name');input.value=x.name;input.focus();input.select();}
function renderSettings(){const settings=overview.profile; $('verified').textContent=`Verified GitHub account: ${overview.login} · ${overview.user.id}`;
  $('contact').value=settings.github_id??overview.user.id;$('display').value=settings.display_name??'';$('sort').value=settings.sort||'recent';
  $('accountKeys').replaceChildren();for(const k of overview.keys.filter(k=>k.scope==='account'))row('accountKeys',k.name,control('delete',`Revoke ${k.name}`,async()=>{if(confirm(`Revoke account key ${k.name}?`)){await api('revoke_account_key',{id:k.id});await landing();}}));
  $('users').replaceChildren();for(const [id,name] of Object.entries(overview.users))row('users',`${name} · ${id}`,id!==overview.user.id&&control('delete',`Remove workspace member ${name}`,async()=>{if(confirm(`Remove ${name} from the workspace and revoke their keys?`)){await api('user',{id,remove:true});await landing();}}));
  for(const [i,[id,name]] of Object.entries(overview.users).entries()){const color=colorPicker(`Workspace color for ${name}`,overview.colors[id]);$('users').children[i].append(color,control('save',`Save workspace color for ${name}`,async()=>{await api('user_color',{id,color:color.value});await landing();}));}
  if(!overview.admin)return;
  const list=$('users'),rows=[...list.children],all=Object.keys(projectRights),inherited=new Map();
  list.prepend(node('p','Permissions save automatically and apply only when adding someone to a project. Existing memberships stay unchanged.'));
  const workspace=permissionsForm('Default project permissions',overview.default_permissions,all,async permissions=>{
    await api('default_permissions',{permissions});overview.default_permissions=permissions;
    for(const form of inherited.values())form.inherit(permissions);
  },list);
  list.firstChild.after(workspace.set);
  for(const [i,[id,name]] of Object.entries(overview.users).entries()){
    if(id===overview.user.id)continue;
    const reset=button('Use workspace defaults',async()=>{
      await pendingRights;await api('default_permissions',{id,inherit:true});await landing();
    });
    const form=permissionsForm(`Defaults for ${name} · ${id}`,overview.user_defaults[id]??overview.default_permissions,all,async permissions=>{
      await api('default_permissions',{id,permissions});inherited.delete(id);reset.disabled=false;
    },list);
    if(!Object.hasOwn(overview.user_defaults,id)){inherited.set(id,form);reset.disabled=true;}
    form.set.append(reset);rows[i].after(form.set);
  }
}
async function landing(){if(dirty()&&!confirm('Discard all unsaved edits?'))return;drafts={};leaveWorkspace();const settings=location.pathname==='/settings';show('work',false);show('landing',!settings);show('settingsPage',settings);show('home',settings);
  await pendingRights;
  try{overview=await api('overview');}catch(e){if(e.status!==401)throw e;overview=null;}
  show('landingLogin',!overview&&!settings);show('login',!overview);show('logout',!!overview);show('dashboard',!!overview&&!settings);show('settingsGuest',!overview);show('personal',!!overview&&settings);show('admin',!!overview?.admin&&settings);push.hidden=!overview?.admin;
  $('intro').textContent=overview?'Open a project or manage its collaborators and agents.':'Sign in with GitHub to open your workspace.';
  if(overview){if(settings)renderSettings();else renderProjects();}
}
bind('home',()=>location.pathname==='/settings'?location.assign('/'):landing());
bind('logout',async()=>{if(dirty()&&!confirm('Discard drafts and sign out?'))return;await api('logout');drafts={};location.assign('/');});
bind('create',()=>{modal('Create project');fieldForm(panel,'Project name','add',async name=>{const {id}=await api('create',{name});dialog.close();await openProject(id);});});
bind('delegate',()=>{modal('Authorize full account access?');panel.append(node('p','This agent can read and modify all projects available to you, manage credentials, and use your administrative permissions. Only authorize a trusted agent.'));
  fieldForm(panel,'Agent name','keys',async name=>{const r=await api('new_account_key',{name,confirm:true});await landing();modal('Copy account key now');const input=node('input','');input.readOnly=true;input.value=r.token;input.setAttribute('aria-label','Account agent token');panel.append(input);input.select();},120,'Authorize full account access');});
bind('invite',async()=>{await pendingRights;modal('Invite workspace member');
  panel.append(node('p','Leave unchanged to follow workspace defaults, or customize for future projects.'));
  const form=permissionsForm('New user defaults',overview.default_permissions,Object.keys(projectRights));
  usernameForm(async (username,color)=>{await api('user',{username,color,...(form.custom()?{permissions:form.selected()}:{})});dialog.close();await landing();},overview.suggested_color);
});
$('profileForm').onsubmit=e=>{e.preventDefault();action(async()=>{await api('settings',{github_id:$('contact').value,display_name:$('display').value,sort:$('sort').value});await landing();$('status').textContent='Settings saved.';})();};
action(landing)();