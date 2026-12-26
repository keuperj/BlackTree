# BlackTree MCP reference

POST JSON-RPC 2.0 to `/mcp` on the deployment's public HTTPS origin. Trust its CA/certificate; send `Authorization: Bearer <secret>` on every request. Cookies do not authenticate MCP. Initialize with protocol `2025-06-18`, send `notifications/initialized`, then `tools/list`. Responses are stateless JSON; notifications return HTTP 202. Example request after initialization:

```json
{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"list_projects","arguments":{}}}
```

Use the IDs returned, then call `read_project` with `{"project":"<id>"}`. `tools/list` gives exact required and optional arguments and types. `agent_guide` returns this document. Most results are JSON encoded in `content[].text`. Check `isError` even on HTTP 200; an invalid/revoked credential returns HTTP 401. On stale revision/version, refresh, re-evaluate, then retry. Busy compiler/renderer: retry later. Never retry a destructive call without checking its result.

### Project collaboration (both credential types)

| Tool | Action or information |
|---|---|
| `list_projects`, `read_project` | Dashboard rows; saved files, folders, revisions, spans, display colors and complete chronological ledger. Span `event` is a zero-based ledger index. |
| `inspect_provenance` | Optional historical revision, per-line declared AI percentage (null if no attributed characters), spans and associated events. These are contributor declarations, not detection. |
| `edit_file`, `tree` | Edit/create/upload a text file; create folder, rename, delete. Tree mutations use `version = len(events)`; rename requires a new leaf `name`. |
| `comment`, `list_comments`, `delete_comments` | Global/file note or selection anchor; live notes with remapped ranges, date/author/scope filtering; resolve/delete by event ID and version. Detached passages have null range. A project key may resolve its own notes only. |
| `file_revision`, `save_picks`, `revert_revision` | Historical text and attribution, unified or indexed diff, selective undo and full restore. See SKILLS.md before restoring. |
| `reply_comment` | Append to an open discussion with `{"project":"<id>","comment_id":7,"text":"Updated the figure."}`. Use the original `id` from `list_comments` for every answer. No count limit; up to 4,000 characters per reply. Returns the reply event `id`. `list_comments` filters on the original note and includes its chronological `replies` (id, actor, time, text). Resolving the parent closes the thread. |
| `git`, `access` | Recent Git history; member identities, visible key metadata, optionally contributor colors and a suggested color (`include_colors:true`). Project keys see only their own key metadata. |
| `compile_project`, `get_compile_diagnostics` | Build saved `main.tex`, or read latest shared report without building. The report identifies compiled revisions and 1-based inclusive diagnostic lines when known. Success includes a base64 `application/pdf` embedded resource. |
| `render_page` | Set `viewer:true` on compile for `viewer.token`, `pages` (width,height) and `boxes` ([page,file,line,x,y,width,height]). Match file/line or hit-test page coordinates in page units for two-way navigation. Request `project,token,page` and optional `thumbnail:true`; response is base64 PNG image content. Pages are 1-based. |

Example edit: `{"project":"<id>","file":"intro.tex","revision":0,"ops":[{"start":0,"end":0,"text":"Introduction."}],"mode":"guided","human_percent":65}`. Use half-open Unicode code-point offsets, sequential within one call. `polish` revises supplied prose; `guided` uses human direction; `free` requires 0% human input. Preserve unchanged spans with narrow edits.

### Project permissions

`list_projects` and `read_project` include your effective `permissions`. Request `access` with `include_permissions:true` for member and visible key grants, including key `effective_permissions`. `tools/list` reflects a project key’s current rights. Account keys are checked for each project at call time.

* `read` covers viewing, history and compilation. `write` controls file/tree edits and restores; dashboard clones require write. `comment` controls comments, replies and resolution subject to ownership checks.
* `use_agent` allows `new_key` (including dependent keys); the human owner must also have this permission for any agent to access the project. `add_user` allows `member` by verified GitHub `username` within the workspace. Neither permits editing existing grants. You cannot delegate rights you lack.
* Supply `permissions` on `member` or `new_key`, e.g. `["read","comment"]`. Omitting it uses individual then workspace defaults for members, capped by the caller. With neither configured, legacy API requests retain read/write/comment/use_agent. Keys default to read/write/comment. An empty list suspends access. Revoking a parent key revokes dependent keys.
* Admins can use `default_permissions` with `permissions` for workspace defaults, add `id` for a user override, or send `id` and `inherit:true` to reset. `user` accepts `permissions` for new invitations. Admin `overview` reports `default_permissions` and `user_defaults`. Existing memberships do not change.
* Account-delegated managers may replace grants via `member_permissions` or `key_permissions` with `project`, target `id` and `permissions`. Project keys never inherit owner or administrator privileges.

### Delegated account tools

Ordinary project keys come from **Manage agent keys**. They never inherit account administration. For dashboard work a person must explicitly authorize a separate **Account-delegated MCP key** in Settings. It can act with that account’s current permissions across projects. Both key types are revocable and secrets are shown only on issuance. Never ask for a session cookie. Agent project events retain the named key identity.

* `overview`, `settings`, `user_color`: dashboard, owner profile/preferences, account color. `overview.user` identifies the acting agent; its `owner` is the authorizing account ID. Only admins see the workspace user directory or change others’ colors.
* `create`, `clone`: new projects belong to the authorizing person. `rename_project`, `delete_project`, removal through `member`, and `member_color` require owner/admin rights; deletion requires exact current name. Add by username (verified) or existing ID, remove by ID with `remove:true`.
* `new_key`, `revoke`: issue/revoke project credentials subject to the same visibility and ownership checks as the dashboard. `revoke_account_key` revokes an owned delegation by ID (self-revocation ends future calls).
* `user`: administrator invites or removes workspace users. `push`: administrator publishes complete project Git history to the server-configured GitHub origin, including deleted material.

**Boundaries:** GitHub sign-in, issuing full account delegation and browser sign-out require human interaction; MCP clients disconnect or revoke their key. Zoom, fit, layout, sorting, syntax coloring, local drafts and unsubmitted selections are client presentation, not shared server state. Use returned text, events, spans, page images and source map to implement equivalent local views. Never write directly to the Git checkout or change the provenance ledger.