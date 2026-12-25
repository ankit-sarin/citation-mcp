# CiteIdentity

CiteIdentity was released as citation-mcp up to version 1.1.0. Earlier versions keep that name in their tags, release notes and Zenodo records.

A self-hosted Model Context Protocol server for citation verification, integrity,
and discovery — built to complement Anthropic's hosted PubMed connector and
`web_fetch` by filling the gaps they cannot.

**Status:** Phase 1.D — multi-database verification, bulk verify, identifier
resolution, plus Streamable HTTP transport behind OAuth 2.1 + PKCE +
Dynamic Client Registration. stdio transport remains unchanged. Cloudflare
Tunnel / Access deployment lands in a downstream step.

## Features

- `verifyCitation` — fans out a single citation across Crossref, PubMed,
  OpenAlex, and Semantic Scholar in parallel (arXiv is opt-in, queried only
  when input has an explicit `arxiv_id`), merges the per-DB records into a
  single canonical, and surfaces inter-database discrepancies
- `bulkVerifyCitations` — verifies up to 200 citations per call, with
  citation-level concurrency control
- `resolveIdentifier` — cross-converts DOI ↔ PMID ↔ arXiv ID ↔ OpenAlex Work
  ID ↔ Semantic Scholar paper ID

## What "verified" means, and its limits

`verified: true` means one real work was identified, and no supplied title or identifier points
to a different work. It does not mean every supplied field is correct. Read `input_check`,
which lists what differs, and look at every result with `requires_review: true`.

- **A changed title can pass.** Titles are compared with a tolerance for subtitles, punctuation
  and small differences between databases. In a test of 50 real titles altered by replacing a
  word or two so that the meaning changed, 32 still agreed and 18 were sent to review.
  `input_check.title_differences` showed the changed words in all 50. This holds also when the
  supplied identifier belongs to that very similar title ("IV antibiotics for appendicitis"
  and "Oral antibiotics for appendicitis").
- **A shortened title can pass** as the longer one when its words, at least three, stand
  together and in order in it, also when the part left out is a number ("statistics" for
  "statistics, 2021"). Titles in which each has a number or a Greek letter that the other
  lacks go to review. A single different Latin letter ("hepatitis B" and "hepatitis C") does not show.
