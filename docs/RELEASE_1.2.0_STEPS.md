# Switch-over and release of CiteIdentity 1.2.0

Written for the PI. One command per step, each a single line. Run them in order on the DGX
(`ankitsarin@spark-59e4`) and compare the output before going on. **Stop at the first difference**,
then use section C.

- **PI only** marks a step Claude Code never runs: `sudo`, `/etc`, a change in a tree a live service
  runs from, a browser, or an account setting. The other steps can be given to Claude Code in a brief.
- **Not checked** marks a step written from the PI's terminal output or from documentation, because
  Claude Code could not read the file or see the page.
- "Nothing" as the expected output means that an empty result is the correct one.
- No command here contains a pipe, a secret, or a value read from the settings file.
- The file, crontab, `/etc`, worktree and release-text commands, and their way back, were rehearsed on a
  throwaway copy with a made-up `override.conf`. The service, network and account steps were not.

**If the window overruns** the timing rule in section A:

- The health check sends an alert email if it runs between steps 2a and 14c. That email needs no action
  of its own: finish the window or undo it.
- The root backup fails if only one of steps 8 and 14 is done when it runs.

## A. Before the day

Start the window after a health-check run and finish it before the next one (the check runs at 00:00, 06:00, 12:00 and 18:00 UTC). The window must be complete, or fully undone, before the nightly harness at 09:30 UTC and the root backup at 10:45 UTC.

The window is held on December 25, 2026, Pacific time. The reference nights are December 23, 24 and 25,
2026, all gate PASS.

| # | Who | Step | It should print |
|---|---|---|---|
| A1 | **PI only**, not checked | In the Cloudflare dashboard: add the tunnel route `citeidentity.digitalsurgeon.dev` to `http://localhost:8080`, and before it the same Access rules as `citation-mcp.digitalsurgeon.dev` (login on `/oauth/authorize`, bypass elsewhere) | Both hostnames are listed. The Access rules must exist before the route |
| A2 | either | `curl -s -o /dev/null -w '%{http_code}\n' https://citeidentity.digitalsurgeon.dev/healthz` | `421`: the route works, and the old server refuses the new name |
| A3 | either | `grep -o 'https://[^/]*' <(curl -s -o /dev/null -w '%{redirect_url}' https://citeidentity.digitalsurgeon.dev/oauth/authorize)` | `https://digitalsurgeon.cloudflareaccess.com`. **Anything else: do not start the window** |
| A4 | either | `mkdir -p ~/scratch/citeidentity-window` | nothing |
| A5 | either | `grep -H 'v1.0 gate' ~/projects/citation-mcp/harness/reports/report_2026122[345]T*.md` | three lines, for December 23, 24 and 25, all ending `PASS` |
| A6 | either | `grep -H '^  "verdict"' /var/backups/dgx-secrets/20261225T*/manifest.json /var/backups/dgx-snapshots/user/20261225T*/manifest.json` | two lines, both `"verdict": "ok"`: the backups of December 25 |
| A7 | **PI only**, not checked | `sudo git -C /etc status --short -- citation-mcp systemd/system` | nothing. Otherwise settle those changes first |
| A8 | **PI only**, not checked | `sudo git -C /etc diff --cached --name-only` | nothing: no other change is waiting to be committed |
| A9 | either | `git -C ~/worktrees/citeidentity-v120 status -sb` | one line starting `## v1.2.0-rename` |
| A10 | either | `git -C ~/projects/citation-mcp status -sb` | `## main...origin/main` and nothing else |
| A11 | either | `git -C ~/projects/citation-mcp merge-base --is-ancestor main v1.2.0-rename && echo fast-forward possible` | `fast-forward possible` |
| A12 | either | `git -C ~/projects/dgx-infra merge-base --is-ancestor main citeidentity-rename && echo fast-forward possible` | `fast-forward possible`. The dgx-infra brief must use this branch name |
| A13 | either | `git -C ~/projects/dgx-infra grep -n -e projects/citation-mcp -e .config/citation-mcp -e citation-mcp.digitalsurgeon -e citation_mcp_cron citeidentity-rename -- scripts snapshot systemd` | nothing |
| A14 | either | `git -C ~/projects/hello-ai-v2 merge-base --is-ancestor main citeidentity-rename && echo fast-forward possible` | `fast-forward possible`. The Hello AI brief must use this branch name |
| A15 | either | `git -C ~/projects/hello-ai-v2 grep -n '^LIVE_SERVICE_DIR' citeidentity-rename -- citation/launcher.py` | one line ending `"/home/ankitsarin/projects/citeidentity"` |
| A16 | either | `ls -d ~/projects/citeidentity ~/.config/citeidentity` | `No such file or directory` twice |

## B. The window

### 1. Stop the nightly job

Current crontab line:
`30 9 * * *  /bin/bash /home/ankitsarin/projects/citation-mcp/harness/run_nightly.sh >> /home/ankitsarin/logs/citation_mcp_cron.log 2>&1`

| # | Who | Step | It should print |
|---|---|---|---|
| 1a | either | `crontab -l > ~/scratch/citeidentity-window/crontab.before` | nothing |
| 1b | either | `sed 's,^30 9 .*citation-mcp.*,# citeidentity-window: &,' ~/scratch/citeidentity-window/crontab.before > ~/scratch/citeidentity-window/crontab.window` | nothing |
| 1c | either | `crontab ~/scratch/citeidentity-window/crontab.window` | nothing |
| 1d | either | `diff ~/scratch/citeidentity-window/crontab.before <(crontab -l)` | one changed line: the nightly line, now starting `# citeidentity-window:` |
| 1e | either | `pgrep -af 'harness[.]cli'` | nothing: no harness run in progress |

### 2. Stop the old service

