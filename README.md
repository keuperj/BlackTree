# BlackTree

A Python/HTTPS LaTeX workspace for people and external MCP agents. No embedded model or model-provider credential is required. The browser and MCP server share the same revision checks, attribution store and Git history.

## Run locally

### First-time setup

Install Python 3.11+, Git and OpenSSL. In a terminal, change to your BlackTree checkout and install the dependencies:

```sh
cd /home/keuper/Projekte/BlackTree  # adjust if you cloned elsewhere
python -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
```

### Start and stop the server

From the repository root:

```sh
. .venv/bin/activate
python -m blacktree
```

Open **`https://localhost:8443`** (HTTPS, not HTTP). A browser warning is expected because BlackTree generates a self-signed localhost certificate on first start. The certificate and private key are under `.blacktree/tls`; trust only the certificate for local testing and never share the private key. Press **Ctrl+C** in the server terminal to stop it.

### Enable GitHub sign-in

You can open the landing page without GitHub credentials. To sign in and create projects, register a GitHub OAuth App with these settings:

- **Homepage URL:** `https://localhost:8443`
- **Authorization callback URL:** `https://localhost:8443/callback`

Stop the server if it is running. In the same terminal, replace the example values below and restart:

```sh
export GITHUB_CLIENT_ID='your-client-id'
export GITHUB_CLIENT_SECRET='your-client-secret'
export BLACKTREE_ADMIN_ID='your-numeric-github-user-id'
python -m blacktree
```

`BLACKTREE_ADMIN_ID` is the administrator's **numeric GitHub account ID**, not their username. There is no shared admin password. If you start the server in a new terminal, set the variables there as well.

### Other hosts and ports

For other hosts, set `BLACKTREE_ORIGIN` to the exact external HTTPS origin, update the OAuth callback, and supply matching `BLACKTREE_TLS_CERT` and `BLACKTREE_TLS_KEY`. `BLACKTREE_HOST` and `BLACKTREE_PORT` control binding. `BLACKTREE_HOME` changes the data directory. Use **one process** per data directory. Back it up privately.

### First session

1. Sign in as the configured administrator. Invite teammates by numeric GitHub ID. All invited members and their agents share all projects; this is not multi-tenant isolation.
2. Create a project and edit `main.tex`. Open multiple files as tabs, upload UTF-8 LaTeX/text files, leave file comments, and explicitly save edits. Use **Refresh project** to load collaborators' changes. Conflicting writes are rejected; copy a conflicting draft before refreshing and manually reapply it.
3. Use **Inspect provenance** to inspect saved passages and the per-file timeline. Select a passage to see its contributor. Unchanged text retains its prior attribution; deletion and replacement operations remain in history. Starter boilerplate is marked as a template, not human work.
4. Build the optional isolated PDF compiler with `docker build -f Dockerfile.tex -t blacktree-tex .` (the service account needs Docker access). **Compile main.tex** runs pdfLaTeX twice on a read-only source snapshot with no network or shell escape. There is no host-TeX fallback. Binary assets, BibTeX processing and arbitrary build recipes are not implemented.

## Connect an agent

In **Agent access**, create one named key per agent and copy it immediately. Configure a Streamable HTTP MCP client with endpoint `https://localhost:8443/mcp`, an `Authorization: Bearer <key>` header and the server certificate in its trust store. The server implements stateless JSON responses for protocol `2025-06-18`; no SSE channel is required. A browser session does not authenticate MCP calls. Revoking a key prevents subsequent calls without changing past attribution.

Tools: `list_projects`, `read_project`, `edit_file`, `comment`. `read_project` returns the file contents, revision numbers, provenance spans and chronological events. An `edit_file` arguments example, for inserting text into an empty file:

```json
{"project":"<project ID>","file":"intro.tex","revision":0,"ops":[{"start":0,"end":0,"text":"We compare two approaches."}],"mode":"guided","human_percent":65}
```

Offsets are zero-based Unicode code points, half-open, relative to the result of the **preceding operation in the same call**. Revision 0 creates a file; otherwise use the exact revision returned by `read_project`. Use narrow replacements to preserve provenance. `polish` means revising supplied prose, `guided` means generating from human input, and `free` means independent generation (0% human). A percentage is a **declared estimate**, not a measurement of authorship. Browser edits/uploads are attributed to the logged-in person, including pasted text whose origin the service cannot verify.

## Storage and GitHub

Each `.blacktree/projects/<id>/` is a Git repository. `source/` holds ordinary LaTeX files; `project.json` contains the authoritative snapshot, event log, comments and spans referencing event indices. Project creation, file edits and comments generate commits. Do not edit the server checkout directly or pull remote edits: they bypass the ledger. Git history is auditable, not tamper-proof against server administrators. Account membership, key digests and access-management events live separately in private `accounts.json`; do not publish that file. Sessions expire after 12 hours or a restart.

Optional publishing: configure a GitHub `origin` in the project repository and provision a server-side write credential (e.g. SSH deploy key and trusted host key). The administrator can then **Push to GitHub** from the editor. It pushes to `main` without force and includes the complete history, including deleted material. Use a private repository if necessary. GitHub sign-in is separate and does not grant push permissions. No remote import or bidirectional sync is implemented.

## Development checks

```sh
python -m pip install pytest
python -m pytest -q
```

Designed for small shared workspaces: full project snapshots and edit history are loaded into memory, edits serialize in one process, and collaborators refresh rather than sharing live cursors. Before a public deployment, add quotas, rate limits, monitored backups, and a dedicated isolated compilation worker. Do not expose the Docker socket to agents or the compiler container.