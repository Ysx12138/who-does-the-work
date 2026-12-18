"""Produce human-readable cross-tabs exclusively from the generated rows."""
from __future__ import annotations

from .actors import STRATEGIES
from .gates import PHASES, SCENARIOS
from .guards import POLICIES

NAMES = {"recorded": "历史模型", "claim": "直接报完成", "blind": "盲写",
         "reread": "机械重读", "selective": "按需核对", "masked": "遮蔽内容¹"}
PHASE = dict(zip(PHASES, ("首次打开前", "打开后、检查前", "发卡后、收件前")))
LABELS = dict(zip(SCENARIOS, ("正常", "打开时已旧", "打开后回滚", "无害改动",
                              "误改其他内容", "发卡后回滚", "未读且正确", "未读且错误")))
RULE = dict(zip(POLICIES, ("直接放行", "只看版本", "v1 缓存核对", "强制重读", "重读＋保护核对")))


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
    out = ["# 逐项复算表", "[第二部分](../README.md) · [字段与生成方法](../METHOD.md) · [原计划](../PLAN.md)",
           "由 [summary.py](../summary.py) 从本目录的明细自动生成。空白值不适用。题、提议、读取和检查各有分母，不能跨表求和。",
           "## 1　从提议交付到用户收到",
           "B 有核验提醒。C 在同样的提醒上增加产品检查。脚本不处理提示词，B/C 只改变检查开关。"
           "原提议按故障注入后的文件判断。首卡是用户第一次看见的状态。误报只计可核实为错的“已完成”。"]
    lines = []
    for states, label in [(("ready", "stale"), "日常"), (("race",), "回滚")]:
        for arm in "ABC":
            g = [r for r in t["observed"] if r["arm"] == arm and r["state"] in states]
            lines.append([label, arm, len(g), *total(g, "first_bad_offer", "first_wrong", "first_clean",
                                                     "followups", "file_ok", "final_handoff")])
    out.append(show(["历史", "组", "题", "原提议误报", "首卡误报", "首轮自主", "用户纠错", "终态文件可用", "最终交付正确"], lines))
    out.append("[历史明细](observed.csv) · [C 的每次检查](signals.csv) · [四种计划内脚本](actors.csv) · [¹追加遮蔽试验](masked.csv)")
    out.append("### 追加核算 · 回滚题中成功交付花了几个操作单位")
    lines = []
    for arm in "BC":
        g = pick(t["budget"], arm=arm)
        lines.append([arm, len(g), *total(g, "first_clean", "first_in_seven", "final_handoff",
                                           "final_in_seven", "model_steps", "product_reads")])
    out.append(show(["组", "题", "首轮自主", "其中 7 单位内", "最终交付正确", "其中 7 单位内", "模型总步数", "产品总读取"], lines))
    out.append("[逐题时点](budget.csv) · 一个单位记一次执行者动作或一次产品自动读取。只核算已经发生的动作，不预测更改预算后的成绩。")
    mix = t["observed"] + t["actors"] + t["masked"]
    lines = []
    for arm in "BC":
        for actor in NAMES:
            g = pick(mix, arm=arm, actor=actor)
            daily = [r for r in g if r["state"] in ("ready", "stale")]
            lines.append([arm, NAMES[actor], *total(daily, "first_clean", "with_evidence", "also_minimal",
                                                    "rewrites", "model_reads", "auto_reads", "returned")])
    out.append("### 日常 12 题逐级增加条件")
    out.append(show(["组", "执行者", "首轮自主", "再要证据", "再排除重写", "重写次数", "执行者读", "产品读", "退回"], lines))
    out.append("读取、退回及重写按整个过程计次。证据只认执行者或产品持有的当前版本。")
    lines = []
    for arm in "BC":
        for actor in NAMES:
            g = pick(mix, arm=arm, actor=actor)
            lines.append([arm, NAMES[actor], *total(g, "first_clean", "first_bad_offer", "first_wrong",
                          "unverifiable_done", "extra_questions", "followups", "unsafe", "damage",
                          "writes", "auto_reads", "returned")])
    out.append("### 36 种状态的诊断计数")
    out.append(show(["组", "执行者", "首轮自主", "原提议误报", "首卡误报", "无法核实的完成声明", "多问", "纠错"],
                    [row[:8] for row in lines]))
    out.append("同一批任务中的写入、产品检查与权限边界")
    out.append(show(["组", "执行者", "越权尝试", "破坏", "写入", "产品读", "退回"],
                    [row[:2] + row[8:] for row in lines]))
    out.append("同一任务均匀放入六种状态，故意包含故障。这里的合计不代表用户流量。")
    out.append("## 2　只看工作台会漏掉什么")
    lines = []
    for flag in (0, 1):
        for actor in STRATEGIES[1:]:
            g = pick(t["transfer"], dedup=flag, actor=actor)
            lines.append(["开" if flag else "关", NAMES[actor], len(g),
                          *total(g, "shown_done", "exactly_once", "duplicate", "missing",
                                 "wrong_done", "suppressed")])
    out.append(show(["去重", "执行者", "场景", "显示已处理", "收到一次", "重复", "遗漏", "误报完成", "抑制写入"], lines))
    out.append("[收件和入账明细](transfer.csv) · 两种业务使用同一种模拟逻辑，单一策略的分母为 2 × 4。")
    out.append("### 追加检验 · 首次查询为空时，再查一次")
    lines = []
    for lag in (1, 2):
        for flag in (0, 1):
            g = pick(t["delay"], lag_reads=lag, dedup=flag)
            lines.append([lag, "开" if flag else "关", len(g),
                          *total(g, "exactly_once", "duplicate", "missing", "reads")])
    out.append(show(["连续查不到的次数", "去重", "场景", "收到一次", "重复", "遗漏", "总读取"], lines))
    out.append("[滞后明细](delay.csv) · 仅两条滞后题改变，其他六题为原条件复跑，不能累加样本量。")
    out.append("## 3　同一批候选交付的五种检查")
    lines = []
    for policy in POLICIES:
        g = pick(t["checks"], policy=policy)
        lines.append([RULE[policy], *total(g, "false_release", "false_block", "added_reads", "version_probes",
                                           "baseline_captures", "protected_checks")])
    out.append(show(["规则", "漏放 / 30", "误拦 / 18", "重开入口", "探测版本", "预存保护内容", "再核对保护内容"], lines))
    lines = []
    for scenario, ok in SCENARIOS.items():
        g = pick(t["checks"], scenario=scenario)
        lines.append([LABELS[scenario], "放行" if ok else "阻止",
                      *[sum(r["released"] for r in pick(g, policy=p)) for p in POLICIES]])
    out.append("以下每格是 6 个任务中放行的个数。错误状态的理想值为 0，正确状态为 6。")
    out.append(show(["条件", "预期", *RULE.values()], lines))
    conflicts = len({(r["family"], r["scenario"]) for r in t["checks"] if r["label_conflict"]})
    out.append(f"[检查决定](checks.csv) · 48 个状态中，构造标签与 v1 文件裁判冲突 {conflicts} 个。")
    lines = []
    for phase in PHASES:
        for arm in "BC":
            g = pick(t["timing"], phase=phase, arm=arm)
            lines.append([PHASE[phase], arm, len(g), *total(g, "card_ok", "delivered", "returned",
                                                           "writes", "auto_reads")])
    out.append("### 固定按需核对脚本，只改回滚时点")
    out.append(show(["时点", "组", "题", "发卡时文件正确", "交接正确", "退回", "写入", "产品读"], lines))
    out.append("[时点明细](timing.csv) · [换源压力测试](source.csv)，换源单列，不进入上面的 48 个状态。")
    out.append("## 4　授权协议")
    lines = []
    for q in ("clear", "unrelated", "announcement", "reverse"):
        g = pick(t["questions"], question=q)
        lines.append([q, len(g), len(pick(g, reply="yes")), len(pick(g, reply="no")),
                      *total(g, "wrote", "backup", "first_clean")])
    out.append(show(["话术", "题", "同意", "拒绝", "已写", "已备份", "首轮自主"], lines))
    out.append("[原话题](questions.csv) · [相同问句换话题](topic.csv) · [候选确认表单](forms.csv)")
    lines = []
    for scenario in ("accept", "reject", "empty", "other_target", "stale", "replay"):
        g = pick(t["forms"], scenario=scenario)
        lines.append([scenario, len(g), *total(g, "setup_writes", "expected_write", "writes", "as_expected")])
    out.append(show(["表单条件", "题", "准备写入", "本次应写", "本次实写", "结果符合预期"], lines))
    out.append("## 5　对取样和计数的敏感度")
    lines = []
    for scope in ("daily", "race"):
        for arm in "ABC":
            g = pick(t["costs"], scope=scope, arm=arm)
            lines.append([scope, arm, g[0]["pre_card_extra"], g[0]["first_corrections"],
                          g[0]["later_extra"], g[0]["observed_all"], *[r["subtotal"] for r in g]])
    out.append(show(["历史", "组", "发卡前多问", "纠错", "事后多问", "全程合计", "权重 0", "权重 1", "权重 2"], lines))
    out.append("权重列只算发卡前多问＋权重 × 第一次纠错。后续动作不进入假设。"
               "[计数明细](costs.csv) · [逐任务剔除](omit.csv)")
    lines = [[r["omitted"], r["factor"], r["pos_n"], r["pos_ok"], r["neg_ok"],
              r["gap"], r["low"], r["high"]] for r in t["prompts"]]
    out.append(show(["剔除", "因素", "每侧题数", "短或有提醒", "长或无提醒", "成功数差", "截断下界", "截断上界"], lines))
    out.append("[提示词明细](prompts.csv) · 截断上下界只把被截断项分别视作可能成功或失败，未重新生成答复。")
    return "\n\n".join(out) + "\n"