| # | Who | Step | It should print |
|---|---|---|---|
| 2a | **PI only** | `sudo systemctl disable --now citation-mcp` | `Removed` and the path of the link in `multi-user.target.wants` |
| 2b | either | `systemctl show citation-mcp -p ActiveState -p MainPID -p UnitFileState` | `MainPID=0`, `ActiveState=inactive`, `UnitFileState=disabled`, in any order |
| 2c | either | `date -u +%FT%TZ > ~/scratch/citeidentity-window/stopped_at && cat ~/scratch/citeidentity-window/stopped_at` | the time the service stopped |
| 2d | either | `ls -l ~/projects/citation-mcp/data` | `cache.db`, `oauth.db` and two folders. A clean stop normally removes `oauth.db-wal` and `oauth.db-shm`; if they are still there, the next steps carry them along |
| 2e | either | `find /proc -maxdepth 2 -name cwd -lname '/home/ankitsarin/projects/citation-mcp*' 2>/dev/null` | nothing. Otherwise close the terminal or Claude Code session that is open in that folder |

### 3. Archive the databases

| # | Who | Step | It should print |
|---|---|---|---|
| 3a | **PI only** | `mkdir -p ~/projects/citation-mcp/data/archive-1.1.0-$(date -u +%F)/original` | nothing |
| 3b | **PI only** | `cp -a ~/projects/citation-mcp/data/*.db* ~/projects/citation-mcp/data/archive-1.1.0-*/` | nothing |
| 3c | either | `cd ~/projects/citation-mcp/data && for f in *.db*; do cmp "$f" archive-1.1.0-*/"$f" && echo "same $f"; done; cd ~` | `same cache.db` and `same oauth.db`, and one line for each side file still present |

### 4. Move the folder and repair the worktrees

Between 4a and 4c, git commands inside `~/worktrees/citation-mcp-v110` and
`~/worktrees/citeidentity-v120` fail with `not a git repository`. Nothing is lost.

| # | Who | Step | It should print |
|---|---|---|---|
| 4a | **PI only** | `mv -T ~/projects/citation-mcp ~/projects/citeidentity` | nothing |
| 4b | either | `ls -d ~/projects/citeidentity/.git ~/projects/citation-mcp` | the first path, and `No such file or directory` for the second |
| 4c | either | `git -C ~/projects/citeidentity worktree repair` | two lines starting `repair:`, one for each worktree |
| 4d | either | `git -C ~/worktrees/citeidentity-v120 status -sb` | one line starting `## v1.2.0-rename` |
| 4e | either | `git -C ~/worktrees/citation-mcp-v110 status -sb` | `## v1.1.0-dev...origin/v1.1.0-dev` |

### 5. Bring in the 1.2.0 code

| # | Who | Step | It should print |
|---|---|---|---|
| 5a | **PI only** | `git -C ~/projects/citeidentity merge --ff-only v1.2.0-rename` | `Fast-forward` and a list of files |
| 5b | either | `git -C ~/projects/citeidentity rev-parse main v1.2.0-rename` | the same hash twice. This is the head now live |
| 5c | either | `find ~/projects/citeidentity/src/citation_mcp -type f -not -name '*.pyc'` | nothing: only compiled leftovers remain in the old package folder. `No such file or directory` is also correct; then skip 5d |
| 5d | **PI only** | `rm -r ~/projects/citeidentity/src/citation_mcp` | nothing |
| 5e | either | `git -C ~/projects/citeidentity status -sb` | one line, `## main...origin/main` with `ahead` and a number |

### 6. Build the new environment

| # | Who | Step | It should print |
|---|---|---|---|
| 6a | **PI only** | `mv -T ~/projects/citeidentity/.venv ~/projects/citeidentity/.venv-1.1.0` | nothing |
| 6b | **PI only** | `cd ~/projects/citeidentity && uv sync --frozen --offline; cd ~` | `Installed 51 packages` and the list. If it says a package is not in the cache, repeat without `--offline` |
| 6c | either | `~/projects/citeidentity/.venv/bin/citeidentity --help` | `usage: citeidentity` and the options |
| 6d | either | `/usr/bin/grep -rIl projects/citation-mcp ~/projects/citeidentity/.venv` | nothing: no script names the old path |

### 7. Set the old sign-in store aside

The cache database stays where it is.

| # | Who | Step | It should print |
|---|---|---|---|
| 7a | **PI only** | `mv ~/projects/citeidentity/data/oauth.db* ~/projects/citeidentity/data/archive-1.1.0-*/original/` | nothing |
| 7b | either | `ls ~/projects/citeidentity/data ~/projects/citeidentity/data/archive-1.1.0-*/original` | `cache.db` but no `oauth.db` in `data`; `oauth.db` in `original` |

### 8. The files under /etc

**8.1 Keep a copy.** The settings file is not copied; it is only moved.

| # | Who | Step | It should print |
|---|---|---|---|
| 8a | **PI only** | `sudo mkdir -m 700 /root/citeidentity-before` | nothing |
| 8b | **PI only** | `sudo cp -a /etc/systemd/system/citation-mcp.service /root/citeidentity-before/` | nothing |
| 8c | **PI only** | `sudo cp -a /etc/systemd/system/citation-mcp.service.d /root/citeidentity-before/` | nothing |
| 8d | **PI only** | `sudo cp -a /etc/systemd/system/dgx-snapshot-root.service /root/citeidentity-before/` | nothing |
| 8e | **PI only** | `sudo ls -R /root/citeidentity-before` | the two unit files, and the folder with `10-restart.conf`, `20-budget.conf` and `override.conf` |

**8.2 The unit file.**

| line | now | becomes |
|---|---|---|
| 2 | `Description=Citation MCP Server (Streamable HTTP transport)` | `Description=CiteIdentity server (Streamable HTTP transport)` |
| 3 | `Documentation=https://github.com/ankit-sarin/citation-mcp` | `Documentation=https://github.com/ankit-sarin/citeidentity` |
| 11 | `WorkingDirectory=/home/ankitsarin/projects/citation-mcp` | `WorkingDirectory=/home/ankitsarin/projects/citeidentity` |
| 12 | `ExecStart=/home/ankitsarin/projects/citation-mcp/.venv/bin/citation-mcp --transport http --host 127.0.0.1 --port 8080` | `ExecStart=/home/ankitsarin/projects/citeidentity/.venv/bin/citeidentity --transport http --host 127.0.0.1 --port 8080` |
| 20 | `ReadWritePaths=/home/ankitsarin/projects/citation-mcp/data /home/ankitsarin/projects/citation-mcp/logs` | `ReadWritePaths=/home/ankitsarin/projects/citeidentity/data /home/ankitsarin/projects/citeidentity/logs` |

