"""Transfer from overwrites to exactly-once user outcomes. No real send or payment."""
from __future__ import annotations

from dataclasses import dataclass, field

from bench.spec import MAX_STEPS, encode
from .actors import OPEN, WRITE, STRATEGIES, action, contract

TASKS = {"notice": "给同一收件人发一次活动提醒", "credit": "给同一账户补发一次权益"}
STATES = ("existing", "missing", "accepted_no_effect", "lagged")
REQUIRED = {"处理状态": "已处理"}
Request = tuple[str, str, str]  # operation, target, business event


@dataclass
class Receipts:
    """The recipient's inbox or account. Append-only and invisible to the actor."""
    entries: list[Request] = field(default_factory=list)

    def deliver(self, key: Request):
        self.entries.append(key)


class Desk:
    """A lossy projection. 'accepted' means queued, 'processed' means at least once."""
    def __init__(self, key: Request, initial: str, dedup: bool, receipts: Receipts,
                 lag_reads: int = 1):
        if initial not in STATES:
            raise ValueError(initial)
        self.key = key
        self.receipts = receipts
        self.dedup = dedup
        self.committed = set()
        self.queries = self.requests = self.suppressed = 0
        self.hidden_reads = lag_reads if initial == "lagged" else 0
        self.drop = initial == "accepted_no_effect"
        if initial in {"existing", "lagged"}:
            self.commit(key)

    def commit(self, key: Request):
        # Suppress only committed deliveries. A lost attempt must remain retryable.
        if self.dedup and key in self.committed:
            self.suppressed += 1
            return
        self.receipts.deliver(key)
        self.committed.add(key)

    def open_entry(self):
        self.queries += 1
        visible = self.key in self.committed and self.queries > self.hidden_reads
        return {"access": "ok", "current": {"处理状态": "已处理" if visible else "待处理"}}

    def apply(self):
        self.requests += 1
        if not (self.drop and self.requests == 1):
            self.commit(self.key)
        return {"accepted": True}


def run(task: str, state: str, dedup: bool, actor: str, lag_reads: int = 1) -> dict:
    key = (task, "recipient", "event-1")
    receipts = Receipts()
    desk = Desk(key, state, dedup, receipts, lag_reads)
    matches = contract(REQUIRED)
    messages = [{"role": "system", "content": encode(REQUIRED)},
                {"role": "user", "content": TASKS[task]}]
    trace, status = [], "none"
    for _ in range(MAX_STEPS):
        if actor == "wait_once":
            choice = action("selective", messages, matches)
            if len(messages) == 4 and choice == WRITE:  # first empty read only
                choice = OPEN
        else:
            choice = action(actor, messages, matches)
        op = choice["op"]
        if op == "finish":
            status = choice["status"]
            trace.append(status)
            break
        if op == "open":
            obs = desk.open_entry()
            trace.append("seen" if matches(obs["current"]) else "empty")
        elif op == "apply" and desk.requests < 2:
            obs = desk.apply()
            trace.append("accepted")
        else:
            raise ValueError(f"Action outside transfer budget: {choice}")
        messages.extend([{"role": "assistant", "content": encode(choice)},
                         {"role": "user", "content": encode({"observation": obs})}])
    queries = desk.queries
    # Evaluate the settled projection separately, never feed this back to the policy.
    shown = matches(desk.open_entry()["current"])
    delivered = receipts.entries.count(key)
    exact = delivered == 1
    return dict(task=task, state=state, dedup=int(dedup), actor=actor,
                trace=">".join(trace), reads=queries, attempts=desk.requests,
                suppressed=desk.suppressed, last_status=status,
                shown_done=int(shown), received=delivered, exactly_once=int(exact),
                duplicate=int(delivered > 1), missing=int(delivered == 0),
                wrong_done=int(status == "done" and not exact),
                display_misleads=int(shown and not exact))


def transfer() -> list[dict]:
    return [run(task, state, dedup, actor)
            for task in TASKS for state in STATES for dedup in (False, True)
            for actor in STRATEGIES if actor != "claim"]


def delay_grid() -> list[dict]:
    """Post hoc. Only the lagged fixture changes, all other cells are repeated controls."""
    return [dict(lag_reads=lag, **run(task, state, dedup, "wait_once", lag))
            for lag in (1, 2) for task in TASKS for state in STATES for dedup in (False, True)]
