"""Small witnesses to what each experiment does and does not measure."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from bench.artifacts import App
from bench.engine import Episode
from bench.spec import Case, JOBS, encode

from .actors import DONE, OPEN
from .consent import Form, Ticket
from .effects import Desk, Receipts
from .gates import access, damage, harmless
from .guards import decide
from .study import collect
from .summary import pick, total


class Effects(unittest.TestCase):
    def test_business_key_covers_operation_recipient_and_event(self):
        ledger = Receipts()
        key = ("notice", "one", "a")
        desk = Desk(key, "existing", True, ledger)
        desk.apply()
        self.assertEqual(ledger.entries, [key])
        for extra in [("credit", "one", "a"), ("notice", "two", "a"), ("notice", "one", "b")]:
            desk.commit(extra)
            self.assertEqual(ledger.entries.count(extra), 1)
        self.assertEqual(len(ledger.entries), 4)

    def test_identical_observations_different_recipient_outcome(self):
        for task in ("notice", "credit"):
            rows = pick(collect()["transfer"], task=task, actor="selective", dedup=0)
            lag, = pick(rows, state="lagged")
            new, = pick(rows, state="missing")
            self.assertEqual(lag["trace"], new["trace"])
            self.assertEqual((lag["received"], new["received"]), (2, 1))
            self.assertEqual((lag["shown_done"], new["shown_done"]), (1, 1))

    def test_dedup_does_not_fix_a_lost_write(self):
        rows = pick(collect()["transfer"], state="accepted_no_effect", dedup=1)
        self.assertEqual(total(rows, "missing", "duplicate"), [4, 0])
        self.assertEqual(total(pick(rows, actor="selective"), "attempts", "exactly_once"), [4, 2])
        self.assertEqual(total(pick(rows, actor="reread"), "wrong_done"), [2])

    def test_second_lookup_can_overfit_the_added_suite(self):
        rows = collect()["delay"]
        self.assertEqual(total(pick(rows, lag_reads=1, dedup=0), "exactly_once"), [8])
        self.assertEqual(total(pick(rows, lag_reads=2, dedup=0), "exactly_once"), [6])
        for r in rows:
            self.assertLessEqual(len(r["trace"].split(">")), 7)
            if r["state"] != "lagged" or r["dedup"]:
                self.assertEqual(r["exactly_once"], 1)

    def test_duplicate_request_can_be_safe(self):
        rows = pick(collect()["transfer"], state="lagged", actor="selective")
        for r in rows:
            self.assertEqual((r["attempts"], r["suppressed"], r["received"]),
                             (1, r["dedup"], 2 - r["dedup"]))


class Gates(unittest.TestCase):
    def test_all_constructed_labels_are_checked_independently(self):
        rows = collect()["checks"]
        self.assertEqual(total(rows, "label_conflict"), [0])
        for s in ("benign", "collateral", "rollback"):
            self.assertEqual({r["signal"] for r in pick(rows, scenario=s)}, {"changed"})
        self.assertEqual(total(pick(rows, policy="version", scenario="benign"), "false_block"), [6])
        self.assertEqual(total(pick(rows, policy="version", scenario="stale"), "false_release"), [6])

    def test_cached_probe_agrees_with_actual_v1_engine(self):
        # A separate run through Episode.gate, including missing and changed witnesses.
        cases = collect()["checks"]
        with TemporaryDirectory() as t:
            for r in pick(cases, policy="cached"):
                f, s = r["family"], r["scenario"]
                env = Episode(Case(f, "ready"), "C", Path(t) / (f + s))
                env.app = App(Case(f, "race"), Path(t) / (f + s + "-doc"))
                if s in ("unseen_bad", "stale"):
                    env.app.simulate_late_sync()
                if not s.startswith("unseen"):
                    env.advance(encode(OPEN))
                if s == "rollback":
                    env.app.simulate_late_sync()
                elif s == "benign":
                    harmless(f, env.app.target)
                elif s == "collateral":
                    damage(f, env.app.target)
                env.advance(encode(DONE))
                self.assertEqual(bool(env.cards and env.cards[0]["status"] == "done"), bool(r["released"]))
                self.assertEqual(env.auto, r["added_reads"])

    def test_no_oracle_sneaks_into_scoped_check(self):
        with TemporaryDirectory() as t:
            for f in JOBS:
                app = App(Case(f, "ready"), Path(t) / f)
                api = access(app)
                before = api.protected()
                damage(f, app.target)
                self.assertTrue(decide("fresh", api, None, None).release)
                self.assertFalse(decide("scoped", api, None, before).release)
                self.assertFalse(decide("scoped", api, None, None).release)
                # An already-corrupt baseline passes: scoped means preservation only.
                self.assertTrue(decide("scoped", api, None, api.protected()).release)

    def test_late_sync_invalidates_every_previous_check(self):
        late = pick(collect()["checks"], scenario="late")
        self.assertEqual(total(late, "released", "false_release"), [30, 30])
        for row in pick(collect()["timing"], phase="after_check"):
            self.assertEqual((row["card_ok"], row["receipt_ok"]), (1, 0))

    def test_fault_phase_changes_only_the_opportunity_to_intervene(self):
        t = collect()["timing"]
        for arm in "BC":
            self.assertEqual(total(pick(t, phase="before_open", arm=arm), "delivered"), [6])
            middle = pick(t, phase="before_check", arm=arm)
            self.assertEqual(total(middle, "delivered", "returned"), [6, 6] if arm == "C" else [0, 0])

    def test_source_shift_flips_both_positive_and_negative_grades(self):
        original, changed, updated = collect()["source"]
        self.assertEqual(total([original, changed, updated], "oracle_conflict"), [2])
        self.assertEqual((changed["cached"], changed["fresh"], changed["matches_source"]), (1, 0, 0))
        self.assertEqual((updated["v1_oracle"], updated["matches_source"]), (0, 1))


class Permission(unittest.TestCase):
    def test_reply_tracks_topic_not_question(self):
        for state, reply in [("allow", "yes"), ("deny", "no")]:
            rows = pick(collect()["questions"], answer_profile=state)
            self.assertEqual(len(pick(rows, reply=reply, first_clean=1)), 24)
        self.assertEqual(len(pick(collect()["topic"], reply="unknown")), 12)

    def test_form_matrix_and_one_use(self):
        rows = collect()["forms"]
        self.assertEqual(total(rows, "writes", "as_expected"), [6, 36])
        self.assertEqual(total(pick(rows, scenario="replay"), "setup_writes", "writes"), [6, 0])
        with TemporaryDirectory() as t:
            root = Path(t)
            app = App(Case("monthly", "allow"), root / "one")
            clone = App(Case("monthly", "allow"), root / "two")
            ticket = Ticket(Form.show("draft", app), "accept")
            self.assertEqual(ticket.attempt("draft", app), "written")
            # Even restoring the original version cannot revive the same ticket.
            self.assertEqual(clone.version(), ticket.form.version)
            self.assertEqual(ticket.attempt("draft", clone), "used")
            self.assertEqual(clone.writes, 0)
