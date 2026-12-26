# Install and operate BlackTree

BlackTree runs one HTTPS Python process per data directory. Git records project changes; Docker runs LaTeX and renders PDF pages. You can start the web server without Docker or OAuth, but sign-in requires OAuth and compilation requires Docker. GitHub Pages serves the manuals, **not** the application.

## Local trial

Install Python 3.11+, Git and OpenSSL. From a checkout:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m blacktree
```

Visit `https://localhost:8443`. On first use BlackTree generates a self-signed localhost certificate and key in `.blacktree/tls/`. Trust only the certificate for local testing; never distribute its private key. Stop with Ctrl+C. For local sign-in, follow [the OAuth and TLS setup](SERVER.md#3-register-oauth-and-install-tls-credentials) using `https://localhost:8443` and `https://localhost:8443/callback`; export `GITHUB_CLIENT_ID`, `GITHUB_CLIENT_SECRET` and `BLACKTREE_ADMIN_ID` privately in the launch environment. Use the same hostname throughout sign-in.

## Ubuntu installation: a service started at boot

The example targets **Ubuntu Server 24.04 LTS** with systemd. It serves TLS directly on port **9443** and keeps code, private settings and project data separate. Replace `papers.example.org` with a name you control. Arrange DNS, a certificate trusted by your clients, and firewall access for the intended clients before testing remotely. Do not expose a Docker TCP endpoint.

### 1. Install the application

On a fresh machine, run as a sudo-capable administrator:

```sh
sudo apt update
sudo apt install git openssl ca-certificates curl python3 python3-venv uidmap dbus-user-session
sudo adduser --disabled-password --gecos '' blacktree
sudo git clone https://github.com/keuperj/BlackTree.git /opt/blacktree
sudo python3 -m venv /opt/blacktree/.venv
sudo /opt/blacktree/.venv/bin/python -m pip install -r /opt/blacktree/requirements.txt
sudo install -d -o blacktree -g blacktree -m 0700 /var/lib/blacktree
sudo install -d -o root -g blacktree -m 0750 /etc/blacktree
```

The service account needs a real home for rootless Docker, not sudo access or write access to `/opt/blacktree`. Use a reviewed checkout for production.

### 2. Prepare the compiler under the service account

