# Release and deployment of v1.1.0

Written for the PI. One command per step, each a single line. Run them in order on the DGX
(`ankitsarin@spark-59e4`), and compare the output before going on. Stop at the first difference.

**PI only** marks a step Claude Code never runs: a change in the live tree, `sudo`, a browser, or
an account setting. The other steps can be given to Claude Code in a brief.

**Do not start between 09:15 and 09:50 UTC**, when the nightly harness runs.

## Before you start

| # | Who | Step | It should print |
|---|---|---|---|
| 1 | either | `git -C ~/worktrees/citation-mcp-v110 status -sb` | `## v1.1.0-dev...origin/v1.1.0-dev` and nothing else |
| 2 | either | `git -C ~/worktrees/citation-mcp-v110 fetch origin` | nothing, or a list of fetched refs |
| 3 | either | `git -C ~/worktrees/citation-mcp-v110 merge-base --is-ancestor origin/main v1.1.0-dev && echo fast-forward possible` | `fast-forward possible` |

## Release

| # | Who | Step | It should print |
|---|---|---|---|
| 4 | either | `sed -i "s/^## \[1.1.0\] — unreleased/## [1.1.0] — $(date -u +%F)/" ~/worktrees/citation-mcp-v110/CHANGELOG.md` | nothing |
| 5 | either | `sed -i "s/^date-released: .*/date-released: $(date -u +%F)/" ~/worktrees/citation-mcp-v110/CITATION.cff` | nothing |
| 6 | either | `git -C ~/worktrees/citation-mcp-v110 diff --stat` | `CHANGELOG.md` and `CITATION.cff`, one line changed in each |
| 7 | either | `git -C ~/worktrees/citation-mcp-v110 commit -am "chore: release 1.1.0"` | a commit line, 2 files changed |
| 8 | either | `git -C ~/worktrees/citation-mcp-v110 push origin v1.1.0-dev v1.1.0-dev:main` | two lines, `v1.1.0-dev -> v1.1.0-dev` and `v1.1.0-dev -> main`. A plain push cannot overwrite `main`: if it is not a fast-forward it is rejected |
| 9 | either | `git -C ~/worktrees/citation-mcp-v110 tag -a v1.1.0 -m "v1.1.0"` | nothing |
| 10 | either | `git -C ~/worktrees/citation-mcp-v110 push origin v1.1.0` | `* [new tag] v1.1.0 -> v1.1.0` |
| 11 | **PI only** | `sed -n '/^## \[1.1.0\]/,/^## \[1.0.5\]/p' ~/worktrees/citation-mcp-v110/CHANGELOG.md \| sed '1d;$d' \| gh release create v1.1.0 -R ankit-sarin/citation-mcp --verify-tag --title "citation-mcp v1.1.0" --notes-file -` | the address of the release page. Zenodo archives the release within a minute; this cannot be undone |
| 12 | either | `curl -sL -o /dev/null -w '%{url_effective}\n' https://doi.org/10.5281/zenodo.24215783` | `https://zenodo.org/records/` and a number other than 24357086. That number is the **version DOI**: `10.5281/zenodo.<number>`. If it is still 24357086, wait a minute and repeat |

Give the version DOI to Claude Code. It adds it to `README.md` and `CITATION.cff` on the branch
(commit `docs: v1.1.0 Zenodo DOI`) and pushes the branch and `main`, as for v1.0.5.

### Note on the v1.0.5 release page

| # | Who | Step | It should print |
|---|---|---|---|
| 13 | either | `gh release view v1.0.5 -R ankit-sarin/citation-mcp --json body --jq .body > ~/scratch/v105_release_body.md` | nothing. This is the copy to go back to |
| 14 | **PI only** | `cat ~/worktrees/citation-mcp-v110/docs/RELEASE_NOTE_1.0.5_WARNING.md ~/scratch/v105_release_body.md \| gh release edit v1.0.5 -R ankit-sarin/citation-mcp --notes-file -` | the address of the v1.0.5 page, which now opens with the warning |

## The three skills must be saved before step 16

