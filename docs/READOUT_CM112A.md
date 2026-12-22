# CM-112A read-out: false "verified" on identifier matches, and silent failures

2026-12-22. Read-only. Source examined: `src/` at `8210a97`, identical to tag v1.0.5 (`9f2c07b`).
No source, test, configuration or service change was made. Nothing here has been fixed.

## Outcome

Every fault named in the brief was reproduced offline. A DOI, PMID or arXiv ID that exists returns
`verified: true`, confidence 1.0, with no warning, whatever title, author or year came with it. The fault is
in every tagged version from v0.3.0 to v1.0.5. A single title threshold does not fix it well: at 0.90 it would call
210 correct references conflicts, because Crossref often leaves out subtitles. A rule that first allows for
subtitles and contained titles calls 9 of 3,118 references conflicts, 4 of them wrongly (all translated
titles), and catches 200 of 200 swapped titles. I recommend that rule with the architect's design and five
changes (Option C), released as v1.1.0. The `manuscript-audit` skill must be updated first, because it
treats `verified: false` as possible fabrication. No title rule reliably catches a title altered by one or two words.

## 1. Faults

Demonstrations ran against fake HTTP transports that apply the filters the clients send, with sockets blocked.
"Reproduced" means both a quoted line (section 1.2) and a failing demonstration exist.

### 1.1 Fault table

| # | Fault | Result | Severity | Source |
|---|---|---|---|---|
| A1 | DOI match: false title, author or year, singly or together, returns verified 1.0 "high", no warning | Reproduced | **Critical** | `server.py:326-329`, `scoring.py:255-260` |
| A2 | The same for a PMID | Reproduced | **Critical** | `server.py:331-337`, `scoring.py:255-260` |
| A3 | The same for an arXiv ID | Reproduced | **Critical** | `server.py:339-342`, `scoring.py:255-260` |
| B | DOI and PMID of different papers: the DOI wins, the PMID is never looked up or compared | Reproduced | High | `server.py:326-331` |
| C1 | Unparseable HTTP 200 reply from OpenAlex, Semantic Scholar, PubMed or arXiv counts as "not found" | Reproduced | High | see 1.2 |
| C2 | Missing OpenAlex key: the database disappears, `databases_failed` stays empty | Reproduced | High | `server.py:449` |
| C3 | Valid JSON without a result list (Crossref, OpenAlex, Semantic Scholar), or a PubMed error document, counts as "not found" | Reproduced | Medium | see 1.2 |
| C4 | A PMID written "PMID: 123" is dropped without a request or a warning | Reproduced | Medium | `pubmed.py:343-345`, `semantic_scholar.py:207-209` |
| D1 | All databases fail: "not found" is cached for 24 h and served after they recover | Reproduced | High | `server.py:537-538` |
| D2 | A miss caused by C1 is cached for 24 h with nothing to show it was degraded | Reproduced | High | `server.py:537-538` |
| D3 | A match made while C1 or C2 applies is cached for 14 days as complete, and survives the key being restored | Reproduced | Medium | `server.py:609-612` |
| D4 | A miss while arXiv is rate-limited is cached for 24 h (its warning is kept) | Reproduced | Low | `server.py:537-538` |
| E | A real paper cited with a year wrong by two or more, without an identifier: "not found", no reason given | Reproduced | High | year filters, see 1.2 |
| X | A DOI that no database holds, with a true title: "not found"; the title is never searched | Reproduced | High | `server.py:326-330` |

**How PMID and arXiv differ from DOI.** Crossref and OpenAlex (and, for arXiv IDs, all the title-searching databases)
still search by title. If the false title belongs to another real paper, those records are dropped with the warning
`excluded_<db>_title_disagrees_with_best_match`. The result is still verified, 1.0, `requires_review: false`.

**For E, the caller can be misled.** With no candidate, `score_breakdown` is null. With an unrelated candidate in the
year window, the reason shown is about that candidate: a wrong author, not a wrong year.

**Other paths that return verified although a supplied field contradicts the record** (all reproduced, none flagged):

