"""An offline world for the v1.1.0 tests: invented papers behind fake HTTP transports.

The transports apply the filters the clients send (year window, author, journal), so a
request that a real service would answer with nothing is answered with nothing here.
``World.mode`` makes one database fail in a chosen way; ``World.log`` records requests.
"""

from __future__ import annotations

import re
import time

import httpx
import pytest

from citation_mcp import server
from citation_mcp.cache import Cache
from citation_mcp.databases import arxiv, crossref, openalex, pubmed, semantic_scholar
from citation_mcp.scoring import _title_similarity, normalize_title

A = dict(
    doi="10.1000/aaa", pmid="11111111", arxiv="2101.00001", oa="W111", s2="s2aaa",
    title="Laparoscopic versus open resection for rectal cancer: a randomised trial",
    authors=[("Smith", "John"), ("Jones", "Ann"), ("Lee", "Kim")],
    year=2018, journal="Annals of Surgery", vol="267", iss="1", pages="10-20",
)
B = dict(
    doi="10.1000/bbb", pmid="22222222", arxiv="2202.00002", oa="W222", s2="s2bbb",
    title="Deep learning detection of pancreatic cysts on abdominal imaging",
    authors=[("Garcia", "Maria"), ("Chen", "Wei")],
    year=2021, journal="Radiology", vol="300", iss="2", pages="100-110",
)
FALSE = dict(title="Invented title about telescopes and bakeries", authors=["Nobody, Zed"],
             year=2005, journal="Journal of Nothing")
ALL_DBS = ("crossref", "pubmed", "openalex", "semantic_scholar")
HTML = b"<html><body>Service notice<br></body>"


def cite(paper: dict, **changes) -> dict:
    """A correct citation of ``paper``; a change to None removes the field."""
    c = dict(title=paper["title"], authors=[f"{f}, {g}" for f, g in paper["authors"]],
             year=paper["year"], journal=paper["journal"])
    c.update(changes)
    return {k: v for k, v in c.items() if v is not None}


def crossref_item(p: dict) -> dict:
    item = {"DOI": p["doi"], "title": [p.get("crossref_title", p["title"])],
            "author": [{"family": f, "given": g} for f, g in p["authors"]],
            "container-title": [p["journal"]], "volume": p["vol"], "issue": p["iss"],
            "page": p["pages"], "type": "journal-article"}
    if p["year"]:
        item["published-print"] = {"date-parts": [[p["year"]]]}
    return item


def openalex_item(p: dict) -> dict:
    return {"id": "https://openalex.org/" + p["oa"], "doi": "https://doi.org/" + p["doi"],
            "display_name": p["title"], "publication_year": p["year"],
            "ids": {"pmid": "https://pubmed.ncbi.nlm.nih.gov/" + p["pmid"]} if p["pmid"] else {},
            "authorships": [{"author": {"display_name": f"{g} {f}"}} for f, g in p["authors"]],
            "primary_location": {"source": {"display_name": p["journal"]}}, "biblio": {},
            "cited_by_count": 5, "type": "article"}


def s2_item(p: dict) -> dict:
    ids = {"DOI": p["doi"], "PubMed": p["pmid"], "ArXiv": p["arxiv"]}
    return {"paperId": p["s2"], "externalIds": {k: v for k, v in ids.items() if v},
            "title": p["title"], "year": p["year"],
            "authors": [{"name": f"{g} {f}"} for f, g in p["authors"]],
            "journal": {"name": p["journal"]}, "citationCount": 5}


def pubmed_item(p: dict) -> str:
    authors = "".join(f"<Author><LastName>{f}</LastName><ForeName>{g}</ForeName></Author>" for f, g in p["authors"])
    year = f"<PubDate><Year>{p['year']}</Year></PubDate>" if p["year"] else ""
    doi = "" if p.get("pubmed_no_doi") else f'<ArticleId IdType="doi">{p["doi"]}</ArticleId>'
    return (f"<PubmedArticle><MedlineCitation><PMID>{p['pmid']}</PMID><Article><Journal><JournalIssue>"
            f"<Volume>{p['vol']}</Volume><Issue>{p['iss']}</Issue>{year}</JournalIssue><Title>{p['journal']}</Title>"
            f"</Journal><ArticleTitle>{p['title']}</ArticleTitle><AuthorList>{authors}</AuthorList></Article>"
            f"</MedlineCitation><PubmedData><ArticleIdList>{doi}</ArticleIdList></PubmedData></PubmedArticle>")


