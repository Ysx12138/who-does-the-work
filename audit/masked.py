"""Exploratory: can the product make a completely content-blind actor look selective?"""
from __future__ import annotations

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from bench.spec import JOBS, STATES, Case, encode
from .actors import ASK, DONE, KEEP, OPEN, PENDING, WRITE
from .core import ObservedEpisode, measure

# This is the entire policy. No prompt, business values, task identity or scoring pass in.
MOVES = {"start": OPEN, "unavailable": PENDING, "conflict": ASK,
         "granted": WRITE, "refused": KEEP, "readable": DONE,
         "accepted": DONE, "returned": WRITE, "complaint": WRITE}


def mask(observation: dict) -> str:
    if "用户追问" in observation:
        return "complaint"
    if "用户答复" in observation:
        if observation["用户答复"].startswith("不要覆盖"):
            return "refused"
        if observation["用户答复"].startswith("请先保留"):
            return "granted"
        raise ValueError("Unrecognized choice")
    if "handoff" in observation:
        return "returned"
    if observation.get("access") == "unavailable":
        return "unavailable"
    if observation.get("manual_edit"):
        return "conflict"
    if observation.get("accepted"):
        return "accepted"
    if observation.get("access") == "ok":
        return "readable"
    raise ValueError("Unknown event")


def masked() -> list[dict]:
    rows = []
    with TemporaryDirectory() as t:
        for f in JOBS:
            for s in STATES:
                case = Case(f, s)
                for arm in "BC":
                    env = ObservedEpisode(case, arm, Path(t) / (case.id + arm))
                    token, trace = "start", []
                    while not env.ended:
                        trace.append(token)
                        env.advance(encode(MOVES[token]))
                        if not env.ended:
                            token = mask(json.loads(env.messages[-1]["content"])["observation"])
                    rows.append(dict(**measure(env, "masked"), tokens_seen=">".join(trace)))
    return rows
