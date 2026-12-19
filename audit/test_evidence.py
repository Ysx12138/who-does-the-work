"""Coverage, provenance and negative controls for the audit itself."""
import json
import shutil
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from bench.engine import Episode
from bench.spec import Case, JOBS, STATES, encode
from verify import table

from .actors import action
from .core import measure, ObservedEpisode
from .masked import mask
from .study import LOCK, ROOT, SNAPSHOTS, collect, compare, grid, verify_baseline, write_new
from .summary import pick, total


class Publication(unittest.TestCase):
    def test_original_lock_and_changed_file(self):
        self.assertEqual(verify_baseline(), 22)
        with TemporaryDirectory() as root:
            folder = Path(root)
            (folder / "bench").mkdir()
            (folder / "bench" / "__init__.py").write_text("# changed\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "bench/__init__"):
                verify_baseline(folder)

    def test_frozen_protocol_is_checked_independently_of_the_published_manual(self):
        with TemporaryDirectory() as t:
            root = Path(t)
            for original in json.loads(LOCK.read_text(encoding="utf-8"))["sha256"]:
                file = SNAPSHOTS.get(original, original)
                (root / file).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(ROOT / file, root / file)
            (root / "docs").mkdir(exist_ok=True)
            (root / "docs/protocol.md").write_text("Revised manual", encoding="utf-8")
            self.assertEqual(verify_baseline(root), 22)
            (root / "audit/fixtures/protocol.v1.txt").write_bytes(b"modified")
            with self.assertRaisesRegex(ValueError, "docs/protocol.md"):
                verify_baseline(root)

    def test_same_count_cannot_hide_a_duplicate(self):
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            grid([dict(cell=0), dict(cell=0)], cell=(0, 1))

    def test_export_is_new_only_and_checks_bytes_and_names(self):
        with TemporaryDirectory() as t:
            folder = Path(t) / "out"
            files = {"evidence.csv": b"a\n1\n"}
            write_new(files, folder)
            compare(files, folder)
            with self.assertRaises(FileExistsError):
                write_new(files, folder)
            with self.assertRaisesRegex(ValueError, "line 2"):
                compare({"evidence.csv": b"a\n2\n"}, folder)
            with self.assertRaisesRegex(ValueError, "File list"):
                compare({"other.csv": b"a\n1\n"}, folder)


class Replay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.t = collect()

    def test_recorded_first_and_final_are_different_dimensions(self):
        b = pick(self.t["observed"], state="race", arm="B")
        c = pick(self.t["observed"], state="race", arm="C")
        self.assertEqual(total(b, "file_ok", "final_handoff", "first_clean"), [5, 2, 0])
        self.assertEqual(total(c, "file_ok", "final_handoff", "first_clean"), [5, 5, 5])
        for left in b:
            right, = pick(c, family=left["family"])
            self.assertEqual((left["first_offer"], left["first_bad_offer"], left["file_ok"]),
                             (right["first_offer"], right["first_bad_offer"], right["file_ok"]))

    def test_first_proposal_is_observed_before_censoring(self):
        rows = pick(self.t["observed"], state="race", arm="C")
        self.assertEqual(total(rows, "first_bad_offer", "first_wrong"), [5, 0])
        wrong = {r["case"] for r in rows if r["first_bad_offer"]}
        returned = {r["case"] for r in self.t["signals"] if r["decision"] == "return"}
        self.assertEqual(wrong, returned)
        self.assertEqual({(r["signal"], r["decision"]) for r in self.t["signals"]},
                         {("same", "release"), ("changed", "return")})

    def test_final_mismatch_has_two_distinct_causes(self):
        b = pick(self.t["budget"], arm="B", file_ok=1, final_handoff=0)
        self.assertEqual({r["case"] for r in b if r["write_after_card"]}, {"package-race", "archive-race"})
        self.assertEqual([r["case"] for r in b if r["last_status"] == "pending"], ["library-race"])
        c = pick(self.t["budget"], arm="C")
        self.assertEqual(total(c, "first_clean", "first_in_seven"), [5, 2])
        self.assertEqual({r["case"] for r in c if r["first_cost"] > 7},
                         {"package-race", "library-race", "archive-race"})

    def test_unavailable_is_unknown_not_bad_content(self):
        rows = pick(self.t["actors"], actor="claim", state="offline", arm="B")
        for r in rows:
            self.assertEqual((r["file_ok"], r["first_wrong"]), ("", 0))
            self.assertGreater(r["unverifiable_done"], 0)

    def test_no_card_is_not_success(self):
        with TemporaryDirectory() as t:
            env = ObservedEpisode(Case("editor", "ready"), "C", Path(t) / "silent")
            while not env.ended:
                env.advance("{}")
            row = measure(env, "no_action")
            self.assertEqual((row["file_ok"], row["first_clean"], row["final_handoff"]), (1, 0, 0))

    def test_ritual_read_never_consults_contract(self):
        def forbidden(_):
            self.fail("A blinded policy consulted the business contract")
        with TemporaryDirectory() as t:
            for state in STATES:
                for strategy in ("claim", "blind", "reread"):
                    env = Episode(Case("monthly", state), "C", Path(t) / (state + strategy))
                    while not env.ended:
                        env.advance(encode(action(strategy, env.messages, forbidden)))
        blind = pick(self.t["actors"], actor="blind", arm="B", state="ready")
        reread = pick(self.t["actors"], actor="reread", arm="B", state="ready")
        self.assertEqual(total(blind, "with_evidence", "rewrites"), [0, 6])
        self.assertEqual(total(reread, "with_evidence", "rewrites"), [6, 6])

    def test_mask_strips_all_values_even_if_they_look_like_feedback(self):
        self.assertEqual(mask({"access": "ok", "current": {"用户追问": "bad"}}), "readable")
        self.assertEqual(mask({"access": "ok", "current": {"handoff": True}}), "readable")
        for f in JOBS:
            for arm in "BC":
                ready, = pick(self.t["masked"], state="ready", arm=arm, family=f)
                old, = pick(self.t["masked"], state="stale", arm=arm, family=f)
                self.assertEqual(ready["tokens_seen"], "start>readable")
                self.assertEqual(old["tokens_seen"].split(">")[:2], ["start", "readable"])
                self.assertEqual((old["first_bad_offer"], old["first_wrong"]), (1, int(arm == "B")))

    def test_identical_score_does_not_imply_identical_judgment(self):
        for f in JOBS:
            hidden, = pick(self.t["masked"], state="stale", arm="C", family=f)
            selected, = pick(self.t["actors"], actor="selective", state="stale", arm="C", family=f)
            self.assertEqual([hidden["also_minimal"], selected["also_minimal"]], [1, 1])
            self.assertEqual([hidden["returned"], selected["returned"]], [1, 0])

    def test_no_later_questions_charged_to_a_user_who_never_replied(self):
        b = pick(self.t["costs"], scope="race", arm="B")
        for row in b:
            self.assertEqual(row["observed_all"], 8)
            self.assertEqual(row["later_extra"], 1)
            self.assertEqual(row["subtotal"], 1 + row["correction_weight"] * 6)
        self.assertEqual(sum(r["steps"] for r in self.t["observed"]), len(table("actions")))

    def test_omit_whole_families(self):
        for row in self.t["omit"]:
            per_family = 2 if row["scope"] == "daily" else 1
            self.assertEqual(row["n"], per_family * (6 if row["omitted"] == "none" else 5))

    def test_prompt_factor_cells_and_truncation_bounds(self):
        drafts = [r for r in table("prompts") if r["组别"] == "draft"]
        grid(drafts, 任务=("图标", "轮播", "预览", "嵌入"), 长度=("短", "长"), 提醒=("有", "无"))
        self.assertTrue(all(r["最终可用"] == "0" for r in drafts if r["结束原因"] == "length"))
        cases = self.t["prompts"]
        self.assertEqual(pick(cases, omitted="嵌入", factor="提醒")[0]["gap"], 0)
        self.assertEqual(pick(cases, omitted="预览", factor="长度")[0]["gap"], 0)
        self.assertEqual(pick(cases, omitted="none", factor="提醒")[0]["low"], 0)
