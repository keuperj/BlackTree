# BlackTree

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="blacktree/static/BackTree-on-black.svg">
  <img src="blacktree/static/BackTree-on-white.svg" alt="BlackTree logo" width="80" height="80">
</picture>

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

You can open the landing page without GitHub credentials. To sign in and create projects, register an OAuth App and connect it to BlackTree.

#### Register the OAuth App

1. Sign in to GitHub and open the [New OAuth App form](https://github.com/settings/applications/new). You can also reach it from your profile picture → **Settings** → **Developer settings** → **OAuth Apps** → **New OAuth App**. Choose **OAuth Apps**, not **GitHub Apps**.
2. Fill in the form for BlackTree's default local setup:

   | Field | Value |
   | --- | --- |
   | Application name | `BlackTree Local` |
   | Homepage URL | `https://localhost:8443` |
   | Application description | Optional; leave blank if you like |
   | Authorization callback URL | `https://localhost:8443/callback` |
   | Enable Device Flow | Leave unchecked |

3. Click **Register application**. On the app's settings page, copy the **Client ID**, then click **Generate a new client secret**. Save the secret privately; do not commit it to Git or paste it into chat.

#### Connect BlackTree and sign in

Open `https://api.github.com/users/YOUR-USERNAME` in a browser, replacing `YOUR-USERNAME` with your GitHub login. Copy the number in the `id` field (not `node_id`). This is your **account ID** for `BLACKTREE_ADMIN_ID`. The **Client ID** you copied above identifies the application instead.

Stop the server with **Ctrl+C** if it is running. From the repository root, run these commands in **Bash**, replacing the two example IDs. Paste the client secret at the prompt so it stays out of your shell history:

```bash
source .venv/bin/activate
export GITHUB_CLIENT_ID='your-app-client-id'
export BLACKTREE_ADMIN_ID='your-numeric-account-id'
read -rsp 'Paste GitHub client secret, then press Enter: ' GITHUB_CLIENT_SECRET
echo
export GITHUB_CLIENT_SECRET
python -m blacktree
```

Open **`https://localhost:8443`** and click **Sign in with GitHub**. Use `localhost` consistently rather than switching to `127.0.0.1`, so the browser address matches the registered callback. There is no shared admin password. If you start the server in a new terminal, set the variables there as well.

### Other hosts and ports

Use `python -m blacktree --help` for startup options. For example, to listen on all IPv4 interfaces on port 9443 and serve a certificate for `papers.example.org`:

```sh
python -m blacktree --host 0.0.0.0 --port 9443 \
  --origin https://papers.example.org:9443 \
  --cert /etc/blacktree/fullchain.pem --key /etc/blacktree/privkey.pem
```

`--host` (also `--ip`) selects the local listening address; `--origin` is the HTTPS address users actually open. Set the GitHub OAuth callback to that origin plus `/callback`. Without `--origin`, BlackTree uses the selected host and port, or `localhost` for loopback and wildcard binds. For LAN access with a wildcard bind or for a reverse proxy, set `--origin` explicitly. The certificate must cover the public hostname or IP. Supply both PEM files, readable by the service account; the key must be unencrypted. Without either file, BlackTree uses its self-signed localhost certificate.

Flags override the corresponding `BLACKTREE_HOST`, `BLACKTREE_PORT`, `BLACKTREE_ORIGIN`, `BLACKTREE_TLS_CERT`, and `BLACKTREE_TLS_KEY` environment variables. `BLACKTREE_HOME` changes the data directory. Use **one process** per data directory. Back it up privately.

### First session

1. Sign in as the configured administrator. Open Settings in the top-right corner and invite teammates by GitHub username. Users can set a contact GitHub ID, display name, and dashboard ordering. These settings never change the OAuth-verified account or its privileges.
2. Create a project and edit `main.tex`. Open multiple files as tabs, upload UTF-8 LaTeX/text files, leave file comments, and explicitly save edits. Use **Refresh project** to load collaborators' changes. Conflicting writes are rejected; copy a conflicting draft before refreshing and manually reapply it.
3. Use **Inspect provenance** to inspect saved passages and the per-file timeline. Select a passage to see its contributor. Unchanged text retains its prior attribution; deletion and replacement operations remain in history. Starter boilerplate is marked as a template, not human work.
4. Opening a project automatically compiles its saved `main.tex`. The triangle in the project header saves each dirty file as a revision before compiling. Clean files get no extra revision. Yellow warning and red error icons toggle individual diagnostic lists in the PDF pane. Click a located message to select its source line(s); recompile first if that file has changed. Messages without source locations remain visible. A failed build never replaces the last successful PDF. BlackTree builds the shared TeX image if missing and starts a private worker on demand. No manual `docker run` is needed.

In the editor, switch between the folder, comments, and version-control tabs on the left. File tabs show an icon and filename. Drag either divider to resize the three desktop panes, or focus it and use the left/right arrow keys. The browser remembers the widths. On narrow screens the panes stack vertically. The refresh icon beside the project title reloads the project and asks before discarding drafts.

### Managing projects

**Comments:** Select text in the editor and click the comment icon beside the selection, or open the Comments tab and use its add icon. Without a selection the comment is project-wide. Posting an anchored comment on a draft also saves that file's edits. The Comments tab has one scrollable column: global comments first, followed by local comments for the open file. Scroll the column independently to browse, or scroll the editor to align it to the relevant passage. Select a local comment to highlight its current text. Each card uses the contributor color from the editor legend. The clock and people icons sort by time or author within global comments and same-line groups; local groups remain in source order. Detached passages are available for bulk management, not attached to unrelated text.

Use the filter icon to narrow the view by contributors, inclusive UTC dates, or scope (global only, local only, or both). The trash icon offers the same criteria for **project-wide** deletion and requires reviewing the count before confirmation. The checkmark on a selected comment resolves it by removing it from the active list, with the deletion recorded in the ledger. Project owners and administrators can delete any project comment; members can delete their own comments and those made by their agents. Deletion appends a Git-versioned audit event rather than rewriting the original record.

In **Project files**, select a folder (or **Project root**) before creating files, adding folders, or uploading. Select a file or folder to reveal the rename and delete icons. Folder deletion includes its contents and asks for confirmation. Renaming preserves comments, edit attribution, and open drafts, but does not rewrite LaTeX references such as `\\input`. The PDF compiler still expects a root `main.tex`. Empty folders are tracked in the project JSON even when Git has no source files to store in them.

The source editor shows colored LaTeX tokens and light-gray line numbers. Hover over the bar beside a line number for its character-weighted **declared AI share** (100 minus the recorded human percentage for agent edits). Human input, including unsaved typing, counts as 0% AI; line breaks and unassigned template text are excluded. An empty or template-only line has a dashed indicator rather than a score. These values describe edit provenance, not AI detection.

Click the revision button to choose a saved revision or diff, then **Open in editor**. Historical source uses the normal line numbers, AI indicators, contributor filters and provenance inspector, calculated from that revision. The red revision button indicates a read-only view. In a diff, toggle the undo arrow beside each change to take the source version of just that block. **Save picks** previews the resulting target and saves it as a new current revision, with the original passage authors intact. **Return to editing** restores your draft without saving it. **Revert to this version** replaces this file with the selected target as a new saved revision, preserving its original attribution. Confirmation discards any draft for this file only. If the project changes before confirmation, refresh and review again.

Use the **Authorship colors** icon to switch from syntax colors to declared AI-share backgrounds and contributor-colored underlines. The legend lists human and agent IDs; uncheck contributors to dim their passages without hiding text or changing line statistics. Inspect provenance highlights saved passages by contributor color, with matching keys in its legend. Tab inserts four spaces or indents selected lines; Shift+Tab outdents. To leave the editor by keyboard, press Escape, then Tab.

The scrollable dashboard lists accessible projects, their original owners and the time of the last document edit. Use each row’s folder to open it, people icon to inspect membership, and key icon to issue or revoke project-specific agent credentials. Owners and the workspace administrator may add/remove invited users and manage all keys for that project. Other members manage only their own keys. Removing a project member also revokes their keys for it.

The overlapping-squares icon clones the project under a new name. The copy keeps the saved source, file revisions, provenance, comments and Git history. You own the independent copy; members, agent keys and Git remotes are not carried over.

To add a user, enter their exact GitHub username and press **+**. BlackTree verifies the account with GitHub and stores its numeric ID. Administrators may invite a new workspace user directly from the project dialog; other project owners can add existing workspace users. If GitHub cannot verify the account, no user is added.

The trash icon requires typing the exact project name. Deletion removes the project from the workspace and revokes its keys; the server retains its Git repository under `BLACKTREE_HOME/deleted-projects/`. A published GitHub remote is not deleted.

**Upgrade note:** Existing projects use their original creation event to determine ownership. The owner and workspace administrator retain access; explicitly add other collaborators. Previously issued workspace-wide agent keys no longer authenticate. Create replacement keys for each project and update the corresponding MCP clients.

### Demo paper for development

Run `python -m blacktree.demo` from the repository root to create a fresh **Demo paper: How long does a moving average remember a pulse?** in the configured workspace. Refresh the project overview to open it. Each run creates a new copy without changing existing projects or creating accounts or keys.

Compile `main.tex` for the paper, then open `sections/experiment.tex` and select **Inspect provenance**. That file mixes simulated human writing (100% human input), agent polishing (90%), generation from a human outline (55%), and free generation (0%). The comments and timeline preserve the outline and earlier wording. The TikZ figure and BibTeX references live in separate editable files.

### LaTeX workers

The built-in PDF viewer renders pages on demand. Use the left thumbnail column, arrow icons or page number to navigate, +/− to zoom, **Fit width** to follow pane resizing, and the download icon for the original PDF. The thumbnails icon hides or shows the column. Double-click a typeset source line to highlight its rendered passage, or double-click PDF text to open and select its source line (including files included from `main.tex`). Links use the last successful build’s SyncTeX map; blank space, non-typeset commands and generated material may have no source location. Recompile after source changes. The on-screen pages are raster previews, not a selectable PDF text layer.

Start Docker and give the **BlackTree service account** access to its daemon. The first compilation builds `blacktree-tex:viewer-v2` from `Dockerfile.tex`; allow time, disk space and network access for the build. To prewarm the image or rebuild it after changing the Dockerfile, run `docker build -t blacktree-tex:viewer-v2 - < Dockerfile.tex` from the repository root. Worker containers themselves have no network, host mounts or Docker socket.

Each GitHub user and each individual agent key gets a separate non-root worker. Successive jobs reuse that worker but unpack a fresh snapshot of saved files into a temporary directory. The default recipe uses pdfLaTeX through `latexmk` (including bibliography passes), with shell escape and project RC files disabled. The image includes scientific, publishing, graphics, font and language packages plus XeTeX, LuaTeX, BibTeX and Biber. The UI currently targets `main.tex` and text-based project files.

**Rootless Docker (Linux).** Install Docker Engine in rootless mode for the account running BlackTree; it does not need membership in the system `docker` group. Start the user daemon and launch BlackTree as that same account:

```sh
systemctl --user start docker
BLACKTREE_DOCKER_MODE=rootless python -m blacktree
```

In this mode, an explicit `DOCKER_CONTEXT` wins over `DOCKER_HOST`; without either, BlackTree uses `$XDG_RUNTIME_DIR/docker.sock` (or `/run/user/<uid>/docker.sock`). For example, set `DOCKER_CONTEXT=rootless` to use that named context. Set these variables in the BlackTree service environment if running under systemd. To prewarm the image, select the same endpoint for `docker build`. Restart BlackTree after changing daemon settings.

BlackTree verifies the rootless daemon at first use and requires cgroup v2/systemd with delegated CPU, memory and PID controllers. It does not remove resource limits or fall back to a rootful socket. Browser and MCP builds, idle cleanup, PDF rendering and thumbnails all use the same endpoint. With `BLACKTREE_DOCKER_MODE` unset, Docker's existing CLI configuration is unchanged.

Set `BLACKTREE_COMPILE_TIMEOUT` (seconds, default `90`) and `BLACKTREE_COMPILER_IDLE` (seconds, default `300`) before starting BlackTree. An overdue compile is terminated by removing its worker. Idle workers are removed automatically; a finite container lifetime also protects against abandoned workers after a server crash. At most two jobs run concurrently, one per identity, with up to 16 warm workers per server process. A busy response means retry later. The first image build has a separate one-hour limit.

## Connect an agent

In the project row’s **Manage agent keys** dialog, create one named key per agent and copy it immediately. Configure a Streamable HTTP MCP client with endpoint `https://localhost:8443/mcp`, an `Authorization: Bearer <key>` header and the server certificate in its trust store. The server implements stateless JSON responses for protocol `2025-06-18`; no SSE channel is required. A browser session does not authenticate MCP calls. Revoking a key prevents subsequent calls without changing past attribution.

Start with [AGENTS.MD](AGENTS.MD), [SKILLS.md](SKILLS.md) and the [MCP reference](MCP.md). Remote agents can call `agent_guide` and `tools/list` for workflows and schemas. Project keys cover collaboration; for dashboard operations explicitly authorize a separate account-delegated key in Settings. Call `compile_project` with `{"project":"<project ID>"}` to compile the saved document in the calling agent's worker and receive a structured diagnostic report plus an embedded PDF resource on success. Use `get_compile_diagnostics` with the same project argument to read the latest browser or agent build without rerunning TeX. Reports include severity, message, project-relative file and 1-based inclusive line range when known, and the compiled file revisions. `read_project` returns the file contents, revision numbers, provenance spans and chronological events. An `edit_file` arguments example, for inserting text into an empty file:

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