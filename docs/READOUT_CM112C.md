# CM-112C read-out: rulings on CM-112B, second independent check, first live test

2026-12-22. Branch `v1.1.0-dev`, from `38a85a2`. Nothing is merged, tagged, released or deployed.

## Outcome

**v1.1.0 is ready to release on the brief's gates, with one exception to the letter of gate 2 (section 6).** Rulings R1 to
R4, R6 and R7 are applied. In the live test all 20 citations with an invented title, a swapped title or mismatched
identifiers came back as conflicts, and the other 29 fixture rows kept their v1.0.5 decision. The second independent check found real faults in
six rounds, several of them in this brief's own fixes; the last round's one finding is fixed with the line the reviewer
tested. The live test showed one weakness: Semantic Scholar refused 57 percent of its requests, and when it fails, a correct
paper cited with a wrong DOI or year is not searched for again. That happened to 3 of 10 such citations. It follows rulings
e and g, never verifies a wrong work, and is question 1 below.

## 1. Rulings (Part 1)

| Ruling | Commit | Result |
|---|---|---|
| R1 | `d473e22` | Containment needs consecutive words. Titles that each have a number the other lacks go to review |
| R4 | `7cdd482` | Greek letters, tags, entities, sub- and superscripts normalised in `title_text.py` |
| R2 | `73516db` | Notices go to review; a mark such as "RETRACTED:" agrees with a warning that names it |
| R3 | `b4bd349` | A PMID given only by OpenAlex or Semantic Scholar is settled by PubMed's own record |
| R6 | README | Original-language titles and author name forms are in the limits |
| R7 | `4c3cad0` | Row 029 is an invented title with a realistic author list, journal and year. Its snapshot is the live result |

Later commits fix what the independent check found: `4434597`, `f5b3c20`, `389c0ac`, `388330f`, `5298f89`, `d877fc2`.

**R5: which ruling settles each finding of CM-112B**

| Finding | Settled by |
|---|---|
| 3 | R1 |
| 4 | R2 |
| 7 | R1 (numbers) |
| 9 | R3 |
| 10, two DOIs of one paper, or a preprint's DOI beside the PMID of the published version | **not settled**; nothing implemented; question 2 below |
| 16 | R4 |

## 2. Title check (Part 2): PASS

All figures are for the final rule (`d877fc2`), rerun after every change of the rule.

| | First 5,000 (CM-112B) | Second 5,000 (new seed) | Third 5,000 (new seed) | Limit |
|---|---|---|---|---|
| agree | 4,986 | 4,985 | 4,977 | |
| review | 7 | 10 | 14 | |
| conflict | 7 | 5 | 9 | 15 on the same work |
| swapped titles that agree, of 200 | 0 | 0 | 0 | 0 |
| swapped titles called conflict | 200 | 200 | 200 | 195 |
| title of the nearest other paper, of 200: agree / review / conflict | 1 / 11 / 188 | 1 / 13 / 186 | 0 / 15 / 185 | none set |
| altered titles, of 50: agree / review | 32 / 18 | 30 / 20 | 28 / 22 | none set |

Seeds: `cm112c-rule-p-20261222` and `cm112c-third-20261222`. The brief asked for one new sample. A third was drawn because
the rule changed after the second. The third was itself drawn before the last five fixes; those moved a few of its references between
agree and review and left its conflicts at 9. All conflicts count against the limit here, also those that are different works.

**Results that moved in the first 5,000: four.** One review became agree: a record title whose words had run together. Three
became review: a record title with a leading chapter number, "aged ≥ 80" against "octogenarians", and a title with a
journal name run into it. All four are the same work.

The ids of all 15,000 references are listed in `~/scratch/cm112c/used_ids.tsv` for the study to exclude.

## 3. Second independent check (Part 3)

One new subagent, which had seen neither the build nor the first report's responses, checked six versions. Its reports are in the
appendix, unedited. Numbers 1 to 27 are its own.

| # | Finding | Response |
|---|---|---|
| 1 | Numbers missed or misread in titles (XI and XII, IIIA and IIA) | **Fixed** |
| 2 | Two works merged into one result | **Fixed** |
| 3 | Title and second identifier name another work | **Fixed** |
| 4 | A PMID given by OpenAlex or Semantic Scholar | **Fixed** |
| 5 | Normal titles read as notices, "1 000" | **Fixed** |
| 6 | Different titles shared one cache entry | **Fixed** |
| 7 | Notices not recognised | **Fixed**; 5 rare forms remain, in the README limits |
| 8 | Greek letters | **Fixed** |
| 9 | A long run of spaces stalled the server | **Fixed** |
| 10 a, b, d, f | Smaller faults | **Fixed** |
| 10 c | A shortened title that leaves out a number still agrees | **Question 3** |
| 10 e | Text that is not valid Unicode fails that one citation | No change: the other citations of the call are not affected |
| 11 | IV, V and X no longer read as numbers | **Fixed** |
| 12 | A record without a title raised an exception | **Fixed** |
| 13 | Correct citations reported as a conflict | **Fixed** |
| 14 | A correction merged with its original | **Fixed** |
| 15 | Correct titles refused for their notation | **Fixed**, except rare number forms |
| 16 | "Comment on" and "Editorial" agreed | **Fixed**. The case with PubMed down follows R3 as written and stays a conflict |
| 17 | 0.01% and 0.1% were one title | **Fixed** |
| 18 | Title and PMID of one paper with the DOI of another: verified, for review | **Fixed**: conflict |
| 19 | "First and second" and a lone V or IV | **Fixed** |
| 20 | Greek residues | "eta" **fixed**. "α2" and "A2" still agree, because "TGF-b1" for "TGF-β1" is common |
| 21 | 0.5% and 5% were one title | **Fixed** |
| 22 | Correct short citations in two spellings called a conflict | **Fixed** for numbers, compounds and British spelling. Abbreviations stay, in the README limits |
| 23 | Smaller points | "Second wave" **fixed**. Two titles of 8,000 characters take 16 s to compare; this needs a database record with such a title. Not changed |
| 24 | Words holding a digit (HER2, EGFR) left out of the comparison | **Fixed** |
| 25 | "alphavbeta3" no longer agreed with "αvβ3" | **Fixed** |
| 26 | Rare notations | No change: a correct citation is refused, never a wrong one verified |
| 27 | "IV iron" and "Oral iron" | **Fixed** with the line the reviewer proposed and ran on the whole suite. No seventh round was made |

**What still passes, and should be known:** two titles of which one word differs and which are 90 percent alike or more agree without review,
also when the DOI belongs to the other paper: "IV antibiotics for appendicitis" and "Oral antibiotics for appendicitis". This is
rule P's measured cut-off. `input_check.title_differences` shows the word. It is the first entry in the README limits.

**The 68 uncaught changes of CM-112B:** the reviewer found 19 that could alter a result and wrote a test for each. One of those tests was
dropped because the change it aimed at makes no difference. 11 alter only other fields, 37 nothing, and 1 sits in code that is gone.

**Mutation check of the final code.** 633 single-point changes, run at `5298f89`; the uncaught ones, and those in the line changed later, were run again
on the final code. 85 were uncaught at first. Each was compared with the original on 20,000 title pairs and up to 20,500 random citation scenarios, and
those that changed a result got a test. 34 remain. In the comparisons none of them altered `verified`, `match_quality`, `requires_review`
or `canonical`; two alter only a warning.

## 4. Live test (Part 4)

Unit `cm112c-live`, 2 GB cap, started 09:51:00 UTC, one citation at a time, own cache, code at `d877fc2`. Preflight: all three keys true.

| Group | As expected |
|---|---|
| Invented titles | **10 of 10** |
| Swapped titles | **5 of 5** |
| Mismatched identifiers | **5 of 5** |
| Fixture rows | **30 of 30** keep `verified`; row 030 is "low" instead of "none" (ruling f of CM-112B) |
| Greek or markup, no identifier | 5 of 5 |
| Other language, English title and DOI | 5 of 5 |
| Wrong DOI character | 3 of 5 |
| Wrong year | 4 of 5 |

**The three misses have one cause.** Semantic Scholar answered 429 four times in a row. Rulings e and g allow the follow-up search only when
every database answered, so none was made. Crossref, PubMed and OpenAlex had all answered. The result says so in a warning, is
not verified and is not cached.

**Requests: 491 for 70 citations, 7 per citation** (4 to 12).

| Database | Requests | Refused or failed | Most in any one second |
|---|---|---|---|
| PubMed | 156 | 0 | 3 (never closer than 0.4 s) |
| Semantic Scholar | 140 | 80 answered 429 | 1 (never closer than 5 s) |
| Crossref | 100 | 4 answered 429, 3 timed out; all succeeded on retry | 2 |
| OpenAlex | 93 | 0 | **1** (never closer than 1.25 s) |
| arXiv | 2 | 0 | 1 |

