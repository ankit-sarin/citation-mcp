"""Rate and budget configuration, read once at startup (v1.0.5).

Rates must lie between 0.01 and 1000 requests per second, and the budget between
1 and 3600 seconds, inclusive. An unset or empty variable takes its default. A
bad value stops startup with a ConfigError naming the variable. No dotenv file is read; the service gets its
environment from systemd.
"""

from __future__ import annotations

import math
import os
import sys
from dataclasses import dataclass
from typing import Mapping

RATE_BOUNDS = (0.01, 1000.0)  # requests per second, inclusive
BUDGET_BOUNDS = (1.0, 3600.0)  # seconds, inclusive

# Variable name -> (RateConfig attribute, default)
_SETTINGS: dict[str, tuple[str, float]] = {
    "CITEIDENTITY_RATE_SEMANTIC_SCHOLAR": ("semantic_scholar", 0.7),
    "CITEIDENTITY_RATE_CROSSREF_QUERY": ("crossref_query", 2.5),
    "CITEIDENTITY_RATE_CROSSREF_SINGLE": ("crossref_single", 8.0),
    "CITEIDENTITY_RATE_PUBMED": ("pubmed", 7.0),  # with an NCBI key; keyless stays 3/s
    "CITEIDENTITY_BULK_BUDGET_SECONDS": ("bulk_budget_seconds", 210.0),
}

# v1.2.0 (CI-03): the prefix used before the server was renamed. Never read, only refused.
_OLD_PREFIX = "CITATION_MCP_"
_NEW_PREFIX = "CITEIDENTITY_"


class ConfigError(ValueError):
    """A configuration variable holds a value the server cannot run with."""


@dataclass(frozen=True)
class RateConfig:
    semantic_scholar: float = 0.7
    crossref_query: float = 2.5
    crossref_single: float = 8.0
    pubmed: float = 7.0
    bulk_budget_seconds: float = 210.0


def _bounded(name: str, raw: str, low: float, high: float, unit: str) -> float:
    problem = f"{name} must be a number from {low:g} to {high:g} {unit} (got {raw!r})"
    try:
        value = float(raw)
    except (TypeError, ValueError):
        raise ConfigError(problem) from None
    if not math.isfinite(value) or not (low <= value <= high):
        raise ConfigError(problem)
    return value


def refuse_old_settings(environ: Mapping[str, str] | None = None) -> None:
    """Exit with status 2 if a setting under the old prefix is present, even an empty one.

    Its value would otherwise be ignored without a word. Every transport passes through
    load_rate_config, which calls this; the CLI also calls it before its own checks.
    """
    env = os.environ if environ is None else environ
    old = sorted(name for name in env if name.startswith(_OLD_PREFIX))
    if not old:
        return
    for name in old:
        new = _NEW_PREFIX + name.removeprefix(_OLD_PREFIX)
        print(f"error: {name} is an old setting name; it is now {new}", file=sys.stderr)
    print("       rename it where it is set, then start again", file=sys.stderr)
    sys.exit(2)


def load_rate_config(environ: Mapping[str, str] | None = None) -> RateConfig:
    env = os.environ if environ is None else environ
    refuse_old_settings(env)
    values: dict[str, float] = {}
    for name, (attr, default) in _SETTINGS.items():
        raw = env.get(name)
        # An empty value counts as unset (CM-108H): systemd's `Environment=NAME=` sets "".
        if raw is None or raw == "":
            values[attr] = default
        elif attr == "bulk_budget_seconds":
            values[attr] = _bounded(name, raw, *BUDGET_BOUNDS, "seconds")
        else:
            values[attr] = _bounded(name, raw, *RATE_BOUNDS, "requests per second")
    return RateConfig(**values)
