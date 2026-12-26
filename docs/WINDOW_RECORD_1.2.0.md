# Window record: CiteIdentity 1.2.0

The switch-over from citation-mcp 1.1.0, run from `docs/RELEASE_1.2.0_STEPS.md` at `a7a45b5`.

## Times

All times UTC, December 26, 2026.

- **Start:** 01:17, step 1 (nightly job off). The old service stopped at about 01:18.
- **End:** 01:55, step 17f. The PI's steps after that, 17a and its fix, are in the addendum; their times
  were not recorded in this session.

## Step tables

Copied from the session reports, with the printed values as reported there. They hold the steps Claude
Code ran. The PI's own steps are not in them. The PI reported that A7 and A8 printed nothing, and that 2a
printed `Removed "/etc/systemd/system/multi-user.target.wants/citation-mcp.service".`

### Steps A2 to 1e

| Step | Expected | Actual | Result |
|---|---|---|---|
| A2 | `421` | `421` | match |
| A3 | `https://digitalsurgeon.cloudflareaccess.com` | the same | match |
| A4 | nothing | nothing | match |
| A5 | three lines ending `PASS` | December 23, 24 and 25, all `PASS` | match |
| A6 | two lines, `"verdict": "ok"` | `20261225T104618Z` (root) and `20261225T103058Z` (user), both `ok` | match |
| A9 | starts `## v1.2.0-rename` | `## v1.2.0-rename` | match |
| A10 | `## main...origin/main` only | the same | match |
| A11 | `fast-forward possible` | the same | match |
| A12 | `fast-forward possible` | the same | match |
| A13 | nothing | nothing | match |
| A14 | `fast-forward possible` | the same | match |
| A15 | one line ending in the new path | `citation/launcher.py:44`, ending `"/home/ankitsarin/projects/citeidentity"` | match |
| A16 | `No such file or directory` twice | twice | match |
| 1a | nothing | nothing | match |
| 1b | nothing | nothing | match |
| 1c | nothing | nothing | match |
| 1d | one changed line | line 8, now starting `# citeidentity-window:` | match |
| 1e | nothing | nothing | match |

### Steps 2b to 2e

| Step | Should print | Printed | Result |
|---|---|---|---|
| 2b | `MainPID=0`, `inactive`, `disabled` | `MainPID=0`, `ActiveState=inactive`, `UnitFileState=disabled` | match |
| 2c | the stop time | `2026-12-26T01:22:36Z` | match |
| 2d | `cache.db`, `oauth.db` and two folders | `cache.db` (18,399,232 bytes), `oauth.db` (970,752 bytes), `backups`, `regression_30_baseline` | match |
| 2e | nothing | nothing | match |

### Step 3c

| Step | Should print | Printed | Result |
|---|---|---|---|
| 3c | `same cache.db` and `same oauth.db` | `same cache.db`, `same oauth.db` | match |

### Steps 4b to 4e

| Step | Should print | Printed | Result |
|---|---|---|---|
| 4b | the new path, and `No such file or directory` for the old one | exactly that | match |
| 4c | two lines starting `repair:` | two, one for each worktree | match |
| 4d | a line starting `## v1.2.0-rename` | `## v1.2.0-rename` | match |
| 4e | `## v1.1.0-dev...origin/v1.1.0-dev` | the same | match |

### Steps 5b to 5c

| Step | Should print | Printed | Result |
|---|---|---|---|
| 5b | the same hash twice | `a7a45b5c27886f4e26fcedd0ade4275505f240a3`, twice | match |
| 5c | nothing | nothing | match |

### Step 5e

| Step | Should print | Printed | Result |
|---|---|---|---|
| 5e | `## main...origin/main` with `ahead` and a number | `## main...origin/main [ahead 9]` | match |

### Steps 6c to 6d

| Step | Should print | Printed | Result |
|---|---|---|---|
| 6c | `usage: citeidentity` and the options | `usage: citeidentity [-h] [--transport {stdio,http}] [--host HOST] [--port PORT]`, then the options | match |
| 6d | nothing | nothing | match |

### Step 7b

| Step | Should print | Printed | Result |
|---|---|---|---|
| 7b | `cache.db` but no `oauth.db` in `data`; `oauth.db` in `original` | `data`: `cache.db`, the archive and two folders; `original`: `oauth.db` | match |

### Step 8i