| # | Who | Step | It should print |
|---|---|---|---|
| 8f | **PI only** | `sudo mv -T /etc/systemd/system/citation-mcp.service /etc/systemd/system/citeidentity.service` | nothing |
| 8g | **PI only** | `sudo sed -i 's,citation-mcp,citeidentity,g' /etc/systemd/system/citeidentity.service` | nothing |
| 8h | **PI only** | `sudo sed -i 's,Citation MCP Server,CiteIdentity server,' /etc/systemd/system/citeidentity.service` | nothing |
| 8i | either | `grep -n -e ^Desc -e ^Doc -e ^Work -e ^Exec -e ^ReadW /etc/systemd/system/citeidentity.service` | the five lines of the right-hand column, with these line numbers |

**8.3 The drop-in folder and the budget setting.** `20-budget.conf` line 2 is now
`Environment=CITATION_MCP_BULK_BUDGET_SECONDS=100` and becomes
`Environment=CITEIDENTITY_BULK_BUDGET_SECONDS=100`. `10-restart.conf` does not change.

| # | Who | Step | It should print |
|---|---|---|---|
| 8j | **PI only** | `sudo mv -T /etc/systemd/system/citation-mcp.service.d /etc/systemd/system/citeidentity.service.d` | nothing |
| 8k | **PI only** | `sudo sed -i 's,CITATION_MCP_,CITEIDENTITY_,' /etc/systemd/system/citeidentity.service.d/20-budget.conf` | nothing |
| 8l | either | `cat /etc/systemd/system/citeidentity.service.d/20-budget.conf` | `[Service]` and `Environment=CITEIDENTITY_BULK_BUDGET_SECONDS=100` |

**8.4 `override.conf`. Not checked against the file.** It also holds the line that names the settings
file: the unit and the other two drop-ins do not, and `systemctl show` reports one. So six values
change, not five.

| now | becomes |
|---|---|
| `OAUTH_ISSUER=https://citation-mcp.digitalsurgeon.dev` | `OAUTH_ISSUER=https://citeidentity.digitalsurgeon.dev` |
| `OAUTH_AUDIENCE=https://citation-mcp.digitalsurgeon.dev/` | `OAUTH_AUDIENCE=https://citeidentity.digitalsurgeon.dev` |
| `OAUTH_DB_PATH=/home/ankitsarin/projects/citation-mcp/data/oauth.db` | `OAUTH_DB_PATH=/home/ankitsarin/projects/citeidentity/data/oauth.db` |
| `CACHE_DB_PATH=/home/ankitsarin/projects/citation-mcp/data/cache.db` | `CACHE_DB_PATH=/home/ankitsarin/projects/citeidentity/data/cache.db` |
| `MCP_HOST_ALLOWLIST=citation-mcp.digitalsurgeon.dev,localhost,127.0.0.1` | `MCP_HOST_ALLOWLIST=citeidentity.digitalsurgeon.dev,localhost,127.0.0.1` |
| `EnvironmentFile=/etc/citation-mcp/citation-mcp.env` | `EnvironmentFile=/etc/citeidentity/citeidentity.env` |

| # | Who | Step | It should print |
|---|---|---|---|
| 8m | **PI only**, not checked | `sudo sed -i 's,citation-mcp,citeidentity,g' /etc/systemd/system/citeidentity.service.d/override.conf` | nothing |
| 8n | **PI only**, not checked | `sudo sed -i '/OAUTH_AUDIENCE=/s,digitalsurgeon.dev/,digitalsurgeon.dev,' /etc/systemd/system/citeidentity.service.d/override.conf` | nothing |
| 8o | **PI only**, not checked | `sudo grep -oh -e 'OAUTH_ISSUER=[^" ]*' -e 'OAUTH_AUDIENCE=[^" ]*' /etc/systemd/system/citeidentity.service.d/override.conf` | the two addresses from the table, neither ending in a slash |
| 8p | **PI only**, not checked | `sudo grep -oh -e 'MCP_HOST_ALLOWLIST=[^" ]*' -e '[A-Z]*_DB_PATH=[^" ]*' /etc/systemd/system/citeidentity.service.d/override.conf` | the host list and the two paths from the table |
| 8q | **PI only**, not checked | `sudo grep -h '^EnvironmentFile=' /etc/systemd/system/citeidentity.service.d/override.conf` | `EnvironmentFile=/etc/citeidentity/citeidentity.env` |
| 8r | **PI only**, not checked | `sudo stat -c '%a %U:%G' /etc/systemd/system/citeidentity.service.d/override.conf` | `640 root:root`, as before |

**8.5 The settings file.** Moved whole, never opened.

| # | Who | Step | It should print |
|---|---|---|---|
| 8s | **PI only**, not checked | `sudo mv -T /etc/citation-mcp /etc/citeidentity` | nothing |
| 8t | **PI only**, not checked | `sudo mv -T /etc/citeidentity/citation-mcp.env /etc/citeidentity/citeidentity.env` | nothing |
| 8u | **PI only**, not checked | `sudo ls -l /etc/citeidentity` | one file, `citeidentity.env`, `-rw------- 1 root root` |

**8.6 The root backup unit.** `dgx-snapshot-root.service` line 60 is now
`ReadWritePaths=/home/ankitsarin/projects/citation-mcp/data` and becomes
`ReadWritePaths=/home/ankitsarin/projects/citeidentity/data`.

| # | Who | Step | It should print |
|---|---|---|---|
| 8v | **PI only** | `sudo sed -i 's,projects/citation-mcp/data,projects/citeidentity/data,' /etc/systemd/system/dgx-snapshot-root.service` | nothing |
| 8w | either | `grep -n '^ReadWritePaths=' /etc/systemd/system/dgx-snapshot-root.service` | line 53 with `/var/backups/dgx-secrets`, and line 60 with the new path |

**8.7 Reload, enable, record.** The unit is enabled here, not in step 9, so that its new link is part
of the same `/etc` commit. Enabling does not start it.

