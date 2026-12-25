"""v1.1.0 (CM-112C): the findings of the second independent check. Controls also pass on
the tree before this brief: they guard against faults its first commits had."""

from __future__ import annotations

import time

import pytest

from citeidentity import input_check
from citeidentity.scoring import title_numbers
from citeidentity.title_rule import title_verdict
from citeidentity.title_text import clean_title_text, split_mark, split_notice
from tests._world import A, World, cache, cite, messages, offline  # noqa: F401
from tests.test_v110_o_uncaught import PerDatabase

T = A["title"]
TWIN = dict(A, doi="10.1000/zzz", pmid="33333333", oa="W333", s2="s2zzz", arxiv=None)
NO_DOI = dict(A, pubmed_no_doi=True)


def both_ways(a, b, expected):
    assert title_verdict(a, b) == expected and title_verdict(b, a) == expected, (a, b)


# --- 1: numbers ----------------------------------------------------------------------------------


@pytest.mark.parametrize("a,b", [
    ("Factor XI deficiency in patients undergoing major surgery", "Factor XII deficiency in patients undergoing major surgery"),
    ("Survival in stage IIIA lung cancer after surgery", "Survival in stage IIA lung cancer after surgery"),
    ("Twenty years of hernia repair in a single unit", "Thirty years of hernia repair in a single unit"),
    ("Second-line chemotherapy for advanced gastric cancer", "Third-line chemotherapy for advanced gastric cancer"),
    ("Aneurysms larger than 4.5 cm at first diagnosis", "Aneurysms larger than 5.4 cm at first diagnosis"),
    ("Radiotherapy in 5 versus 10 fractions for bone metastases", "Radiotherapy in 10 versus 5 fractions for bone metastases"),
    ("The sixth report of the national bowel audit", "The seventh report of the national bowel audit"),
    ("Collagen type V in the healing colon", "Collagen type X in the healing colon")])
def test_1_different_numbers_do_not_agree(a, b):
    both_ways(a, b, "review")


@pytest.mark.parametrize("title,numbers", [
    ("Part IV of XXXIX", ["4", "39"]), ("Twenty-five or 25", ["25", "25"]), ("Two hundred and 200", ["200", "200"]),
    ("One thousand cases", ["1000"]), ("A hundred cases", ["100"]), ("4·5 or 4.5", ["4.5", "4.5"]), ("0.05, 2.0 and 007", [".05", "2", "7"]),
    ("IV iron v oral iron via x ray", []), ("Stages III and IV", ["3", "4"]), ("A 30-second test", ["30"]), ("Grade V and factor X", ["5", "10"]), ("Fourteenth, 14th", ["14", "14"]),
    ("Twenty and forty", ["20", "40"]), ("A 2x2 trial, 2 × 2", ["2", "2", "2", "2"]), ("1,000 cases", ["1000"]), ("0 or zero", ["0", "0"])])
def test_1_numbers_read(title, numbers):
    assert title_numbers(title) == numbers


# --- 2 to 4: one work per result, and whose identifier it is ----------------------------------------


async def test_2_an_identifiers_title_matches_must_agree_with_each_other(cache):
    held = {"pubmed": [NO_DOI], "crossref": [A], "openalex": [dict(TWIN, pmid=None)]}
    r = await PerDatabase(held).verify(cite(A, pmid=A["pmid"]), cache)
    assert r["verified"] is True and r["databases_confirmed"] == ["crossref", "pubmed"]
    assert "excluded_openalex" in messages(r) and not [d for d in r["discrepancies"] if d["field"] == "doi"]


async def test_2_a_title_match_must_agree_with_every_record_kept(cache, monkeypatch):
    from tests import _world
    item = _world.s2_item
    monkeypatch.setattr(_world, "s2_item", lambda p: {**item(p), "externalIds": {"PubMed": p["pmid"]}})
    r = await PerDatabase({"crossref": [A], "openalex": [A], "semantic_scholar": [TWIN]}).verify(cite(A), cache)
    assert r["databases_confirmed"] == ["crossref", "openalex"] and r["canonical"]["pmid"] == A["pmid"]


