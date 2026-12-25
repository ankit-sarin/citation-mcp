"""No test may open or create a database outside pytest's temporary folders (v1.2.0, CI-04).

``install`` watches this process for good, through a Python audit hook. A database opened
elsewhere is refused before SQLite touches the file, and so is a child process that would not
inherit safe database paths. Each refusal is also recorded, because the code under test may
swallow the exception; the fixture in conftest.py fails the test on any record.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit

DB_VARIABLES = ("CACHE_DB_PATH", "OAUTH_DB_PATH")

violations: list[str] = []
_root: Path | None = None  # pytest's temporary folder; None until the first test starts


def set_root(root: Path) -> None:
    global _root
    _root = Path(root).resolve()


def _inside(path: str) -> bool:
    return _root is not None and Path(path).resolve().is_relative_to(_root)


def _refuse(message: str) -> None:
    violations.append(message)
    raise RuntimeError(message)


def _hook(event: str, args: tuple) -> None:
    if event == "sqlite3.connect":
        name = os.fsdecode(args[0])
        if name.startswith("file:"):
            name = unquote(urlsplit(name).path)
        if name not in ("", ":memory:") and not _inside(name):
            _refuse(f"test opened a database outside pytest's temporary folder: {name}")
    elif event == "subprocess.Popen" and _root is not None:
        env = os.environ if args[3] is None else args[3]
        for variable in DB_VARIABLES:
            if not env.get(variable) or not _inside(env[variable]):
                _refuse(f"test started a process without a temporary {variable}")


def install() -> None:
    sys.addaudithook(_hook)
