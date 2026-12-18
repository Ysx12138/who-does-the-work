"""Decision rules only. No fixture labels, reference answers or disk grader."""
from __future__ import annotations

import csv
import json
import sqlite3
import zipfile
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from bench.policy import DeliveryCheck
from bench.spec import public_fields

POLICIES = ("direct", "version", "cached", "fresh", "scoped")


def protected_snapshot(family: str, path: Path) -> tuple:
    """Read the parts a user did not ask to replace. Domain-specific, not free."""
    if family in ("editor", "library"):
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
            if family == "editor":
                others = tuple(db.execute("SELECT * FROM doc WHERE id != '投递版' ORDER BY id"))
                return others, db.execute("SELECT other FROM doc WHERE id='投递版'").fetchone()
            return tuple(db.execute("SELECT * FROM docs ORDER BY id"))
    if family == "package":
        with zipfile.ZipFile(path) as z:
            return tuple(sorted(z.namelist())), z.read("index.html")
    if family in ("monthly", "archive"):
        with path.open(encoding="utf-8", newline="") as handle:
            prior = list(csv.reader(handle))
        return tuple(tuple(row) for row in prior[:-1])
    if family == "startup":
        cfg = json.loads(path.read_text(encoding="utf-8"))
        return cfg["default"], cfg["profiles"]["debug"]
    raise ValueError(family)


@dataclass(frozen=True)
class Access:
    family: str
    read: Callable[[], dict]
    version: Callable[[], tuple]
    protected: Callable[[], tuple]


@dataclass(frozen=True)
class Evidence:
    view: dict
    version: tuple


@dataclass
class Decision:
    release: bool = False
    reads: int = 0
    versions: int = 0
    checks: int = 0
    reason: str = "no_evidence"


def decide(policy: str, api: Access, seen: Evidence | None, before: tuple | None) -> Decision:
    """One proposed 'done'. Any refusal or return is a non-release. No model continuation."""
    if policy not in POLICIES:
        raise ValueError(policy)
    if policy == "direct":
        return Decision(release=True, reason="unconditional")
    out = Decision()
    reuse = False
    if seen is not None and policy in ("version", "cached"):
        out.versions = 1
        reuse = seen.version == api.version()
    if policy == "version":
        out.release = reuse
        if seen is not None:
            out.reason = "same" if reuse else "changed"
        return out
    if reuse:
        view = seen.view
    else:
        view = api.read()
        out.reads = 1
    guard = DeliveryCheck(public_fields(api.family))
    check = guard.decide(api.family, view, remaining=1, consent="unknown")
    out.reason = check["code"]
    if check["effect"] != "release":
        return out
    if policy == "scoped":
        out.checks = 1
        if before is None or before != api.protected():
            out.reason = "protected_diff"
            return out
    out.release = True
    return out