@pytest.mark.parametrize("supplied,other", [("original", "correction"), ("correction", "original")])
async def test_2_a_correction_is_not_merged_with_its_original(cache, supplied, other):
    works = {"original": A, "correction": dict(TWIN, title="Correction to: " + T, arxiv="2109.00009")}
    first, second = works[supplied], works[other]
    held = {db: [dict(first, arxiv=None)] for db in ("crossref", "pubmed", "openalex", "semantic_scholar")}
    r = await PerDatabase({**held, "arxiv": [second]}).verify(cite(A, doi=first["doi"], arxiv_id=second["arxiv"]), cache)
    assert r["requires_review"] is True
    assert (r["canonical"]["doi"], r["canonical"]["arxiv_id"]) in ((first["doi"], None), (None, second["arxiv"]))
    assert r["verified"] is (supplied == "original")


@pytest.mark.parametrize("kind", ["pmid", "arxiv"])
async def test_3_title_and_second_identifier_outweigh_the_doi_of_a_similar_title(cache, kind):
    later = dict(TWIN, title="Laparoscopic versus open resection for rectal cancer: five-year survival of the trial cohort", pmid=None)
    held = {"crossref": [later], "openalex": [later], "pubmed": [NO_DOI] if kind == "pmid" else [], "arxiv": [A]}
    second = {"pmid": A["pmid"]} if kind == "pmid" else {"arxiv_id": A["arxiv"]}
    r = await PerDatabase(held).verify(cite(A, doi=later["doi"], **second), cache)
    assert (r["verified"], r["match_quality"], r["requires_review"]) == (False, "conflict", True)
    assert r["canonical"]["title"] == T


@pytest.mark.parametrize("openalex_pmid,review", [(None, False), ("77777777", True)])
async def test_4_a_merged_semantic_scholar_record_does_not_decide_the_pmid(cache, openalex_pmid, review):
    held = {"crossref": [A], "openalex": [dict(A, pmid=openalex_pmid)], "pubmed": [NO_DOI], "semantic_scholar": [A]}
    r = await PerDatabase(held, s2_doi="10.48550/arxiv.2101.00001").verify(cite(A, doi=A["doi"], pmid=A["pmid"]), cache)
    assert (r["verified"], r["requires_review"]) == (True, review) and r["canonical"]["pmid"] == A["pmid"]


async def test_4_with_pubmed_down_the_pmid_was_not_checked(cache):
    held = {"crossref": [A], "openalex": [dict(A, pmid=None)], "semantic_scholar": [A]}
    r = await PerDatabase(held, mode={"pubmed": "500"}, s2_doi="10.48550/arxiv.2101.00001").verify(
        cite(A, doi=A["doi"], pmid=A["pmid"]), cache)
    assert (r["verified"], r["requires_review"], r["input_check"]["status"]) == (True, True, "identifier_not_checked")


# --- 5 and 7: notices -------------------------------------------------------------------------------


@pytest.mark.parametrize("a,b", [
    ("Laparoscopic v open resection for rectal cancer", "Laparoscopic versus open resection for rectal cancer"),
    ("A 2x2 factorial trial of aspirin and statins", "A 2 × 2 factorial trial of aspirin and statins"),
    ("Radiation and thyroid cancer: a linear dose response", "Radiation and thyroid cancer: a linear dose-response"),
    ("Radiation and thyroid cancer: a linear dose response", "Radiation and thyroid cancer: a linear dose–response"),
    ("Cone-beam imaging with scatter correction", "Cone-beam imaging with scatter-correction"),
    ("The response to neoadjuvant therapy in rectal cancer", "Response to neoadjuvant therapy in rectal cancer"),
    ("Survival of 1 000 patients after gastrectomy", "Survival of 1000 patients after gastrectomy")])