Semantic Scholar refuses 57 percent also at 0.2 requests per second, about the share measured at 0.5 and 0.7 (CM-110A, CM-110B).
A lower rate does not help.

**Fixture rows against the v1.0.5 snapshot.** Every row gains `input_check`. Row 015 loses its Semantic Scholar source: v1.0.5 had merged
the record of the paper's published correction, and R2 keeps it out. Rows 024 and 025 gain the warning about "RETRACTED". Row 028 shows
the other OpenAlex record of the same paper. Other differences come from Semantic Scholar answering on one of the two nights only.

**Shapes of the replies.** Every field of the fake replies occurs in the real ones with the same type, for 9 kinds of request. One field,
the arXiv ID in a single Semantic Scholar record, did not occur in 36 real records but did in its search results. No fake needed a correction, and no
recorded reply was added to the repository.

| Group | Citation | Expected | Actual | As expected | Requests |
|---|---|---|---|---|---|
| fixture | row_001 | true, as v1.0.5 | true, high, agrees | yes | 6 |
| fixture | row_002 | true, as v1.0.5 | true, high, agrees | yes | 5 |
| fixture | row_003 | true, as v1.0.5 | true, high, agrees | yes | 5 |
| fixture | row_004 | true, as v1.0.5 | true, high, agrees | yes | 5 |
| fixture | row_005 | true, as v1.0.5 | true, high, agrees | yes | 5 |
| fixture | row_006 | true, as v1.0.5 | true, high, agrees | yes | 5 |
| fixture | row_007 | true, as v1.0.5 | true, high, agrees | yes | 5 |
| fixture | row_008 | true, as v1.0.5 | true, high, agrees | yes | 6 |
| fixture | row_009 | true, as v1.0.5 | true, high, agrees | yes | 4 |
| fixture | row_010 | true, as v1.0.5 | true, high, agrees | yes | 4 |
| fixture | row_011 | true, as v1.0.5 | true, high, agrees | yes | 4 |
| fixture | row_012 | true, as v1.0.5 | true, high, agrees | yes | 4 |
| fixture | row_013 | true, as v1.0.5 | true, high, agrees | yes | 4 |
| fixture | row_014 | true, as v1.0.5 | true, high, agrees | yes | 4 |
| fixture | row_015 | true, as v1.0.5 | true, medium, agrees | yes | 5 |
| fixture | row_016 | true, as v1.0.5 | true, medium, agrees | yes | 5 |
| fixture | row_017 | true, as v1.0.5 | true, medium, agrees | yes | 6 |
| fixture | row_018 | true, as v1.0.5 | true, medium, agrees, S2 failed | yes | 8 |
| fixture | row_019 | true, as v1.0.5 | true, high, agrees | yes | 5 |
| fixture | row_020 | true, as v1.0.5 | true, high, agrees | yes | 6 |
| fixture | row_021 | true, as v1.0.5 | true, high, agrees, S2 failed | yes | 7 |
| fixture | row_022 | true, as v1.0.5 | true, high, agrees | yes | 6 |
| fixture | row_023 | true, as v1.0.5 | true, high, agrees | yes | 5 |
| fixture | row_024 | true, as v1.0.5 | true, high, agrees | yes | 5 |
| fixture | row_025 | true, as v1.0.5 | true, high, agrees | yes | 5 |
| fixture | row_026 | true, as v1.0.5 | true, high, agrees | yes | 7 |
| fixture | row_027 | true, as v1.0.5 | true, high, agrees | yes | 6 |
| fixture | row_028 | true, as v1.0.5 | true, high, agrees | yes | 5 |
| fixture | row_029 | false | false, none, S2 failed | yes | 7 |
| fixture | row_030 | false | false, low, review | yes | 9 |
| invented | inv1 | conflict | false, conflict, review | yes | 8 |
| invented | inv2 | conflict | false, conflict, review | yes | 8 |
| invented | inv3 | conflict | false, conflict, review | yes | 9 |
| invented | inv4 | conflict | false, conflict, review | yes | 9 |
| invented | inv5 | conflict | false, conflict, review | yes | 8 |
| invented | inv6 | conflict | false, conflict, review | yes | 11 |
| invented | inv7 | conflict | false, conflict, review | yes | 8 |
| invented | inv8 | conflict | false, conflict, review | yes | 11 |
| invented | inv9 | conflict | false, conflict, review | yes | 10 |
| invented | inv10 | conflict | false, conflict, review | yes | 8 |
| swapped | swap1 | conflict | false, conflict, review, S2 failed | yes | 12 |
| swapped | swap2 | conflict | false, conflict, review | yes | 10 |
| swapped | swap3 | conflict | false, conflict, review | yes | 12 |
| swapped | swap4 | conflict | false, conflict, review | yes | 10 |
| swapped | swap5 | conflict | false, conflict, review | yes | 12 |
| wrong DOI | typo1 | true, review, identifier_not_found | false, none, identifier_not_checked, S2 failed | **no** | 7 |
| wrong DOI | typo2 | true, review, identifier_not_found | true, medium, review, identifier_not_found | yes | 11 |
| wrong DOI | typo3 | true, review, identifier_not_found | true, medium, review, identifier_not_found | yes | 8 |
| wrong DOI | typo4 | true, review, identifier_not_found | true, medium, review, identifier_not_found | yes | 10 |
| wrong DOI | typo5 | true, review, identifier_not_found | false, none, identifier_not_checked, S2 failed | **no** | 7 |
| wrong year | year1 | true, review, year_conflict | true, medium, review, year_conflict | yes | 9 |
| wrong year | year2 | true, review, year_conflict | true, medium, review, year_conflict | yes | 10 |
| wrong year | year3 | true, review, year_conflict | true, medium, review, year_conflict | yes | 8 |
| wrong year | year4 | true, review, year_conflict | true, medium, review, year_conflict | yes | 9 |
| wrong year | year5 | true, review, year_conflict | false, none, S2 failed | **no** | 7 |
| Greek or markup | greek1 | true | true, high, agrees | yes | 4 |
| Greek or markup | greek2 | true | true, high, agrees | yes | 7 |
| Greek or markup | greek3 | true | true, high, agrees, S2 failed | yes | 8 |
| Greek or markup | greek4 | true | true, high, agrees | yes | 7 |
| Greek or markup | greek5 | true | true, high, agrees | yes | 8 |
| other language | lang1 | true | true, high, agrees | yes | 6 |
| other language | lang2 | true | true, high, agrees | yes | 5 |
| other language | lang3 | true | true, high, agrees | yes | 5 |
| other language | lang4 | true | true, high, agrees | yes | 5 |
| other language | lang5 | true | true, high, agrees | yes | 5 |
| mismatched | pair1 | conflict | false, conflict, review | yes | 6 |
| mismatched | pair2 | conflict | false, conflict, review | yes | 6 |
| mismatched | pair3 | conflict | false, conflict, review, S2 failed | yes | 9 |
| mismatched | pair4 | conflict | false, conflict, review, S2 failed | yes | 9 |
| mismatched | pair5 | conflict | false, conflict, review | yes | 6 |

"S2 failed": Semantic Scholar did not answer.

## 5. Release preparation (Part 5)

- a. `CHANGELOG.md`, the README limits and `CLAUDE.md` follow the rulings.
- b. `docs/RELEASE_1.1.0_STEPS.md` has the steps; `docs/RELEASE_NOTE_1.0.5_WARNING.md` is the note for the v1.0.5 page. The three skills must
  be saved before step 16, the restart.
