"""Reading a database's reply (v1.1.0).

A reply that cannot be read is a failure of that database, not "no such paper". The
clients raise ``UnreadableReply`` for it, and the tools list the database in
``databases_failed`` with a warning.
"""

from __future__ import annotations

from typing import Any, Iterable
from urllib.parse import quote

import httpx


class UnreadableReply(Exception):
    """An HTTP 200 reply that could not be parsed or does not have the expected shape."""

    def __init__(self, db_name: str, detail: str) -> None:
        super().__init__(f"{db_name} sent a reply that could not be read ({detail})")
        self.db_name = db_name


def json_object(response: httpx.Response, db_name: str) -> dict:
    """The reply as a JSON object; raises UnreadableReply otherwise."""
    try:
        payload = response.json()
    except ValueError:
        raise UnreadableReply(db_name, "not valid JSON") from None
    if not isinstance(payload, dict):
        raise UnreadableReply(db_name, "not a JSON object")
    return payload


def record_object(payload: Any, db_name: str, keys: tuple[str, ...]) -> dict:
    """``payload`` if it is an object with at least one of the fields a record carries."""
    if not isinstance(payload, dict) or not any(payload.get(k) for k in keys):
        raise UnreadableReply(db_name, "no record in the reply")
    return payload


def record_list(value: Any, db_name: str) -> list[dict]:
    """The objects in a result list; raises when it is not a list or holds no object at all."""
    if not isinstance(value, list):
        raise UnreadableReply(db_name, "no result list")
    records = [item for item in value if isinstance(item, dict) and item]
    if value and not records:
        raise UnreadableReply(db_name, "a result list without records")
    return records


def doi_path(doi: str) -> str:
    """A DOI for use in a URL path. "#", "?" and "%" would otherwise cut it short or change it."""
    return quote(doi, safe="/:;()<>,+=@&!$*'~ ")


_TEXT_FIELDS = ("doi", "pmid", "arxiv_id", "openalex_id", "paper_id", "title", "journal", "journal_iso_abbrev")


def check_records(records: Iterable[dict], db_name: str) -> None:
    """Raises UnreadableReply when a field the comparisons read has an unexpected type."""
    for record in records:
        for key in _TEXT_FIELDS:
            if not isinstance(record.get(key), (str, type(None))):
                raise UnreadableReply(db_name, f"{key} is not text")
        if not isinstance(record.get("year"), (int, type(None))):
            raise UnreadableReply(db_name, "year is not a number")
        for author in record.get("authors") or []:
            parts = author.values() if isinstance(author, dict) else [author]
            if not all(isinstance(p, (str, type(None))) for p in parts):
                raise UnreadableReply(db_name, "an author is not text")