| # | Contradiction | Returned | Severity |
|---|---|---|---|
| F1 | A different paper by the same first author in the same year, title similarity 0.705 | medium, 0.85 to 0.88 | **High** |
| F2 | Wrong first author, exact title and year | medium, 0.75 to 0.78 | High |
| F3 | A PMID or arXiv ID that does not exist, true title | high, 1.0 | High |
| F4 | Record has no year; cited year 28 years off | medium, 0.80 | Medium |
| F5 | Wrong journal, or all co-authors wrong | high, 0.90 | Medium |
| F6 | Year off by one | high, 0.94 | Low, intended |
| F7 | Wrong volume, issue or pages: never compared | high, 1.0 | Low |

F1 is the same kind of fault as A1 without an identifier: with an author supplied, the title floor is only 0.70
(`scoring.py:469`).

**resolveIdentifier.** It takes no title, so A1 to A3 cannot arise. Its equivalents:

| # | Fault | Result | Severity | Source |
|---|---|---|---|---|
| G1 | An identifier nobody holds is echoed in `resolved`, with no "not found" sign | Reproduced | Medium | `server.py:799-801` |
| G2 | Unparseable replies, or a missing OpenAlex key, give nulls cached for 14 days as complete | Reproduced | High | `server.py:844`, `857`, `888-891` |
| G3 | If PubMed's DOI search returns another paper, that paper's PMID is returned; the record's DOI is not checked | Reproduced with a constructed reply | Medium | `server.py:730-733`, `pubmed.py:354-357` |
| G4 | Two databases disagree: whichever answers first wins, with no sign; the result depends on timing | Reproduced | Medium | `server.py:730-733` |
| G5 | All databases fail: nulls cached 24 h; no warning text and no cache marker, though `databases_failed` is set | Reproduced | Medium | `server.py:829-834`, `888-891` |

**Not reproduced:** Crossref. An unparseable Crossref reply raises and is reported in `databases_failed`, as it should be
(`crossref.py:220`, `254`). Crossref is affected only by C3.

### 1.2 Source lines

```
server.py:326-330   if doi:
                        if hasattr(client, "search_by_doi"):
                            rec = await client.search_by_doi(doi)
                            return db_name, "doi", ([rec] if rec else []), None
                        return db_name, "doi", [], None
server.py:331-333   if pmid:
                        if db_name == "pubmed":
                            rec = await client.search_by_pmid(pmid)
server.py:339-341   if arxiv_id:
                        if db_name == "arxiv":
                            rec = await client.search_by_arxiv_id(arxiv_id)
scoring.py:255-258  if normalizer(in_val) == normalizer(cand_val):
                        return {"confidence": 1.0, "match_quality": "high",
scoring.py:524-525  layer1 = check_identifier_match(input_citation, candidate)
                    if layer1 is not None:            (returns before any field is scored)
```

C1 and C3:

```
openalex.py:241-242, 263-264           except ValueError: return None
openalex.py:298-300                    except ValueError: return []   /  items = payload.get("results") or []
semantic_scholar.py:188-189            except ValueError: return None
semantic_scholar.py:238-240            except ValueError: return []   /  data = payload.get("data") or []
pubmed.py:320-322                      except ValueError: return []   /  (payload.get("esearchresult") or {}).get("idlist") or []
pubmed.py:222-224, 229                 except ET.ParseError ... return []   /  return []  (wrong root element)
arxiv.py:135-137                       except ET.ParseError ... return []
crossref.py:255-256                    message = payload.get("message") or {}  /  items = message.get("items") or []
pubmed.py:344, semantic_scholar.py:208 if not pmid_s.isdigit(): return None
server.py:449                          if openalex is not None and getattr(openalex, "enabled", True):
server.py:844, 857                     if openalex is not None and openalex.enabled:
```

D, E, F and G:

```
server.py:537-538   if not budget_skipped:
                        await cache.set(cache_key, result, ..., ttl_seconds=_TTL_NO_MATCH)
server.py:609-612   clean = not result["databases_failed"] and not rate_limited
                    ttl = _TTL_MATCH if (result["match_quality"] != "none" and clean) else _TTL_NO_MATCH
crossref.py:244     params["filter"] = f"from-pub-date:{year - 1},until-pub-date:{year + 1}"
openalex.py:281     filters.append(f"publication_year:{year - 1}|{year}|{year + 1}")
semantic_scholar.py:227   params["year"] = f"{year - 1}-{year + 1}"
pubmed.py:374       parts.append(f"{year - 1}:{year + 1}[PDAT]")
scoring.py:452      if input_year is not None and cand_year is not None and abs(...) > 1:      (F4)
scoring.py:457-458  and first_author_match < 1.0 and title_sim < 0.95                          (F2)
scoring.py:469      elif input_title and input_authors and title_sim < 0.70:                   (F1)
scoring.py:495-497  elif weighted_score >= 0.75: match_quality = "medium"; requires_review = False   (F1, F2, F4)
scoring.py:492-494  if weighted_score >= 0.90 and title_sim >= 0.95: match_quality = "high"          (F5, F6)
server.py:731-733   for k, v in more.items(): if v and not base.get(k): base[k] = v            (G3, G4)
server.py:799       resolved[from_type] = identifier                                            (G1)
server.py:888-889   clean = not result["databases_failed"] ...; ttl = _TTL_RESOLVE if clean ...     (G2, G5)
```

F3 follows from `server.py:331-342`: databases without that lookup go on to a title search, and nothing records that the
identifier was not found. F7: volume, issue and pages do not appear in `score_bibliographic_match`.

### 1.3 Controls

| Control | Result |
|---|---|
| DOI, PMID and arXiv ID, each with every field in agreement | Verified, no warnings |
| Invented citation without an identifier | Not verified |
| HTTP 500 from each database | Reported in `databases_failed` |
| Match with one HTTP 500 | Cached 24 h, not 14 days |
| Budget skip | Not cached |
| Real paper without a year, or off by one | Verified |

## 2. Title rules measured

**Data.** The study's 3,118 references whose DOI resolved. Its own figures were reproduced first: 214 below 0.90 and 29
below 0.50 by its measure. The server's measure (token sort) gives 216 and 30.

**Judged by reading.** I read all 216 pairs below 0.90, so every conflict and every flagged reference under every rule,
not a sample of 50. **These are one reader's judgements from the titles alone:**

| Judgement | n |
|---|---|
| Same work (mostly a missing subtitle; some translations, markup, truncation) | 210 |
| Different work, or a supplied title that is not an article title | 4 |
| DOI points to the meeting-abstract collection that holds the item | 1 |
| Cannot tell | 1 |

The 2,902 pairs at 0.90 or above were not read.

**Rules.** (1) similarity alone; (2) plus the server's subtitle allowance; (3) plus token-set and containment rescoring at
0.90 for similarities from 0.50 to 0.90. Below the threshold is a conflict; from the threshold to 0.90 is review.
**(P)** is a variant I added, defined below.

| Rule | Threshold | Conflicts | of which same work | Review | Swapped titles caught as conflict (200) | Nearest-title swaps: conflict / review / missed (200) | Altered titles flagged (50) |
|---|---|---|---|---|---|---|---|
| 1 | 0.50 | 30 | 26 | 186 | 195 | 1 / 198 / 1 | 20 |
| 1 | 0.70 | 82 | 76 | 134 | 200 | 185 / 14 / 1 | 20 |
| 1 | 0.90 | 216 | 210 | 0 | 200 | 199 / 0 / 1 | 20 |
| 2 | 0.50 | 9 | 5 | 48 | 195 | 1 / 198 / 1 | 20 |
| 2 | 0.70 | 22 | 16 | 35 | 200 | 185 / 14 / 1 | 20 |
| 2 | 0.90 | 57 | 51 | 0 | 200 | 199 / 0 / 1 | 20 |
| 3 | 0.50 | 9 | 5 | 5 | 195 | 1 / 197 / 2 | 2 |
| 3 | 0.70 | 13 | 8 | 1 | 200 | 185 / 13 / 2 | 2 |
| 3 | 0.90 | 14 | 9 | 0 | 200 | 198 / 0 / 2 | 2 |
| **P** | **0.70** | **9** | **4** | **12** | **200** | **185 / 14 / 1** | **18** |

- "Conflicts" also counts the abstract collection and the unclear pair where they fall in, so the columns do not always
  differ by exactly the 4 different works.
- The five swapped titles not caught at 0.50 fall into review. No rule accepted any of the 200.
- **Nearest-title swaps** are an extra, harder test: each DOI gets the most similar other title in the set. One "miss" under
  every rule is two records with the same title. The second miss under rule 3 is real: two guidelines from the
  same series, for different operations.
- **Altered titles:** all 50 changes were made by word substitution and alter the meaning. Every one is a fabrication a caller would want caught.