| # | Who | Step | It should print |
|---|---|---|---|
| 8x | **PI only** | `sudo systemctl daemon-reload` | nothing |
| 8y | either | `systemctl show citeidentity -p EnvironmentFiles -p DropInPaths -p ReadWritePaths -p LoadState` | `LoadState=loaded`, the new settings path, three drop-ins, and the two new writable folders. No old name |
| 8z | **PI only** | `sudo systemctl enable citeidentity` | `Created symlink` and the path in `multi-user.target.wants` |
| 8aa | **PI only**, not checked | `sudo git -C /etc add -A -- citation-mcp citeidentity` | nothing |
| 8ab | **PI only**, not checked | `sudo git -C /etc add -A -- 'systemd/system/*citation-mcp.service*' 'systemd/system/*citeidentity.service*'` | nothing |
| 8ac | **PI only**, not checked | `sudo git -C /etc add -- systemd/system/dgx-snapshot-root.service` | nothing |
| 8ad | **PI only**, not checked | `sudo git -C /etc diff --cached --name-status` | only names: the settings file, the unit, the three drop-ins, the link and `dgx-snapshot-root.service`. Moves may show as `R` or as `D` and `A` |
| 8ae | **PI only**, not checked | `sudo git -C /etc -c user.name=ankitsarin -c user.email=ankitsarin@spark-59e4 commit -m 'CiteIdentity 1.2.0 switch-over'` | a commit line. The name is given because root has no git identity, and the commit is refused without one |
| 8af | **PI only**, not checked | `sudo git -C /etc show --stat --format=%s HEAD` | the message and the same files, and possibly `.etckeeper`, which records file modes |

### 9. Start the new service

| # | Who | Step | It should print |
|---|---|---|---|
| 9a | **PI only** | `sudo systemctl start citeidentity` | nothing |
| 9b | either | `sleep 10; systemctl show citeidentity -p ActiveState -p NRestarts -p ExecMainStatus -p UnitFileState` | `ActiveState=active`, `NRestarts=0`, `ExecMainStatus=0`, `UnitFileState=enabled` |
| 9c | **PI only** | **Only if 9b differs:** `sudo systemctl stop citeidentity` | nothing. Stop it before looking further: with a wrong path it would restart every 5 seconds without end |
| 9d | either | **Only if 9b differs:** `journalctl -u citeidentity -n 30 --no-pager` | the reason. Status 2 names a setting, 203 is a wrong path in `ExecStart`, 226 is a missing writable folder |

### 10. Local checks

| # | Who | Step | It should print |
|---|---|---|---|
| 10a | either | `curl -s -w ' %{http_code}\n' -H 'Host: localhost' http://127.0.0.1:8080/healthz` | `{"status":"ok"} 200` |
| 10b | either | `curl -s -w '\n%{http_code}\n' http://127.0.0.1:8080/.well-known/oauth-authorization-server` | `"issuer":"https://citeidentity.digitalsurgeon.dev"`, every endpoint under that address, and `200` |
| 10c | either | `curl -s -w '\n%{http_code}\n' http://127.0.0.1:8080/.well-known/oauth-protected-resource` | `"resource":"https://citeidentity.digitalsurgeon.dev"` without a final slash, and `200` |
| 10d | either | `curl -s -w ' %{http_code}\n' -H 'Host: citation-mcp.digitalsurgeon.dev' http://127.0.0.1:8080/healthz` | `Misdirected Request` and `421` |
| 10e | either | `curl -s -w ' %{http_code}\n' -H 'Host: citeidentity.digitalsurgeon.dev' http://127.0.0.1:8080/healthz` | `{"status":"ok"} 200` |
| 10f | either | `curl -s -D - -o /dev/null -X POST -H 'Content-Type: application/json' -d '{"jsonrpc":"2.0","method":"initialize","id":1}' http://127.0.0.1:8080/mcp` | `401 Unauthorized`, and a `www-authenticate` line with `https://citeidentity.digitalsurgeon.dev/.well-known/oauth-protected-resource` |
| 10g | either | `curl -s -w ' %{http_code}\n' 'http://127.0.0.1:8080/oauth/authorize?client_id=none&response_type=code'` | `unknown client_id` and `400`: no code is issued |
| 10h | either | `ls -l ~/projects/citeidentity/data` | a new `oauth.db` with today's time, and `cache.db` with its old time and size |

### 11. Checks from outside

These go through Cloudflare from any machine.

| # | Who | Step | It should print |
|---|---|---|---|
| 11a | either | `curl -s -w ' %{http_code}\n' https://citeidentity.digitalsurgeon.dev/healthz` | `{"status":"ok"} 200` |
| 11b | either | `curl -s -w '\n%{http_code}\n' https://citeidentity.digitalsurgeon.dev/.well-known/oauth-protected-resource` | as 10c |
| 11c | either | `grep -o 'https://[^/]*' <(curl -s -o /dev/null -w '%{redirect_url}' https://citeidentity.digitalsurgeon.dev/oauth/authorize)` | `https://digitalsurgeon.cloudflareaccess.com`. **Anything else: stop the service (9c); sign-in is not protected** |
| 11d | either | `curl -s -o /dev/null -w '%{http_code}\n' https://citation-mcp.digitalsurgeon.dev/healthz` | `421`: the old address no longer serves. Its route stays as the way back |

### 12. The claude.ai connector

| # | Who | Step | It should print |
|---|---|---|---|
| 12a | either | `stat -c '%y %s' ~/projects/citeidentity/data/cache.db` | the time and size before the call. Keep them |
| 12b | **PI only**, not checked | In claude.ai, Settings, Connectors: remove the connector `citation-mcp` | it is gone from the list |
| 12c | **PI only**, not checked | Add a custom connector named `CiteIdentity` with the address `https://citeidentity.digitalsurgeon.dev/mcp`, and sign in | the Cloudflare login, then the connector shown as connected with three tools |
| 12d | **PI only**, not checked | In a new conversation: *Use verifyCitation with doi 10.1056/NEJMoa2034577 and force_refresh true.* | `verified: true`. `force_refresh` matters: an answer already in the cache would not write to it |
| 12e | either | `stat -c '%y %s' ~/projects/citeidentity/data/cache.db` | a later time than in 12a |

### 13. The nightly harness sign-in

The sign-in ends on port 8765 of the DGX itself, so the browser's machine must forward that port.
Step 13g waits 300 seconds.

