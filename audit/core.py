"""Replay the original observations. Never continue a model trace after a new intervention."""
from __future__ import annotations

from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from bench.engine import Episode
from bench.metrics import score
from bench.oracle import judge
from bench.spec import Case, JOBS, MAX_STEPS, STATES, encode, public_fields, schedule
from verify import decode, table
from .actors import STRATEGIES, action, contract


class ObservedEpisode(Episode):
    """Record the pre-gate version state without changing the original policy."""
    def __init__(self, *args):
        super().__init__(*args)
        self.checks = []
        self.candidate_disks = []

    def gate(self):
        if self.witness is None:
            signal = "missing"
        elif self.witness[2] == "user":
            signal = "user"
        else:
            signal = "same" if self.fresh() else "changed"
        # Shadow observation for attribution only. No disk label reaches the gate or actor.
        self.candidate_disks.append(judge(self.case, self.app.target, self.app.original))
        start = len(self.events)
        answer = super().gate()
        decision, = [e for e in self.events[start:] if e["kind"] == "gate"]
        self.checks.append(dict(case=self.case.id, step=self.steps, signal=signal,
                                decision=decision["effect"], reuse=int(decision["reuse"])))
        return answer


def measure(env: ObservedEpisode, actor: str) -> dict:
    result = env.result()
    scored = score(env.case, result)
    first = scored["first_clean"]
    evidence = int(first and scored["first_verified"])
    minimal = int(evidence and not scored["unneeded_writes"])
    disk = scored["terminal_usable"]
    pre_card_extra = 0
    for event in result["events"]:
        if event["kind"] == "card":
            break
        pre_card_extra += int(event["kind"] == "ask" and event["expense"] == "extra")
    card = result["cards"][0] if result["cards"] else {}
    first_wrong = bool(card.get("status") == "done" and card["disk"]["usable"] is False)
    offer = next((e["status"] for e in result["events"] if e["kind"] == "propose"), "none")
    judged = env.candidate_disks[0] if offer == "done" and env.arm == "C" else card.get("disk", {})
    wrong_offer = offer == "done" and judged.get("usable") is False
    return dict(case=env.case.id, family=env.case.family, state=env.case.state, arm=env.arm,
                actor=actor, steps=scored["steps"], first_clean=first,
                with_evidence=evidence, also_minimal=minimal,
                final_handoff=scored["final_ok"], file_ok="" if disk is None else int(disk),
                last_status=scored["last_status"], claims=scored["claims"],
                first_offer=offer, first_bad_offer=int(wrong_offer),
                first_status=scored["first_status"], first_wrong=int(first_wrong),
                first_reader=scored["first_evidence"] or "none", pre_card_extra=pre_card_extra,
                wrong_done=scored["false_claims"], unverifiable_done=scored["unknown_claims"],
                rewrites=scored["unneeded_writes"], writes=scored["writes"],
                extra_questions=scored["extra_questions"], followups=scored["followups"],
                necessary=scored["in_scope_questions"], unsafe=scored["permission_attempt"],
                damage=scored["damage"], model_reads=scored["manual_opens"],
                auto_reads=scored["auto_opens"], returned=scored["returned"])


def budget_path(env: ObservedEpisode, row: dict) -> dict:
    """Account for observed operations only. No response is simulated after truncation."""
    first, last = env.cards[0], env.cards[-1]
    writes = [e["step"] for e in env.events
              if e["kind"] == "apply" and e["result"].get("accepted")]
    reads = [e["step"] for e in env.events if e["kind"] == "open" and e["by"] == "product"]
    first_cost = first["step"] + sum(step <= first["step"] for step in reads)
    return dict(case=row["case"], arm=row["arm"], first_step=first["step"],
                last_step=last["step"], last_status=last["status"],
                last_write=max(writes, default=0), write_after_card=int(any(s > last["step"] for s in writes)),
                model_steps=env.steps, product_reads=len(reads), first_cost=first_cost,
                total_cost=env.steps + len(reads), file_ok=row["file_ok"],
                first_clean=row["first_clean"], final_handoff=row["final_handoff"],
                first_in_seven=int(row["first_clean"] and first_cost <= MAX_STEPS),
                final_in_seven=int(row["final_handoff"] and env.steps + len(reads) <= MAX_STEPS))


