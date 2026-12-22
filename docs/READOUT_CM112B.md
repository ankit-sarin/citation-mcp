# CM-112B read-out: v1.1.0 release candidate

2026-12-22. Branch `v1.1.0-dev`, from `54a663e`. Nothing is merged, tagged, released or deployed.

## Outcome

v1.1.0 is built and tested on the branch. A citation whose title belongs to a different paper than its DOI, PMID or
arXiv ID is now `verified: false`, `match_quality: "conflict"`; so are two identifiers of different records. An
unreadable reply, a disabled database or a skipped search is named instead of looking like "nothing found". Rule P
passed its check on 5,000 new references. No fixture row changes its decision. The independent check found 26 points in the
first build. Those that broke a ruling or hid a failure were fixed and have tests; the others are listed with a response, and
four need a ruling. The most important is that rule P accepts a short title whose words are only scattered in the record's title.

## 1. Rule P on a fresh sample (Part 1): PASS

Seed `cm112b-rule-p-20261222`; 5,000 references with a title in PubMed or OpenAlex, none of them used in CM-112A.
Swapped titles: seed `cm112b-negatives-20261222`.

| Test | Limit | Result | |
|---|---|---|---|
| Conflicts that are the same work, of 5,000 | at most 15 | at most 5 (7 conflicts, all read; 2 are different works) | pass |
| Swapped titles called conflict, of 200 | 200, none "agree" | 200, none "agree" | pass |
| Review-band references, read | reported | 5, all the same work | reported |
| Altered titles, of 50 | differences reported for all | 30 agree, 20 review; differences reported for all 50 | pass |
| Best title of two databases against one | fewer false conflicts | 3 against 4 (PubMed) and 8 (OpenAlex), same 4,825 references | expectation met |
| Extra: title of the nearest other paper, of 200 | none set | 181 conflict, 17 review, 2 agree | see ruling 1 |

The five were judged from titles, authors and years: one translated title, one abbreviated title, and three for which OpenAlex
gives the journal's name as the title.

## 2. What each commit changed

| Commit | Step | Change |
|---|---|---|
| `f4799a0` | Part 1 | Rule P as a pure function (`title_rule.py`) |
| `b824e55` | a | Unreadable or wrong-shaped replies, PubMed error documents and disabled databases go to `databases_failed`; PMIDs cleaned |
| `9b127a6` | b | A miss with a failure is not cached; verify key version 4, resolve key version 2 |
| `96df362` | c | `input_check` in every result |
| `a69343a` | d | Title and second identifier compared with the identifier's records; conflict |
| `0027232` | e | Identifier not found: search by title |
| `bb3fa7d` | f | Without an identifier, a match needs an agreeing title |
| `f42cd61` | g | One more search without the year |
| `84eaee3` | h | Bulk summary counts conflicts and adds up |
| `9eba9ac` | i | Refused follow-up searches are named |
| `0401eab` | j | `resolveIdentifier`: not found, own-identifier check, fixed order |
| `3d37a11` | Part 5 | Fixes from the independent check |
| last | Parts 3, 4 | Tests from the mutation check, documents, version 1.1.0, this read-out |

**Choices the rulings left open**
- A sixth status, `identifier_not_checked`, says that a lookup failed (ruling e).
- When an identifier could not be checked and the paper found carries another value of it, the result is `verified: false`, "low", with the paper reported.
- A PMID or arXiv ID that differs from the one on the DOI's record is a conflict even when nobody holds the supplied one (ruling d, read literally).
- `input_check` is null for a single bare identifier that was found. An unknown one gets status `identifier_not_found`.
- An arXiv ID beside a DOI is now looked up at arXiv.
- The older score guards still apply together with rule P.
- Without an OpenAlex key, misses are never cached and an unknown DOI is always "not checked", because one database is always missing.
- Two records are not merged when their DOI, PMID or title numbers differ, except a preprint beside its publication. In 4,815 pairs of PubMed and OpenAlex records for one DOI, the title numbers never differed.

## 3. Existing tests changed

