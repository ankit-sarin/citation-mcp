"""v1.1.0 (c): input_check says how the supplied fields compare with the record."""

from __future__ import annotations

import pytest

from tests._world import A, B, FALSE, World, cache, cite, offline  # noqa: F401

KEYS = {"status", "identifier", "differences", "title_differences", "title_search"}


async def test_present_in_every_result_and_null_for_a_bare_identifier(cache):
    for citation in (cite(A), cite(A, doi=A["doi"]), FALSE):
        r = await World().verify(citation, cache)
        assert set(r["input_check"]) == KEYS
    for citation in ({"doi": A["doi"]}, {"pmid": A["pmid"]}):
        r = await World().verify(citation, cache)
        assert r["verified"] is True and r["input_check"] is None


async def test_input_check_survives_the_cache_and_bulk(cache):
    w = World()
    first = await w.verify(cite(A, doi=A["doi"]), cache)
    again = (await w.bulk([cite(A, doi=A["doi"])], cache))["results"][0]
    assert again["warnings"][-1] == {"source": "cache"} and again["input_check"] == first["input_check"]


async def test_agreeing_citation(cache):
    r = await World().verify(cite(A, doi=A["doi"]), cache)
    c = r["input_check"]
    assert c["status"] == "agrees" and c["differences"] == {} and c["title_differences"] is None
    assert c["identifier"]["type"] == "doi" and c["identifier"]["supplied"] == A["doi"]
    assert c["identifier"]["record_title"] == A["title"] and c["identifier"]["title_similarity"] == 1.0


@pytest.mark.parametrize("change,field,expected", [
    (dict(authors=["Nobody, Zed", "Jones, Ann"]), "first_author", {"supplied": "Nobody, Zed", "record": "Smith, John"}),
    (dict(year=2005), "year", {"supplied": 2005, "record": 2018}),
    (dict(journal="Journal of Nothing"), "journal", {"supplied": "Journal of Nothing", "record": "Annals of Surgery"}),
    (dict(authors=["Smith, John", "Nobody, Zed"]), "other_authors", {"supplied": ["nobody"], "record": ["smith", "jones", "lee"]}),
])
@pytest.mark.parametrize("identifier", [dict(doi=A["doi"]), dict(pmid=A["pmid"]), dict(arxiv_id=A["arxiv"])],
                         ids=["doi", "pmid", "arxiv"])
async def test_a_field_that_disagrees_is_listed_and_does_not_change_verified(cache, identifier, change, field, expected):
    """CM-112A A1 to A3 (author or year false) and F5."""
    r = await World().verify({**cite(A, **change), **identifier}, cache)
    assert r["verified"] is True
    differences = r["input_check"]["differences"]
    if field == "journal" and "arxiv_id" in identifier:
        assert differences.get(field, expected) == expected
    else:
        assert differences == {field: expected}


@pytest.mark.parametrize("change", [
    dict(year=2019), dict(journal="Ann Surg"), dict(journal="Ann. Surg."), dict(authors=["Smith J"]),
    dict(authors=["John Smith", "Jones A", "Lee K"]), dict(journal="ANNALS OF SURGERY"),
])
async def test_equivalent_forms_are_not_differences(cache, change):
    r = await World().verify(cite(A, doi=A["doi"], **change), cache)
    assert r["input_check"]["differences"] == {}


async def test_abbreviated_and_compound_names_are_not_differences(cache):
    p = dict(A, journal="International Journal of Colorectal Disease", authors=[("Garcia Lopez", "Ana")])
    w = World(papers=[p])
    for journal in ("Int J Colorectal Dis", "Intl J Colorectal Dis"):
        for author in ("García-López A", "Lopez, Ana"):
            r = await w.verify(cite(p, doi=p["doi"], journal=journal, authors=[author]), cache)
            assert r["input_check"]["differences"] == {}
    r = await w.verify(cite(p, doi=p["doi"], journal="Int J Cancer"), cache)
    assert set(r["input_check"]["differences"]) == {"journal"}


async def test_title_differences_name_the_changed_word(cache):
    altered = A["title"].replace("rectal", "gastric")
    r = await World().verify(cite(A, title=altered, doi=A["doi"]), cache)
    assert r["input_check"]["title_differences"] == {"only_in_supplied": ["gastric"], "only_in_record": ["rectal"]}


async def test_fields_that_cannot_be_used_give_a_warning(cache):
    r = await World().verify({"doi": A["doi"], "title": 5, "year": "about 2018"}, cache)
    text = " ".join(w["message"] for w in r["warnings"])
    assert "the title '5' could not be read" in text and "the year 'about 2018' could not be read" in text
    assert r["verified"] is True and r["input_check"] is None


async def test_year_as_text_is_used(cache):
    r = await World().verify(cite(A, year="2018"), cache)
    assert r["verified"] is True and r["databases_failed"] == [] and r["input_check"]["differences"] == {}


async def test_control_nothing_found_has_nothing_to_compare(cache):
    r = await World().verify(FALSE, cache)
    assert r["verified"] is False and r["match_quality"] == "none" and r["warnings"] == []
