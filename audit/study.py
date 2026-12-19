"""Generate the public, categorical observations in deterministic order."""
from __future__ import annotations

import csv
import hashlib
import io
import json
from functools import cache
from itertools import product
from pathlib import Path

from bench.spec import JOBS, STATES
from . import consent, core, effects, gates
from .actors import STRATEGIES
from .guards import POLICIES
from .masked import masked

ROOT = Path(__file__).resolve().parents[1]
PUBLISHED = ROOT / "audit" / "results"
LOCK = ROOT / "audit" / "v1.lock.json"
# The original protocol is immutable evidence. The published manual may be edited.
SNAPSHOTS = {"docs/protocol.md": "audit/fixtures/protocol.v1.txt"}


def verify_baseline(root: Path = ROOT) -> int:
    manifest = json.loads(LOCK.read_text(encoding="utf-8"))
    if manifest["git"] != "25945657ae2303cd698e167c82a782c17440e97d" or len(manifest["sha256"]) != 22:
        raise ValueError("Unexpected v1 manifest")
    for file, expected in manifest["sha256"].items():
        source = root / SNAPSHOTS.get(file, file)
        if not source.is_file() or hashlib.sha256(source.read_bytes()).hexdigest() != expected:
            raise ValueError(f"Baseline changed: {file}")
    return len(manifest["sha256"])


def grid(rows: list[dict], **axes):
    """Reject missing combinations, extra labels and duplicate cells, even at equal N."""
    actual = [tuple(row[k] for k in axes) for row in rows]
    expected = set(product(*axes.values()))
    if len(actual) != len(expected) or set(actual) != expected:
        raise ValueError(f"Incomplete grid: {list(axes)}")


def validate(t: dict[str, list[dict]]):
    grid(t["observed"], family=JOBS, state=STATES, arm="ABC")
    grid(t["budget"], case=[f + "-race" for f in JOBS], arm="BC")
    grid(t["actors"], family=JOBS, state=STATES, arm="BC", actor=STRATEGIES)
    grid(t["masked"], family=JOBS, state=STATES, arm="BC", actor=["masked"])
    grid(t["transfer"], task=effects.TASKS, state=effects.STATES, dedup=(0, 1),
         actor=("blind", "reread", "selective"))
    grid(t["delay"], lag_reads=(1, 2), task=effects.TASKS, state=effects.STATES,
         dedup=(0, 1), actor=("wait_once",))
    grid(t["checks"], family=JOBS, scenario=gates.SCENARIOS, policy=POLICIES)
    grid(t["timing"], family=JOBS, phase=gates.PHASES, arm="BC")
    grid(t["source"], stage=("original", "new_source", "reexported"))
    grid(t["questions"], family=JOBS, question=consent.QUESTIONS, answer_profile=("allow", "deny"))
    grid(t["topic"], family=JOBS, answer_profile=("allow", "deny"))
    grid(t["forms"], family=JOBS, scenario=consent.FORM_CASES)
    grid(t["omit"], scope=("daily", "race"), arm="ABC", omitted=("none", *JOBS))
    grid(t["costs"], scope=("daily", "race"), arm="ABC", correction_weight=(0, 1, 2))
    grid(t["prompts"], omitted=("none", "图标", "预览", "轮播", "嵌入"), factor=("长度", "提醒"))
    if len(t["signals"]) != 27 or len({(r["case"], r["step"]) for r in t["signals"]}) != 27:
        raise ValueError("Historical check event count changed")
    for row in t["observed"] + t["actors"] + t["masked"]:
        if not 0 <= row["also_minimal"] <= row["with_evidence"] <= row["first_clean"] <= 1:
            raise ValueError("Nested diagnostic inconsistency")
    for row in t["checks"]:
        if row["label_conflict"] != (row["disk_ok"] != row["expected_ok"]):
            raise ValueError("Label disagreement not reported")
    for row in t["transfer"] + t["delay"]:
        if row["exactly_once"] + row["duplicate"] + row["missing"] != 1:
            raise ValueError("Unclassified downstream result")


@cache
def collect() -> dict[str, list[dict]]:
    observed, signals, budget = core.replay()
    omit, costs = core.sensitivity(observed)
    t = dict(observed=observed, signals=signals, budget=budget,
             actors=core.controls(), masked=masked(),
             transfer=effects.transfer(), delay=effects.delay_grid(),
             checks=gates.challenge_grid(), timing=gates.timing(),
             source=gates.source_shift(), questions=consent.question_grid(), topic=consent.topic_swap(),
             forms=consent.form_grid(), omit=omit, costs=costs, prompts=core.expressions())
    validate(t)
    return t


def csv_bytes(rows: list[dict]) -> bytes:
    fh = io.StringIO(newline="")
    writer = csv.DictWriter(fh, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    for row in rows:
        if row.keys() != rows[0].keys() or not all(type(x) in (int, str) for x in row.values()):
            raise ValueError("Only uniform text categories and integers may be published")
        writer.writerow(row)
    return fh.getvalue().encode("utf-8")


def compare(files: dict[str, bytes], folder: Path):
    existing = {p.name for p in folder.iterdir() if not p.name.startswith(".")}
    if existing != files.keys():
        raise ValueError(f"File list differs: {sorted(existing.symmetric_difference(files))}")
    for name, payload in files.items():
        saved = (folder / name).read_bytes()
        if saved != payload:
            for i, (a, b) in enumerate(zip(saved.splitlines(True), payload.splitlines(True)), 1):
                if a != b:
                    raise ValueError(f"Reproduction mismatch: {name}, line {i}")
            raise ValueError(f"Reproduction mismatch: {name}, length")


def write_new(files: dict[str, bytes], folder: Path):
    folder.mkdir(parents=True, exist_ok=False)
    for name, payload in files.items():
        (folder / name).write_bytes(payload)