| Step | Should print | Printed | Result |
|---|---|---|---|
| 8i | the five new lines, numbered 2, 3, 11, 12 and 20 | all five, exactly as in the runbook's right-hand column | match |

### Step 8l

| Step | Should print | Printed | Result |
|---|---|---|---|
| 8l | `[Service]` and `Environment=CITEIDENTITY_BULK_BUDGET_SECONDS=100` | exactly those two lines | match |

### Step 8w

| Step | Should print | Printed | Result |
|---|---|---|---|
| 8w | line 53 with `/var/backups/dgx-secrets`, line 60 with the new path | `53:ReadWritePaths=/var/backups/dgx-secrets`, `60:ReadWritePaths=/home/ankitsarin/projects/citeidentity/data` | match |

### Step 8y

| Step | Should print | Printed | Result |
|---|---|---|---|
| 8y | `LoadState=loaded` | `LoadState=loaded` | match |
| 8y | the new settings path | `/etc/citeidentity/citeidentity.env` | match |
| 8y | three drop-ins | `10-restart.conf`, `20-budget.conf`, `override.conf`, all under `citeidentity.service.d` | match |
| 8y | two new writable folders | `.../projects/citeidentity/data` and `.../projects/citeidentity/logs` | match |
| 8y | no old name | none | match |

### Steps 9b to 11d

| Step | Should print | Printed | Result |
|---|---|---|---|
| 9b | `active`, `NRestarts=0`, `ExecMainStatus=0`, `enabled` | the same | match |
| 10a | `{"status":"ok"} 200` | the same | match |
| 10b | new issuer, all endpoints under it, `200` | the same | match |
| 10c | new `resource` without a final slash, `200` | the same | match |
| 10d | `Misdirected Request` and `421` | the same | match |
| 10e | `{"status":"ok"} 200` | the same | match |
| 10f | `401` and the new address in `www-authenticate` | the same | match |
| 10g | `unknown client_id` and `400` | the same | match |
| 10h | a new `oauth.db`; `cache.db` unchanged | `oauth.db` from 01:36; `cache.db` still Dec 25 09:31, 18,399,232 bytes | match |
| 11a | `{"status":"ok"} 200` | the same | match |
| 11b | as 10c | the same | match |
| 11c | `https://digitalsurgeon.cloudflareaccess.com` | the same | match |
| 11d | `421` | `421` | match |

### Step 12a

| Step | Should print | Printed | Result |
|---|---|---|---|
| 12a | the time and size before the call | `2026-12-25 09:31:55.937298657 +0000`, 18,399,232 bytes | match; recorded for 12e |

### Steps 12e to 13e

| Step | Should print | Printed | Result |
|---|---|---|---|
| 12e | a later time than 12a | `2026-12-26 01:40:47 +0000`, 18,407,424 bytes | match |
| 13a | nothing | nothing | match |
| 13b | nothing | nothing | match |
| 13c | nothing | nothing | match |
| 13d | only `old-1.1.0`, with two files | `old-1.1.0`, holding `client.json` and `tokens.json` | match |
| 13e | `Registered. client_id ends in` and 8 characters | `Registered. client_id ends in jq6Ct3zQ.` | match |

### Steps 13h to 13i

| Step | Should print | Printed | Result |
|---|---|---|---|
| 13h | `"access_token_present": true` and a positive `access_expires_in_seconds` | `true` and `3567` | match |
| 13i | `Report written:` under `projects/citeidentity`, and `v1.0 gate: PASS` | `.../projects/citeidentity/harness/reports/report_20261226T014654Z.md`, `v1.0 gate: PASS` | match |

### Steps 14a to 14b

| Step | Should print | Printed | Result |
|---|---|---|---|
| 14a | nothing | nothing | match |
| 14b | nothing | nothing | match |

### Steps 14d to 14e

| Step | Should print | Printed | Result |
|---|---|---|---|
| 14d | `identical` | `identical` | match |
| 14e | `main -> main` | `9d1cdea..bf2a02d  main -> main` | match |

### Steps 14h to 14l