- c. Stale skill copies on this machine, for the PI to remove, all under `~/.claude/plugins/synced/<account>/` (the full paths are in the
  session's report, because this repository is public): `advanced-researcher`, `advanced-researcher.meta.json`, `manuscript-drafter`,
  `manuscript-drafter.meta.json`. The current copies are the folders ending in `~g2`. Nothing was removed.
- **The required skill versions are not on this machine yet:** manuscript-audit is 1.2.4 (needed 1.2.5), advanced-researcher 1.1.2 (1.1.4),
  manuscript-drafter 1.1.2 (1.1.3).

## 6. Gates

| Gate | Result |
|---|---|
| 1. Part 2 limits | **PASS**, on three samples |
| 2. Suite, new tests, uncaught changes | Suite in a clean export: **1,334 passed, 4 skipped**. No uncaught change was found to alter the four fields. **Not met to the letter:** of the new tests, 253 fail on `38a85a2`; 116 controls (named so) and 18 tests for the changes nobody caught pass there, because they pin behaviour that did not change |
| 3. Second independent check | **PASS**: no open finding breaks the principle or a ruling |
| 4. Live test | **PASS** |
| 5. Live tree, service, databases | **PASS**: tree at `54a663e` and clean, service running since 2026-12-16, `oauth.db` unchanged, `cache.db` last written at 09:31 by the nightly run |

For the functions that do not exist on `38a85a2`, the tests ran there against stand-ins that raise an error.

## 7. Unexpected

- The fixes needed six rounds. Four of the five rounds after the first found a fault that an earlier fix had brought in.
- The recorder of the live test would have broken every compressed reply. This was found and tested before the run.
- PubMed gives "[Not Available]" as the title of some records. It is now read as no title.

## 8. Rulings needed

1. **Should a failed Semantic Scholar request stop the second search?** It did in 3 of 10 live citations with a wrong DOI or year.
   (a) Keep as it is. (b) Search again when Semantic Scholar is the only database that failed: the paper is verified for review, and the status still says
   that the identifier was not checked. **Recommended: (b), in v1.1.1.** The present behaviour errs on the safe side, and the change touches
   the logic that decides `verified`, so it needs its own check.
2. **Finding 10: two DOIs of one paper, or a preprint's DOI beside the PMID of the published version.** Now a conflict. (a) Keep. (b) Review
   instead, when title and first author agree and one DOI is a preprint's. (c) Review for any two DOIs with the same title and first author.
   **Recommended: (b), in v1.1.1.** (c) would also accept a conference paper beside its journal version.
3. **Finding 10 c: a shortened title that leaves out a number**, "Colorectal cancer statistics" for "Colorectal cancer statistics, 2021". Now agrees.
   (a) Keep. (b) Review when the part left out holds a number. **Recommended: (b), in v1.1.1**, after counting on the three samples how
   many correct citations it would send to review.

## Appendix: the reviewer's reports

Unedited, except that headings are two levels lower.

### First report (on `01f2462`)

### Second independent review of citation-mcp v1.1.0 (tree/)

Every finding was run on `tree/` with no network; "v1.0.5" means the same script on `v105/` (tree/ with src_from_v105.diff reversed). "Held" means the paper in the fake databases. Nothing in `tree/` was changed. My 20 tests pass on `tree/`; the whole suite with them gives 1058 passed, 0 failed, 4 skipped.

**Summary.** Findings 1 to 4, 7, 8, 10a and 10b break the principle or a ruling. Finding 4 and the refusals in 5 are also regressions from v1.0.5. Finding 6 (cache) and 9 (time) are new in this version and break no numbered ruling directly. 19 of the 68 changes are consequential; each has a test.

#### A. Findings

**1. Many numbers are not seen as numbers, so a different work is verified. Breaks the principle and C-R1.**
- Input: title "Factor XI deficiency in patients undergoing major surgery" with the held paper's authors, year and journal; held "Factor XII deficiency in ...". Result: verified true, "high", requires_review false, status "agrees". The same with only the held DOI and that title.
- Also verified true without review: "stage IIIA" / "stage IIA" (high), "twenty years" / "thirty years" (medium), "Second-line" / "Third-line" (medium), "4.5 cm" / "5.4 cm" (high). Title rule only: XII/XIII, XIV/XV, IIIB/IVB, fifteen/thirteen, "sixth report"/"seventh report", "5 versus 10"/"10 versus 5" all give "agree".
- Should: review.
- Cause: `scoring._NUMBER_WORDS` stops at x and twelve and has no ordinals; a Roman numeral with a letter attached is not read; numbers are compared as an unordered set of digit groups, so 4.5 equals 5.4.
- Where: scoring.py `_telling_words`, `title_numbers`. Demonstrated: scripts/s1.py, s7.py, titles2.py.

**2. Two works are still merged into one result on the identifier path. Breaks the principle ("one real work").**
- (a) Supplied: A's citation and PMID. PubMed holds the PMID without a DOI; Crossref's title match has DOI 10.1000/aaa, OpenAlex's has 10.1000/zzz. Result: verified true, high, no review; canonical from all three; the only trace is a `doi` entry in `discrepancies`. The same databases without the PMID correctly give `excluded_openalex_record_is_another_work...`. With titles "..., 2nd edition" (Crossref) and "..., 3rd edition" (OpenAlex) both editions are merged too.
- (b) Without an identifier: Crossref (DOI, no PMID) is best, OpenAlex has PMID 11111111, Semantic Scholar has PMID 33333333 and no DOI. All three are merged; verified true, high, no review.
- (c) Supplied: DOI of "Correction to: T", arXiv ID of T, title T, with no database giving the correction an arXiv ID. Result: verified true, review, and canonical has the correction's DOI and PMID with the original's arXiv ID. The reverse (original's DOI, correction's arXiv ID) also merges.
- Should: a record that contradicts any record already kept is left out; the record judged "review" in (c) is not merged.
- Where: server.py `_decide_by_identifier` (`contradicts(r, records)` looks only at the identifier's own records; the second `matched.update`, over `run.looked_up`, has no exclusion) and `_one_work` (compares only with the best record). Demonstrated: scripts/s2.py, s6.py, s4.py; the random search fuzz.py found (c).

**3. A DOI of another work is verified although the title and the PMID (or arXiv ID) both name the cited one. Breaks the principle and ruling d.**
- Input: title and PMID of A, DOI of a follow-up paper "Laparoscopic versus open resection for rectal cancer: five-year survival of the trial cohort". PubMed's record of the PMID has no DOI; no other database gives the DOI's record a PMID.
- Result: verified true, "high", requires_review true, canonical is the follow-up paper. The same with A's arXiv ID in place of the PMID.
- Should: conflict, with canonical from the PMID's record, because its title agrees exactly and the DOI's title does not. That is what happens when PubMed's record has its DOI.
- Where: input_check.py `same_work` returns "review" from the titles alone; server.py `_decide_by_identifier` considers the other record only on a conflict. Demonstrated: scripts/s4.py.

**4. A correct DOI with its correct PMID is reported as a conflict. Breaks C-R3; regression (v1.0.5: verified, high).**
- Input: A's citation with its DOI and PMID. Semantic Scholar answers the DOI with a merged record that shows another DOI (for example the arXiv one) and the same PMID; PubMed's record has no DOI, or PubMed is down.
- Result: verified false, "conflict", "the supplied identifiers belong to different records". If Semantic Scholar is down the same citation is verified, high. If OpenAlex gives another PMID, which is the C-R3 case, the result is also conflict instead of review.
- Should: ask PubMed for the supplied PMID and decide on its record. With PubMed down: "could not be checked", not a conflict.
- Cause: server.py `_compare_identifier` takes Semantic Scholar's record and never asks PubMed (`elsewhere(run.holders(...)) or ...`).
- This is not the open question about two DOIs: the caller supplies one DOI and its own PMID. Demonstrated: scripts/s6.py, s7.py.

**5. Normal citations are now refused. Breaks no numbered ruling exactly; C-R1/C-R2 applied to text that is not a number or a notice. Regression (v1.0.5: all verified, high).**
Without an identifier, with correct authors, year and journal, each gives verified false, "low":
- "Laparoscopic **v** open resection ..." against "versus": "v" is read as 5. This is the BMJ's house form.
- "A **2x2** factorial trial ..." against "2 × 2": "x" is read as 10.
- "... linear **dose response**" against "dose-response" (hyphen or en dash): "-response" at the end is read as a reply notice. "scatter-correction" is read as a correction.
- "**The response to** neoadjuvant therapy ..." against "Response to neoadjuvant therapy ...": read as a reply notice.
- "1 000 patients" against "1000 patients".
- Should: agree. Where: scoring.py `_NUMBER_WORDS`; title_text.py `_NOTICE_AFTER` (a hyphen without spaces counts as a separator) and `_NOTICES["reply"]`. Demonstrated: scripts/s1.py, s5.py ("scatter-correction": title rule only, titles2.py).

**6. Two citations that get different answers share one cache entry. None: observation, but it gives wrong answers.**
- Input, in order: "... linear dose response", then the exact title "... linear dose-response". The second returns the first's cached refusal (verified false, low); fresh it is verified, high.
- The other way: with a DOI, "X reply" (verified, no review) and then "X. Reply" returns no review; fresh it needs review.
- Cause: the notice rules read punctuation, but the key holds only the normalised title. Should: the key also holds the notice kind and the mark. Where: cache.py `make_cache_key`. Demonstrated: scripts/s5.py.

**7. Common notice forms are not recognised. Breaks C-R2 and the principle.**
- Input: A's DOI and title; the DOI's record is `Response by Smith et al to Letter Regarding Article, "<A's title>"` (the form used by Circulation and Stroke). Result: verified true, high, no review. Without an identifier: verified true, medium, no review.
- The title rule also says "agree" for: "Letter by Smith Regarding Article, ...", "Discussion of/on ...", "Correspondence on ...", "Invited discussion on ...", "A response to ...", "Rebuttal to: ...", "Notice of correction: ...", "Erratum in: ...", "Withdrawal notice to: ...", "...: reply from the authors", "...: a reply", "... Reply", "...: a commentary", "... [Letter]", "...: Retraction", "... [Retraction]", "...: Retraction notice".
- "RETRACTED: Correction to: T" and "RETRACTED: Comment on T" agree with T because the mark is removed after the notice check.
- Should: review. Where: title_text.py `_NOTICES`, `_NOTICE_AFTER`, `split_notice`. Demonstrated: scripts/s1.py, s6.py, titles.py, s5.py.

**8. Titles that differ only in a Greek letter can agree. Breaks C-R4 and the principle.**
- "αβδ subunits of the sodium channel" against held "αβγ subunits ...": verified true, high, no review. Runs of three or more letters are left as a word.
- "PKC-θ signalling in cardiac myocytes of the rat" against held "PKCeta signalling ...": verified true, medium, no review. The short names (eta, theta, zeta ...) are not separated from the word before them.
- Should: review. Where: title_text.py `spell_greek`. Demonstrated: scripts/s1.py.

**9. A title with "<" and many spaces blocks the whole server. None: observation (bears on "one bad input" and on ruling i).**
- Input: bulk call with one good citation and the title "Trial of <" + 1000 spaces + "5 mm mesh".

| Spaces | tree: whole call | tree: longest stall of the event loop | v1.0.5: whole call |
|---|---|---|---|
| 500 | 0.7 s | 0.3 s | 0.02 s |
| 1000 | 2.3 s | 1.1 s | 0.02 s |
| 2000 | 9.1 s | 4.2 s | 0.03 s |

- The call budget was 5 s and did not stop it; no other request is served during a stall. The time grows with the square of the length: one clean-up of 16,000 spaces takes 4.2 s.
- Cause: title_text.py `_BREAK_TAG_RE` (`<\s*/?\s*`). Collapsing whitespace first, or `<\s*(?:/\s*)?`, should remove it (fix not tested). Demonstrated: scripts/redos.py, slow2.py.

**10. Smaller points.**
- (a) A mark in front without a colon, dash or bracket, or at the end without brackets, agrees but gives no warning: "RETRACTED ARTICLE T", "T - RETRACTED". Breaks the second half of C-R2. scripts/s6.py.
- (b) `authors: [""]` with the title "Hernia repair" alone: requires_review false; without the empty author it is true. Breaks ruling f. server.py `_review_reasons`. scripts/s6.py.
- (c) A number in only one title agrees when the rest is a shortened form: DOI of "Colorectal cancer statistics, 2021" with the title "Colorectal cancer statistics" gives verified, high, no review; "Surgical anatomy of the pelvic floor" and "...: part 2" agree. An existing test treats this as intended; the words of C-R1 do not say so. Needs a decision. scripts/s1.py, titles2.py.
- (d) Observation: every DOI starting 10.1101/ counts as a preprint, including journals of Cold Spring Harbor Laboratory Press (10.1101/gr..., gad...). Such a record is merged with a same-titled record under another DOI, without a warning. input_check.py `_PREPRINT_DOIS`. scripts/s2.py.
- (e) Observation: a lone surrogate character in the DOI makes verify raise and gives "verification_failed" in bulk; the other citations are unaffected. scripts/bad.py. Whether such text can arrive through the MCP tools: not demonstrated.
- (f) Observation: a second identifier is called "not found" although one database that can look it up failed. Supplied DOI (Crossref and Semantic Scholar down) and PMID 99999999: status identifier_not_found for the PMID, because only PubMed was asked. Ruling e asks for every such database; R4 leaves Semantic Scholar out. `databases_failed` does name both. scripts/fuzz.py (1 case in 6000).
- Known limit, not counted: one different letter still agrees ("Hepatitis B"/"Hepatitis C", "Vitamin D"/"Vitamin E", "stage IIA"/"stage IIB").

#### B. What held

- 6000 random verify calls over five similar works, random identifiers and failing databases (fuzz.py): no failure reported as a clean miss, no miss cached after a failure, no 14-day entry after a failure, no unknown identifier without review. The merges it found are finding 2, or records with the same title and nothing to tell them apart.
- 4000 random resolve calls (fuzzr.py): no identifiers of two works mixed, no "not found" with a failed database, no "not checked" result cached.
- 42 malformed inputs in one bulk call (wrong types, huge year, blank or very long DOI): every citation got a result and the counts added up.
- Notation that agrees as it should: α/alpha/&alpha;, TGF-β1, NF-κB, γδ, Aβ42, 17β, CO2 in five forms, Ca2+, m², 10⁵ and 10(5), PM2.5, 18F, tags and JATS tags, double-escaped entities, "p < 0.05", "a<b and c>d", 1,000/1000, II/2, HIV-1/HIV-I.
- Pairs that go to review as they should: interferon-α/β, µ/δ/κ-opioid, ERα/β, ω-3/6, CD4/CD8, B6/B12, factor VIII/IX, phase II/III, part I/II, 2020/2021.
- Non-Latin titles (Japanese, Russian, Greek): equal ones agree, different ones do not. Very short titles do not agree with longer ones.
- 90 of 137 notice forms tried go to review (the other 47 agree; the usual ones are in finding 7). Marks with a colon or brackets agree and give the warning.
- The other regular expressions, on 23 hostile patterns of about 16,000 characters: under 0.05 s each.

#### C. The 68 changes

Each was applied to a copy of `tree/` and run against my test file, and compared with `tree/` over 2500 random verify and resolve calls (scripts/runmut.py, diffz.py). "Equivalent" rests on reading the callers; the comparison showed no difference for any of them. Totals: 19 consequential, 11 other fields only, 37 equivalent, 1 gone.

Tests are in `test_v110_n_uncaught.py`; copy it to `tests/` to run it.

| id | verdict | reason | test |
|---|---|---|---|
| title_rule.py#15 | consequential | only for a title escaped three times: main title equal, words not consecutive | test_main_title_counts_even_when_the_words_are_not_consecutive |
| title_rule.py#32 | consequential | on a tie the last record's title wins; canonical changes | test_equally_good_record_titles_keep_the_first_databases_record |
| title_rule.py#41 | equivalent | the record title passed in was already usable | |
| input_check.py#2 | consequential | an empty key ("v1") matches records without an arXiv ID | test_an_arxiv_id_without_a_number_matches_no_record |
| input_check.py#19 | equivalent | the set of held DOIs never contains "" | |
| input_check.py#33 | equivalent | equal sets are caught by the other comparison | |
| input_check.py#34 | equivalent | the same | |
| input_check.py#66 | affects only other fields | input_check.differences.journal | |
| input_check.py#69 | equivalent | `_abbreviates("", x)` is already true | |
| input_check.py#70 | equivalent | the same | |
| input_check.py#71 | equivalent | the same | |
| input_check.py#73 | equivalent | the same | |
| input_check.py#76 | affects only other fields | input_check.differences.journal | |
| input_check.py#81 | equivalent | every client gives a list of authors | |
| input_check.py#87 | equivalent | without other authors nothing is absent | |
| databases/_reply.py#1 | affects only other fields | text of the warning; the database still fails | |
| databases/_reply.py#5 | affects only other fields | text of the warning; the database still fails | |
| databases/_reply.py#9 | consequential | `{"results": {}}` becomes a clean empty answer | test_a_result_list_that_is_an_empty_object_is_a_failure |
| databases/_reply.py#11 | consequential | one junk item loses the database's good record | test_junk_in_a_result_list_does_not_hide_the_record |
| server.py#2 | equivalent | the list is never None | |
| server.py#5 | equivalent | the list is never None | |
| server.py#8 | equivalent | arXiv is asked only when an arXiv ID was supplied | |
| server.py#19 | consequential | the journal is no longer sent to three databases | test_the_journal_narrows_the_title_search |
| server.py#20 | equivalent | arXiv never reaches the title search | |
| server.py#85 | equivalent | `normalize_title(None)` is "" | |
| server.py#89 | equivalent | the same | |
| server.py#92 | consequential | a record at exactly 0.90 is left out of canonical | test_records_at_the_same_work_floor_are_merged |
| server.py#100 | consequential | record title "RETRACTED: ???": the best record is dropped, canonical is empty | test_the_best_record_is_kept_when_only_a_mark_is_left_of_its_title |
| server.py#106 | equivalent | every kept score has the key | |
| server.py#109 | affects only other fields | warnings (the "capped" message) | |
| server.py#112 | equivalent | the key is always present | |
| server.py#120 | equivalent | the only caller passes force_refresh | |
| server.py#133 | equivalent | a cached result always has a warnings list | |
| server.py#139 | equivalent | the client always has `enabled` | |
| server.py#146 | consequential | only when called without an arXiv client, which the tools never do: counted as a failure, no search without the year | test_no_arxiv_client_is_not_a_failed_database |
| server.py#190 | consequential | one more PubMed request; its record joins canonical | test_a_pmid_already_on_a_record_costs_pubmed_no_second_request |
| server.py#207 | consequential | other years fill the result list after an unknown DOI | test_the_search_after_an_unknown_doi_uses_the_year |
| server.py#299 | equivalent | no arXiv DOI ends in a bare PMID | |
| server.py#305 | consequential | PubMed's record is compared instead of Semantic Scholar's | test_the_second_identifier_is_compared_with_the_record_already_received |
| server.py#320 | equivalent | any() over an empty list is false | |
| server.py#339 | consequential | verify raises for a similar title without a year | test_a_similar_title_without_a_year_is_reported |
| server.py#340 | affects only other fields | input_check.title_search.databases; seen only without an arXiv client | |
| server.py#341 | consequential | as #339 | test_a_similar_title_without_a_year_is_reported |
| server.py#368 | affects only other fields | input_check.status (year_conflict instead of review) | |
| server.py#379 | consequential | only for a direct call with something other than a list | test_bulk_takes_a_list_only |
| server.py#398 | affects only other fields | resolveIdentifier `resolved` | |
| server.py#399 | affects only other fields | resolveIdentifier `resolved` | |
| server.py#400 | equivalent | only one database gives each of these two IDs | |
| server.py#408 | equivalent | the only caller passes force_refresh | |
| server.py#427 | equivalent | a cached result always has a warnings list | |
| server.py#446 | equivalent | a missing ID becomes "none", which equals no real identifier | |
| server.py#491 | affects only other fields | resolveIdentifier databases_queried when OpenAlex is disabled; raises if there is no client at all | |
| server.py#513 | affects only other fields | resolveIdentifier databases_queried | |
| server.py#542 | equivalent | only arXiv sets the flag, and then nothing was found and nothing is cached | |
| server.py#568 | equivalent | without an error the list is never None | |
| scoring.py#1 | equivalent | no caller passes None | |
| scoring.py#4 | equivalent | "None" and "True" do not match the PMID pattern | |
| scoring.py#5 | equivalent | the same | |
| scoring.py#6 | equivalent | the same | |
| scoring.py#7 | equivalent | the same | |
| scoring.py#9 | equivalent | every caller checks for None first | |
| scoring.py#12 | consequential | unusable PMIDs share a cached miss; canonical.pmid is the other caller's | test_unusable_pmids_do_not_share_a_cached_miss (abc, xyz) |
| scoring.py#13 | consequential | PMID "0" shares a cached miss with no PMID | test_unusable_pmids_do_not_share_a_cached_miss (None, 0) |
| scoring.py#16 | gone | replaced by `_telling_words`; `work_title` handles None | |
| scoring.py#21 | equivalent | equality is caught by the other comparison | |
| scoring.py#22 | equivalent | the same | |
| cache.py#3 | consequential | no authors and `[""]` share a key; requires_review differs (see 10b) | test_blank_and_absent_authors_do_not_share_a_cached_result |
| cache.py#5 | consequential | only for text with a lone surrogate: accepted instead of an error | test_text_that_is_not_unicode_stays_with_its_citation |

**Three tests pin behaviour that should or may change; do not read them as approval.**
- server.py#305 pins the conflict of finding 4. When finding 4 is fixed the test must change; the mutated code gives the better answer there.
- cache.py#5 pins an error for a citation that could be accepted.
- cache.py#3 depends on finding 10b; once that is fixed the two inputs give the same answer and only the `[""]` key differs.

#### Scripts

In `scripts/`, run as `PYTHONPATH= ./run.sh $PWD/tree $PWD/scripts/<name>.py` from `indep/` (`fuzz.py` takes a seed and a count). `mutants.py` lists the 68 changes as applied; `python3 scripts/runmut.py tests` runs my tests against each.

### Second (on `4434597`)

### Recheck of the fixes (tree2), second independent reviewer

**There are open findings that break the principle or a ruling.** All demonstrations of findings 1-10 now give the right answer, but the fixes brought three new faults of consequence: 11 (Roman IV, V and X are no longer read as numbers after most words), 12 (a record without a title raises an exception) and 13 (correct citations reported as a conflict). Finding 14 is an older merge that the fix for finding 2 did not reach. I would not release before 11, 12 and 13 are fixed.

"tree" is the first candidate, "v1.0.5" the released version. Everything below was run on tree2 unless marked otherwise.

#### 1. Findings 1-10

| Finding | Result | Remark |
|---|---|---|
| 1 numbers in titles | partly fixed | All my demonstrated pairs are right (XI/XII, IIIA/IIA, second/third-line, twenty/thirty, 4.5/5.4). The new Roman-numeral rule loses pairs the first candidate got right: finding 11. |
| 2 two works merged | partly fixed | All three demonstrations fixed. One other route still merges: finding 14. |
| 3 title and second identifier name another work | fixed | Now a conflict, canonical from the matching record. The new rule also hits correct citations: finding 13. |
| 4 PMID given by S2 or OpenAlex | fixed | One related case is an open question, see 16. |
| 5 normal titles read as notices, and "1 000" | fixed | |
| 6 cache key shared by different titles | fixed | |
| 7 notices not recognised | fixed | 5 of 137 rare forms still agree with the original: "Replication and Correction of:", "Retracted and Republished:", "Republished:", "Protocol for:", "Abstract P123:". |
| 8 Greek letters | fixed | At a cost to correct titles: finding 15. |
| 9 slow titles | fixed | 500 to 3,000 spaces: whole bulk call at most 0.12 s, longest stall 0.04 s. |
| 10 a, b, d, f | fixed | a: "T: Retracted", "Withdrawn as duplicate: T" and "This article has been retracted: T" still agree without the warning (minor). f: checked only by the build's own test, which passes. |
| 10 c, e | not faults, as decided | |

#### 2. New findings

##### 11. IV, V and X are not read as numbers after most words
**Breaks the principle and C-R1. New in tree2: the first candidate got these right.**

- **Smallest input:** title "Apolipoprotein A-IV and plasma triglycerides in healthy men", no identifier; the databases hold only "Apolipoprotein A-V and plasma triglycerides in healthy men".
- **Happens:** `verified: true`, high, no review. The same when the DOI of the A-V paper is supplied with the A-IV title: `agrees`, no review.
- **Should happen:** false/low without an identifier; `review` with the DOI.
- **Also wrong, without an identifier, each true with no review:**
  - Bethesda category IV / V
  - Schatzker IV / V
  - synaptotagmin IV / X
  - DSM-IV / DSM-V
  - "Factors V and VIII" / "Factors X and VIII"
  - "stages III and IV" / "stages III and V"
  - "stage III" / "stage III/IV"
  - "... practice IV" / "... practice V"
- **Cause:** `title_numbers` counts "iv", "v" and "x" only directly after a word in `_COUNTED`. Plurals, "category", names such as "A-" and a preceding numeral are not in it.
- **Direction for a fix:** the exception was needed for "v" as versus and "x" as times. When both titles have the same words except one such token on each side, and the tokens differ, treat them as numbers.
- **Demonstrated:** through World, `scripts/r2.py`, `scripts/r3.py` part C. The first candidate gives false/low, or `review` with the DOI. v1.0.5 also gives true without an identifier.

##### 12. A record without a title raises an exception
**Breaks no ruling by name, but a correct citation gets no answer. New in tree2.**

- **Smallest input:** a correct DOI and PMID, no title. Crossref's record has no title; PubMed's record of the PMID has no DOI.
- **Happens:** `verifyCitation` raises `TypeError: 'NoneType' object is not subscriptable`. In a bulk call that item returns `verification_failed`; the other items are not affected.
- **Should happen:** `review`, as in the first candidate.
- **Also raises:** the reverse case (PubMed's record has no title), with or without a supplied title; and an untitled DOI record with an arXiv ID.
- **Cause:** in `_decide_by_identifier`, `best_title(...)[0]` is used although `best_title` returns None when nothing can be compared.
- **Demonstrated:** through World, single and bulk, `scripts/r2.py`, `scripts/r3.py` part D.

##### 13. A correct DOI, PMID and title are reported as a conflict
**Breaks ruling d and the purpose of `review`. New in tree2.**

- **Smallest input:** the paper's own DOI and PMID with PubMed's title, "Epoetin alfa in patients with advanced cancer and anaemia". Crossref writes "Epoetin alpha ...", and PubMed's record has no DOI.
- **Happens:** `verified: false`, `conflict`, "the supplied identifiers belong to different records".
- **Should happen:** `verified: true`. The first candidate gave `agrees` here.
- **Also a conflict:** NF-κB / NF-kB, "peptidase IV" / "peptidase-4", AlphaFold / Alphafold. The same for a Crossref title without its subtitle ("CONSORT 2010", "Gastric cancer") and for a Crossref title in the original language; those three gave true with `review` before.
- **It depends on whose title is cited:** with Crossref's wording the same seven citations give true with `review`.
- **Cause:** the fix for finding 3 turns `review` into `conflict` whenever the title agrees with the second record and only partly with the first. It does not ask whether the two records are different works.
- **Direction for a fix:** upgrade only on positive evidence of two works: one is a notice, the numbers differ on both sides, or the DOIs differ. Otherwise keep `review`.
- **Demonstrated:** through World, `scripts/r3.py` part B. It needs a PubMed record without a DOI and no other database record of the DOI with the agreeing title.

##### 14. A correction and its original are still merged through an identifier lookup
**Breaks the principle (canonical describes two works), though the answer asks for review. Also in the first candidate.**

- **Smallest input:** the DOI of a correction with the title of the original. Crossref returns the correction; Semantic Scholar answers the same DOI with the original's record, under the original's DOI.
- **Happens:** true, high, `review`; canonical has the correction's title and DOI with the original's arXiv ID; sources Crossref and Semantic Scholar.
- **Second form:** a DOI that only Semantic Scholar answers, with the original, plus the PMID of the correction. Canonical has the original's DOI and the correction's PMID and title.
- **Should happen:** the second record is left out with the usual `excluded_...` warning.
- **Cause:** `added` in `_decide_by_identifier` takes looked-up records that match the supplied title. It is not checked against the records already kept, and the title need not match those.
- **Demonstrated:** through World, `scripts/r3.py` A1 and A2; the random comparison also produced it (merged works 1 and 3).

##### 15. Correct titles refused because of how a number or Greek letter is written
**Breaks C-R4 where the two forms are the same letter (α/alfa, Aβ42/Abeta42, β/ß); otherwise a loss of correct matches. Mostly new in tree2.**

- **Smallest input:** title "Interferon alfa-2b for resected high-risk melanoma in adults", no identifier; the databases have "Interferon α-2b ...".
- **Happens:** `verified: false`, low. The first candidate and v1.0.5 gave true.
- **Should happen:** `verified: true`.
- **New refusals of the same kind:**
  - alfa / alpha (peginterferon, epoetin)
  - NF-κB / NF-kB and TNF-α / TNF-a
  - Aβ42 / Abeta42 and Interleukin-1β / 1ß
  - AlphaFold / Alphafold or ALPHAFOLD, GammaKnife / Gammaknife, PKCeta / PKCETA
  - "IV" / "4" after an uncounted word (category, peptidase); "Stages III-IV" / "Stages 3-4"
  - "4,5 cm" / "4.5 cm" (similarity 1.0)
  - "30-second" / "30-s"; "Tai Chi" / "Tai ji"
  - "phase 2 100 patients" and "COVID 19 200 patients", where the two numbers are joined into one
- **Already refused in the first candidate, but not in v1.0.5:** "P < .05" / "P < 0.05", "1 000 000" / "1,000,000", "Version 2.0" / "Version 2", "Response to" / "Responses to".
- **Most worth fixing:** alfa/alpha, the capitalisation cases, NF-κB and the decimal comma.
- **Demonstrated:** through World, `scripts/r2.py`; the two joined-number pairs by calling `title_verdict` (`scripts/r4.py`).

##### 16. Smaller points

- **"Comment on: T" agrees with "Discussion of: T" and "Editorial: T"** (true, medium, no review). These can be different works by different authors. New in tree2, because all three are now one kind of notice and that kind is ignored. Demonstrated through World, `scripts/r2.py`.
- **For the owner:** correct DOI, PMID and title, OpenAlex's record gives another PMID, and PubMed is down. The result is `conflict`, with PubMed in `databases_failed`. This follows the letter of C-R3, but the database that decides was not heard; `identifier_not_checked` would be the consistent answer. The same in the first candidate. Demonstrated through World, `scripts/r4.py`.

#### 3. What held

- **Random verify comparison:** 2 seeds, 6,000 calls each. I read one example of each kind of flagged result, not every one. The merges were the same paper under two DOIs (open question with the owner) or finding 14. The only results without review where a supplied identifier was another record were also that same paper under two DOIs.
- **Random resolve comparison:** 4,000 calls, nothing flagged.
- **Malformed input:** 42 malformed items in one bulk call. None stopped or stalled the others; the only exception was the lone surrogate (10e).
- **Time:** 56 hostile title patterns, most of about 16,000 characters, through the text, number, notice, cache-key and verdict functions. None was slow (32 patterns timed against 0.3 s, 24 against 0.05 s).
- **Suite on tree2 with my 20 earlier tests added:** 1,192 passed, 4 skipped, 1 failed. The failure is my test for server.py#305, which you dropped on purpose.
- **Not repeated:** the mutant run on tree2.

I changed nothing in tree or tree2. The scripts are in `~/scratch/cm112c/indep/scripts/`.

### Third (on `f5b3c20`)

### Second recheck of the fixes (tree3), second independent reviewer

**Yes, open findings break the principle or a ruling: 17, 18 and 19.** 17 is the most serious: "atropine 0.01%" and "atropine 0.1%" are now one title, verified with no review. 18 answers your question on finding 13: the narrower conflict rule does let a different work through as verified, always with `requires_review`, never without. Findings 11 to 15 give the right answer for my demonstrations.

#### 1. Findings 1-16 on tree3

| Finding | Result | Remark |
|---|---|---|
| 1 numbers in titles | partly | My demonstrated pairs are right; decimals and "first and second" are not: 17, 19. |
| 2 two works merged | fixed | |
| 3 title and second identifier name another work | partly | My demonstrations (a notice beside its original) are still a conflict. Two ordinary papers with similar titles are verified again: 18. |
| 4 PMID from S2 or OpenAlex | fixed | |
| 5, 6 normal titles read as notices; cache key | fixed | |
| 7 notices | fixed | The 5 rare forms listed last time still agree. |
| 8 Greek letters | fixed | See 20 for small residues. |
| 9 slow titles | fixed | |
| 10 a, b, d, f | fixed | a: "T: Retracted" and "This article has been retracted: T" now give the warning. "Withdrawn as duplicate: T" still does not (minor). f: checked only by the build's own test. |
| 11 IV, V, X | fixed | All pairs right, with and without a DOI. A numeral missing from one title is a separate case: 19. |
| 12 record without a title | fixed | All five forms, single and bulk. "[Not Available]" also gives `review`. |
| 13 correct citation called a conflict | fixed | Only the original-language title is still a conflict (decided). The price is 18. |
| 14 correction merged with its original | fixed | |
| 15 correct titles refused | fixed | All listed pairs agree. |
| 16 comment, discussion, editorial | fixed | The PubMed-down case is unchanged, as decided. |

#### 2. New findings

##### 17. Decimals that differ only in zeros after the point are read as the same number
**Breaks the principle or a ruling on realistic citations: YES (principle, C-R1).** Right in tree2, wrong in tree3; the first candidate also had it.

- **Smallest input:** title "Atropine 0.01% eye drops for myopia control in children", no identifier; the databases have only "Atropine 0.1% eye drops for myopia control in children".
- **Happens:** `verified: true`, high, no review. With the DOI of the 0.1% paper: `agrees`, no review.
- **Should happen:** false/low without an identifier; `review` with the DOI.
- **Also:** 0.05% / 0.5%, P < 0.05 / P < 0.005, 1.05 mg / 1.5 mg.
- **Cause:** `_split_decimals` strips leading zeros from the part after the point, so 0.01 and 0.1 both become ["1"].
- **Direction for a fix:** strip zeros only from the whole part, and keep the digits after the point as written ("01" and "1").
- **Demonstrated:** through World (`scripts/u1.py`) and by calling `_compare_numbers` (`scripts/u2.py`).

##### 18. Title and PMID (or arXiv ID) of one paper with the DOI of another: verified true
**Breaks the principle on realistic citations: YES.** The answer does carry `requires_review`. Conflict in tree2; the first candidate also had it.

- **Smallest input:** title "Laparoscopic surgery for rectal cancer" with that paper's PMID, and the DOI of "Laparoscopic surgery for colon cancer". PubMed's record has no DOI.
- **Happens:** `verified: true`, high, `review`; canonical is the colon paper. The supplied title and PMID both point to the other work.
- **Should happen:** `conflict`, canonical from the rectal paper, as in tree2.
- **Also:** pembrolizumab / tislelizumab, women / men, appendicitis / diverticulitis, smoking / obesity, laparoscopic / robotic, aspirin / statins, apolipoprotein A-IV / A-I.
- **When:** the second record has no DOI. That holds for the PubMed records of some papers and is common for arXiv records; I ran both. With a different DOI on the second record it is still a conflict, by reading `same_work` (not demonstrated here).
- **Cause:** `clearly_two_works` needs two words on each side that the other title lacks, and calls a number only when both sides have one. These pairs differ in one word on each side, or only one numeral is certain (A-I / A-IV).
- **Direction for a fix:** one word on each side is enough when the two words are not spellings of each other, and `one_more_number` should count too. The cases of finding 13 either agree by `same_but_for_notation` or have unmatched words on one side only, so they should stay as they are (reasoned, not run).
- **Demonstrated:** through World, `scripts/u1.py`.

##### 19. A number present in only one title is missed in two cases
**Breaks a ruling on realistic citations: YES (C-R1).** Neither title is a shortened form of the other, so 10c does not cover these.

- **"First and second".** Smallest input: "First- and second-trimester screening for Down syndrome in twins" against "First-trimester screening for Down syndrome in twins".
  - True, medium, no review. The same for first- and second-line chemotherapy, and first and second generation antipsychotics.
  - Right in tree2; the first candidate also had it.
  - Cause: "second" after a number is skipped as a unit of time, and "and", "or", "to" do not reset that. Skip it only directly after the number.
- **IV, V or X in only one title.** Smallest input: "Glycogen storage disease V in children of the Netherlands" against the same title without "V".
  - True, high, no review. The same for "Dipeptidyl peptidase IV activity ..." and "Dipeptidyl peptidase activity ...".
  - Also in tree2; the first candidate got it right.
  - Cause: an unsure numeral counts only when the other title has a number to set against it. When the rest of the title is the same and nothing stands in its place, it is a numeral, not "versus" or "times".
- **Should happen:** false/low, or `review` with an identifier.
- **Demonstrated:** through World, `scripts/u1.py`.

##### 20. `same_but_for_notation` and the Greek check: small residues
**Breaks the principle or a ruling on realistic citations: NO (constructed titles).** Right in tree2 except the Rho case; the first candidate had all three.

- "Haemoglobin α2 chain variants in thalassaemia" and "Haemoglobin A2 chain variants in thalassaemia" agree. This is the only pair I found where `same_but_for_notation` joins two different subjects.
- "Protein kinase C eta in metastatic ..." agrees with the title without "eta", because "eta" is looked for inside the joined text and "metastatic" contains it. The same for "rho" in "cirrhosis".
- Demonstrated through World, `scripts/u1.py`.

#### 3. What held

- **Verify comparison:** seeds 1 and 3, 6,000 calls each. No merge of a correction with its original any more; the only merges left are the same paper under two DOIs. Six results had no review although an identifier was another record; the two I read are that same pair.
- **Resolve comparison:** 4,000 calls, nothing flagged.
- **Time:** all 56 patterns under their limits (0.05 or 0.3 s); 3,000 spaces 0.03 s for the whole bulk call.
- **Malformed input:** 42 items in one bulk call, only the lone surrogate raised (10e).
- **Random titles:** 60,000 pairs built from numbers, numerals, Greek names and marks. No exception, and the verdict was the same in both directions.
- **Suite with my 20 tests added:** 1,242 passed, 4 skipped, 1 failed (the server.py#305 test you dropped).
- **Not run:** the mutants on tree3.

I changed nothing in tree3.

### Fourth (on `389c0ac`)

### Third recheck of the fixes (tree4), second independent reviewer

**Yes, one open finding breaks the principle on realistic citations: 21.** "Fluorouracil 0.5% cream" and "Fluorouracil 5% cream" are one title, verified with no review. A one-line change fixed it in my copy. **Finding 22 breaks ruling d** for a small group of correct citations with short titles; it never verifies a wrong work.

#### 1. Findings 1-20: what is not right

- **17, partly fixed.** Zeros after the point now count (0.01 / 0.1, 0.05 / 0.5, 1.05 / 1.5). A decimal below 1 beside the same digits without the point does not: finding 21.
- **13, partly back** for short titles in two spellings: finding 22.
- **18 and 19 are fixed.** 20 is fixed for "Protein kinase C eta"; the other two pairs are unchanged, as you decided.
- Everything else gives the same results as on tree3. The minor leftovers of 7 and 10a are also unchanged.

#### 2. New findings

##### 21. A decimal below 1 equals the whole number with the same digits
**Breaks the principle or a ruling on realistic citations: YES (principle, C-R1).** Also in tree3, where I missed it. Right in tree2 and in the first candidate.

- **Smallest input:** title "Fluorouracil 0.5% cream for actinic keratosis in older adults", no identifier; the databases have only "Fluorouracil 5% cream for actinic keratosis in older adults".
- **Happens:** `verified: true`, high, no review. With the DOI of the 5% paper: `agrees`, no review.
- **Should happen:** false/low without an identifier; `review` with the DOI.
- **Also:** lidocaine 0.5% / 5%, bupivacaine 0.25% / 25%. "Atropine 0.5% for myopia" with that paper's PMID and the DOI of the 5% paper is also `agrees`, no review.
- **Cause:** 0.5 is stored as ".5", and `_split_decimals` drops the empty whole part, which leaves ["5"].
- **Fix I tried in a copy:** `return [part or "0" for n in numbers for part in n.split(".")]`.
  - All these pairs then give false/low without an identifier and `review` with the DOI. The atropine case with a DOI and a PMID becomes true with `review`, not a conflict.
  - "P < .05" / "P < 0.05" and "0,5" / "0.5" still agree. `u1.py` and `r2.py` give the same results, and the suite passes (1,253 passed, 4 skipped).
- **Demonstrated:** through World, `scripts/x1.py`.

##### 22. One word written in two ways makes a correct short citation a conflict
**Breaks a ruling on realistic citations: YES (ruling d), but uncommon.** New in tree4; tree3 gave true with `review`.

- **Smallest input:** the paper's own DOI and PMID with PubMed's title, "10-year results of hernia repair". Crossref writes "Ten-year results of hernia repair", and PubMed's record has no DOI.
- **Happens:** `verified: false`, `conflict`.
- **Should happen:** `verified: true` with `review`, as in tree3.
- **Also new conflicts:**
  - "Stage III colon cancer" / "Stage 3 colon cancer"
  - "in children" / "in childhood"; "the US" / "the United States"; "MRI" / "Magnetic resonance imaging"
  - a missing subtitle together with programme / program, Healthcare / Health care, Preoperative / Pre-operative, "Type 2" / "Type II", or "Ten years" / "10 years"
- **When:** the title is short enough for one word to bring it under 0.90, PubMed has no DOI, and no other database's record of the DOI agrees with the cited title. In longer titles these pairs agree.
- **Cause:** `_different_words` compares words as written. It does not know that "ten" is 10 or "III" is 3, and a compound word with a missing subtitle leaves words on both sides.
- **Direction for a fix (not run):** leave number words, numerals and digits out of `_different_words`, because `title_numbers_differ` already judges them. Drop a word that equals two neighbouring words of the other title joined. Abbreviations and children/childhood would stay; I would accept those.
- **Unavoidable cost of 18:** a preprint whose title changed by one word on publication, cited with its arXiv title and both identifiers, cannot be told from two different papers and should also give a conflict (not demonstrated).
- **Demonstrated:** through World, `scripts/x1.py`.

##### 23. Smaller points
**Break the principle or a ruling on realistic citations: NO.**

- **New lost matches,** false/low without an identifier, true in tree3:
  - "Thirty-second chair stand test" / "30-second chair stand test" (read as 32), and "Sixty-second" / "60-second"
  - "Intravenous (IV) iron ..." / "Intravenous iron ..."
- **One pair that should not agree does:** "Outcomes of COVID-19 second wave admissions ..." and "... COVID-19 wave admissions ...", because "second" follows a number directly. First wave against second wave is right. Also in tree3 and the first candidate.
- **Time:** comparing two very long titles is slow, 1.6 s at 4,000 characters each and 16.5 s at 8,000. The same in tree3 and the first candidate, so it is not from this diff. It needs a database record with a title that long; a supplied title of 21,000 characters against a normal record takes 0.14 s.
- **Demonstrated:** `scripts/x1.py`, `scripts/x2.py`, `scripts/x3.py`.

#### 3. What held

- **Verify comparison:** seeds 1 and 4, 6,000 calls each. The only merges are the same paper under two DOIs. Five results had no review although an identifier was another record; the two I read are that same pair.
- **Timing patterns:** 55 of 56 under their limits. One, 16,000 characters of separate Greek pairs, took 0.36 s against a limit of 0.3 s. 3,000 spaces: 0.03 s for the whole bulk call.
- **Random titles:** 60,000 pairs, no exception, same verdict in both directions.
- **Malformed input:** 42 items in one bulk call, only the lone surrogate raised (10e).
- **Suite with my 20 tests added:** 1,272 passed, 4 skipped, 1 failed (the server.py#305 test you dropped).
- **Not run:** `fuzzr.py` (not asked this time) and the mutants on tree4.

I changed nothing in tree4.

### Fifth (on `388330f`)

### Fourth recheck of the fixes (tree5), second independent reviewer

**Yes, two open findings break the principle or a ruling on realistic citations: 24 and 25.** Both are new in tree5 and have one cause: `is_number` is true for any word that contains a digit, such as "HER2", "p53" or "alphavbeta3". A one-line change fixed both in my copy, and the suite still passes. 24 always carries `requires_review`.

#### 1. Findings 1-23: what is not right

- **18, partly back** when the words that differ contain a digit: finding 24.
- **21 is fixed.** All decimal pairs are right, also with the DOI of one paper and the PMID of the other.
- **22 is fixed**, except the pairs you left on purpose (abbreviations, children/childhood, US/United States).
- **23:** "COVID-19 second wave" against "COVID-19 wave" is fixed. The rest is unchanged on purpose.
- **Greek letters (8, 15):** one form that agreed on tree4 no longer does: finding 25.
- Everything else gives the same results as on tree4. My demonstration of 13 with a label before the title ("Original article: ...") is still a conflict; that is a different title by Rule P.

#### 2. New findings

##### 24. Title and PMID of one paper with the DOI of another: verified true when the words that differ contain a digit
**Breaks the principle on realistic citations: YES** (with `requires_review`). A conflict in tree4.

- **Smallest input:** title "EGFR in gastric cancer" with that paper's PMID, and the DOI of "HER2 in gastric cancer". PubMed's record has no DOI.
- **Happens:** `verified: true`, `review`; canonical is the HER2 paper.
- **Should happen:** `conflict`, as in tree4. The same with an arXiv ID in place of the PMID.
- **Also:** SGLT2 / COX2 inhibitors, SGLT2 / ACE inhibitors, p53 / KRAS, BRCA1 / obesity, CD8 / regulatory T cells, PDL1 / KRAS, VEGF / VEGFR2, T1 / fat mapping, ResNet50 / UNet, YOLOv8 / UNet, GPT4 / simulation.
- **Cause:** `_different_words` leaves out every word for which `is_number` is true, and "HER2" counts as a number.
- **Fix I tried in a copy:** in `is_number`, `return bool(_read_numbers(word)) and (word.isalpha() or word.isdigit())`.
  - All the pairs above become a conflict, and finding 25 is fixed too.
  - `x1.py` and `r2.py` give the same results as on tree5. The suite passes (1,272 passed, 4 skipped).
  - One cost: "IL6 in sepsis" / "Interleukin-6 in sepsis" becomes a conflict again, as in tree4. That is an abbreviation, which you accept.
- **Not fixed by that line:** "First results of hernia repair" / "Late results of hernia repair", because "first" is itself a number word and the other title has none. Leaving a number out only when the other title has the same value should cover it (not run).
- **Demonstrated:** through World, `scripts/x4.py`.

##### 25. "alphavbeta3" no longer agrees with "αvβ3"
**Breaks a ruling on realistic citations: YES (C-R4).** Agreed in tree4.

- **Smallest input:** title "αvβ3 integrin in bone metastasis of breast cancer", no identifier; the databases have "alphavbeta3 integrin ...".
- **Happens:** `verified: false`, low. The same for "alphaVbeta3" and αvβ6 / alphavbeta6.
- **Should happen:** `verified: true`.
- **Cause:** "alphavbeta3" counts as a number, so the "v" of the other title is taken to be a numeral that stands alone.
- **Fix:** the same line as for 24; tried, and all these pairs agree again.
- **Demonstrated:** through World, `scripts/x4.py`.

##### 26. Smaller points
**Break the principle or a ruling on realistic citations: NO.** All need a correct citation whose two databases word a short title differently, or a rare notation. None verifies a wrong work.

- **New conflicts, true in tree4:**
  - "COVID-19 second wave" / "The second wave of COVID-19 in Italy": the same numbers in another order
  - "Aneurysms of 4,5 cm" / "Aneurysms of 4.5 cm: 10-year results": a decimal comma together with an extra number
- **Lost matches, not new in tree5:**
  - "6 x 6 matrix" / "6×6 matrix"
  - "αIIbβ3" / "alphaIIbbeta3"
- **Demonstrated:** through World, `scripts/x4.py`.

#### 3. What held

- **Verify comparison:** seeds 1 and 5, 6,000 calls each. The only merges are the same paper under two DOIs. Four results had no review although an identifier was another record; the one I read is that same pair.
- **Resolve comparison:** 4,000 calls, nothing flagged.
- **Timing patterns:** 55 of 56 under their limits. The same one as last time takes 0.36 s (16,000 characters of Greek pairs, limit 0.3 s). 3,000 spaces: 0.02 s for the whole bulk call.
- **Random titles:** 60,000 pairs, no exception, same verdict in both directions.
- **Malformed input:** 42 items in one bulk call, only the lone surrogate raised (10e).
- **Suite with my 20 tests added:** 1,291 passed, 4 skipped, 1 failed (the server.py#305 test you dropped).
- **Not run:** the mutants on tree5.

I changed nothing in tree5.

### Sixth (on `5298f89`)

### Fifth recheck of the fixes (tree6), second independent reviewer

**One open finding breaks the principle on realistic citations: 27.** It is a small remainder of 18, limited to short titles where "IV" or "X" is the word that differs, and it always carries `requires_review`. A one-line change fixed it in my copy with the suite passing. I found no open finding that breaks a ruling, and nothing in this diff that refuses a citation of the kind C-R4 names.

#### 1. Findings 24 and 25

- **24 is fixed.** All pairs with a digit in the word (HER2 / EGFR, SGLT2 / COX2, p53 / KRAS and the rest) are a conflict, and so is "First results" / "Late results".
- **25 is fixed.** All αvβ3 and αvβ6 forms agree.
- `x1.py`, `u1.py`, `r2.py`, `r3.py`, `r4.py` and `s1.py` to `s7.py` give the same results as on tree5. What is left in `x4.py` is what you accepted, or pairs at 0.90 or more alike.

#### 2. New finding

##### 27. Title and PMID of one paper with the DOI of another: verified true when "IV" or "X" is the word that differs
**Breaks the principle on realistic citations: YES** (with `requires_review`). Also in tree5, where I missed it; a conflict in tree4.

- **Smallest input:** title "Oral iron for anaemia" with that paper's PMID, and the DOI of "IV iron for anaemia". PubMed's record has no DOI.
- **Happens:** `verified: true`, `review`; canonical is the IV iron paper.
- **Should happen:** `conflict`, as in tree4. The same with an arXiv ID in place of the PMID.
- **Also:** IV / oral contrast in abdominal CT, IV / epidural lidocaine for postoperative ileus, "Fragile X syndrome" / "Fragile skin syndrome".
- **Cause:** `is_known_number` leaves out an unsure numeral whatever the other title says. "iv" is dropped, only "oral" is left, and one side alone is not enough for a conflict.
- **Fix I tried in a copy:** leave an unsure numeral out only when the other title has its value, or when it is "iv" and the other title has "intravenous":
  `(all(value in title_numbers(title) for value, _ in _read_numbers(word)) or word == "iv" and "intravenous" in work_title(title).split())`
  - The pairs above become a conflict. "IV iron in men" / "Intravenous iron in men" stays as your test wants it.
  - `x1.py` and `x4.py` give the same results as on tree6, and the suite passes (1,281 passed, 4 skipped).
- **Not this finding:** the longer "IV iron for anaemia in pregnancy" / "Oral iron ..." is 0.91 alike and agrees with no review. That is the documented similarity limit (one altered word). "X chromosome loss" / "Y chromosome loss" is one different letter.
- **Demonstrated:** through World, `scripts/x5.py`.

##### Smaller point
**Breaks the principle or a ruling on realistic citations: NO (constructed).** "Two-stage hepatectomy in 2 centres" / "Single-stage hepatectomy in 2 centres" gives true with `review`: "two" is left out because the other title has a 2 elsewhere. Also in tree5; a conflict in tree4. Demonstrated through World, `scripts/x5.py`.

#### 3. What held

- **C-R4 forms:** 18 pairs, all agree in both directions with and without a DOI: α5β1, αvβ3, αMβ2, α4β7, β2, IL-1β, TGF-β1, Aβ42, PPARγ, NF-κB, interferon-γ, CO2, Ca2+, H2O2, type IV collagen, tags and entities.
- **Verify comparison:** seeds 1 and 6, 6,000 calls each. The only merges are the same paper under two DOIs. Five results had no review although an identifier was another record; the two I read are that same pair.
- **Random titles:** 60,000 pairs, no exception, same verdict in both directions.
- **Suite with my 20 tests added:** 1,300 passed, 4 skipped, 1 failed (the server.py#305 test you dropped).
- **Not run:** `fuzzr.py`, the timing patterns and the mutants on tree6.

I changed nothing in tree6.
