"""v1.2.0 (CI-03): a setting under the server's former name stops the start.

Its value would otherwise be ignored without a word, and the default used in its place.
"""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import threading

import pytest

OLD_PREFIX = "CITATION_MCP_"

ENTRY_POINTS = {
    "cli-stdio": ["-m", "citeidentity.cli", "--transport", "stdio"],
    "cli-http": ["-m", "citeidentity.cli", "--transport", "http"],
    "server-module": ["-m", "citeidentity.server"],
    "http-factory": ["-c", "from citeidentity.http_app import build_http_app_from_env as f; f()"],
}


def _env(tmp_path, **extra):
    env = {k: v for k, v in os.environ.items()
           if not k.endswith("_API_KEY") and not k.startswith((OLD_PREFIX, "CITEIDENTITY_"))}
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    env.update({
        "CACHE_DB_PATH": str(tmp_path / "cache.db"), "OAUTH_DB_PATH": str(tmp_path / "oauth.db"),
        "OAUTH_SIGNING_KEY": "ab" * 32, "MCP_HTTP_HOST": "127.0.0.1", "MCP_HTTP_PORT": str(port),
    })
    env.update(extra)
    return env


def _start(args, env):
    return subprocess.run([sys.executable, *args], env=env, stdin=subprocess.DEVNULL,
                          capture_output=True, text=True, timeout=15)


@pytest.mark.parametrize("entry", ENTRY_POINTS)
def test_old_setting_stops_the_start(entry, tmp_path):
    env = _env(tmp_path, **{OLD_PREFIX + "BULK_BUDGET_SECONDS": "77"})
    p = _start(ENTRY_POINTS[entry], env)
    assert p.returncode == 2, p.stderr[-500:]
    assert OLD_PREFIX + "BULK_BUDGET_SECONDS" in p.stderr
    assert "CITEIDENTITY_BULK_BUDGET_SECONDS" in p.stderr
    assert "77" not in p.stderr  # names only, never a value
    assert "Traceback" not in p.stderr and "Uvicorn running" not in p.stderr
    assert not (tmp_path / "cache.db").exists()


def test_old_setting_is_named_before_a_missing_signing_key(tmp_path):
    env = _env(tmp_path, **{OLD_PREFIX + "LOG_LEVEL": "INFO"})
    del env["OAUTH_SIGNING_KEY"]
    p = _start(ENTRY_POINTS["cli-http"], env)
    assert p.returncode == 2
    assert "CITEIDENTITY_LOG_LEVEL" in p.stderr


def test_every_old_setting_is_named_even_when_empty_or_beside_the_new_one(tmp_path):
    env = _env(tmp_path, **{OLD_PREFIX + "RATE_PUBMED": "", OLD_PREFIX + "ANYTHING": "x",
                            "CITEIDENTITY_RATE_PUBMED": "5"})
    p = _start(ENTRY_POINTS["cli-stdio"], env)
    assert p.returncode == 2
    assert "CITEIDENTITY_RATE_PUBMED" in p.stderr and "CITEIDENTITY_ANYTHING" in p.stderr


@pytest.mark.parametrize("entry", ["cli-stdio", "server-module", "http-factory"])
def test_control_start_without_an_old_setting_is_not_refused(entry, tmp_path):
    """stdio serves until its input ends, and the factory returns: both finish with status 0."""
    p = _start(ENTRY_POINTS[entry], _env(tmp_path, CITEIDENTITY_BULK_BUDGET_SECONDS="77"))
    assert p.returncode == 0, p.stderr[-500:]


def test_control_http_start_without_an_old_setting_serves(tmp_path):
    env = _env(tmp_path, CITEIDENTITY_BULK_BUDGET_SECONDS="77")
    p = subprocess.Popen([sys.executable, *ENTRY_POINTS["cli-http"]], env=env, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    seen = [""]
    limit = threading.Timer(30, p.kill)  # a silent hang ends the loop below, and fails
    limit.start()
    try:
        for line in p.stderr:  # ends when the server serves or exits
            seen.append(line)
            if "Uvicorn running" in line:
                break
    finally:
        limit.cancel()
        p.terminate()
        p.wait(timeout=10)
        p.stderr.close()
    assert "Uvicorn running" in seen[-1], "".join(seen)[-500:]