Install Docker Engine and its rootless extras using [Docker’s Ubuntu apt instructions](https://docs.docker.com/engine/install/ubuntu/) and [rootless prerequisites](https://docs.docker.com/engine/security/rootless/). Verify `newuidmap`, `newgidmap`, and nonoverlapping ranges of at least 65,536 IDs for `blacktree` in both `/etc/subuid` and `/etc/subgid`. On Ubuntu 24.04 use the packaged rootless tooling/AppArmor setup, not a global relaxation of user-namespace restrictions. No membership in the system `docker` group is needed.

```sh
grep '^blacktree:' /etc/subuid /etc/subgid
sudo loginctl enable-linger blacktree
sudo machinectl shell blacktree@ /bin/bash
```

If `machinectl` is unavailable, install `systemd-container` or use a genuine login session for `blacktree`. In **that account’s session** (not a root shell), run:

```sh
dockerd-rootless-setuptool.sh install
systemctl --user enable --now docker.service
docker --context rootless info
docker --context rootless build -t blacktree-tex:viewer-v2 - < /opt/blacktree/Dockerfile.tex
exit
```

The build needs outbound network, time and disk space; prewarming is optional. BlackTree checks for rootless mode, cgroup v2, the systemd cgroup driver, and working CPU quota/period, memory and PID limits. If controllers are missing, configure delegation on the host following [Docker’s resource-limit guidance](https://docs.docker.com/engine/security/rootless/tips/) and check `docker info` again. Do not remove the limits or switch sockets to silence the check. The user Docker service and the system BlackTree service are **different units**.

### 3. Register OAuth and install TLS credentials

Register a [GitHub OAuth App](https://github.com/settings/applications/new), not a GitHub App. For this example use homepage `https://papers.example.org:9443` and callback `https://papers.example.org:9443/callback`. Copy the app client ID and generate a client secret. Look up the administrator at `https://api.github.com/users/YOUR-LOGIN` and copy the numeric `id`, not `node_id` or the OAuth client ID.

Install the certificate chain and matching **unencrypted** private key. Substitute the actual source paths from your certificate issuer:

```sh
sudo install -o root -g blacktree -m 0640 /path/to/fullchain.pem /etc/blacktree/fullchain.pem
sudo install -o root -g blacktree -m 0640 /path/to/privkey.pem /etc/blacktree/privkey.pem
sudo install -o root -g root -m 0600 /dev/null /etc/blacktree/server.env
sudoedit /etc/blacktree/server.env
```

Enter the following in the file, replacing the three example OAuth/account values. Do not commit this file or put the secret on a command line. The **system** service manager reads the root-only environment file; the service account reads the PEM files.

```ini
BLACKTREE_HOME=/var/lib/blacktree
BLACKTREE_HOST=0.0.0.0
BLACKTREE_PORT=9443
BLACKTREE_ORIGIN=https://papers.example.org:9443
BLACKTREE_TLS_CERT=/etc/blacktree/fullchain.pem
BLACKTREE_TLS_KEY=/etc/blacktree/privkey.pem
BLACKTREE_ADMIN_ID=YOUR_NUMERIC_GITHUB_ID
GITHUB_CLIENT_ID=YOUR_OAUTH_APP_CLIENT_ID
GITHUB_CLIENT_SECRET=YOUR_OAUTH_APP_SECRET
BLACKTREE_DOCKER_MODE=rootless
DOCKER_CONTEXT=rootless
```

### 4. Install and start the systemd service

The supplied [blacktree.service](deploy/blacktree.service) runs `/opt/blacktree/.venv/bin/python -m blacktree` as `blacktree`, with a private umask and automatic restart on failure. Install the unit as root:

```sh
sudo install -m 0644 /opt/blacktree/deploy/blacktree.service /etc/systemd/system/blacktree.service
sudo systemctl daemon-reload
sudo systemctl enable --now blacktree.service
systemctl is-enabled blacktree.service
systemctl status --no-pager blacktree.service
sudo journalctl -u blacktree.service -n 50 --no-pager
```

### 5. Verify from a client

1. Run `curl --fail --silent --show-error https://papers.example.org:9443/ -o /dev/null` from a client. For a private CA use `--cacert /path/to/ca.pem`, not `-k`.
2. Visit that exact origin, sign in as the configured administrator, and invite a teammate in Settings. Create a project and add that teammate via the project’s people button.
3. Open `main.tex`, make a small edit and compile. Check that the edit is saved, a PDF page and thumbnail appear, and the original PDF downloads. Double-click a typeset line to check source navigation. Repeat after a reboot to verify both services start.
4. If using agents, issue a project key and test `list_projects` and `get_compile_diagnostics` as described in the [MCP reference](MCP.md). Do not use an account-delegated key for this check.

## Configuration and troubleshooting

| Setting | Meaning |
| --- | --- |
| `--host` / `--ip`, `--port` | Bind address and port; defaults `127.0.0.1:8443`. |
| `--origin` | Public HTTPS origin (no path). Loopback and wildcard binds default to localhost. Set explicitly for LAN or reverse-proxy access; forward to the HTTPS upstream. |
| `--cert`, `--key` | PEM chain and key, both or neither. Aliases: `--ssl-certfile`, `--ssl-keyfile`. |
| `BLACKTREE_HOME` | Private data directory; default `.blacktree` relative to the working directory. |
| `BLACKTREE_DOCKER_MODE` | `rootless` verifies the daemon; unset/`default` uses normal Docker CLI configuration. In rootless mode `DOCKER_CONTEXT` wins over `DOCKER_HOST`, then the user runtime socket. |
| `BLACKTREE_COMPILE_TIMEOUT`, `BLACKTREE_COMPILER_IDLE` | Seconds; defaults 90 per job and 300 idle. First image build has a separate one-hour limit. |

Flags override the corresponding host, port, origin and TLS environment settings shown above. Run `python -m blacktree --help` from the application environment. Each human or agent key gets a separate non-root worker; jobs use fresh snapshots, no host mounts, no Docker socket, no network and no shell escape. At most two builds run concurrently, one per identity, with up to 16 warm workers. Retries are appropriate for a busy worker, not a TeX error.

- **Cannot sign in / unexpected origin:** compare browser URL, `BLACKTREE_ORIGIN` and callback (including port). Check the invited numeric ID and restart after changing credentials. Sessions expire after 12 hours or server restart.
- **Service exits on startup:** inspect `journalctl`; check the working directory, venv and that `blacktree` can read both PEM files. Install renewed certificates with the same permissions and restart.
- **Landing page works but compilation fails:** read the build diagnostics; check `main.tex`, the user Docker service, selected context and delegated controllers. Use the same account/endpoint for building the image and rendering pages. A successful landing-page request does not verify Docker.
- **Operate the unit:** `sudo systemctl stop blacktree`, `start blacktree`, or `restart blacktree`. Restart after changing `server.env`; run `daemon-reload` first only if the unit changed. `sudo systemctl disable --now blacktree` stops it and disables startup.

## Storage, updates and publishing

Run only **one application process per data directory**. Each `projects/<id>/` contains `.git/`, `source/` and `project.json` (authoritative events, comments and spans). `accounts.json` holds private membership, key digests and audit data. Project deletion moves the repository to `deleted-projects/`, revokes its keys, and leaves remote repositories untouched. Never edit/pull directly into a project checkout: that bypasses provenance.

**Backup and restore:** stop BlackTree, back up the entire `BLACKTREE_HOME` including hidden Git directories, and restart. Separately protect `/etc/blacktree`, the unit, and any publishing credentials. Restore to a stopped instance with the same service ownership and private permissions. Verify sign-in, document history and a compile before admitting users. Stop and back up before updating `/opt/blacktree` to a reviewed revision; reinstall requirements into its venv, rebuild the image if `Dockerfile.tex` changed, restart, and repeat the client checks.

**Optional GitHub publishing:** configure a GitHub `origin` in the desired project repository as the service user. Provision a separate server-side write credential and verify the SSH host key if using SSH. The administrator’s **Push to GitHub** publishes to `main` without force, including deleted material in full history. OAuth sign-in does not grant push access. There is no remote import or bidirectional sync.

**Development demo:** run `python -m blacktree.demo` from the checkout with a private development `BLACKTREE_HOME`; each run creates another simulated paper, not accounts or credentials. Sign in as the development administrator to open it. For development checks install pytest in the venv and run `python -m pytest -q`.

Before exposing a shared deployment, plan for disk quotas, rate limits, monitored backups and compiler isolation. Git history is auditable, not tamper-proof against server administrators. For day-to-day project and key management see the [user manual](USER.md).