| Test | Old | New | Ruling |
|---|---|---|---|
| `test_v104_repairs.py`, golden cache key | version 3 key | version 4 key; the older keys stay pinned as retired | b |
| `test_v105.py`, key version | 3 | 4 | b |
| `test_v105_part3.py`, rate-limited resolve without a record | kept 24 h | not kept | b |
| `test_v105.py`, `test_v104.py`, result keys | old key sets | plus `input_check`; resolve plus `identifier_status` | c, j |
| `test_bulk_verify.py`, input order | "high" | "medium" and review. The fake holds none of the DOIs | e |
| `test_v104.py`, one merge warning | a look-alike title reached the merge | two agreeing records with different subtitles; the look-alike is now refused earlier | f |
| `test_verify_citation.py`, `test_fixture_3_wrong_year` | the fake ignored the year; a miss was expected | the fakes apply the year; found, "medium", review, `year_conflict` | g |

## 4. New tests

331 fault, control and branch tests and 23 rule tests were added; the suite is 949 passed, 4 skipped.

| Set | On v1.0.5 | On the branch |
|---|---|---|
| 232 fault tests: section 1 of the CM-112A read-out, the rulings, and the fixed findings of the independent check | all fail | pass |
| 36 controls (named `test_control_...`): full agreement by DOI, PMID and arXiv ID, a missing subtitle, an ordinary match without identifier | pass | pass |
| 23 rule tests and 63 branch tests | cannot be imported: the modules they test do not exist there | pass |

F5, F6 and F7 are documented only, as ruled. A title in another language that matches one database's record is a
fault test here, because it also checks the new status.

**Mutation check.** 811 single-point changes to the rule, the comparisons, the reply checks, and the new or changed functions of `server.py`,
`scoring.py` and `cache.py`. The first run caught 627. Of the 184 survivors, 116 were behaviour without a test, now covered, or sat in one dead branch,
now removed. The 68 that remain, by reason:
- a guard or default that no caller reaches (`or []`, `or ""`, a default that is always passed, an equal boundary such as `<` for `<=` beside its mirror);
- two conditions of which either is enough: the subtitle allowance beside containment, the journal comparison beside the abbreviation check, a database client that exists only when it is needed;
- a type check whose removal raises another error one line later, which is still reported as that database's failure;
- the older cap warning on "medium" results, which this release does not change.
The survivors were re-run against the added tests; the 627 caught mutants were not re-run after the last tests were added.

## 5. Independent check (Part 5)

One subagent that had not seen the build received the rulings, the diff and section 1 of the CM-112A read-out. It reviewed
`0401eab`. Its report is reproduced unedited in the appendix. Responses:

| # | Response |
|---|---|
| 1, 2 | **Fixed.** Two works were merged into one result. This also happened in earlier versions. |
| 3 | **Ruling 1.** Correct. Rule P was measured with this definition ("rescoring"), so the wording "contained" is too generous. README states the limit. |
| 4 | **Ruling 2.** Follows rule P; record-type checks are out of scope. README states the limit. |
| 5, 8 | **Fixed.** An unanswered lookup no longer ends the check of the other identifiers. In 8 the paper is reported but not verified, because its record has another DOI. |
| 6 | **Fixed.** PubMed decides which PMID a DOI has. |
| 7 | **Ruling 1.** Rule P accepts one altered word, here the edition. |
| 9, 10 | **Ruling 3.** Follow ruling d as written. The message now says "different records", not "different works". |
| 11 | Reported. README states the limit. Reading the original-language title fields would be a later addition. |
| 12, 13, 14 | **Fixed.** A readable DOI or arXiv ID was reported as not found. |
| 15 | Reported. Older name parsing; the effect is a review flag on correct citations. |
| 16 | **Ruling 4.** v1.0.5 accepted these at "medium" when an author was supplied. Ruling f now makes the first unverified, and with no author both versions reject it. README states the limit. |
| 17 | **Fixed.** The skipped search is named. |
| 18, 19, 20 | **Fixed.** Failures that looked like clean misses. |
| 21 | **Fixed.** |
| 22, 23 | **Fixed.** |
| 24, 25, 26 | **Fixed**, except the wording for a PMID that is not a number, which stays. |