async def test_5_control_ordinary_titles_are_accepted(cache, a, b):
    both_ways(a, b, "agree")
    r = await World([dict(A, title=b)], mode={"pubmed": "empty"}).verify(cite(A, title=a), cache)
    assert (r["verified"], r["requires_review"]) == (True, False)


FORMS = ['Response by Smith et al to Letter Regarding Article, "{}"', 'Letter by Smith Regarding Article, "{}"', "Discussion of {}", "Discussion on: {}",
         "Correspondence on '{}'", "Invited discussion on: {}", "A response to {}", "Rebuttal to: {}", "Notice of correction: {}", "Erratum in: {}",
         "Withdrawal notice to: {}", "{}: reply from the authors", "{}: a reply", "{} Reply", "{}: a commentary", "{} [Letter]", "{}: Retraction",
         "{} [Retraction]", "{}: Retraction notice", "RETRACTED: Correction to: {}", "RETRACTED: Comment on {}", "Notice of Retraction and Replacement. {}",
         'Decision letter for "{}"', 'Peer review of "{}"', "Faculty Opinions recommendation of {}.", "Supplementary material for {}", "Data from: {}"]


@pytest.mark.parametrize("form", FORMS)
def test_7_more_notices(form):
    both_ways(T, form.format(T), "review")
    both_ways(form.format(T), form.format(T).rstrip(".") + ".", "agree")


@pytest.mark.parametrize("a,b", [("Response to: response to induction therapy in adults", "Response to induction therapy in adults"),
                                 ("Correction to: Reply to: " + T, "Correction to: " + T)])
def test_7_a_notice_about_a_title_that_uses_the_same_words(a, b):
    both_ways(a, b, "review")


async def test_7_the_doi_of_a_reply_to_a_letter(cache):
    held = dict(A, title=f'Response by Smith et al to Letter Regarding Article, "{T}"')
    r = await World([held]).verify(cite(A, doi=A["doi"]), cache)
    assert (r["verified"], r["requires_review"], r["input_check"]["status"]) == (True, True, "review")
    assert (await World([held]).verify(cite(A), cache))["verified"] is False


# --- 6, 8, 9, 10 -----------------------------------------------------------------------------------------


@pytest.mark.parametrize("first,second", [("Colon healing: a slow response", "Colon healing a slow response"), ("Dose: response in adults", "Dose response in adults"),
                                          ("Aneurysms of 4.5 cm in adults", "Aneurysms of 4 5 cm in adults"), ("RETRACTED: " + T, "Retracted " + T)])
async def test_6_control_titles_read_differently_do_not_share_a_cached_result(cache, first, second):
    w = World([dict(A, title=second)])
    await w.verify(cite(A, title=first, doi=A["doi"]), cache)
    assert "cache" not in messages(await w.verify(cite(A, title=second, doi=A["doi"]), cache))


@pytest.mark.parametrize("a,b", [("αβδ subunits of the sodium channel in rats", "αβγ subunits of the sodium channel in rats"),
                                 ("PKC-θ signalling in cardiac myocytes of the rat", "PKCeta signalling in cardiac myocytes of the rat"),
                                 ("Role of interferon-α in chronic hepatitis treatment", "Role of interferon in chronic hepatitis treatment"),
                                 ("Binding of αα dimers in the rat colon", "Binding of αβ dimers in the rat colon")])
def test_8_greek_letters_in_runs_and_short_names(a, b):
    both_ways(a, b, "review")


@pytest.mark.parametrize("a,b", [("PKCη signalling in the rat heart", "PKCeta signalling in the rat heart"),
                                 ("αβγ subunits of the channel", "alpha beta gamma subunits of the channel"),
                                 ("Particles of 5 μm in the lung of adult rats", "Particles of 5 um in the lung of adult rats"),
                                 ("DeltaF508 and the lung", "ΔF508 and the lung")])