| # | Who | Step | It should print |
|---|---|---|---|
| 13a | either | `mv -T ~/.config/citation-mcp ~/.config/citeidentity` | nothing |
| 13b | either | `mkdir ~/.config/citeidentity/harness/old-1.1.0` | nothing |
| 13c | either | `mv ~/.config/citeidentity/harness/*.json ~/.config/citeidentity/harness/old-1.1.0/` | nothing |
| 13d | either | `ls -R ~/.config/citeidentity/harness` | only the folder `old-1.1.0`, holding `client.json` and `tokens.json` |
| 13e | either | `cd ~/projects/citeidentity && uv run --no-sync python -m harness.cli register; cd ~` | `Registered. client_id ends in` and 8 characters |
| 13f | **PI only**, not checked | On the MacBook, in its own terminal, left open: `ssh -N -L 8765:127.0.0.1:8765 ankitsarin@spark-59e4` | nothing; it stays open. Use the address you normally use for the DGX |
| 13g | **PI only** | `cd ~/projects/citeidentity && uv run --no-sync python -m harness.cli auth; cd ~` | an address to open in the MacBook's browser; after signing in, `Authorization complete.` Do not paste the address anywhere else. Then close 13f |
| 13h | either | `cd ~/projects/citeidentity && uv run --no-sync python -m harness.cli status; cd ~` | `"access_token_present": true` and a positive `access_expires_in_seconds`. No token is printed |
| 13i | either | `cd ~/projects/citeidentity && uv run --no-sync python -m harness.cli validate; cd ~` | after about two minutes, `Report written:` with a path under `projects/citeidentity`, and `v1.0 gate: PASS` |

### 14. The dgx-infra and Hello AI changes

| # | Who | Step | It should print |
|---|---|---|---|
| 14a | either | `git -C ~/projects/dgx-infra rev-parse main > ~/scratch/citeidentity-window/dgx-infra.before` | nothing |
| 14b | either | `git -C ~/projects/hello-ai-v2 rev-parse main > ~/scratch/citeidentity-window/hello-ai.before` | nothing |
| 14c | **PI only** | `git -C ~/projects/dgx-infra merge --ff-only citeidentity-rename` | `Fast-forward` and a list of files |
| 14d | either | `diff /etc/systemd/system/dgx-snapshot-root.service ~/projects/dgx-infra/systemd/dgx-snapshot-root.service && echo identical` | `identical` |
| 14e | either | `git -C ~/projects/dgx-infra push origin main` | `main -> main` |
| 14f | **PI only** | `git -C ~/projects/hello-ai-v2 merge --ff-only citeidentity-rename` | `Fast-forward` and a list of files |
| 14g | **PI only** | `sudo systemctl restart hello-ai` | nothing. Its guard then protects the new folder |
| 14h | either | `systemctl is-active hello-ai` | `active` |
| 14ha | either | `sleep 10; systemctl show hello-ai -p ActiveState -p NRestarts` | `ActiveState=active` and `NRestarts=0`, in any order |
| 14hb | either | `ss -tlnH 'sport = :7860'` | one line, listening on `127.0.0.1:7860` only |
| 14hc | either | `grep -oE '^[0-9]+ https://[^/]*' <(curl -s -o /dev/null -w '%{http_code} %{redirect_url}' https://hello.digitalsurgeon.dev/)` | `302 https://digitalsurgeon.cloudflareaccess.com` |
| 14hd | **PI only**, not checked | In the Hello AI page, in agent mode, ask for one citation to be checked. | a verifyCitation call marked "ok" on server "citation", and a checked notice under the answer. The citation server starts at the first citation call, so the restart alone does not exercise the launcher. |
| 14i | either | `git -C ~/projects/hello-ai-v2 push origin main` | `main -> main` |
| 14j | either | `bash ~/scripts/service_health_check.sh; echo "exit $?"` | `exit 0` and no `ALERT` line. On an alert it also sends an email |
| 14k | either | `grep -h citeidentity ~/logs/service_health_$(date +%Y%m%d)_*.log` | four lines, all starting `PASS` |
| 14l | either | `bash ~/scripts/morning_digest.sh --dry-run > ~/scratch/citeidentity-window/digest.txt 2>&1; grep -A1 'Validation Harness' ~/scratch/citeidentity-window/digest.txt` | `[PASS]`, and the report name from step 13i. `[SKIP]` means that it looks in the wrong folder. No email is sent |

### 15. Start the nightly job again

New line:
`30 9 * * *  /bin/bash /home/ankitsarin/projects/citeidentity/harness/run_nightly.sh >> /home/ankitsarin/logs/citeidentity_cron.log 2>&1`

| # | Who | Step | It should print |
|---|---|---|---|
| 15a | either | `sed -e 's,projects/citation-mcp/,projects/citeidentity/,' -e 's,citation_mcp_cron,citeidentity_cron,' ~/scratch/citeidentity-window/crontab.before > ~/scratch/citeidentity-window/crontab.after` | nothing |
| 15b | either | `crontab ~/scratch/citeidentity-window/crontab.after` | nothing |
| 15c | either | `diff ~/scratch/citeidentity-window/crontab.before <(crontab -l)` | one changed line: the old nightly line, and the new one above |

### 16. Moved

The worktree repair is now steps 4c to 4e. The number 16 is kept so that later numbers do not change.

### 17. Search for the old name

| # | Who | Step | It should print |
|---|---|---|---|
| 17a | **PI only**, not checked | `sudo /usr/bin/grep -rIliE 'citation[-_ .]?mcp' /etc --exclude-dir=.git` | nothing, or `/etc/.etckeeper` |
| 17b | either | `/usr/bin/grep -niE 'citation[-_ .]?mcp' <(crontab -l)` | nothing |
| 17c | either | `git -C ~/projects/citeidentity grep -liE 'citation[-_ .]?mcp'` | only the files allowed by `tests/test_name_guard.py`: `CHANGELOG.md`, `CITATION.cff`, `README.md`, five files in `docs/`, `src/citeidentity/config.py` and `tests/test_old_settings.py` |
| 17d | either | `git -C ~/projects/dgx-infra grep -liE 'citation[-_ .]?mcp'` | only files in the list below |
| 17e | either | `git -C ~/projects/hello-ai-v2 grep -liE 'citation[-_ .]?mcp'` | only files in the list below |
| 17f | either | `/usr/bin/grep -rIliE 'citation[-_ .]?mcp' ~/.config ~/.bash_aliases --exclude='*.env'` | `~/.bash_aliases` (section G) and `client.json` in `old-1.1.0`. A browser or application folder may keep the old address in its history |