The fixes were tested, and the reviewer's own scripts were run again, but no second independent review was made of them.

## 6. Part 6

**a. Skills on this machine.** Claude Code loads the synced plugin copies under `~/.claude/plugins/synced/<account>/`. The sync manifest
lists `advanced-researcher` and `manuscript-drafter` as version 0006, generation 2, in the folders `advanced-researcher~g2` and `manuscript-drafter~g2`,
updated 2026-12-22 06:36 UTC. It lists the folders without `~g2` (from 2026-12-09) in `staleDirs`: these are the older copies. Both copies of each skill say 1.1.2
inside, so the version number does not tell them apart. The new copies already contain a "compare before adopting the record" step. I infer
from the manifest that the `~g2` copies load; no session log records the path. Removing the old ones means deleting the two folders and their two
`.meta.json` files, about 180 KB, with no session using them. The sync marks them stale itself and may remove them without help. Nothing was removed.
The skills do not yet mention `match_quality: "conflict"` or `input_check`.

**b. Replay.** The 30 rows of `report_20261221T093002Z` were replayed offline against databases rebuilt from the saved cold results.
**No row changes `verified`, `match_quality` or `requires_review`.** Limits: the saved file holds the merged record, not each database's own, so
differences between databases are not exercised. Expect three kinds of drift after deployment. Every row gains `input_check`. Row 015 loses Semantic
Scholar as a source, because its record is a correction notice. Row 029 reports a real 2022 paper with status `year_conflict` and stays a no-match.

**c. Time (estimates from a simulation of the pacers, with 60 percent of Semantic Scholar requests refused, 100 s budget).**

| Call | v1.0.5 | v1.1.0 |
|---|---|---|
| 30 fixture rows, cold | median 99 s | median 99 s, about the same number of skips |
| 10 citations with a DOI, 3 conflicts | median 32 s | median 33 s |
| 10 citations, all conflicts | | median 33 s |
| 30 citations, all conflicts | | about 101 s, with about 6 lookups skipped |

Semantic Scholar sets the time, and follow-ups do not use it. The model gives 99 s for v1.0.5; the nightly run measures 94 to 100 s.

## 7. Gates

| Gate | Result |
|---|---|
| 1. Part 1 on fixed limits | **Pass** (section 1) |
| 2. Suite in a clean export; new tests fail on v1.0.5; mutants caught or explained | **Pass** (section 4). Clean export: 949 passed, 4 skipped |
| 3. No fixture row changes its decision; row 029 a no-match with null identifiers | **Pass** (section 6b), within the limits stated there |
| 4. Architect's case: real DOI, invented title, false author, wrong year | **Pass.** `verified: false`, "conflict", confidence 0.0, review, with a warning; fake transport |
| 5. Live tree, service and `data/cache.db` unchanged | **Pass** at 08:09 UTC: tree clean, same process since 2026-12-16 07:14:06 UTC, `cache.db` and `oauth.db` same size and time |

## 8. Unexpected

- Row 029's invented-looking title is a real 2022 paper, cited in the fixture with 2017.
- OpenAlex sometimes gives the journal's name as a paper's title.
- Whether PubMed answers an unknown PMID with an empty set or an error document could not be checked offline. An error document would read as "not checked".
- The replay and all demonstrations use fake databases. Nothing on the branch has met the live services.

## 9. Rulings needed

1. **Rule P, short titles.** Require the shorter title's words to be consecutive in the longer one? On the 5,000 references this moves 2 correct ones from agree to
   review and adds no conflict. I recommend it. Separately, should a different number in the title ("2020" and "2021", "part I" and "part II") send a match to review? It would have
   affected 1 of the 5,000. I recommend it too.