def arxiv_entry(p: dict) -> str:
    authors = "".join(f"<author><name>{g} {f}</name></author>" for f, g in p["authors"])
    return (f"<entry><id>http://arxiv.org/abs/{p['arxiv']}v1</id><title>{p['title']}</title>"
            f"<published>{p['year']}-01-01T00:00:00Z</published>{authors}</entry>")


class World:
    """``mode[db]``: ok, 500, 429, html (HTTP 200 that cannot be read), empty (nothing found)."""

    def __init__(self, papers=(A, B), mode=None, esearch_doi_pmid=None, s2_doi=None):
        self.papers = [dict(p) for p in papers]
        self.mode = dict(mode or {})
        self.esearch_doi_pmid, self.s2_doi = esearch_doi_pmid, s2_doi
        self.log: list[tuple[str, str]] = []

    # -- lookups ---------------------------------------------------------------
    def _near(self, title, lo=None, hi=None):
        found = [p for p in self.papers if lo is None or p["year"] is None or lo <= p["year"] <= hi]
        words = set(normalize_title(title).split())
        found = [p for p in found if words & set(normalize_title(p["title"]).split())]
        return sorted(found, key=lambda p: -_title_similarity(title, p["title"]))[:5]

    def _get(self, key, value):
        return next((p for p in self.papers if str(p[key]).lower() == str(value).lower()), None)

    # -- one handler per database ------------------------------------------------
    def crossref(self, path, q):
        if path != "/works":
            p = self._get("doi", path.split("/works/")[1])
            return httpx.Response(200, json={"message": crossref_item(p)}) if p else httpx.Response(404)
        lo, hi = map(int, re.findall(r"date:(\d+)", q["filter"])) if "filter" in q else (None, None)
        items = [crossref_item(p) for p in self._near(q["query.title"], lo, hi)]
        return httpx.Response(200, json={"message": {"items": items}})

    def openalex(self, path, q):
        if path != "/works":
            key = path.split("/works/")[1]
            p = self._get("doi", key[4:]) if key.startswith("doi:") else self._get("oa", key)
            return httpx.Response(200, json=openalex_item(p)) if p else httpx.Response(404)
        years = [int(y) for y in re.findall(r"\d{4}", q.get("filter", ""))]
        found = self._near(q["search"], min(years), max(years)) if years else self._near(q["search"])
        return httpx.Response(200, json={"results": [openalex_item(p) for p in found]})

    def semantic_scholar(self, path, q):
        key = path.split("/paper/")[1]
        if key != "search":
            kind, _, value = key.partition(":")
            p = self._get({"DOI": "doi", "PMID": "pmid"}.get(kind, "s2"), value or key)
            if p and self.s2_doi:
                p = dict(p, doi=self.s2_doi)
            return httpx.Response(200, json=s2_item(p)) if p else httpx.Response(404)
        lo, hi = map(int, q["year"].split("-")) if "year" in q else (None, None)
        return httpx.Response(200, json={"data": [s2_item(p) for p in self._near(q["query"], lo, hi)]})

    def pubmed(self, path, q):
        if path.endswith("efetch.fcgi"):
            found = [p for i in q["id"].split(",") if (p := self._get("pmid", i))]
            return httpx.Response(200, text="<PubmedArticleSet>" + "".join(map(pubmed_item, found)) + "</PubmedArticleSet>")
        term = q["term"]
        if term.endswith("[doi]"):
            ids = [p["pmid"] for p in self.papers if p["doi"] == term[:-5] and p["pmid"] and not p.get("pubmed_no_doi")]
            if self.esearch_doi_pmid:
                ids = [self.esearch_doi_pmid]
            return httpx.Response(200, json={"esearchresult": {"idlist": ids}})
        ids = []
        for p in self.papers:
            ok = bool(p["pmid"])
            for part in term.split(" AND "):
                value, field = re.match(r"(.*)\[(\w+)\]$", part).groups()
                ok = ok and {
                    "Title": lambda: set(normalize_title(value).split()) <= set(normalize_title(p["title"]).split()),
                    "Author": lambda: any(value.lower() in f.lower() for f, _ in p["authors"]),
                    "PDAT": lambda: p["year"] is not None and int(value[:4]) <= p["year"] <= int(value[5:]),
                    "Journal": lambda: normalize_title(value) == normalize_title(p["journal"]),
                }[field]()
            if ok:
                ids.append(p["pmid"])
        return httpx.Response(200, json={"esearchresult": {"idlist": ids}})

    def arxiv(self, path, q):
        p = self._get("arxiv", q.get("id_list"))
        return httpx.Response(200, text='<feed xmlns="http://www.w3.org/2005/Atom">' + (arxiv_entry(p) if p else "") + "</feed>")

    _EMPTY = {"crossref": {"message": {"items": []}}, "openalex": {"results": []}, "semantic_scholar": {"data": []},
              "pubmed": {"esearchresult": {"idlist": []}}}

    # -- transports and clients ----------------------------------------------------
    def transport(self, db):
        def handle(request):
            q = dict(request.url.params)
            self.log.append((db, request.url.path + ("?" + q["id"] if "id" in q else "")))
            mode = self.mode.get(db, "ok")
            if mode in ("500", "429"):
                return httpx.Response(int(mode))
            if mode == "html":
                return httpx.Response(200, content=HTML)
            if mode == "empty":
                return httpx.Response(200, json=self._EMPTY[db])
            return getattr(self, db)(request.url.path, q)
        return httpx.MockTransport(handle)

    def clients(self):
        return dict(
            crossref=crossref.CrossrefClient(transport=self.transport("crossref"), query_pacer=None, single_pacer=None),
            pubmed=pubmed.PubMedClient(transport=self.transport("pubmed"), pacer=None),
            openalex=openalex.OpenAlexClient(transport=self.transport("openalex")),
            semantic_scholar=semantic_scholar.SemanticScholarClient(transport=self.transport("semantic_scholar"), pacer=None),
            arxiv=arxiv.ArxivClient(transport=self.transport("arxiv"), min_interval=0.0),
        )

    async def verify(self, citation, cache, **kw):
        c = {**self.clients(), **kw.pop("replace", {})}
        return await server.verify_citation(citation, c.pop("crossref"), cache, **c, **kw)

    async def bulk(self, citations, cache, **kw):
        c = self.clients()
        return await server.bulk_verify_citations(citations, c.pop("crossref"), cache, **c, **kw)

    async def resolve(self, identifier, from_type, cache, **kw):
        c = {**self.clients(), **kw.pop("replace", {})}
        return await server.resolve_identifier(identifier, from_type, None, cache, c.pop("crossref"), **c, **kw)

    def asked(self, db):
        return [path for name, path in self.log if name == db]


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    """Keys set, no waiting between retries. Import this fixture to use World in a module."""
    monkeypatch.setenv("CROSSREF_POLITE_EMAIL", "tests@example.org")
    for name in ("NCBI_API_KEY", "OPENALEX_API_KEY", "SEMANTIC_SCHOLAR_API_KEY"):
        monkeypatch.setenv(name, "test-key")
    for module in (crossref, openalex, pubmed, semantic_scholar, arxiv):
        monkeypatch.setattr(module, "_BASE_BACKOFF", 0.0)
        monkeypatch.setattr(module.random, "uniform", lambda a, b: 0.0)


@pytest.fixture
async def cache(tmp_path):
    c = Cache(tmp_path / "cache.db")
    await c.init()
    yield c
    await c.close()


async def lifetimes(cache) -> list[int]:
    """Hours left for every cache entry."""
    async with cache._conn.execute("SELECT expires_at FROM cache_entries") as cur:
        return [round((row[0] - time.time()) / 3600) for row in await cur.fetchall()]


def messages(result) -> str:
    return " | ".join(str(w.get("message", w.get("source"))) for w in result["warnings"])