| Step | Should print | Printed | Result |
|---|---|---|---|
| 14h | `active` | `active` | match |
| 14ha | `ActiveState=active`, `NRestarts=0` | the same | match |
| 14hb | one line, `127.0.0.1:7860` only | one line, `127.0.0.1:7860` | match |
| 14hc | `302 https://digitalsurgeon.cloudflareaccess.com` | the same | match |
| 14i | `main -> main` | `5e634a7..40b12fa  main -> main` | match |
| 14j | `exit 0`, no `ALERT` | `exit 0`, no `ALERT` | match |
| 14k | four lines, all `PASS` | four lines, all `PASS` | match |
| 14l | `[PASS]` and the report name from 13i | `[PASS] CiteIdentity Validation Harness`, `report_20261226T014654Z.md` | match |

### Steps 15a to 17f

| Step | Should print | Printed | Result |
|---|---|---|---|
| 15a | nothing | nothing | match |
| 15b | nothing | nothing | match |
| 15c | one changed line | line 8, now with the new folder and log name | match |
| 17b | nothing | nothing | match |
| 17c | only the 10 allowed files | exactly those 10 | match |
| 17d | only `ops/` and `docs/` | 11 files, all in those two folders | match |
| 17e | only the allowed Hello AI paths | 13 files, all allowed | match |
| 17f | `~/.bash_aliases` and the old `client.json` | exactly those two | match |

## Final state

| Item | Value |
|---|---|
| Head live in `~/projects/citeidentity` | `a7a45b5c27886f4e26fcedd0ade4275505f240a3` |
| `citeidentity` service started | 2026-12-26 01:36:07 UTC, no restarts |
| dgx-infra `main` | `bf2a02d72bac8e4810835ed83140f6ec4c96af9b`, pushed |
| hello-ai-v2 `main` | `40b12fa77b3bc712ec61ba16357435f03ec18728`, pushed |
| `hello-ai` service started | 2026-12-26 01:52:30 UTC |
| Harness verdict (13i) | `v1.0 gate: PASS`; both tiers PASS, 30 of 30 rows |

## Architect addendum: steps run by the PI outside the runbook

All times UTC, December 26, 2026. Outputs are quoted from the PI's terminal.

1. Sign-in store mode. After step 13, the PI ran chmod 600 on data/oauth.db*. stat printed
   600 for oauth.db, oauth.db-shm and oauth.db-wal. The code still creates a new store as
   644; that is an open source finding, not fixed in 1.2.0 unless the PI rules otherwise.
2. Step 13f. No ssh forward was opened. The MacBook's port 8765 was already forwarded to the
   DGX's 127.0.0.1:8765 by the VS Code window connected as SSH: dgx-tailscale, and 13g used
   that forward.
3. Step 17a, first run, printed one path:
   /etc/systemd/system/citeidentity.service.d/override.conf
   The match was line 12, a comment: "# Citation-mcp database backends". The runbook's
   edits replaced lower-case spellings and missed this capitalised one.
4. Fix. Line 12 was reworded to "# CiteIdentity database backends". After daemon-reload the
   service read NRestarts=0, ActiveState=active, ActiveEnterTimestamp=Sat 2026-12-26
   01:36:07 UTC. The change is /etc commit f747fd4, "1 file changed, 1 insertion(+),
   1 deletion(-)". A plain git commit as root was refused for want of an author identity;
   the commit borrowed the author of c21dbde for that one commit, with no config change.
5. Step 17a, re-run, printed nothing.
6. Runbook corrections owed before this runbook is reused: search /etc case-insensitively
   for every spelling before step 8ae; give the /etc commit command with an explicit author;
   state the MacBook's ssh host alias for 13f and check for an existing forward first.

## After the window

Window end. Step 17a first ran at about 01:56 UTC, the fix was committed at about 01:57
UTC, and the re-run printed nothing at about 01:58 UTC. These are the times the PI sent
each output to the architect, not clock readings from the DGX.

PI rulings (December 25, 2026 Pacific):
1. Push main now. main was pushed to origin at a7a45b5 before the release. Until the
   repository is renamed at release, the public repository still carries its old name and
   the README's repository address does not resolve.
2. The fix for new sign-in stores being created as mode 644 is deferred to 1.2.1. The live
   store was set to 600 by hand during the window.

Port 8080 (CI-12): one process, MainPID and listener the same, working directory
~/projects/citeidentity, started through that folder's .venv. A VS Code Ports label showing
the old folder at about 01:45 UTC was stale.

Still to merge before release: this branch is ahead of main by the record commits and the
name-guard allowance. They reach the live tree by a fast-forward the PI runs.
