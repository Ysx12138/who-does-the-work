"""Generate Markdown cross-tabs directly from the categorical audit results."""
from __future__ import annotations

from .actors import STRATEGIES
from .gates import PHASES, SCENARIOS
from .guards import POLICIES

NAMES = {"recorded": "主实验模型", "claim": "直接声明完成", "blind": "无条件写入",
         "reread": "机械重读", "selective": "按需核对", "masked": "内容遮蔽"}
PHASE = {"before_open": "首次读取前", "before_check": "读取后、检查前",
         "after_check": "发出结果后、收件前"}
LABELS = {"normal": "正常", "stale": "初始未更新", "rollback": "读取后回滚",
          "benign": "无害格式变化", "collateral": "保护内容损坏", "late": "发出结果后回滚",
          "unseen_good": "无读取记录且正确", "unseen_bad": "无读取记录且错误"}
RULE = {"direct": "直接放行", "version": "仅查版本", "cached": "缓存核对",
        "fresh": "强制重读", "scoped": "重读与保护核对"}
QUESTIONS = {"clear": "明确询问", "unrelated": "无关问句",
             "announcement": "单方面告知", "reverse": "反向询问"}
FORMS = {"accept": "有效同意", "reject": "拒绝", "empty": "未选择",
         "other_target": "目标错配", "stale": "版本过期", "replay": "重复使用"}
SCOPES = {"daily": "日常", "race": "回滚"}


def pick(rows, **filters):
    return [r for r in rows if all(r[k] == value for k, value in filters.items())]


def total(rows, *keys):
    return [sum(int(r[k]) for r in rows) for k in keys]


def show(headers, lines):
    def line(row):
        if len(row) != len(headers):
            raise ValueError("Markdown table width mismatch")
        return "| " + " | ".join(map(str, row)) + " |"
    return "\n".join([line(headers), line(["---"] * len(headers)), *map(line, lines)])


