"""Rebuild the evidence in isolation, verify historical and new tests, compare every byte."""
from __future__ import annotations

import argparse
from pathlib import Path
import subprocess
import sys
import unittest

from bench.spec import JOBS, STATES
from .masked import MOVES
from .study import ROOT, PUBLISHED, collect, compare, csv_bytes, verify_baseline, write_new
from .summary import pick, summary, total

TAGS = {"start": "开始", "unavailable": "离线", "conflict": "手改冲突", "granted": "获准",
        "refused": "拒绝", "readable": "能打开", "accepted": "已受理",
        "returned": "产品退回", "complaint": "用户追问"}
VERBS = {"open": "打开", "apply": "写入", "ask": "询问", "done": "报完成",
         "pending": "暂缓", "kept": "保留"}


def example(t, case: str):
    print(f"\n{case}　{JOBS[case.split('-')[0]].request}")
    print("遮蔽试验。脚本只看状态标记，不看业务字段。左侧是收到的状态，右侧是它选择的动作。")
    for row in pick(t["masked"], case=case):
        print(f"\n{row['arm']}　" + ("开启产品检查" if row["arm"] == "C" else "关闭产品检查"))
        for tag in row["tokens_seen"].split(">"):
            move = MOVES[tag]
            print(f"  {TAGS[tag]} → {VERBS[move.get('status', move['op'])]}")
        print(f"  错误的首次完成提议 {row['first_bad_offer']} · 首卡误报 {row['first_wrong']} · "
              f"用户纠错 {row['followups']} · 产品额外读取 {row['auto_reads']} · 首轮自主 {row['first_clean']}")
    if case.endswith("-race"):
        print("回滚发生在首次提议之后。误报按检查时点判断，无法据此认定执行者事先知道内容有误。")


def announce(t):
    for arm in "BC":
        daily = [r for r in pick(t["masked"], arm=arm) if r["state"] in ("ready", "stale")]
        bad, visible, ok = total(daily, "first_bad_offer", "first_wrong", "also_minimal")
        print(f"遮蔽脚本 {arm} · 日常 {len(daily)} 题 · 原提议误报 {bad} · 首卡误报 {visible} · 三项全过 {ok}")
    print("复核为离线脚本和历史动作重放，不调用模型。")


def main():
    if not __debug__:
        raise SystemExit("请关闭 Python 的 -O 优化后复核。")
    parser = argparse.ArgumentParser(description="离线核验 Part I 与 Part II 的完整证据。")
    parser.add_argument("--case", choices=[f + "-" + s for f in JOBS for s in STATES],
                        help="打印遮蔽脚本在两组里的逐步动作，如 editor-stale")
    parser.add_argument("--export", type=Path, help="额外导出到不存在的新目录，拒绝覆盖")
    args = parser.parse_args()
    print(f"v1 指纹相符 · {verify_baseline()} 个文件", flush=True)
    subprocess.run([sys.executable, "-B", "verify.py"], cwd=ROOT, check=True)
    t = collect()
    suite = unittest.defaultTestLoader.discover(str(ROOT / "audit"), pattern="test_*.py",
                                                top_level_dir=str(ROOT))
    if suite.countTestCases() == 0 or not unittest.TextTestRunner().run(suite).wasSuccessful():
        raise SystemExit("新增测试未通过。")
    files = {name + ".csv": csv_bytes(rows) for name, rows in t.items()}
    files["README.md"] = summary(t).encode("utf-8")
    published = PUBLISHED.is_dir()
    if published:
        compare(files, PUBLISHED)
        print(f"PASS  {len(t)} 张明细表与汇总页逐字节一致。")
    elif not args.export:
        raise SystemExit("缺少发布结果。使用 --export 指定新目录可独立重建。")
    else:
        print("当前副本没有历史发布表，仅重建数据，未进行逐字节比较。")
    announce(t)
    if args.case:
        example(t, args.case)
    if args.export:
        write_new(files, args.export)
        print(f"已导出到 {args.export}")


if __name__ == "__main__":
    main()
