"""Rule P (CM-112B Part 1): each clause, each cut-off, and the word differences."""

from __future__ import annotations

import pytest

from citation_mcp import title_rule as t
from citation_mcp.title_rule import best_title, title_differences, title_verdict

LONG = "Laparoscopic versus open resection for rectal cancer: a randomised trial"


@pytest.mark.parametrize("supplied,record,expected", [
    (LONG, LONG, "agree"),
    (LONG, LONG.upper() + ".", "agree"),
    (LONG, "Laparoscopic versus open resection for rectal cancer", "agree"),  # subtitle dropped
    ("Laparoscopic versus open resection for rectal cancer a randomised trial of outcomes",
     "Laparoscopic versus open resection for rectal cancer", "agree"),  # contained, no delimiter
    ("Tranexamic acid: a review of its use in the treatment of bleeding", "Tranexamic acid", "review"),  # two words
    ("Invented title about telescopes and bakeries", LONG, "conflict"),
    ("Guidelines for care in bariatric surgery: Society recommendations: a 2021 update",
     "Guidelines for care for liver surgery: Society recommendations", "review"),  # same series, other operation
])
def test_verdict(supplied, record, expected):
    assert title_verdict(supplied, record) == expected
    assert title_verdict(record, supplied) == expected


@pytest.mark.parametrize("similarity,rescored,words,expected", [
    (0.90, 0.0, 9, "agree"), (0.899, 0.0, 9, "review"),
    (0.70, 0.0, 9, "review"), (0.699, 0.899, 9, "conflict"), (0.699, 0.90, 9, "review"),
    (0.10, 0.98, 3, "agree"), (0.10, 0.979, 3, "review"), (0.10, 0.98, 2, "review"),
])
def test_cut_offs(monkeypatch, similarity, rescored, words, expected):
    monkeypatch.setattr(t, "_title_similarity", lambda a, b: similarity)
    monkeypatch.setattr(t, "_rescore", lambda a, b: rescored)
    assert title_verdict(" ".join(f"a{i}" for i in range(words)), " ".join(f"b{i}" for i in range(12))) == expected


@pytest.mark.parametrize("absent", [None, "", "  ", "...", 5])
def test_absent_titles_are_not_compared(absent):
    assert title_verdict(absent, LONG) is None
    assert title_verdict(LONG, absent) is None
    assert best_title(absent, [LONG]) is None
    assert title_differences(absent, LONG) is None


def test_best_title_takes_the_best_database():
    english = "Open pelvic fracture: treatment strategy and results for 12 patients"
    german = "Die offene Beckenfraktur"
    assert title_verdict(english, german) == "conflict"
    assert best_title(english, [german, None, english])[0] == "agree"
    assert best_title(english, [english, german])[2] == english
    assert best_title(english, [german])[0] == "conflict"
    assert best_title(english, [None, ""]) is None


def test_best_title_ranks_verdict_before_similarity(monkeypatch):
    # "agree" by containment at a low similarity beats "review" at a higher one.
    monkeypatch.setattr(t, "title_verdict", lambda a, b: {"x": "agree", "y": "review"}[b])
    monkeypatch.setattr(t, "_title_similarity", lambda a, b: {"x": 0.5, "y": 0.8}[b])
    assert best_title("q", ["y", "x"]) == ("agree", 0.5, "x")


def test_differences():
    assert title_differences(LONG, LONG.upper()) is None
    assert title_differences("Open repair of hernia", "Robotic repair of hernia") == {
        "only_in_supplied": ["open"], "only_in_record": ["robotic"]}
    assert title_differences("hernia repair", "repair hernia") == {"only_in_supplied": [], "only_in_record": []}
