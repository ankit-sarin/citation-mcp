"""v1.2.0 (CI-04): the suite cannot reach a database outside pytest's temporary folders."""

from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
import tempfile

import pytest

from citeidentity import cache as cache_mod
from citeidentity.auth import storage as storage_mod
from citeidentity.auth.storage import OAuthStorage
from citeidentity.cache import Cache

from . import _isolation


@pytest.fixture
def base(tmp_path_factory):
    return tmp_path_factory.getbasetemp().resolve()


@pytest.fixture
def expect_refusal():
    """For a test that breaks the rule on purpose: take the record, so that the test can pass."""
    yield
    assert _isolation.violations, "the check recorded nothing"
    _isolation.violations.clear()


@pytest.mark.parametrize("cleared", [False, True], ids=["paths-set", "paths-cleared"])
def test_default_paths_are_temporary(monkeypatch, base, cleared):
    if cleared:
        for variable in _isolation.DB_VARIABLES:
            monkeypatch.delenv(variable)
    for module in (cache_mod, storage_mod):
        assert module._default_db_path().resolve().is_relative_to(base)


async def test_default_cache_and_store_open_in_the_temporary_folder():
    for store in (Cache(), OAuthStorage()):
        await store.init()
        await store.close()
    assert _isolation.violations == []


def test_tempfile_is_inside_the_temporary_folder(base):
    with tempfile.NamedTemporaryFile(suffix=".db") as tmp:
        sqlite3.connect(tmp.name).close()
    assert _isolation.violations == []


@pytest.mark.parametrize("form", ["{}", "file:{}?mode=rwc"])
def test_database_elsewhere_is_refused_and_not_created(base, expect_refusal, form):
    outside = base.parent / f"{base.name}-outside.db"
    with pytest.raises(RuntimeError, match="outside pytest's temporary folder"):
        sqlite3.connect(form.format(outside), uri=form.startswith("file:"))
    assert not outside.exists()


async def test_cache_pointed_elsewhere_is_refused(monkeypatch, base, expect_refusal):
    outside = base.parent / f"{base.name}-outside.db"
    monkeypatch.setenv("CACHE_DB_PATH", str(outside))
    with pytest.raises(RuntimeError, match="outside pytest's temporary folder"):
        await Cache().init()
    assert not outside.exists()


@pytest.mark.parametrize("variable", _isolation.DB_VARIABLES)
def test_child_process_without_a_temporary_path_is_refused(expect_refusal, variable):
    env = {k: v for k, v in os.environ.items() if k != variable}
    with pytest.raises(RuntimeError, match=variable):
        subprocess.run([sys.executable, "-c", ""], env=env)


def test_control_child_process_with_the_inherited_environment_runs():
    assert subprocess.run([sys.executable, "-c", ""]).returncode == 0
