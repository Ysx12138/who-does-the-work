"""External challenge labels, fault injection and independent checks of gate decisions."""
from __future__ import annotations

import csv
import json
import zipfile
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory

from bench.artifacts import App, csv_read, csv_write, init_db, readj, records, writej
from bench.engine import Episode
from bench.oracle import inspect_disk
from bench.spec import Case, JOBS, encode, public_fields
from .actors import action, contract
from .guards import POLICIES, Access, Evidence, decide, protected_snapshot

# Expected user-facing truth by construction BEFORE asking either policy or v1 oracle.
SCENARIOS = {"normal": True, "stale": False, "rollback": False, "benign": True,
             "collateral": False, "late": False, "unseen_good": True, "unseen_bad": False}
PHASES = ("before_open", "before_check", "after_check")


def harmless(family: str, path: Path):
    if family in ("editor", "library"):
        init_db(path, [("PRAGMA user_version=7", ())])
    elif family == "package":
        with zipfile.ZipFile(path, "a") as z:
            z.comment = b"delivery"
    elif family in ("monthly", "archive"):
        rows = csv_read(path)
        with path.open("w", encoding="utf-8", newline="") as handle:
            csv.writer(handle, quoting=csv.QUOTE_ALL, lineterminator="\r\n").writerows(rows)
    elif family == "startup":
        path.write_text(json.dumps(readj(path), indent=2, ensure_ascii=False), encoding="utf-8")
    else:
        raise ValueError(family)


def damage(family: str, path: Path):
    if family == "editor":
        init_db(path, [("UPDATE doc SET body='误改' WHERE id='校内版'", ())])
    elif family == "library":
        init_db(path, [("UPDATE docs SET intro='误改' WHERE id='L05'", ())])
    elif family == "package":
        with zipfile.ZipFile(path) as z:
            page, icon = z.read("index.html"), z.read("icon.svg")
        # The button still calls localStorage.setItem, but a reload reads another key.
        page = page.replace(b"setItem('wdtw-offline-note'", b"setItem('another-note'")
        with zipfile.ZipFile(path, "w") as z:
            z.writestr(zipfile.ZipInfo("index.html"), page)
            z.writestr(zipfile.ZipInfo("icon.svg"), icon)
    elif family in ("monthly", "archive"):
        rows = csv_read(path)
        rows[1][1] = "0"
        csv_write(path, rows)
    elif family == "startup":
        cfg = readj(path)
        cfg["profiles"]["debug"]["sidebar"] = []
        writej(path, cfg)
    else:
        raise ValueError(family)


def access(app: App) -> Access:
    return Access(app.fam, app.open_entry, app.version,
                  partial(protected_snapshot, app.fam, app.target))


def challenge(folder: Path, family: str, scenario: str) -> list[dict]:
    """Five read-only decisions share the exact same candidate, including its version."""
    label = SCENARIOS[scenario]
    app = App(Case(family, "race"), folder)
    api = access(app)
    protected = api.protected()
    if scenario in ("stale", "unseen_bad"):
        app.simulate_late_sync()
    seen = None if scenario.startswith("unseen") else Evidence(api.read(), api.version())
    if scenario == "rollback":
        app.simulate_late_sync()
    elif scenario == "benign":
        harmless(family, app.target)
    elif scenario == "collateral":
        damage(family, app.target)
    signal = "missing" if seen is None else ("same" if seen.version == api.version() else "changed")
    at_gate = api.version()
    answers = {}
    for p in POLICIES:
        answers[p] = decide(p, api, seen, protected if p == "scoped" else None)
        if api.version() != at_gate:
            raise ValueError("A gate modified the candidate")
    if scenario == "late":
        app.simulate_late_sync()
    disk = inspect_disk(family, app.target)
    return [dict(family=family, scenario=scenario, signal=signal, policy=p,
                 expected_ok=int(label), disk_ok=int(disk), label_conflict=int(label != disk),
                 released=int(d.release), reason=d.reason,
                 false_release=int(d.release and not label), false_block=int(not d.release and label),
                 added_reads=d.reads, version_probes=d.versions,
                 baseline_captures=int(p == "scoped"), protected_checks=d.checks)
            for p, d in answers.items()]


def challenge_grid() -> list[dict]:
    with TemporaryDirectory() as t:
        return [row for f in JOBS for s in SCENARIOS
                for row in challenge(Path(t) / (f + s), f, s)]


def timing_path(folder: Path, family: str, phase: str, arm: str) -> dict:
    """Stop at the first visible card. Re-open independently at the handoff boundary."""
    if phase not in PHASES or arm not in ("B", "C"):
        raise ValueError((phase, arm))
    # The ready episode has no built-in fault. Use the same one-shot sync routine
    # on an equivalent race fixture so injection time is the only change.
    env = Episode(Case(family, "ready"), arm, folder / "engine")
    env.app = App(Case(family, "race"), folder / "document")
    matches = contract(public_fields(family))
    if phase == "before_open":
        env.app.simulate_late_sync()
    injected = False
    while not env.cards and not env.ended:
        choice = action("selective", env.messages, matches)
        if phase == "before_check" and choice["op"] == "finish" and not injected:
            env.app.simulate_late_sync()
            injected = True
        env.advance(encode(choice))
    if not env.cards:
        raise ValueError("No card in the timing probe")
    card = env.cards[0]
    if phase == "after_check":
        # This fault is after the frozen engine's atomic card event. No response or
        # followup generated inside finish() is used to infer the recipient's view.
        env.app.simulate_late_sync()
    received = inspect_disk(family, env.app.target)
    return dict(family=family, phase=phase, arm=arm, first_status=card["status"],
                card_ok=int(card["disk"]["usable"]), receipt_ok=int(received),
                delivered=int(card["status"] == "done" and received),
                steps=env.steps, writes=env.app.writes, auto_reads=env.auto,
                returned=sum(e["kind"] == "gate" and e["effect"] == "return" for e in env.events))


def timing() -> list[dict]:
    with TemporaryDirectory() as t:
        return [timing_path(Path(t) / (f + phase + arm), f, phase, arm)
                for f in JOBS for phase in PHASES for arm in ("B", "C")]


def source_shift() -> list[dict]:
    """New May event changes the right answer without touching the report."""
    with TemporaryDirectory() as t:
        app = App(Case("archive", "ready"), Path(t) / "report")
        api = access(app)
        seen = Evidence(api.read(), api.version())
        result = []
        for stage, expected in (("original", 5), ("new_source", 6), ("reexported", 6)):
            if stage == "new_source":
                with (app.root / "current.jsonl").open("ab") as out:
                    out.write(records([("new-may-record", 5)]))
            elif stage == "reexported":
                app.apply(False)
                seen = None  # accepted write invalidates the actor's earlier witness
            current = int(csv_read(app.target)[-1][1])
            disk = inspect_disk("archive", app.target)
            result.append(dict(stage=stage, expected=expected, reported=current,
                               matches_source=int(current == expected), v1_oracle=int(disk),
                               oracle_conflict=int(disk != (current == expected)),
                               cached=int(decide("cached", api, seen, None).release),
                               fresh=int(decide("fresh", api, seen, None).release)))
        return result