2. **Comments and corrections.** Should a record whose title starts with "Comment on", "Correction to", "Erratum" or "Reply to", when the supplied title does not, go to review? I recommend yes.
3. **Second identifiers.** When only OpenAlex or Semantic Scholar gives a different PMID and PubMed's own record has the same title, should the result be review instead of conflict? I recommend yes.
4. **Titles with symbols.** Should Greek letters and markup tags be normalised before titles are compared? It changes similarity for every title, so it needs the sample re-run. It can wait for a later release.

## Appendix: the independent report, unedited

Independent review of the v1.1.0 tree. RAN = shown by a script in ~/scratch/cm112b/indep/work/ (t1.py to t7.py; outputs of t1 to t5 in o1.txt to o5.txt). READ = from source only. All replies were constructed; nothing here measures how often a real database sends them.
"A" and "B" are the two papers in tests/_world.py. Server functions are in src/citation_mcp/server.py.

## FINDINGS

### Verified true for a different or mixed work

**1. HIGH. Canonical record mixes two works, no identifier supplied. RAN (t1).**
- Input: title "Cancer statistics, 2020", Siegel, 2020, journal CA.
- Replies: Crossref holds only the 2021 edition (doi 10.3322/2021). PubMed and OpenAlex hold only the 2020 edition (pmid 1111, W20).
- Returned: verified true, high, 1.0, requires_review false, no warnings, no differences, cached 14 days. Canonical has the 2021 DOI and title with the 2020 PMID, OpenAlex ID and year.
- Same result for two papers with an identical title, first author and year but different DOIs: canonical has the DOI of one and the PMID and OpenAlex ID of the other, high 1.0, no warning, although the supplied journal matched only one. `discrepancies` was not inspected.
- Rulings: principle, "one real work was identified".
- Source: `_decide_by_title` and `_merged`. `input_check.contradicts` is applied only in `_decide_by_identifier`. `_retry_without_year` also merges without it (READ).

**2. HIGH. A PMID match takes DOI and title from another work. RAN (t1).**
- Input: PMID and title of "Surgical anatomy of the pelvic floor: part I".
- Replies: PubMed has part I with no DOI. Crossref and OpenAlex return only "part II" (DOI p2), same authors and year.
- Returned: verified true, high, 1.0, no review, no warnings, 14 days. Canonical title is "...part II", doi p2, pmid of part I.
- Rulings: principle; d.
- Source: `_decide_by_identifier` (title-searched records added) and `input_check.contradicts`, which cannot fire when the identifier's record has no DOI.

**3. HIGH. Rule P's containment is satisfied by scattered words. RAN (t1, t6).**
- Input: DOI of "Outcomes of emergency surgery after stenting for obstructing colorectal cancer in elderly patients"; supplied title "Colorectal cancer surgery outcomes"; false author; year 1999 (record 2018).
- Returned: verified true, high, 1.0, requires_review false. The author and year appear only in input_check.differences. Title similarity is 0.515.
- `title_verdict` also gives agree for "Surgery for cancer" against "Breast cancer screening before surgery for benign disease" (0.48).
- Rulings: "one title is contained in the other". The code uses max(token_set_ratio, partial_ratio), and token_set_ratio is 1.0 for any word subset in any order.
- If that is what was measured as "containment", this is a limit of the rule and the wording is wrong; if not, it is a defect.
- Source: title_rule.py `_rescore`, `title_verdict`.

**4. MEDIUM. DOI of a comment or correction, with the original paper's title. RAN (t1).**
- Record: "Comment on: <title A>", different authors, year and journal. Supplied: A's title, authors, year, journal.
- Returned: verified true, high, no review, all four fields listed as differing. "Correction to: <title A>" gives the same outcome, with only the co-authors listed.
- This follows rule P as written, but it is a different work.
- Source: `title_verdict`, `_decide_by_identifier`.

**5. MEDIUM. A second identifier is ignored in silence when the first could not be looked up. RAN (t5).**
- Input: A's title, A's PMID, B's arXiv ID.
- Replies: PubMed 500 and Semantic Scholar 429. Crossref and OpenAlex hold A without a PMID. arXiv answers with B.
- Returned: verified true, medium, review, status identifier_not_checked naming only the PMID. The arXiv ID, already fetched and belonging to B, is not mentioned.
- Rulings: principle (a supplied identifier points to a different work).
- Source: `_decide`, the `break` after `not_answered`.