- **A correction, comment, reply or retraction notice** is recognised by its title ("Correction
  to: ...") or by its type in PubMed or OpenAlex, and goes to review when you supply the title
  of the original work. A notice that neither marks, or in a rare form of words, is not recognised.
- **A paper cited by its original-language title** is called a conflict, or is not found, when no
  database holds the title in that language. Titles that Crossref and PubMed keep in separate
  fields for the original language are not read. Cite the title the databases use, usually the English one.
- **Some forms of author names do not match**: a letter written as two (Müller and Mueller) or
  replaced (Sørensen and Sorensen), a suffix after the initials ("DeVita VT Jr"), and "et al."
  as the only author. The effect is a difference in `input_check` or a review, or a miss when no
  identifier is supplied and the title is not close.
- **Two DOIs of one paper**, or a preprint's DOI beside the PMID of the published version, are
  reported as a conflict between identifiers.
- **A short title worded differently in two databases** ("MRI" and "magnetic resonance imaging")
  can give a conflict although DOI and PMID are correct, when PubMed's record has no DOI.
- **A bare identifier is only looked up.** With no title supplied, nothing shows that it is the
  identifier you meant.
- **Authors, year and journal** that differ are listed in `input_check.differences`. By
  themselves they do not make an identifier match unverified.
- **Volume, issue and pages are not compared**, and neither are retraction status or record type.
- **Follow-up searches** (after a conflict, an identifier nobody holds, or a wrong year) use
  Crossref, PubMed and OpenAlex. Semantic Scholar is left out because of its request limit.
  `input_check.title_search` names the databases searched, failed and skipped. **They are not
  made when a database failed.** A correct paper with a wrong DOI or a wrong year is then not
  found; a warning says so. Semantic Scholar often refuses requests, so repeat such a citation later.
- **A miss is only as good as the databases that answered.** `databases_failed` lists those that did not.

| `input_check.status` | Meaning | `verified` |
|---|---|---|
| `agrees` | The title, or every supplied identifier, agrees with the record. | true |
| `review` | The title resembles the record's title but does not clearly agree. | true with an identifier, false without |
| `conflict` | The title or a second identifier belongs to another work. | false |
| `identifier_not_found` | Every database that could look it up answered, and none holds it. | true if the title search found the work, else false |
| `identifier_not_checked` | At least one lookup failed, so nothing is known about it. | true if the title search found the work and it carries no other identifier of that kind, else false |
| `year_conflict` | Found only when the year was left out. | true if title and first author agree, else false |

## Tool usage notes

### Forcing a fresh fetch

All three caching tools accept an optional `force_refresh: bool = false`.
Pass `true` to bypass the read-cache and force a fresh DB roundtrip; results
are still written to cache for subsequent normal calls.

```text
verifyCitation(doi="10.1056/NEJMoa2034577", force_refresh=true)
bulkVerifyCitations(citations=[...], force_refresh=true)
resolveIdentifier(identifier="10.1056/NEJMoa2034577", from_type="doi", force_refresh=true)
```

Use only for testing, validation, or after known upstream-DB updates.
Routine production calls should leave it at the default.

### Authors field — input vs output shape

`verifyCitation` and `bulkVerifyCitations` accept `authors: list[str]` only
on input. The response's `canonical.authors` is always
`list[{family, given}]` regardless of input form. String inputs are parsed
into structured form at the scoring layer (Comma, NLM, Initials-Family, and
Western forms are recognised).

## Quick start

```bash
git clone git@github.com:ankit-sarin/citeidentity.git
cd citeidentity
uv sync
uv run pytest
```

To launch the server interactively in mcp-inspector:

```bash
uv run mcp dev src/citeidentity/server.py
```

To run the stdio server directly (for an MCP client to launch):

```bash
uv run citeidentity
```

To launch the HTTP transport (requires `OAUTH_SIGNING_KEY` — see
[HTTP transport and OAuth](#http-transport-and-oauth)):

```bash
export OAUTH_SIGNING_KEY=$(openssl rand -hex 32)
uv run citeidentity --transport http --port 8080
```

## Configuration

Set whichever database keys you have; missing keys cause that backend to
degrade gracefully. Without an OpenAlex key, OpenAlex is not queried: every result lists it in
`databases_failed`, and because one database is then always missing, misses are not cached.

```bash
export CROSSREF_POLITE_EMAIL=you@example.org
export NCBI_API_KEY=...
export OPENALEX_API_KEY=...
export SEMANTIC_SCHOLAR_API_KEY=...
```

### Request pacing and time budget

citeidentity spaces its requests to Crossref, PubMed and Semantic Scholar and gives every
tool call a time budget. The pacing is per process: within one server process, every
tool call and request, in both the HTTP and the stdio transport, draws on the same
per-database pacing, however many citations or calls are in flight. It does not reach
across processes. The services' published limits are per key, so another process using
the same keys (a stdio instance, or a script that builds the clients directly) adds its
own rate on top, and together they can exceed the limit. These settings are read once,
when the process starts and before it serves anything. Rates must be from 0.01 to 1000
requests per second and the budget from 1 to 3600 seconds; a value outside its range,
or not a number, stops the process at startup (exit status 2) with an error naming the
variable. Unset or empty means the default.

| Variable | Default | Unit | What it controls |
|---|---|---|---|
| `CITEIDENTITY_RATE_SEMANTIC_SCHOLAR` | `0.7` | requests per second | Semantic Scholar, all endpoints together (the API key's limit is 1 per second across all endpoints). |
| `CITEIDENTITY_RATE_CROSSREF_QUERY` | `2.5` | requests per second | Crossref list/query requests (title and bibliographic searches). |
| `CITEIDENTITY_RATE_CROSSREF_SINGLE` | `8` | requests per second | Crossref single-record requests (DOI lookups). |
| `CITEIDENTITY_RATE_PUBMED` | `7` | requests per second | PubMed (esearch and efetch together) when `NCBI_API_KEY` is set. Without a key PubMed stays at 3 per second whatever this is set to; the value is still checked at startup, so an invalid one stops the process either way. |
| `CITEIDENTITY_BULK_BUDGET_SECONDS` | `210` | seconds | The time budget of every tool call: verifyCitation, bulkVerifyCitations (one budget for the whole batch) and resolveIdentifier. A budget much above the default can make a call run past claude.ai's 300 s tool-call limit. |

Every attempt is paced, retries included. When a request, a retry wait or arXiv's 3 s
spacing could not start before the call's budget runs out, that database is skipped for
that citation instead of waiting: it is listed in `databases_failed` with the warning
`"<db> skipped: rate budget exhausted"`, and the call still returns a result for every
citation. No request starts after the budget; a request already in flight may finish
after it, within its client timeout (10–30 s). OpenAlex and arXiv are not rate-paced
(arXiv keeps its own 3 s spacing), but they respect the budget.

A client constructed directly (`CrossrefClient()`, `PubMedClient()`,
`SemanticScholarClient()`) paces itself at the built-in default rates above, not at the
`CITEIDENTITY_*` settings, and `pacer=None` (for Crossref, `query_pacer=None` and
`single_pacer=None`) turns its pacing off; a directly built
`ArxivClient()` keeps its own 3 s spacing. A script that shares the server's keys must
pass its own pacers (`citeidentity.pacing.RatePacer`) set to its share of each limit.

A match with any database failed, or with arXiv rate-limited, is cached for 24 hours
rather than 14 days, so the gap is refilled soon. A miss with a failure is not cached. A result in which any database was
skipped by the budget is not cached at all.

## Security / Logging

httpx logs each outbound request URL at INFO. NCBI E-utilities and OpenAlex
authenticate via `api_key=` query params, which would otherwise leak the
key into log files and terminal scrollback. On package import, citeidentity
installs `QueryParamRedactionFilter` on the `httpx` logger; sensitive query
values (`api_key`, `apikey`, `api-key`, `key`, `token`, `access_token`,
`refresh_token`, `client_secret`) are rewritten to `***` before emission.
Header-based auth (e.g. Semantic Scholar's `x-api-key`) is unaffected
because httpx does not log request headers at INFO.

**Exception-string redaction.** Each `raise_for_status()` call site in the
database clients wraps in `try / except httpx.HTTPStatusError /
reraise_redacted`, which re-raises with the URL query string scrubbed.
This closes the path where `httpx.HTTPStatusError.__str__` would otherwise
embed the unredacted URL in logs and tracebacks.

**Re-attaching after dictConfig.** If a consumer reconfigures Python
logging via `logging.config.dictConfig` after import, call
`citeidentity.log_redaction.install_redaction_filter()` afterward to
reattach the filter.

## HTTP transport and OAuth

`--transport http` exposes Streamable HTTP at `/mcp`, behind OAuth 2.1
(authorization code + PKCE, refresh-token rotation with reuse detection),
Dynamic Client Registration at `/oauth/register`, and the two discovery
documents (`/.well-known/oauth-authorization-server`,
`/.well-known/oauth-protected-resource`).

### Required env vars

| Variable | Required | Default | Notes |
|---|---|---|---|
| `OAUTH_SIGNING_KEY` | yes (http) | — | 32-byte hex; generate via `openssl rand -hex 32`. |
| `OAUTH_ISSUER` | no | `https://citeidentity.digitalsurgeon.dev` | `iss` claim and discovery base URL. |
| `OAUTH_AUDIENCE` | no | same as `OAUTH_ISSUER` | `aud` claim. |
| `OAUTH_DB_PATH` | no | `data/oauth.db` | aiosqlite path for clients + tokens. |
| `OAUTH_ALLOW_MISSING_CF_EMAIL` | no | `false` | Dev only: bypass the Cloudflare Access header check. |
| `OAUTH_DEV_USER_EMAIL` | no | `dev@localhost` | Fallback `sub` when the dev bypass is on. |
| `MCP_ORIGIN_ALLOWLIST` | no | `https://claude.ai` | CSV; enforced on `/mcp` POST. |
| `MCP_HOST_ALLOWLIST` | no | `citeidentity.digitalsurgeon.dev,localhost,127.0.0.1` | CSV; enforced globally. |
| `MCP_HTTP_HOST` | no | `127.0.0.1` | CLI default, overridden by `--host`. |
| `MCP_HTTP_PORT` | no | `8080` | CLI default, overridden by `--port`. |

### CVE defenses

Three custom middlewares are wired into the HTTP transport:

- **`HostHeaderMiddleware`** → `421 Misdirected Request` when the `Host`
  header is not in `MCP_HOST_ALLOWLIST`. Defends against CVE-2026-35568
  (Java SDK DNS rebinding); belt-and-suspenders over the SDK's internal
  CVE-2025-66416 fix and applies to all paths beyond `/mcp`.
- **`McpOriginMiddleware`** → `403 Forbidden` when a `/mcp` POST carries a
  non-allowlisted `Origin`. Defends against CVE-2026-33252 (Go SDK
  cross-site POST). Absent `Origin` is allowed (server-to-server flows).
- **`McpContentTypeMiddleware`** → `415 Unsupported Media Type` when a
  `/mcp` POST is not `application/json`. Belt-and-suspenders against the
  cross-site form-POST vector that backs CVE-2026-33252.

### Trust boundary

In production the server runs behind Cloudflare Access at the edge.
Cloudflare stamps `Cf-Access-Authenticated-User-Email` on requests that
pass its challenge; the authorization server trusts this header as the
user identity (the accompanying JWT is not verified against Cloudflare's
JWKS — this is intentional and documented).

## Roadmap

- **Phase 1.A** — stdio transport, `verifyCitation` tool, Crossref-only, SQLite cache *(shipped)*
- **Phase 1.B** — PubMed, OpenAlex, Semantic Scholar, arXiv clients; `bulkVerifyCitations`, `resolveIdentifier` *(shipped)*
- **Phase 1.D.0** — httpx URL query-param redaction filter *(shipped)*
- **Phase 1.D** — Streamable HTTP transport + OAuth 2.1 + DCR + CVE defenses + exception-string redaction *(shipped)*
- **Phase 1.C** — additional citation-integrity tools
- **Downstream** — Cloudflare Tunnel + Cloudflare Access (Google SSO), claude.ai custom-connector registration

## Citation

If you use citeidentity in your research, please cite the archived release on Zenodo.

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.24215783.svg)](https://doi.org/10.5281/zenodo.24215783)

- All versions (concept DOI; always resolves to the latest release): [10.5281/zenodo.24215783](https://doi.org/10.5281/zenodo.24215783)
- Version 1.1.0: [10.5281/zenodo.25540665](https://doi.org/10.5281/zenodo.25540665)
- Version 1.0.5: [10.5281/zenodo.24357086](https://doi.org/10.5281/zenodo.24357086)
- Version 1.0.4: [10.5281/zenodo.24273417](https://doi.org/10.5281/zenodo.24273417)
- Version 1.0.3: [10.5281/zenodo.24270761](https://doi.org/10.5281/zenodo.24270761)
- Version 1.0.2: [10.5281/zenodo.24215784](https://doi.org/10.5281/zenodo.24215784)

Cite the version DOI of the release you used, so readers can retrieve the exact code. Citation metadata is in [CITATION.cff](CITATION.cff); GitHub's "Cite this repository" button formats it as APA or BibTeX.

Example: Sarin A. citeidentity: self-hosted MCP server for citation verification. Version 1.1.0. Zenodo; 2026. doi:10.5281/zenodo.25540665

## Acknowledgements

citeidentity queries Crossref, PubMed (NCBI E-utilities), OpenAlex, Semantic Scholar and arXiv. We thank each of them for providing open scholarly metadata.

Semantic Scholar data are used under the Semantic Scholar API License Agreement. Work that uses citeidentity should cite:

Kinney R, Anastasiades C, Authur R, et al. The Semantic Scholar Open Data Platform. arXiv. 2023. arXiv:2301.10140. doi:10.48550/arXiv.2301.10140

## License

MIT — see [LICENSE](LICENSE).

---

Built and maintained at [digitalsurgeon.dev](https://digitalsurgeon.dev).