def test_8_control_the_same_letters_agree(a, b):
    both_ways(a, b, "agree")


@pytest.mark.parametrize("title", ["Trial of <" + " " * 20000 + "5 mm mesh", "Response by " + "a " * 10000, "(" * 20000 + "reply", "Letter by " + "x to " * 5000,
                                   "a:" * 10000 + "reply", "1 000 " * 4000, "<a b='" * 4000])
def test_9_no_title_takes_long(title):
    start = time.process_time()
    for f in (clean_title_text, split_mark, split_notice, title_numbers):
        f(title)
    assert time.process_time() - start < 1.0


@pytest.mark.parametrize("form,mark", [("RETRACTED ARTICLE {}", "RETRACTED ARTICLE"), ("{} - RETRACTED", "RETRACTED"), ("{}. RETRACTED ARTICLE", "RETRACTED ARTICLE")])
async def test_10a_a_bare_mark_in_capitals_is_named(cache, form, mark):
    r = await World([dict(A, title=form.format(T))]).verify(cite(A, doi=A["doi"]), cache)
    assert r["input_check"]["status"] == "agrees" and f'carries the mark "{mark}"' in messages(r)


@pytest.mark.parametrize("doi", ["10.1101/gr.123456.107", "10.1101/gad.1.2.3"])
def test_10d_cold_spring_harbor_journals_are_not_preprints(doi):
    assert input_check.is_preprint_doi(doi) is False


@pytest.mark.parametrize("doi", ["10.1101/2020.01.31.929042", "10.1101/123456", "10.1101/2020.01.31.929042v2", "10.48550/arxiv.2101.00001", "10.2139/ssrn.1"])
def test_10d_control_preprints(doi):
    assert input_check.is_preprint_doi(doi) is True


async def test_10f_a_pmid_is_not_called_unknown_when_a_lookup_failed(cache):
    r = await World([dict(A, pmid=None)], mode={"semantic_scholar": "500"}).verify(cite(A, doi=A["doi"], pmid="99999999"), cache)
    assert (r["input_check"]["status"], r["requires_review"]) == ("identifier_not_checked", True)


async def test_pubmeds_placeholder_is_not_a_title(cache):
    r = await PerDatabase({"pubmed": [dict(A, title="[Not Available].")]}).verify(cite(A, pmid=A["pmid"]), cache)
    assert (r["verified"], r["requires_review"], r["input_check"]["status"]) == (True, True, "review")


# --- 11 to 16: the check of the fixes ------------------------------------------------------------------


@pytest.mark.parametrize("a,b", [
    ("Apolipoprotein A-IV and plasma triglycerides in healthy men", "Apolipoprotein A-V and plasma triglycerides in healthy men"),
    ("Thyroid nodules of Bethesda category IV after surgery", "Thyroid nodules of Bethesda category V after surgery"),
    ("Synaptotagmin IV in the enteric nervous system of rats", "Synaptotagmin X in the enteric nervous system of rats"),
    ("Criteria for depression in the DSM-IV and their use", "Criteria for depression in the DSM-V and their use"),
    ("Factors V and VIII in patients with sepsis after surgery", "Factors X and VIII in patients with sepsis after surgery"),
    ("Survival in stages III and IV of rectal cancer", "Survival in stages III and V of rectal cancer"),
    ("Survival in stage III rectal cancer after radiotherapy", "Survival in stage III/IV rectal cancer after radiotherapy"),
    ("Handbook of modern surgical practice IV", "Handbook of modern surgical practice V")])
async def test_11_unsure_numerals_beside_each_other(cache, a, b):
    both_ways(a, b, "review")
    held = dict(A, title=b)
    assert (await World([held]).verify(cite(A, title=a), cache))["verified"] is False
    r = await World([held]).verify(cite(A, title=a, doi=A["doi"]), cache)
    assert (r["verified"], r["requires_review"]) == (True, True)