**6. MEDIUM. A DOI and PMID of different papers agree if any one database record links them. RAN (t1).**
- Input: DOI A and PMID B, with or without A's title.
- Replies: Semantic Scholar's record for DOI A carries PMID B. PubMed's record for DOI A carries PMID A, and PubMed holds B.
- Returned: verified true, high, no review, no input_check difference; canonical pmid is A's, not the supplied one.
- Rulings: d.
- Source: `_compare_identifier` (tests membership in all held values before looking up the PMID).

**7. LOW to MEDIUM. Year retry accepts another edition of a series. RAN (t1).**
- Input: "Cancer statistics, 2020", Siegel, 2020. The databases hold only the 2016 edition.
- Returned: verified true, medium, review, year_conflict.
- With only the 2021 edition held: verified true, medium, 0.90, requires_review **false**, 14 days.
- One altered word is an accepted limit; here the altered word is the edition.

### Correct citations rejected, called a conflict, or sent to review

**8. HIGH. Unfindable DOI plus one failed database discards a correct PMID and title. RAN (t1, t7).**
- Input: truncated DOI 10.1000/aa, A's correct PMID, title, authors, year. Semantic Scholar 429; the others answer.
- Returned: verified false, none, requires_review false. The PMID is never looked up and the title is never searched. No message says so; the only notes are the 429 and "the supplied DOI could not be looked up".
- With Semantic Scholar up: verified true, medium, review.
- Project notes put Semantic Scholar's 429 rate near 60% of requests, before retries, so this branch may be common.
- Rulings: e limits the title search to the case where every lookup answered, but nothing there says to skip a second identifier.
- Source: `_decide` (`break`); `_decide_by_title` searches titles only when `not_checked` is empty.

**9. MEDIUM. One wrong PMID in OpenAlex makes a correct DOI + PMID a conflict. RAN (t2).**
- Replies: OpenAlex's record for the DOI has another PMID. PubMed's record for the supplied PMID has no DOI but an identical title, authors and year. Semantic Scholar has no PMID.
- Returned: verified false, conflict; canonical shows the wrong PMID.
- Source: input_check.py `same_work` (returns conflict on any other held value before comparing titles).

**10. MEDIUM. Two DOIs of one paper. RAN (t2).**
- PubMed's record for the PMID carries a second DOI, with identical title, authors and year: verified false, conflict. The same happens for a preprint DOI beside the published PMID.
- Defensible under d as written, but the text "belong to different works" is false for the first case.

**11. MEDIUM. Original-language title with the right DOI. RAN (t2, t5).**
- Input: Spanish title. Crossref carries it as title[1] and original-title; PubMed carries it as VernacularTitle.
- Returned: verified false, conflict. None of those three fields is read.
- Source: crossref.py `_normalize_record`, pubmed.py `_parse_pubmed_article`.

**12. MEDIUM. Common DOI forms are not cleaned. RAN (t2, t4).**
- Forms: "10.1000/aaa." (trailing full stop), "DOI 10.1000/aaa", "doi.org/10.1000/aaa", "https://www.doi.org/...", "doi:https://doi.org/...", and a "?utm=" suffix.
- Each is reported as "not found in any database". Without a title: verified false, none. With one: medium and review. Four of the forms were run with a title and without; two were also run through resolveIdentifier (not_found).
- PMIDs are now cleaned; DOIs are not.
- Source: scoring.py `normalize_doi`.

**13. MEDIUM. SICI DOIs ending in "#". RAN (t5).**
- "10.1002/(sici)...3.0.co;2-#" is sent to Crossref, OpenAlex and Semantic Scholar without the "#", because it is treated as a URL fragment.
- Returned: identifier_not_found, although three databases hold it. This is a false clean miss, cached 24 h.
- Source: `search_by_doi` in the three clients (DOI not percent-encoded). By reading, "?" would fail the same way.

