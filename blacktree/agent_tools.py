"""MCP tool discovery, credential scopes and argument validation."""
from .store import require


def schema(props):
    return dict(type='object',properties=props,required=list(props),additionalProperties=False)


S, I = {'type':'string'}, {'type':'integer'}
tools = {name:dict(name=name,description=desc,inputSchema=schema(props)) for name,desc,props in [
    ('list_projects','List shared projects.',{}),
    ('read_project','Read files, revisions, provenance spans and chronological events.',dict(project=S)),
    ('compile_project','Compile the saved main.tex and return diagnostics plus a PDF when available.',dict(project=S)),
    ('get_compile_diagnostics','Read the latest completed project compile report, including warnings, errors and compiled file revisions.',dict(project=S)),
    ('comment','Add a global comment, or supply file, revision and a Unicode code-point anchor for a selected passage.',dict(project=S,text=S)),
    ('edit_file','Apply sequential Unicode code-point replacements. Revision 0 creates a file. Declare human input; free generation requires zero.',dict(project=S,file=S,revision=I,ops=dict(type='array',items=schema(dict(start=I,end=I,text=S))),mode=dict(enum=['polish','guided','free']),human_percent=dict(type='integer',minimum=0,maximum=100)))
]}


tools['comment']['inputSchema']['properties'].update(file=S,revision=I,anchor=schema(dict(start=I,end=I)))


B={'type':'boolean'}
ids=dict(type='array',items=I)
project=dict(project=S)
rev=dict(**project,file=S,revision=I)
version=dict(**project,version=I)
account_tools=set()


def register(name,description,required,optional=None,account=False):
    spec=schema(required);spec['properties']={**required,**(optional or {})}
    tools[name]=dict(name=name,description=description,inputSchema=spec)
    if account: account_tools.add(name)


tools['compile_project']['inputSchema']['properties']['viewer']=B
register('agent_guide','Read the MCP reference (default), skills playbook or agent entry point.',{},dict(document=dict(enum=['MCP.md','SKILLS.md','AGENTS.MD'])))
register('file_revision','Read a snapshot, unified diff, or interactive indexed changes.',rev,dict(from_revision=I,interactive=B))
register('revert_revision','Restore a prior revision preserving original attribution.',dict(**rev,version=I))
register('save_picks','Save target snapshot with selected zero-based change indices undone.',dict(**rev,version=I,from_revision=I,picks=ids))
register('tree','Create folder, rename (requires name), or recursively delete an entry.',dict(**version,path=S,action=dict(enum=['create folder','rename','delete'])),dict(name=S))
register('delete_comments','Resolve or delete selected comment event IDs at reviewed project version.',dict(**version,ids=ids))
register('reply_comment','Append a reply to an open thread. Use the original comment id from list_comments, not a reply id.',dict(**project,comment_id=I,text=S))
register('list_comments','Return open comments, chronological replies, current ranges and lines. Filter original comments by kind:id authors or YYYY-MM-DD dates.',project,dict(file=S,scope=dict(enum=['global','local']),authors=dict(type='array',items=S),**{'from':S,'through':S}))
register('inspect_provenance','Read current or historical spans, contributing events and length-weighted declared AI percent per line.',dict(**project,file=S),dict(revision=I))
register('render_page','Render a compiled viewer page (1-based) or thumbnail as PNG.',dict(**project,token=S,page=I),dict(thumbnail=B))
register('git','Read the most recent 40 Git commits.',project)
permissions=dict(type='array',items=dict(enum=['read','write','comment','use_agent','add_user']))
register('access','Read project members and visible keys. Request include_permissions to see current rights.',project,dict(include_colors=B,include_permissions=B))
register('member','Add a verified GitHub username. Managers may also add by ID or remove by ID.',project,dict(username=S,id=S,remove=B,color=S,permissions=permissions))
register('new_key','Issue a project key bounded by your permissions. Secret returned once.',dict(**project,name=S),dict(permissions=permissions))
for name,desc,req,opt in [
    ('overview','Dashboard, acting identity, owner login/profile, projects, account keys and permitted user/color listings.',{},{}),
    ('create','Create project owned by delegating account.',dict(name=S),{}),
    ('clone','Copy project history to independent project.',dict(**project,name=S),{}),
    ('settings','Update delegating account profile.',dict(display_name=S,github_id=S,sort=dict(enum=['recent','name'])),{}),
    ('user','Admin: invite with optional project defaults; remove by ID.',{},dict(username=S,id=S,remove=B,color=S,permissions=permissions)),
    ('default_permissions','Admin: set workspace defaults, override for a user ID, or reset that ID with inherit:true.',{},dict(id=S,permissions=permissions,inherit=B)),
    ('user_color','Change own account color or, as admin, another user’s.',dict(id=S,color=S),{}),
    ('member_permissions','Manager: replace a member’s project rights.',dict(**project,id=S,permissions=permissions),{}),
    ('key_permissions','Manager: replace a project key’s rights.',dict(**project,id=S,permissions=permissions),{}),
    ('member_color','Manager: change project contributor color.',dict(**project,id=S,color=S),{}),
    ('rename_project','Manager: rename project.',dict(**project,name=S),{}),
    ('delete_project','Manager: delete project; confirm with exact current name.',dict(**project,confirm=S),{}),
    ('revoke','Revoke a visible project key by ID.',dict(**project,id=S),{}),
    ('revoke_account_key','Revoke your delegated account key by ID, including self.',dict(id=S),{}),
    ('push','Admin: publish complete Git history to configured GitHub origin.',project,{})]:
    register(name,desc,req,opt,account=True)


def validate(value,spec):
    """Validate the small JSON Schema subset used by this registry before dispatch."""
    kind=spec.get('type')
    if kind: require(type(value) is {'object':dict,'array':list,'integer':int,'boolean':bool,'string':str}[kind],'Invalid argument type: expected '+kind)
    if 'enum' in spec: require(value in spec['enum'],'Invalid argument choice')
    if kind=='object':
        require(set(spec['required'])<=value.keys(),'Missing required argument')
        require(value.keys()<=spec['properties'].keys(),'Unexpected argument')
        for k,v in value.items(): validate(v,spec['properties'][k])
    elif kind=='array':
        for v in value: validate(v,spec['items'])
    elif kind=='integer':require(spec.get('minimum',value)<=value<=spec.get('maximum',value),'Integer out of range')