**Answer to the brief's question.** Of the nine combinations asked for, **rule 3 at 0.70** gives the fewest false conflicts (8)
while calling every swapped title a conflict. If review counts as caught, rules 2 and 3 at 0.50 give 5. Rule 3 has a cost: its
rescoring accepts 48 of 50 altered titles.

**Rule P, recommended:**
1. **Agree** if similarity is at least 0.90, or the subtitle allowance applies, or one title is contained in the other at 0.98
   or more and the shorter has at least three words.
2. **Conflict** if similarity is below 0.70 and rescoring is below 0.90.
3. **Review** otherwise.

It has half of rule 3's false conflicts and flags 18 altered titles instead of 2. Its four false conflicts are all titles
cited in English for a paper whose Crossref title is in German or Spanish.

**Limits.**
- P was chosen after reading these 216 pairs, so its figures are optimistic. It needs a fresh sample.
- The comparison used Crossref titles only. Comparing with every database's title and taking the best should remove some false
  conflicts, since PubMed usually gives an English title. Not measured.
- The data hold no authors or years, so their value as a second signal is not measured.
- **32 of 50 altered titles pass under P, and 30 under similarity alone.** A caller must not read "verified" as "the title is word for word right".

## 3. Design options

**Option A: the architect's hypothesis, as written.**

**Option B: keep `verified: true` on a conflict,** and set `requires_review: true`, `match_quality: "low"` and a warning.
It breaks fewest readers, but anything that reads only `verified` is still told a false citation is good. The fault stays for them.

**Option C, recommended: Option A with rule P and five changes.**
1. **Compare with every database's title** for the identifier and use the best agreement. A conflict needs all of them to disagree.
2. **Search by title when an identifier is not found, too** (faults X and F3), not only on a conflict. Otherwise a typing error in
   a DOI still makes a real paper look invented.
3. **Compare a supplied PMID with the DOI record's PMID** (fault B). No request is needed when the record carries one.
4. **Leave Semantic Scholar out of follow-up searches,** and name the databases searched. See the cost table.
5. **Keep follow-up results out of `canonical`.** `canonical` stays the identifier's record; the title-search record goes
   in the new field, so the two papers can never be merged.

A fourth design, scoring identifier matches like any other, was rejected: the year guard would then turn every wrong year into "not found".

**Proposed fields (Option C).** `input_check` is present in every result and null when nothing was supplied to compare:

| Field | Holds |
|---|---|
| `input_check.status` | `agrees`, `review`, `conflict`, `identifier_not_found`, `year_conflict` |
| `input_check.identifier` | type, supplied value, supplied title, record title, similarity; a second identifier if it disagrees |
| `input_check.differences` | author, year (more than one apart), journal: supplied and record values. Never changes `verified` |
| `input_check.title_search` | databases searched, those that failed or were skipped, and the record found, if any |

A conflict gives `verified: false`, `match_quality: "conflict"`, `requires_review: true`. An unparseable reply or a
disabled database goes into `databases_failed` with a warning.

### 3.1 Comparison

Sizes are my estimates.

| | A | B | C |
|---|---|---|---|
| Files | `scoring.py`, `server.py`, `cache.py`, `openalex.py`, `semantic_scholar.py`, `pubmed.py`, `arxiv.py`, `crossref.py` | the same | the same |
| Source lines | about 220 | about 120 | about 300 |
| New tests | about 35 | about 20 | about 50 |
| False "verified" for a caller reading only `verified` | Fixed | **Not fixed** | Fixed |
| Fault B, X, F3 | No | No | Fixed |
| Fixture rows whose decision changes | 0 of 30 expected | 0 | 0 expected |
| Snapshot | New key: all 30 rows show UNEXPECTED until re-baselined | Same if a field is added | Same as A |

**Existing tests that assert present behaviour** (595 passed, 4 skipped at `8210a97` in a clean export; found by an observing probe):

| Test | Why it changes |
|---|---|
| `test_v104_repairs.py::test_r5_bulk_item_with_non_string_title_does_not_sink_the_batch` | Expects a DOI with title `5` to be verified. Treat a non-string title as absent, or change the test (A, C) |
| `test_v105.py`, exact key sets (`V104_VERIFY_KEYS`) | Any new top-level key breaks it, on purpose |
| `test_v104_repairs.py`, `GOLDEN_KEY` | Any cache version change breaks it, on purpose |
| `test_scoring.py::test_score_match_short_circuits_on_identifier` | Only if the comparison goes inside `score_match`. Doing it in `server.py` leaves this test alone |