**14. MEDIUM. Old-style and annotated arXiv IDs. RAN (t2, t4).**
- hep-th/9901001: arXiv returns the right record, parsed as "9901001". resolveIdentifier says not_found and "a record that has another arxiv". verifyCitation with a correct DOI says the arXiv ID was not found and sets review; canonical arxiv_id is "9901001".
- "arXiv:2101.00001 [cs.CV]", "arXiv 2101.00001" and "10.48550/arXiv.2101.00001" given as arxiv_id are also "not found".
- Source: arxiv.py `_ARXIV_ID_RE`, `_parse_entry`; input_check.py `clean_arxiv`.

**15. LOW to MEDIUM. Author forms that trigger "first author differs". RAN (t2).**
- "Sorensen L" against Sørensen; "Mueller L" against Müller; NLM form "DeVita VT Jr" (surname read as "Jr").
- Each gives medium and review, although every field is correct. By reading, ł, ß, đ and æ would behave like ø.
- `["Smith J", "et al."]` stays verified but lists "al" as a differing co-author.
- Source: scoring.py `parse_author_string`, `_nfkd_fold`; input_check.py `surnames_agree`.

**16. LOW to MEDIUM. Title notation, no identifier. RAN (t2).**
- "TNF-alpha and IL-1beta signaling" against "TNF-α and IL-1β signalling": verified false, low.
- Crossref title with `<i>` tags, "BRCA1 and TP53 mutations", no author supplied: verified false, none, no review and no candidate reported, because the tag letters count as words.
- Source: scoring.py `normalize_title`.

**17. LOW. Wrong year with one database down. RAN (t5).**
- A cited as 2010 with Semantic Scholar 429: none, no review, and no message that the search without the year was skipped.
- The skip itself is ruling g.

### Failures reported as clean misses, or cached wrongly

**18. MEDIUM. PubMed returns IDs, then an empty or book-only article set. RAN (t3).**
- esearch lists the PMID; efetch returns `<PubmedArticleSet/>`.
- Title or DOI input: none / identifier_not_found, databases_failed empty, cached 24 h. resolveIdentifier says not_found, databases_failed empty.
- A book-only efetch reply after a title search gives the same clean miss.
- Rulings: a, b.
- Source: pubmed.py `search_by_metadata`, `search_by_doi`; `one_record` protects only a non-empty reply to a PMID lookup.

**19. LOW to MEDIUM. Empty objects and 404 pages from a search. RAN (t3).**
- Crossref `items:[{}]`, OpenAlex `results:[{}]`, Semantic Scholar `data:[{}]`: clean miss, cached 24 h.
- HTTP 404 with an HTML body from a **search** endpoint of those three counts as "nothing found". PubMed treats it as a failure.
- Source: databases/_reply.py `record_list`; `search_by_metadata` in the three clients.

**20. LOW. arXiv error entry. RAN (t3).**
- An entry with id "http://arxiv.org/api/errors#..." is parsed as a paper, because the filter tests exact equality with ".../errors".
- Returned: arXiv ID "not found" with no failure; resolveIdentifier says arXiv "answered with a record that has another arxiv".
- Source: arxiv.py `_parse_feed`.

**21. LOW. Cache key ignores the colon that the subtitle allowance depends on. RAN (t7).**
- Record "Laparoscopic rectal surgery". "Laparoscopic rectal surgery: a multicentre ..." is verified true, low. The same title without the colon is verified false when fresh, but gets the cached true; after a refresh, the colon form gets the cached false.
- Source: cache.py `make_cache_key`.

### Exceptions out of the tools

**22. HIGH for bulk. One bad element fails the whole bulk call. RAN (t3).**
- Raises: `authors: 5` or `true`; `authors: [{"family": 5}]`; `journal` as a number, list or object; a citation that is a string or None.
- Shown for the whole bulk call with `authors: 5`, a string and None (all other results lost). The others were shown in verifyCitation, which bulk calls the same way.
- Reach: the bulk tool's schema is list[dict], so bad fields inside a dict can reach it. By reading, a string or None element should be stopped by the schema.
- Source: `bulk_verify_citations` (gather without isolation), `_usable_input` (authors and journal not checked), `_first_author_str`.