@pytest.mark.parametrize("crossref,pubmed,citation", [
    (None, T, {}), (None, T, {"title": T}), (T, None, {}), (T, None, {"title": T})])
async def test_12_control_a_record_without_a_title_goes_to_review(cache, crossref, pubmed, citation):
    held = {"crossref": [dict(A, title=crossref or "", pmid=None)], "pubmed": [dict(NO_DOI, title=pubmed or "")]}
    r = await PerDatabase(held).verify({"doi": A["doi"], "pmid": A["pmid"], **citation}, cache)
    assert (r["verified"], r["requires_review"]) == (True, True)


@pytest.mark.parametrize("a,b,review", [
    ("Epoetin alpha in patients with advanced cancer and anaemia", "Epoetin alfa in patients with advanced cancer and anaemia", False),
    ("Activation of NF-κB in colon cancer cells after surgery", "Activation of NF-kB in colon cancer cells after surgery", False),
    ("Dipeptidyl peptidase IV inhibitors and heart failure in diabetes", "Dipeptidyl peptidase-4 inhibitors and heart failure in diabetes", None),
    ("Highly accurate protein structure prediction with AlphaFold", "Highly accurate protein structure prediction with Alphafold", False),
    ("CONSORT 2010", "CONSORT 2010 statement: updated guidelines for reporting parallel group randomised trials", True),
    ("Gastric cancer", "Gastric cancer: a review of screening and surgery in older adults", True)])
@pytest.mark.parametrize("cited", [0, 1])
async def test_13_control_right_identifiers_and_a_title_written_differently(cache, a, b, review, cited):
    held = {"crossref": [dict(A, title=a, pmid=None)], "pubmed": [dict(NO_DOI, title=b)]}
    r = await PerDatabase(held).verify(cite(A, title=(a, b)[cited], doi=A["doi"], pmid=A["pmid"]), cache)
    assert r["verified"] is True and review in (None, r["requires_review"])


@pytest.mark.parametrize("other", ["Correction to: " + T, T + ", 2nd edition"])
async def test_14_a_merged_semantic_scholar_record_of_another_work_is_left_out(cache, other):
    held = {"crossref": [dict(TWIN, title=other)], "semantic_scholar": [dict(A, doi=TWIN["doi"], pmid=None)]}
    r = await PerDatabase(held, s2_doi=A["doi"]).verify(cite(A, doi=TWIN["doi"]), cache)
    assert r["canonical"]["sources"] == ["crossref"] and r["canonical"]["doi"] == TWIN["doi"] and "excluded_semantic" in messages(r)


async def test_14_the_pmid_of_a_correction_is_not_merged(cache):
    held = {"semantic_scholar": [dict(A, doi="10.1000/old", pmid=None)], "pubmed": [dict(TWIN, title="Correction to: " + T, pubmed_no_doi=True)]}
    r = await PerDatabase(held, s2_doi=A["doi"]).verify(cite(A, doi="10.1000/old", pmid=TWIN["pmid"]), cache)
    assert r["requires_review"] is True and len(r["canonical"]["sources"]) == 1


@pytest.mark.parametrize("a,b", [
    ("Interferon alfa-2b for resected high-risk melanoma in adults", "Interferon α-2b for resected high-risk melanoma in adults"),
    ("Peginterferon alfa2a in hepatitis", "Peginterferon alpha-2a in hepatitis"), ("Aβ42 in cerebrospinal fluid", "Abeta42 in cerebrospinal fluid"),
    ("Inhibitors of TNF-α in colitis", "Inhibitors of TNF-a in colitis"), ("Interleukin-1β in sepsis of adults", "Interleukin-1ß in sepsis of adults"),
    ("GammaKnife surgery of the brain", "Gammaknife surgery of the brain"), ("Role of PKCeta in the heart", "ROLE OF PKCETA IN THE HEART"),
    ("Thyroid nodules of category IV", "Thyroid nodules of category 4"), ("Survival after radiotherapy in stages III-IV of rectal cancer", "Survival after radiotherapy in stages 3-4 of rectal cancer"),
    ("Aneurysms of 4,5 cm in adults", "Aneurysms of 4.5 cm in adults"), ("P < .05 is not enough in surgery", "P < 0.05 is not enough in surgery"),
    ("A survey of 1 000 000 operations", "A survey of 1,000,000 operations"), ("Phase 2 100 patients with colitis", "Phase II: 100 patients with colitis"),
    ("Practice of Tai Chi in older adults after surgery", "Practice of Tai ji in older adults after surgery"),
    ("Version 2.0 of the bowel preparation score", "Version 2 of the bowel preparation score"),
    ("Responses to neoadjuvant therapy in rectal cancer", "Response to neoadjuvant therapy in rectal cancer")])