- `test_v105_part3.py::test_v2_concurrent_tool_calls_space_semantic_scholar_starts` sends a DOI with a false title and counts Semantic
  Scholar requests. It keeps passing only if follow-ups leave that database out.
- Four tests cache a degraded miss, but none asserts it. No test covers an unparseable reply being reported or not.

**Harness.** All 18 fixture rows with an identifier agree under rule P (lowest similarity 0.932), and their PMIDs agree. The nightly gate is
unaffected, provided the title-search record stays out of `canonical`: row 029 gates on null identifiers there. Until the
re-baseline, the digest's advisory Snapshot line will report every compared row.

**Cache.** Raise `_CACHE_KEY_VERSION` from 3 to 4 (`cache.py:34`). **The resolveIdentifier key has no version at all**
(`server.py:714-715`), so its 14-day entries from G2 would survive the fix. Add one. Degraded misses are not cached;
degraded matches keep their 24 hours, now including C1 to C3.

### 3.2 Extra requests per citation

A normal lookup by DOI or by title is up to 5 requests: Crossref 1, PubMed 2, OpenAlex 1, Semantic Scholar 1.

| Case | Extra, all databases | Extra, without Semantic Scholar | How often |
|---|---|---|---|
| Titles agree | 0 | 0 | Almost always |
| Title conflict | up to 5 | up to 4 | 9 of 3,118 in this sample; nearly always for a false title on a real DOI |
| Identifier not found | up to 5 | up to 4 | Not measured |
| Second search without the year | up to 5 | up to 4 | Every miss that carries a year |

- **Semantic Scholar is the constraint.** At about 60 percent 429s and up to 4 attempts, one lookup takes about 2.2 attempts, or 3 s
  of its 0.7 per second. The 100 s budget covers about 32 lookups. The nightly 30-citation cold pass already takes 94 to 100 s.
- **Without it,** 30 follow-ups add about 12 s of paced Crossref time, alongside the other databases.
- A follow-up refused by the budget is reported as skipped, and the result is not cached, as for budget skips now.

**Confidence.** High that A1 to A3 need `verified: false` on a conflict, and in C1, C2 and the cache changes. Moderate in P's exact cut-offs.
Moderate that leaving Semantic Scholar out of follow-ups costs few finds; not measured.

## 4. Consumers

This repository holds no description of the skills. Their text is on this machine and was read there. **Installed versions differ from
the brief:** `manuscript-audit` is 1.2.4, but `advanced-researcher` and `manuscript-drafter` are 1.1.2, not 1.1.3. Two copies of each 1.1.2 skill
are installed with different text; the newer adds "compare before adopting the record".

| Consumer | Reads | On `verified: false` | Under A or C | Under B |
|---|---|---|---|---|
| `manuscript-audit` 1.2.4 | `verified`, `match_quality`, `confidence`, `requires_review`, `score_breakdown.layer`, `canonical`, `databases_confirmed`, `databases_failed`, `discrepancies` | **Treats it as possible fabrication.** Runs a rescue search first, then NOT_FOUND | **Breaks.** A real paper with a wrong DOI could be reported as not existing. It also says `canonical` on a miss is an echo of the input, which is untrue for a conflict | Routed to UNCERTAIN |
| `advanced-researcher` 1.1.2 | `verified`, `match_quality`, `confidence`, `requires_review`, `canonical`, `databases_failed`, `discrepancies`; newer copy also conflict warnings | Excludes the citation | Safe, but may drop a real paper that the title search found | Marked uncertain or excluded |
| `manuscript-drafter` 1.1.2 | `canonical`, `discrepancies`, "cannot be verified" | Keeps it out of the text and asks the user | Safe | Older copy would write the wrong paper's record |
| Hello AI | Nothing. No use of citation-mcp found in either of its repositories | – | None | None |
| Harness | `verified`, identifiers, `discrepancies`, `warnings`, `databases_failed`, whole result as snapshot | Row 029 only | Re-baseline | Re-baseline |
| Morning digest | The report's gate and Snapshot lines, not results | – | Advisory line noisy until re-baseline | Same |
| Study batch client | Planned, not built; pinned to v1.0.5 | Goes to its own comparator | Needs a new pinned version; most of its workarounds become unnecessary | Same |