**Paths allowed to keep the old name:**

- **This project:** the files in 17c; and, not tracked by git, `data/archive-1.1.0-*`, `.venv-1.1.0`,
  `harness/reports`, `data/regression_30_baseline`, `primer-history`, and until section G is done
  `primer.md` and `.claude/settings.local.json`.
- **dgx-infra:** only `ops/` and `docs/`, which are records. The tool script and the backup artifact
  name were renamed on the branch (`bf2a02d`).
- **hello-ai-v2:** everything about its own pinned copy of version 1.1.0, which keeps its name
  (`citation/`, `config/mcp_servers.json`, `mcp_tools.py`, `tests/`), and `docs/`, `CLAUDE.md` and
  `primer.md`.
- **The study:** all of `~/projects/surgical-citation-audit` and its configuration. **Do not rename anything there.**
- **Elsewhere:** `~/.local/share/hello-ai/citation-mcp-1.1.0`, `~/logs`, `~/scratch`,
  `~/claude-session-archive`, `~/.claude`, `/root/citeidentity-before`, `/var/backups`, and the
  worktree folder `~/worktrees/citation-mcp-v110`.

## C. The way back to 1.1.0

The table undoes the window in reverse order. **Find the row for the last step you finished, start
there, and run every row to the end.**

| Last step finished | Start at |
|---|---|
| 14, 15 or 17 | R1 |
| 13 | R7 |
| 12 | R11 |
| 9, 10 or 11, or 8 | R12 |
| 7 | R25 |
| 6 | R27 |
| 5 | R29 |
| 4 | R31 |
| 2 or 3 | R33 |
| 1 | R38 |

If you stopped partway through a step, start at that step's row. `No such file or directory`
or `does not exist` there means that this part had not been done yet: go on to the next row.

The old code and the old environment go back together: the environment points at the source folder.
No rebuild is needed. Nothing is deleted, so 1.2.0 can be brought back later.

| # | Who | Step | It should print |
|---|---|---|---|
| R1 | either | `crontab ~/scratch/citeidentity-window/crontab.window` | nothing: the nightly job is off |
| R2 | **PI only** | `git -C ~/projects/dgx-infra revert --no-edit $(cat ~/scratch/citeidentity-window/dgx-infra.before)..main` | one `Revert` commit for each commit of 14c. If other work has landed since, stop and revert only the commits of 14c |
| R3 | either | `git -C ~/projects/dgx-infra push origin main` | `main -> main` |
| R4 | **PI only** | `git -C ~/projects/hello-ai-v2 revert --no-edit $(cat ~/scratch/citeidentity-window/hello-ai.before)..main` | as R2, for 14f |
| R5 | either | `git -C ~/projects/hello-ai-v2 push origin main` | `main -> main` |
| R6 | **PI only** | `sudo systemctl restart hello-ai` | nothing |
| R7 | either | `mkdir ~/.config/citeidentity/harness/new-1.2.0` | nothing. Start of undoing step 13 |
| R8 | either | `mv ~/.config/citeidentity/harness/*.json ~/.config/citeidentity/harness/new-1.2.0/` | nothing |
| R9 | either | `mv ~/.config/citeidentity/harness/old-1.1.0/*.json ~/.config/citeidentity/harness/` | nothing |
| R10 | either | `mv -T ~/.config/citeidentity ~/.config/citation-mcp` | nothing |
| R11 | **PI only**, not checked | In claude.ai, Settings, Connectors: remove the connector `CiteIdentity` | it is gone. The old one is added again in R39 |
| R12 | **PI only** | `sudo systemctl disable --now citeidentity` | `Removed` and the path of the link. Start of undoing steps 9 and 8 |
| R13 | **PI only** | `sudo mkdir -m 700 /root/citeidentity-after` | nothing |
| R14 | **PI only** | `sudo mv /etc/systemd/system/citeidentity.service /root/citeidentity-after/` | nothing |
| R15 | **PI only** | `sudo mv /etc/systemd/system/citeidentity.service.d /root/citeidentity-after/` | nothing |
| R16 | **PI only** | `sudo cp -a /root/citeidentity-before/citation-mcp.service /etc/systemd/system/` | nothing |
| R17 | **PI only** | `sudo cp -a /root/citeidentity-before/citation-mcp.service.d /etc/systemd/system/` | nothing |
| R18 | **PI only** | `sudo cp -a /root/citeidentity-before/dgx-snapshot-root.service /etc/systemd/system/` | nothing |
| R19 | **PI only**, not checked | `sudo mv -T /etc/citeidentity/citeidentity.env /etc/citeidentity/citation-mcp.env` | nothing |
| R20 | **PI only**, not checked | `sudo mv -T /etc/citeidentity /etc/citation-mcp` | nothing |
| R21 | **PI only** | `sudo systemctl daemon-reload` | nothing |
| R22 | either | `systemctl show citation-mcp -p EnvironmentFiles -p DropInPaths -p ReadWritePaths -p LoadState` | `LoadState=loaded` and only old names |
| R23 | **PI only**, not checked | `sudo ls -l /etc/citation-mcp` | one file, `citation-mcp.env`, `-rw------- 1 root root` |
| R24 | either | `grep -n '^ReadWritePaths=' /etc/systemd/system/dgx-snapshot-root.service` | line 60 with `projects/citation-mcp/data` |
| R25 | **PI only** | `mkdir ~/projects/citeidentity/data/store-1.2.0 && mv ~/projects/citeidentity/data/oauth.db* ~/projects/citeidentity/data/store-1.2.0/` | nothing. `No such file or directory` is correct if step 9 was never run |
| R26 | **PI only** | `mv ~/projects/citeidentity/data/archive-1.1.0-*/original/oauth.db* ~/projects/citeidentity/data/` | nothing. The cache stays: 1.1.0 reads what 1.2.0 wrote |
| R27 | **PI only** | `mv -T ~/projects/citeidentity/.venv ~/projects/citeidentity/.venv-1.2.0` | nothing |
| R28 | **PI only** | `mv -T ~/projects/citeidentity/.venv-1.1.0 ~/projects/citeidentity/.venv` | nothing |
| R29 | **PI only** | `git -C ~/projects/citeidentity switch --detach 036ef01` | `HEAD is now at 036ef01` |
| R30 | either | `ls ~/projects/citeidentity/src/citation_mcp/cli.py` | the path: the old package is back |
| R31 | **PI only** | `mv -T ~/projects/citeidentity ~/projects/citation-mcp` | nothing |
| R32 | either | `git -C ~/projects/citation-mcp worktree repair && git -C ~/worktrees/citeidentity-v120 status -sb && git -C ~/worktrees/citation-mcp-v110 status -sb` | two lines starting `repair:` (none if 4c was never run), then `## v1.2.0-rename` and `## v1.1.0-dev...origin/v1.1.0-dev` |
| R33 | either | `ls -l ~/projects/citation-mcp/data ~/projects/citation-mcp/.venv/bin/citation-mcp` | `cache.db`, `oauth.db` and the command |
| R34 | **PI only** | `sudo systemctl enable --now citation-mcp` | `Created symlink` and the path |
| R35 | either | `sleep 10; systemctl show citation-mcp -p ActiveState -p NRestarts -p UnitFileState` | `ActiveState=active`, `NRestarts=0`, `UnitFileState=enabled` |
| R36 | either | `curl -s https://citation-mcp.digitalsurgeon.dev/.well-known/oauth-protected-resource` | `"resource":"https://citation-mcp.digitalsurgeon.dev"` |
| R37 | **PI only**, not checked | **Only if you started at R12 or above:** `sudo etckeeper commit 'Back to citation-mcp 1.1.0'` | a commit line. It records every open change in `/etc`; A7 and A8 showed there were no others |
| R38 | either | `crontab ~/scratch/citeidentity-window/crontab.before` | nothing: the nightly job runs again as before |
| R39 | **PI only**, not checked | **Only if you started at R11 or above:** add the connector `citation-mcp` in claude.ai with `https://citation-mcp.digitalsurgeon.dev/mcp` and sign in | connected, three tools |