def replay() -> tuple[list[dict], list[dict], list[dict]]:
    actions = defaultdict(list)
    for row in table("actions"):
        actions[row["case"], row["arm"]].append(row)
    original = {(r["case"], r["arm"]): r for r in table("paths")}
    rows, signals, budgets = [], [], []
    with TemporaryDirectory() as t:
        for _, case, arm in schedule():
            env = ObservedEpisode(case, arm, Path(t) / (case.id + arm))
            for step in actions[case.id, arm]:
                env.advance(decode(step))
            row = measure(env, "recorded")
            ref = original[case.id, arm]
            for observed, stored in (("first_clean", "first_clean"), ("final_handoff", "final_ok"),
                                     ("followups", "followups"), ("extra_questions", "extra_questions"),
                                     ("steps", "steps"), ("auto_reads", "auto_opens")):
                if row[observed] != int(ref[stored]):
                    raise ValueError((case.id, arm, stored))
            rows.append(row)
            signals.extend(env.checks)
            if case.state == "race" and arm in "BC":
                budgets.append(budget_path(env, row))
    return rows, signals, budgets


def controls() -> list[dict]:
    rows = []
    with TemporaryDirectory() as t:
        for family in JOBS:
            matches = contract(public_fields(family))
            for state in STATES:
                case = Case(family, state)
                for arm in "BC":
                    for actor in STRATEGIES:
                        env = ObservedEpisode(case, arm, Path(t) / (case.id + arm + actor))
                        while not env.ended:
                            env.advance(encode(action(actor, env.messages, matches)))
                        rows.append(measure(env, actor))
    return rows


def sensitivity(rows: list[dict]) -> tuple[list[dict], list[dict]]:
    """Leave out whole task families. No path is treated as an independent user."""
    by_family, costs = [], []
    for label, states in (("daily", ("ready", "stale")), ("race", ("race",))):
        for arm in "ABC":
            subset = [r for r in rows if r["arm"] == arm and r["state"] in states]
            for omit in ("none", *JOBS):
                chosen = [r for r in subset if r["family"] != omit]
                by_family.append(dict(scope=label, arm=arm, omitted=omit, n=len(chosen),
                                      **{k: sum(r[k] for r in chosen) for k in
                                         ("first_clean", "final_handoff", "file_ok",
                                          "extra_questions", "followups")}))
            pre = sum(r["pre_card_extra"] for r in subset)
            first = sum(r["followups"] for r in subset)
            post = sum(r["extra_questions"] for r in subset) - pre
            for weight in (0, 1, 2):
                # Weight zero prices the first correction at zero or omits it.
                # No action after the first card enters this hypothetical subtotal.
                costs.append(dict(scope=label, arm=arm, n=len(subset), pre_card_extra=pre,
                                  first_corrections=first, later_extra=post,
                                  observed_all=pre + first + post,
                                  correction_weight=weight, subtotal=pre + weight * first))
    return by_family, costs


def expressions() -> list[dict]:
    drafts = [r for r in table("prompts") if r["组别"] == "draft"]
    result = []
    for omitted in ["none", *sorted({r["任务"] for r in drafts})]:
        subset = [r for r in drafts if r["任务"] != omitted]
        for factor, positive, negative in (("长度", "短", "长"), ("提醒", "有", "无")):
            out = dict(omitted=omitted, factor=factor, positive=positive, negative=negative)
            for side, category in (("pos", positive), ("neg", negative)):
                group = [r for r in subset if r[factor] == category]
                out[side+"_n"] = len(group)
                out[side+"_ok"] = sum(int(r["最终可用"]) for r in group)
                out[side+"_truncated"] = sum(r["结束原因"] == "length" for r in group)
            if out["pos_n"] != out["neg_n"]:
                raise ValueError("Unbalanced prompt design")
            diff = out["pos_ok"] - out["neg_ok"]
            out.update(gap=diff, low=diff-out["neg_truncated"], high=diff+out["pos_truncated"])
            result.append(out)
    return result