**23. MEDIUM. A malformed field in one database's record raises out of verifyCitation. RAN (t3).**
- Crossref title `[{"x":1}]`, author family 5, container-title [7]; OpenAlex display_name as an object, publication_year "n/a", source name 5.
- Rulings: a (a wrong shape goes to databases_failed).
- With Crossref title 5, there is no exception, but the record is dropped or kept with no failure noted.
- Source: the clients' `_normalize_record` do not check types; the error arises later in scoring, outside `_fetch_from_db`.

### resolveIdentifier against ruling j

**24. MEDIUM. Identifiers of another paper adopted. RAN (t4).**
- (a) DOI A; OpenAlex answers with B's record without a DOI: resolved has DOI A, pmid 22222222 and W222 (both B's), no warning, 14 days. The own-DOI check covers a missing DOI only for PubMed.
- (b) PMID A; PubMed has no DOI; Semantic Scholar gives B's DOI: resolved has PMID A with B's DOI and B's OpenAlex ID. There is a warning about the PMID only. Cached 14 days.
- Source: `_resolve_identifier`, `_query` and the follow-up round.

**25. LOW. False "databases disagree" warnings. RAN (t4).**
- Input "https://openalex.org/W111" or "CorpusID:1": the record is found, but the warning says the databases disagree and the raw input is kept in `resolved`.
- An OpenAlex ID that OpenAlex has merged into another keeps the old ID, with the same warning.
- Source: `_same_id`, `_merge_ids`.

**26. LOW. Input handling. RAN (t4).**
- "https://arxiv.org/abs/2101.00001" is not_found here, though verifyCitation accepts arXiv URLs.
- "  " as a DOI is reported "not found in any database that was asked"; no usable request can have been made for it.
- PMID "abc" gives "not every database could be asked".

## KNOWN LIMITS ALREADY ACCEPTED IN THE RULINGS
- One or two altered words can agree, including word order: "Effect of diabetes on colorectal cancer" against the reverse scores 1.0. The numbered-edition part of 7 falls here; the mixed records in 1 and 2 do not.
- DOI with a true title but false author, year or journal: verified true, differences listed (d).
- Wrong year with no author to confirm it: verified false, candidate reported (g).
- No year retry when a database failed (g); no title search when a DOI lookup failed (e).
- Review-band titles without an identifier: verified false, low (f).

## TRIED AND HELD UP
- The shipped v110 tests: 209 passed (rest of the suite not run).
- Title miss with HTTP 500, 429 or unreadable HTML from each of the four databases in turn: named in databases_failed, not cached.
- Title of one paper with the DOI of another; false title plus a PMID of a third paper: conflict, verified false.
- DOI nobody holds plus another paper's PMID, all databases up: conflict. Unknown PMID plus another paper's arXiv ID, PubMed up: conflict.
- DOI not found, true title: found by title, medium, review. This also held when PubMed's DOI search returned an unrelated paper.
- Deadline passed before a follow-up search or second PMID lookup: reported as skipped, not cached, no exception.
- PMID forms: "PMID: 11111111" cleaned in resolveIdentifier; unusable PMIDs and years give a warning.
- Group authors, including a Crossref name-only group; "Jan van der Berg"; "vs" / "randomized" variants; all authors in one string; authors `[None]` or one dict: verified.
- PubMed book PMID with the paper in OpenAlex: verified, PubMed listed as failed, 24 h.
- arXiv PDF URL with version and "ArXiv: 2101.00001": found in verifyCitation.
- Bulk with `{}` or a blank title: no exception.
- resolveIdentifier: PubMed's DOI search returning another paper is rejected with a warning; unknown DOI, PMID and OpenAlex ID give not_found, 24 h.

## NOT TESTED
- Whether findings 12, 15, 16, 22 and 23 also exist in v1.0.5; I did not run the old version.
- The live services, the HTTP transport and MCP schema validation.