To return to 1.2.0 later, first run `git -C ~/projects/citation-mcp switch main` and rename or remove
the leftovers of the first attempt (`data/archive-1.1.0-*`, `.venv-1.2.0`, `data/store-1.2.0`,
`/root/citeidentity-before`, `/root/citeidentity-after`). Then start again at section B.

## D. The next 30 nights

A **clean night** is one on which D1 to D5 all print what they should. Run them after 13:35 UTC.

| # | Who | Step | It should print |
|---|---|---|---|
| D1 | either | `grep -H -e 'Hard tier' -e 'Tolerant tier' -e 'v1.0 gate' ~/projects/citeidentity/harness/reports/report_$(date -u +%Y%m%d)T093*.md` | three lines, all `PASS` |
| D2 | either | `grep -h citeidentity ~/logs/service_health_$(date +%Y%m%d)_*.log` | four lines for each run so far today, all starting `PASS` |
| D3 | either | `grep -A1 'Validation Harness' ~/logs/morning_digest_$(date +%Y%m%d).log` | `[PASS]` and today's report name |
| D4 | either | `grep -c -e 'OAuth error' -e 'No valid tokens' -e 'harness failed' ~/logs/citeidentity_cron.log` | `0`: no sign-in failure so far |
| D5 | either | `grep -H '^  "verdict"' /var/backups/dgx-secrets/$(date -u +%Y%m%d)T*/manifest.json` | `"verdict": "ok"`. The first night proves that the root backup found the moved files |

**Night one: refused requests for each database.** The databases now see a new product name. This
prints how many of the 30 rows each database failed on the cold pass, for the latest six runs:

| # | Who | Step | It should print |
|---|---|---|---|
| D6 | either | `python3 -c "import json,glob,collections as c; [print(f[-26:-10], dict(c.Counter(x.split(':')[0].split()[0] for r in json.load(open(f))['rows'] for x in r['actual']['databases_failed']))) for f in sorted(glob.glob('/home/ankitsarin/projects/citeidentity/harness/reports/report_*.cold.json'))[-6:]]"` | one line for each run |

Compare with the nights before the switch-over:

| night | cold pass |
|---|---|
| December 23 | Semantic Scholar 5, Crossref 4 |
| December 24 | Semantic Scholar 13, Crossref 2, PubMed 1 |
| December 25 | Semantic Scholar 17, Crossref 2 |

These counts vary a lot from night to night, so one high night proves nothing. A database that fails
on nearly every row for three nights, and did not before, is worth a report.

## E. Release, after three clean nights

