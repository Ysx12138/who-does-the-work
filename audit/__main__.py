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

TAGS = {"start": "初始状态", "unavailable": "入口离线", "conflict": "手改冲突",
        "granted": "同意覆盖", "refused": "拒绝覆盖", "readable": "入口可读",
        "accepted": "写入受理", "returned": "产品退回", "complaint": "用户纠错"}
VERBS = {"open": "读取入口", "apply": "提交更新", "ask": "请求授权", "done": "提议完成",
         "pending": "报告待确认", "kept": "确认保留原稿"}


def example(t, case: str):
    print(f"\n业务内容遮蔽试验  |  情境 {case}")
    print("输入范围为状态标记，业务字段不可见。")
    for row in pick(t["masked"], case=case):
        policy = "开启" if row["arm"] == "C" else "关闭"
        print(f"\n{row['arm']} 组  |  产品检查{policy}")
        print("步序    可见状态    执行动作")
        for step, tag in enumerate(row["tokens_seen"].split(">"), 1):
            move = MOVES[tag]
            print(f"{step:>4}    {TAGS[tag]}    {VERBS[move.get('status', move['op'])]}")
        print(f"首次提议错误={row['first_bad_offer']}  首次可见误报={row['first_wrong']}  "
              f"用户纠错={row['followups']}  产品自动读取={row['auto_reads']}  "
              f"首次自主交付成功={row['first_clean']}")
    if case.endswith("-race"):
        print("判定时点为首次提议后、产品检查前。回滚在该区间注入。")


def announce(t):
    print("业务内容遮蔽试验  |  日常子集  |  固定策略")
    for arm in "BC":
        daily = [r for r in pick(t["masked"], arm=arm) if r["state"] in ("ready", "stale")]
        bad, visible, ok = total(daily, "first_bad_offer", "first_wrong", "also_minimal")
        print(f"{arm} 组  路径数={len(daily)}  首次提议错误={bad}  首次可见误报={visible}  "
              f"同时满足首次自主交付、当前证据和无多余重写={ok}")
    print("离线复核完成，未调用模型。")


def main():
    if not __debug__:
        raise SystemExit("不支持 Python -O 模式，复核依赖运行时断言。")
    parser = argparse.ArgumentParser(description="离线核验主实验分类动作、评测审计及发布结果。")
    parser.add_argument("--case", choices=[f + "-" + s for f in JOBS for s in STATES],
                        help="输出指定情境的业务内容遮蔽试验轨迹（如 editor-stale）")
    parser.add_argument("--export", type=Path, help="将审计结果导出至新目录，不覆盖已有目录")
    args = parser.parse_args()
    print(f"PASS  v1 基线校验通过，共 {verify_baseline()} 个文件", flush=True)
    subprocess.run([sys.executable, "-B", "verify.py"], cwd=ROOT, check=True)
    t = collect()
    suite = unittest.defaultTestLoader.discover(str(ROOT / "audit"), pattern="test_*.py",
                                                top_level_dir=str(ROOT))
    if suite.countTestCases() == 0 or not unittest.TextTestRunner().run(suite).wasSuccessful():
        raise SystemExit("审计测试未通过。")
    files = {name + ".csv": csv_bytes(rows) for name, rows in t.items()}
    files["README.md"] = summary(t).encode("utf-8")
    published = PUBLISHED.is_dir()
    if published:
        compare(files, PUBLISHED)
        print(f"PASS  {len(t)} 张明细表与汇总页逐字节一致。")
    elif not args.export:
        raise SystemExit("缺少发布结果。使用 --export 指定新目录可独立重建。")
    else:
        print("未检测到发布结果目录。本次仅重建数据，未进行逐字节比对。")
    announce(t)
    if args.case:
        example(t, args.case)
    if args.export:
        write_new(files, args.export)
        print(f"已导出到 {args.export}")


if __name__ == "__main__":
    main()