- **`manuscript-audit` is the one consumer that treats `verified: false` as "may not exist".** It needs a rule for `match_quality: "conflict"`:
  wrong identifier or wrong title, never NOT_FOUND.
- `manuscript-audit` and both newer 1.1.2 copies already compare the title themselves, so they partly guard against the fault today.
- `bulkVerifyCitations` counts qualities in four fixed groups (`server.py:667-674`). Without a `conflict` group, the counts stop adding up.

## 5. Release plan

**Recommended version: 1.1.0.** The result gains a field and a new `match_quality` value, and the same input can now give a different `verified`.
That is more than a patch. Nothing is removed or renamed, so 2.0.0 is not needed.

1. **Rulings** on section 7.
2. **Build** in a worktree on a branch, with its own environment. Order: failures made visible, cache rules, title comparison, follow-up
   searches. The demonstrations in section 1 become tests that must fail on v1.0.5 first.
3. **Check rule P on a fresh sample** before the cut-offs are fixed.
4. **Tests** in a clean checkout, then an independent review.
5. **Changelog,** stating the fault plainly. Draft: *"Fixed: in all earlier versions (v0.3.0 to v1.0.5), a citation whose DOI, PMID or arXiv ID exists was
   returned as verified with confidence 1.0 even when its title, authors or year belonged to a different work, with no warning. Results from those versions
   that rest on an identifier show that the identifier exists, not that the citation is correct."*
6. **README limits section:** what "verified" does and does not mean; altered titles can pass; translated titles can be called conflicts;
   volume, issue and pages are not compared; the title-search databases.
7. **Skills first.** Update `manuscript-audit`, and bring the other two to one copy, before deployment.
8. **Release:** version in `pyproject.toml`, `__init__.py`, `uv.lock` and `CITATION.cff`; tag; GitHub release; then the Zenodo version DOI in a follow-up commit.
   Consider a note on the v1.0.5 release page pointing to the fix.
9. **PI deploys:** fast-forward the live tree, restart, then the architect's DOI check from 2026-12-21 must return `verified: false`.
10. **Re-baseline the harness** from the first clean night after deployment, and confirm the digest line is quiet.

## 6. Unexpected

- **A mistyped DOI hides a real paper** (fault X). It was not in the brief and matters as much as fault E.
- **F1:** without an identifier, a different paper by the same author in the same year can be verified at title similarity 0.70. Option C does not fix this.
- **resolveIdentifier's cache key has no version,** so no release has ever retired its old entries.
- **The test for a wrong year uses a fake that ignores the year filter** (`test_fixture_3_wrong_year`). It passes on a reply the real services are asked not to give, which is why fault E stayed hidden.
- **The study repository was in use during this task.** Its working tree changed and a commit (`10e13aa`) was made there by another session. I wrote nothing there.

**Limits of the demonstrations.** The fake replies were written from the client code, not recorded from the services. How often real services send
unparseable replies was not measured. The live check of 2026-12-21 is the architect's and was not repeated.

## 7. Rulings needed

1. **Design:** Option C, A or B?
2. **Rule P** at 0.70, 0.90 and 0.98, subject to a fresh sample?
3. **Fault X:** search by title when an identifier is not found?
4. **Semantic Scholar** left out of follow-up searches?
5. **F1 and F2,** matches without an identifier: this release, a later one, or a documented limit?
6. **G1, G3 and G4** in resolveIdentifier: this release or later? G2 and G5 are covered by the shared fixes and the new cache version.
7. **Version 1.1.0,** and the skills updated before deployment?

## 8. Gates

| Gate | Result |
|---|---|
| 1. Quoted line and failing demonstration for every fault | Met |
| 2. Agreeing control comes back verified | Met, for DOI, PMID and arXiv ID |
| 3. Both repositories unchanged apart from this file | Met for this repository. The study repository was changed by its own session, not by this task |
| 4. Live cache size and time unchanged | Met: 17,182,720 bytes, 2026-12-22 06:29:27 UTC, before and after. The nightly harness had not run |

Scripts and output are in the task's scratch folder (`cm112a`), outside this repository. They include study data at reference level and must not be published.