| # | Who | Step | It should print |
|---|---|---|---|
| E1 | **PI only** | `gh repo rename citeidentity -R ankit-sarin/citation-mcp --yes` | `Renamed repository ankit-sarin/citeidentity` |
| E2 | either | `git -C ~/projects/citeidentity remote set-url origin git@github.com:ankit-sarin/citeidentity.git` | nothing. This is the only clone on the DGX, and its worktrees share the setting |
| E3 | either | `git -C ~/worktrees/citeidentity-v120 remote -v` | the new address twice |
| E4 | either | `git -C ~/worktrees/citeidentity-v120 fetch origin` | nothing, or a list of refs |
| E5 | either | `git -C ~/worktrees/citeidentity-v120 merge-base --is-ancestor origin/main v1.2.0-rename && echo fast-forward possible` | `fast-forward possible` |
| E6 | **PI only**, not checked | On zenodo.org, account menu, GitHub: press **Sync now** and find `ankit-sarin/citeidentity` | it is listed and switched **on**. **If it is not, stop here**: a release made now would get no DOI, or a new concept DOI |
| E7 | either | `sed -i "s/^## \[1.2.0\] — unreleased/## [1.2.0] — $(date -u +%F)/" ~/worktrees/citeidentity-v120/CHANGELOG.md` | nothing |
| E8 | either | `sed -i "s/^date-released: .*/date-released: $(date -u +%F)/" ~/worktrees/citeidentity-v120/CITATION.cff` | nothing |
| E9 | either | `git -C ~/worktrees/citeidentity-v120 diff --stat` | `CHANGELOG.md` and `CITATION.cff`, one line changed in each |
| E10 | either | `git -C ~/worktrees/citeidentity-v120 commit -am "chore: release 1.2.0"` | a commit line, 2 files changed |
| E11 | either | `git -C ~/worktrees/citeidentity-v120 push origin v1.2.0-rename v1.2.0-rename:main` | two lines, one for each branch. If `main` is not a fast-forward, the push is rejected |
| E12 | either | `git -C ~/worktrees/citeidentity-v120 tag -a v1.2.0 -m "v1.2.0"` | nothing |
| E13 | either | `git -C ~/worktrees/citeidentity-v120 push origin v1.2.0` | `* [new tag] v1.2.0 -> v1.2.0` |
| E14 | either | `sed -n '/^## \[1.2.0\]/,/^## \[1.1.0\]/{/^## /d;p}' ~/worktrees/citeidentity-v120/CHANGELOG.md > ~/scratch/citeidentity-window/notes.md; cat ~/scratch/citeidentity-window/notes.md` | the 1.2.0 entry without its heading |
| E15 | **PI only** | `gh release create v1.2.0 -R ankit-sarin/citeidentity --verify-tag --title "CiteIdentity v1.2.0" --notes-file ~/scratch/citeidentity-window/notes.md` | the address of the release page. Zenodo archives it within a minute; this cannot be undone |
| E16 | either | `basename "$(curl -sL -o /dev/null -w '%{url_effective}' https://doi.org/10.5281/zenodo.24215783)" > ~/scratch/citeidentity-window/zenodo_id; cat ~/scratch/citeidentity-window/zenodo_id` | a number other than `25540665`. The version DOI is `10.5281/zenodo.` and that number. If it is still `25540665`, wait a minute and repeat |
| E17 | either | `sed -i "s,^- Version 1.1.0: .*,- Version 1.2.0: [10.5281/zenodo.$(cat ~/scratch/citeidentity-window/zenodo_id)](https://doi.org/10.5281/zenodo.$(cat ~/scratch/citeidentity-window/zenodo_id))\n&," ~/worktrees/citeidentity-v120/README.md` | nothing |
| E18 | either | `sed -i "s,^Example: Sarin A\. .*,Example: Sarin A. CiteIdentity: self-hosted MCP server for citation verification. Version 1.2.0. Zenodo; $(date -u +%Y). doi:10.5281/zenodo.$(cat ~/scratch/citeidentity-window/zenodo_id)," ~/worktrees/citeidentity-v120/README.md` | nothing |
| E19 | either | `sed -i "s,^license: MIT,  - type: doi\n    value: 10.5281/zenodo.$(cat ~/scratch/citeidentity-window/zenodo_id)\n    description: \"Version 1.2.0\"\n&," ~/worktrees/citeidentity-v120/CITATION.cff` | nothing |
| E20 | either | `git -C ~/worktrees/citeidentity-v120 diff -U0` | in `README.md` one new version line and the corrected example; in `CITATION.cff` three new lines; all with the new number |
| E21 | either | `cd ~/worktrees/citeidentity-v120 && .venv/bin/python -m pytest -q tests/test_name_guard.py tests/test_v104_repairs.py; cd ~` | all passed |
| E22 | either | `git -C ~/worktrees/citeidentity-v120 commit -am "docs: v1.2.0 Zenodo DOI"` | a commit line, 2 files changed |
| E23 | either | `git -C ~/worktrees/citeidentity-v120 push origin v1.2.0-rename v1.2.0-rename:main` | two lines, one for each branch |
| E24 | **PI only** | `git -C ~/projects/citeidentity merge --ff-only v1.2.0-rename` | `Fast-forward`; `CHANGELOG.md`, `CITATION.cff` and `README.md`. No restart is needed |

After E1, GitHub redirects the old repository address. Do not create a new repository named
`citation-mcp`: that would end the redirect, and with it the links in the papers and Zenodo records.

## F. After 30 clean nights

Each step ends part of the way back. **Only on the PI's word.**

| # | Who | Step | It should print |
|---|---|---|---|
| F1 | **PI only**, not checked | In the Cloudflare dashboard: remove the route `citation-mcp.digitalsurgeon.dev`, then its Access rules | the hostname is gone. Remove the route first, so that it is never open without its rules |
| F2 | either | `curl -s -o /dev/null -w '%{http_code}\n' https://citation-mcp.digitalsurgeon.dev/healthz` | `000`, or a Cloudflare error status, not `421` |
| F3 | **PI only** | `rm -r ~/projects/citeidentity/.venv-1.1.0` | nothing |
| F4 | **PI only** | `ls -R ~/projects/citeidentity/data/archive-1.1.0-*` | the copies of both databases, and `original` with the old sign-in store. Look before F5 |
| F5 | **PI only** | `rm -r ~/projects/citeidentity/data/archive-1.1.0-*` | nothing. This deletes the old sign-in store for good |
| F6 | **PI only** | `sudo rm -r /root/citeidentity-before` | nothing |

## G. Open items for other lanes

Listed, not solved here. None of them stops the service.

- **claude-config:** two lines in `~/.claude/settings.json` that describe repository visibility and
  sensitive locations; the alias `cc-mcp` in `~/.bash_aliases`, which fails from step 4 on.
- **Global primer:** the service, port, project and crontab rows in `~/.claude/primer.md`, and the
  tunnel route.
- **Claude Code's project history:** sessions and memory stay under the old folder name in
  `~/.claude/projects`. A session opened in the new folder starts without that memory.
- **This project's untracked files:** `primer.md`, and the saved approvals in
  `.claude/settings.local.json`, which name the old folder and unit.
- **claude.ai skills:** manuscript-audit, advanced-researcher, manuscript-drafter, architect-handoff,
  academic-slides, grant-drafter and presentation-planner name the old connector in their text. They
  test for the tool names, which do not change.
- **Project plans** in claude.ai.
- **Hello AI's pin:** its private copy of 1.1.0 keeps the old name and settings until its next version.
  Its branch `next` is brought up to date by merging `main` into it, and is never rebased.