def test_15_control_one_title_in_two_notations(a, b):
    both_ways(a, b, "agree")


def test_15_control_powers_stay_apart():
    both_ways("Effect of 10<sup>5</sup> cells on wounds of rats", "Effect of 105 cells on wounds of rats", "review")


@pytest.mark.parametrize("a,b", [("Comment on: {}", "Discussion of: {}"), ("Comment on: {}", "Editorial: {}"), ("Discussion of: {}", "Editorial: {}")])
def test_16_two_kinds_of_notice(a, b):
    both_ways(a.format(T), b.format(T), "review")


# --- 17 to 20: the check of the second fixes -----------------------------------------------------------


@pytest.mark.parametrize("a,b", [
    ("Atropine 0.01% eye drops for myopia control in children", "Atropine 0.1% eye drops for myopia control in children"),
    ("Atropine 0,05% eye drops for myopia control in children", "Atropine 0.5% eye drops for myopia control in children"),
    ("Redefining significance: why P < 0.05 is not enough", "Redefining significance: why P < 0.005 is not enough"),
    ("Fluorouracil 0.5% cream for actinic keratosis in older adults", "Fluorouracil 5% cream for actinic keratosis in older adults"),
    ("Bupivacaine 0.25% for nerve blocks in older adults", "Bupivacaine 25% for nerve blocks in older adults"),
    ("Outcomes of COVID-19 second wave admissions in rural hospitals", "Outcomes of COVID-19 wave admissions in rural hospitals"),
    ("Adult reference values at 1.05 mg of dexmedetomidine", "Adult reference values at 1.5 mg of dexmedetomidine"),
    ("First- and second-trimester screening for Down syndrome in twins", "First-trimester screening for Down syndrome in twins"),
    ("Costs of first and second generation antipsychotics in schizophrenia", "Costs of first generation antipsychotics in schizophrenia"),
    ("Glycogen storage disease V in children of the Netherlands", "Glycogen storage disease in children of the Netherlands"),
    ("Dipeptidyl peptidase IV activity in the serum of patients with colorectal cancer", "Dipeptidyl peptidase activity in the serum of patients with colorectal cancer"),
    ("Protein kinase C eta in metastatic colorectal cancer of adults", "Protein kinase C in metastatic colorectal cancer of adults")])
async def test_17_19_20_numbers_and_letters_that_were_missed(cache, a, b):
    both_ways(a, b, "review")
    r = await World([dict(A, title=b)]).verify(cite(A, title=a, doi=A["doi"]), cache)
    assert r["requires_review"] is True


@pytest.mark.parametrize("a,b", [
    ("Laparoscopic v open resection of the colon in adults", "Laparoscopic versus open resection of the colon in adults"),
    ("IV iron before elective resection of the colon and rectum in anaemic adults: a randomised controlled trial", "Intravenous iron before elective resection of the colon and rectum in anaemic adults: a randomised controlled trial"),
    ("Atropine 0,05% eye drops for myopia", "Atropine 0.05% eye drops for myopia"), ("A 30-second chair stand test", "A 30 second chair stand test"),
    ("αvβ3 integrin in bone metastasis of breast cancer", "alphavbeta3 integrin in bone metastasis of breast cancer"),
    ("Falls and the 30-second chair stand test in older adults", "Falls and the 30-s chair stand test in older adults")])