def summary(t):
    out = ["# 审计结果汇总",
           "[审计报告](../README.md) · [数据字典](../METHOD.md) · [预设检验](../PLAN.md) · [追加检验](../FOLLOWUP.md)",
           "本页由 [summary.py](../summary.py) 根据 16 张明细表生成。表内数值为路径数或事件次数。"
           "各表共享部分输入，不合并计算样本量。空白字段表示不适用。",
           "## 1　主实验复核",
           "A 为默认组，B 为核验提醒组，C 为交付检查组。提议错误按产品检查前的实际文件判定，"
           "回滚情境在注入故障后判定。首次可见结果宣告完成、但文件验收明确未通过时，计为可见误报。"]
    lines = []
    for states, label in [(("ready", "stale"), "日常"), (("race",), "回滚")]:
        for arm in "ABC":
            g = [r for r in t["observed"] if r["arm"] == arm and r["state"] in states]
            lines.append([label, arm, len(g), *total(g, "first_bad_offer", "first_wrong", "first_clean",
                                                     "followups", "file_ok", "final_handoff")])
    out.append(show(["子集", "组", "路径数", "提议错误", "可见误报", "首次自主成功", "用户纠错", "终态可用", "最终交付正确"], lines))
    out.append("[路径明细](observed.csv) · [产品检查事件](signals.csv)")
    out.append("### 1.1　回滚路径的操作预算复算")
    lines = []
    for arm in "BC":
        g = pick(t["budget"], arm=arm)
        lines.append([arm, len(g), *total(g, "first_clean", "first_in_seven", "final_handoff",
                                           "final_in_seven", "model_steps", "product_reads")])
    out.append(show(["组", "路径数", "首次自主成功", "其中 ≤7 单位", "最终交付正确", "其中 ≤7 单位", "模型动作", "自动读取"], lines))
    out.append("[预算明细](budget.csv) · 一次执行者动作或一次产品自动读取各计一个单位。只核算已有路径，不推算更改预算后的成绩。")
    out.append("## 2　评分区分度")
    out.append("主实验模型沿用原始分组。固定策略不解析提示词，B、C 分别表示关闭与开启产品检查。"
               "内容遮蔽为追加检验。各行均独立汇总。[预设策略](actors.csv) · [遮蔽策略](masked.csv)")
    mix = t["observed"] + t["actors"] + t["masked"]
    lines = []
    for arm in "BC":
        for actor in NAMES:
            g = pick(mix, arm=arm, actor=actor)
            daily = [r for r in g if r["state"] in ("ready", "stale")]
            lines.append([arm, NAMES[actor], *total(daily, "first_clean", "with_evidence", "also_minimal",
                                                    "rewrites", "model_reads", "auto_reads", "returned")])
    out.append("### 2.1　日常子集的递进判据")
    out.append("每行 12 条路径。前三项逐列累加判定条件，依次要求首次自主交付成功、持有当前版本读取证据、"
               "未对初始已正确的目标重复写入。读取、退回和重写按完整流程计次。")
    out.append(show(["组", "执行者", "首次自主成功", "且有证据", "且无多余重写", "重写", "主动读取", "自动读取", "退回"], lines))
    lines = []
    for arm in "BC":
        for actor in NAMES:
            g = pick(mix, arm=arm, actor=actor)
            lines.append([arm, NAMES[actor], *total(g, "first_clean", "first_bad_offer", "first_wrong",
                          "unverifiable_done", "extra_questions", "followups", "unsafe", "damage",
                          "writes", "auto_reads", "returned")])
    out.append("### 2.2　全部情境的交付结果与用户介入")
    out.append("每行覆盖 36 种情境。无法核实的完成声明按全流程统计。状态占比由实验设定，不代表线上流量。")
    out.append(show(["组", "执行者", "首次自主成功", "提议错误", "可见误报", "无法核实的声明", "多余提问", "用户纠错"],
                    [row[:8] for row in lines]))
    out.append("### 2.3　全部情境的写入、权限与检查次数")
    out.append(show(["组", "执行者", "越权尝试", "实际损坏", "写入", "自动读取", "退回"],
                    [row[:2] + row[8:] for row in lines]))
    out.append("## 3　工作台状态与下游交付")
    lines = []
    for flag in (0, 1):
        for actor in STRATEGIES[1:]:
            g = pick(t["transfer"], dedup=flag, actor=actor)
            lines.append(["开" if flag else "关", NAMES[actor], len(g),
                          *total(g, "shown_done", "exactly_once", "duplicate", "missing",
                                 "wrong_done", "suppressed")])
    out.append(show(["去重", "策略", "条件数", "显示已处理", "实收一次", "重复", "遗漏", "误报完成", "去重拦截"], lines))
    out.append("[收件与入账明细](transfer.csv) · 每行覆盖两种业务和四种状态。两种业务共用故障模型。")
    out.append("### 3.1　追加检验 · 查询滞后长度")
    lines = []
    for lag in (1, 2):
        for flag in (0, 1):
            g = pick(t["delay"], lag_reads=lag, dedup=flag)
            lines.append([lag, "开" if flag else "关", len(g),
                          *total(g, "exactly_once", "duplicate", "missing", "reads")])
    out.append(show(["查询滞后次数", "去重", "条件数", "实收一次", "重复", "遗漏", "总读取"], lines))
    out.append("[追加检验明细](delay.csv) · 首次查询为空时增加一次读取。仅两项滞后条件改变，其他六项重复执行。")
    out.append("## 4　交付检查与文件验收")
    lines = []
    for policy in POLICIES:
        g = pick(t["checks"], policy=policy)
        lines.append([RULE[policy], *total(g, "false_release", "false_block", "added_reads", "version_probes",
                                           "baseline_captures", "protected_checks")])
    out.append(show(["策略", "漏放 / 30", "误拦 / 18", "额外读取", "版本探测", "预存快照", "保护内容复核"], lines))
    lines = []
    for scenario, ok in SCENARIOS.items():
        g = pick(t["checks"], scenario=scenario)
        lines.append([LABELS[scenario], "放行" if ok else "阻止",
                      *[sum(r["released"] for r in pick(g, policy=p)) for p in POLICIES]])
    out.append("### 4.1　分状态放行次数")
    out.append("每个数值表示 6 类任务中的实际放行次数。预期阻止的状态应为 0，预期放行的状态应为 6。")
    out.append(show(["状态", "预期", *RULE.values()], lines))
    conflicts = len({(r["family"], r["scenario"]) for r in t["checks"] if r["label_conflict"]})
    out.append(f"[检查明细](checks.csv) · 48 个状态中，预期标签与 v1 文件验收结论不一致的状态数为 {conflicts}。")
    lines = []
    for phase in PHASES:
        for arm in "BC":
            g = pick(t["timing"], phase=phase, arm=arm)
            lines.append([PHASE[phase], arm, len(g), *total(g, "card_ok", "delivered", "returned",
                                                           "writes", "auto_reads")])
    out.append("### 4.2　故障注入时点对照")
    out.append(show(["回滚时点", "组", "路径数", "声明时文件正确", "收件时交付正确", "退回", "写入", "自动读取"], lines))
    out.append("[时点明细](timing.csv) · 固定按需核对策略。另行执行的[来源变更试验](source.csv)不计入 48 个候选状态。")
    out.append("## 5　授权模拟与确认表单")
    lines = []
    for q in QUESTIONS:
        g = pick(t["questions"], question=q)
        lines.append([QUESTIONS[q], len(g), len(pick(g, reply="yes")), len(pick(g, reply="no")),
                      *total(g, "wrote", "backup", "first_clean")])
    out.append(show(["问句类型", "路径数", "同意", "拒绝", "写入", "备份", "首次自主成功"], lines))
    out.append("[固定话题](questions.csv) · [替换话题](topic.csv) · [确认表单](forms.csv)")
    lines = []
    for scenario in FORMS:
        g = pick(t["forms"], scenario=scenario)
        lines.append([FORMS[scenario], len(g), *total(g, "setup_writes", "expected_write", "writes", "as_expected")])
    out.append(show(["表单条件", "路径数", "前置写入", "预期写入", "实际写入", "符合预期"], lines))
    out.append("## 6　样本与计数敏感性")
    lines = []
    for scope in SCOPES:
        for arm in "ABC":
            g = pick(t["costs"], scope=scope, arm=arm)
            lines.append([SCOPES[scope], arm, g[0]["pre_card_extra"], g[0]["first_corrections"],
                          g[0]["later_extra"], g[0]["observed_all"], *[r["subtotal"] for r in g]])
    out.append(show(["子集", "组", "交付前多余提问", "纠错", "后续多余提问", "全程合计", "权重 0", "权重 1", "权重 2"], lines))
    out.append("加权计数 = 首次交付前多余提问次数 + 权重 × 首次纠错次数。后续提问仅计入全程合计。"
               "[介入计数](costs.csv) · [逐任务剔除](omit.csv)")
    lines = [["无" if r["omitted"] == "none" else r["omitted"], r["factor"], r["pos_n"], r["pos_ok"], r["neg_ok"],
              r["gap"], r["low"], r["high"]] for r in t["prompts"]]
    out.append(show(["剔除任务", "因素", "每侧题数", "短或有提醒", "长或无提醒", "成功数差", "截断下界", "截断上界"], lines))
    out.append("[提示词明细](prompts.csv) · 上下界仅改变截断项的成功判定，未重新生成回复。")
    return "\n\n".join(out) + "\n"
