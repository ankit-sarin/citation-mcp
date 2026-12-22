"""Reading a database's reply (v1.1.0).

A reply that cannot be read is a failure of that database, not "no such paper". The
clients raise ``UnreadableReply`` for it, and the tools list the database in
``databases_failed`` with a warning.
"""

from __future__ import annotations

from typing import Any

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
    records = [item for item in value if isinstance(item, dict)]
    if value and not records:
        raise UnreadableReply(db_name, "a result list without records")
    return records