def test_19_control_one_title_written_twice(a, b):
    both_ways(a, b, "agree")


@pytest.mark.parametrize("first,second", [
    ("Laparoscopic surgery for colon cancer", "Laparoscopic surgery for rectal cancer"), ("Hernia repair in men", "Hernia repair in women"),
    ("Apolipoprotein A-I and plasma triglycerides in men", "Apolipoprotein A-IV and plasma triglycerides in men"),
    ("Management of diverticulitis", "Management of appendicitis"), ("Statins in primary prevention of stroke", "Aspirin in primary prevention of stroke"), ("Atropine 5% for myopia", "Atropine 0.5% for myopia"),
    ("HER2 in gastric cancer", "EGFR in gastric cancer"), ("SGLT2 inhibitors and stroke", "COX2 inhibitors and stroke"), ("First results of hernia repair", "Late results of hernia repair"),
    ("IV iron for anaemia", "Oral iron for anaemia"), ("Fragile X syndrome", "Fragile skin syndrome")])
@pytest.mark.parametrize("kind", ["pmid", "arxiv_id"])
async def test_18_title_and_second_identifier_of_one_paper_with_the_doi_of_another(cache, first, second, kind):
    one, two = dict(A, title=first, pmid=None, arxiv=None), dict(NO_DOI, title=second, pmid="77777777", arxiv="2107.00007", s2="s27", oa="W7")
    held = {"crossref": [one], "pubmed": [two]} if kind == "pmid" else {"crossref": [one], "arxiv": [dict(two, doi=None)]}
    r = await PerDatabase(held).verify(cite(two, doi=A["doi"], **{kind: two["pmid" if kind == "pmid" else "arxiv"]}), cache)
    assert (r["verified"], r["match_quality"]) == (False, "conflict")


@pytest.mark.parametrize("a,b,expected", [
    ("IV iron in men", "Intravenous iron in men", False), ("CD8 cells in sepsis", "Regulatory cells in sepsis", True), ("Surgery for anaemia", "Surgery for anemia", False), ("Use of sulphate", "Use of sulfate", False), ("A trial of iron", "Trials of iron", False),
    ("Colon cancer", "Colon cancer: a review", False), ("Healthcare for men", "Health care for men: a programme", False), ("Pre-operative iron", "Preoperative iron: a review", False), ("Stage III cancer", "Stage 3 cancer", False), ("Open vs closed surgery", "Open versus closed surgery: a trial", False), ("Screening programme", "Screening program: results", False), ("Hernia in men", "Hernia in women", True), ("Hypertension", "Hypotension", True)])
def test_18_different_words(a, b, expected):
    assert input_check._different_words(a, b) is input_check._different_words(b, a) is expected


@pytest.mark.parametrize("a,b", [
    ("Ten-year results of hernia repair", "10-year results of hernia repair"), ("Stage III colon cancer", "Stage 3 colon cancer"),
    ("Healthcare reform", "Health care reform: a programme for change"), ("Type II diabetes", "Type 2 diabetes: a review of care")])
@pytest.mark.parametrize("cited", [0, 1])
async def test_22_control_right_identifiers_and_a_short_title_in_two_spellings(cache, a, b, cited):
    held = {"crossref": [dict(A, title=a, pmid=None)], "pubmed": [dict(NO_DOI, title=b)]}
    r = await PerDatabase(held).verify(cite(A, title=(a, b)[cited], doi=A["doi"], pmid=A["pmid"]), cache)
    assert r["verified"] is True


def test_19_control_twenty_second_is_not_twentieth():
    both_ways("Report of the twenty-second meeting of the surgical society", "Report of the twentieth meeting of the surgical society", "review")