**Stop here until all three are saved in claude.ai: manuscript-audit 1.2.5, advanced-researcher
1.1.4 and manuscript-drafter 1.1.3.** From step 16 on the connector returns
`match_quality: "conflict"` and `input_check`, which earlier versions of the skills do not know.
Steps 1 to 14 do not change the live service, so they can be done before the skills are saved.

## Deployment

| # | Who | Step | It should print |
|---|---|---|---|
| 15 | **PI only** | `git -C ~/projects/citation-mcp pull --ff-only origin main` | `Fast-forward` and a list of files. The running service does not change until the restart |
| 16 | **PI only** | `sudo systemctl restart citation-mcp` | nothing |
| 17 | either | `systemctl show citation-mcp -p ActiveState -p NRestarts -p ExecMainStartTimestamp` | `ActiveState=active`, `NRestarts=0`, and the time of step 16 |
| 18 | either | `curl -s http://127.0.0.1:8080/.well-known/oauth-protected-resource` | JSON with `"resource":"https://citation-mcp.digitalsurgeon.dev"` |
| 19 | **PI only** | In a new claude.ai conversation: *Use verifyCitation with doi 10.1016/S0140-6736(26)00603-3 and title "Seasonal variation in gallstone colour among mountain villagers".* | `verified: false`, `match_quality: "conflict"`, `requires_review: true`, and the real record of that DOI in `canonical`. **`verified: true` means the old version is still running: go back to step 16** |
| 20 | **PI only** | In the same conversation: *Use verifyCitation with doi 10.1016/S0140-6736(26)00603-3 only.* | `verified: true` and no `input_check` |

No package changed, so the live environment needs no installation step. Cached results of v1.0.5 are
not reused: the cache keys have a new version.

## Going back

| To undo | Who | Command | It should print |
|---|---|---|---|
| Steps 4 to 7, before step 8 | either | `git -C ~/worktrees/citation-mcp-v110 reset --hard origin/v1.1.0-dev` | `HEAD is now at` and the commit before step 7 |
| Step 10, before step 11 only | **PI only** | `git push git@github.com:ankit-sarin/citation-mcp.git :refs/tags/v1.1.0` | `- [deleted] v1.1.0` |
| Step 14 | **PI only** | `gh release edit v1.0.5 -R ankit-sarin/citation-mcp --notes-file ~/scratch/v105_release_body.md` | the address of the v1.0.5 page |
| Step 15 or 16, first command | **PI only** | `git -C ~/projects/citation-mcp switch --detach 54a663e` | `HEAD is now at 54a663e` |
| Step 15 or 16, second command | **PI only** | `sudo systemctl restart citation-mcp` | nothing; step 19 then gives `verified: true` again |
| Return to v1.1.0 later | **PI only** | `git -C ~/projects/citation-mcp switch main` | `Switched to branch 'main'`; then step 16 |

A published release (step 11) and its Zenodo record stay. A fault found later is fixed in v1.1.1.
The code at 54a663e is v1.0.5 with later documentation and harness changes. It reads the same cache
file and ignores what v1.1.0 stored in it.

## The nightly harness

The nightly run uses the live tree, so the first run after step 15 compares v1.1.0 with a baseline
taken from v1.0.5. PASS or FAIL is not affected: snapshot differences do not decide it.

Expected differences until step 22 is done:

- **every row**: the new field `input_check`;
- **row 030**: `match_quality` "low" instead of "none", `requires_review` true, still not verified;
- **row 015**: no Semantic Scholar `paper_id`, because that record is the paper's published correction;
- **rows 024 and 025**: a warning that names the mark "RETRACTED" on the title;
- **row 028**: possibly the other OpenAlex record of the same paper.

A changed `verified` on any row, or a changed DOI, PMID or title, is not expected.

| # | Who | Step | It should print |
|---|---|---|---|
| 21 | either | After 09:50 UTC on the next day: `ls -t ~/projects/citation-mcp/harness/reports/report_*.md \| head -1 \| xargs sed -n '1,25p'` | `PASS`, and a `**Snapshot:**` line in which most rows count as unexpected. That is expected, see below |
| 22 | either | A separate brief: take a new `expected.snapshot` from a night on which every row was written by its own cold pass, as in CM-111B | 30 rows validated by `tests/test_regression_30_fixture.py`, and the next night's report without unexpected differences |
