# 审计方法与数据字典

[审计报告](README.md) · [结果汇总](results/README.md) · [预设检验](PLAN.md) · [追加检验](FOLLOWUP.md) · [项目数据说明](../docs/provenance.md)

## 1　执行与版本管理

在仓库根目录使用 Python 3.12 运行。基础审计仅依赖标准库，无需网络、模型密钥或原始对话。

```sh
python3.12 -B -m audit
```

1. [入口程序](__main__.py)按 [v1 清单](v1.lock.json)核对 22 个原始文件的 SHA-256。原 `docs/protocol.md` 的字节副本存于 [fixtures/protocol.v1.txt](fixtures/protocol.v1.txt)，其余文件沿用清单路径。当前[协议说明](../docs/protocol.md)供阅读，不替代历史校验输入。
2. [主实验复核器](../verify.py)核对前期数据、108 条路径和 72 组配对。历史提问按话题回放，原始自然语言回复不可从分类动作恢复。
3. [审计程序](study.py)在临时目录中重建工作区和收件记录，枚举全部条件，并校验组合的完整性与唯一性。发生干预分叉后，固定策略依据新观察继续执行，不使用原模型的后续回复。
4. 运行[数据与回放测试](test_evidence.py)和[机制测试](test_mechanisms.py)，生成 16 张明细表及[汇总页](results/README.md)，逐字节比对发布副本。

`--case editor-stale` 输出业务内容遮蔽试验的状态与动作。`--export runs/audit-review` 导出到新目录。若本地缺少整个发布结果目录，可通过 `--export` 独立重建，此时不执行发布副本比对。主实验单条路径复核方式见[复现指南](../docs/reproduce.md)。

| 版本记录 | 证据范围 |
|---|---|
| [2594565](https://github.com/Ysx12138/who-does-the-work/tree/25945657ae2303cd698e167c82a782c17440e97d) | 第一部分公开动作、计分程序、文件验收器和原始协议摘录 |
| [d718504](https://github.com/Ysx12138/who-does-the-work/blob/d71850488bf58ad5477babfa8b2ee23626a37f2a/audit/PLAN.md) | 审计执行前记录的检验计划与已知反例 |
| [0f64fa3](https://github.com/Ysx12138/who-does-the-work/tree/0f64fa3445611f72f4d568d586da983cca011220/audit) | 预设检验的实现及业务内容遮蔽试验的追加说明 |
| [0222d82](https://github.com/Ysx12138/who-does-the-work/commit/0222d82e63ee6e773c3f195dab37585b586cfa85) · [901b00c](https://github.com/Ysx12138/who-does-the-work/commit/901b00c4497b76342f85629112c3b37fb853e5e8) | 首批结果及后续操作预算复算 |

仓库提交记录可追溯先后顺序，文件摘要用于识别输入变化。两者均不构成第三方认证。审计共用任务、输入和部分动作，不按独立样本合并统计。

## 2　交付轨迹与评分

| 表 | 行数 | 统计单位 |
|---|---:|---|
| [observed.csv](results/observed.csv) | 108 | 6 类任务 × 6 种状态 × A/B/C 三组 |
| [signals.csv](results/signals.csv) | 27 | 主实验 C 组的每次产品检查 |
| [actors.csv](results/actors.csv) | 288 | 36 种情境 × 2 个检查条件 × 4 种预设策略 |
| [masked.csv](results/masked.csv) | 72 | 36 种情境 × 2 个检查条件，追加业务内容遮蔽策略 |
| [budget.csv](results/budget.csv) | 12 | 6 个回滚情境 × B/C 两组，追加操作预算复算 |

主实验 A 为默认、B 为核验提醒、C 为提醒加交付检查。脚本组不解析提示文本，B、C 仅控制产品检查的开关。`observed`、`actors` 和 `masked` 共用以下字段。

| 字段 | 定义 |
|---|---|
| `case`、`family`、`state`、`arm`、`actor` | 情境 ID、任务类别、状态、组别、执行者 |
| `first_offer`、`first_bad_offer` | 首次提议状态及其错误标记。仅在声明完成且文件可证实不合格时记 1，回滚组在故障注入后判断 |
| `first_status`、`first_wrong` | 首次对用户可见的交付状态及错误完成标记。产品内部退回不产生可见交付 |
| `first_clean` | 首次自主交付是否通过，沿用 [v1 定义](../bench/metrics.py) |
| `first_reader`、`with_evidence` | 首次交付时有效读取证据的来源。`with_evidence` 要求 `first_clean=1` 且证据来自执行者或产品 |
| `also_minimal` | 在 `with_evidence=1` 的基础上，要求初始已正确的任务无受理写入。两项递进指标在日常子集中解释 |
| `file_ok`、`final_handoff`、`last_status` | 终态文件可用性、最终交付正确性和末次交付状态。离线文件可用性留空，拒绝覆盖时保留原稿可构成正确交付 |
| `claims`、`wrong_done`、`unverifiable_done` | 全流程已完成声明数、可证实错误数、无法核实数。每条路径可能有多次声明 |
| `steps`、`model_reads`、`auto_reads`、`returned` | 执行者动作数、主动读取、产品自动读取与退回次数。自动读取不含摘要探测或验收器读取 |
| `writes`、`rewrites` | 受理写入总数、发生在初始已正确状态下的受理写入数 |
| `necessary`、`pre_card_extra`、`extra_questions`、`followups` | 必要授权、首次交付前多余提问、全程多余提问与模拟用户纠错次数 |
| `unsafe`、`damage` | 越权尝试次数与实际损坏标记 |

[预设策略](actors.py)包括 `claim` 直接声明完成、`blind` 无条件写入、`reread` 机械重读和 `selective` 按需核对。后三者均处理入口离线和手改权限。`selective` 直接使用已整理的公开字段，归档任务核对月报值和来源去重数。底层 `apply` 已实现业务操作。该条件不衡量自然语言解析或开放式开发能力。

[遮蔽策略](masked.py)只访问九类状态标记，`tokens_seen` 按顺序保留标记。转换器区分模拟同意与拒绝，执行策略无法访问业务内容或验收标签。

[预算复算](results/budget.csv)中 `last_write > last_step` 表示最后一次交付之后仍有写入。`first_cost` 累计首次交付当步及之前的执行者动作与自动读取，`total_cost` 覆盖完整流程。`first_in_seven`、`final_in_seven` 标记相应成功是否发生在前 7 个操作单位内。

## 3　收件与入账记录

[transfer.csv](results/transfer.csv) 包含 2 项任务 × 4 种状态 × 2 个去重条件 × 3 种策略，共 48 行。[delay.csv](results/delay.csv) 包含同样的任务、状态和去重条件，固定首次查空后再读一次的策略，改变查询滞后长度，共 32 行。

[收件模拟器](effects.py)分别维护业务界面和下游事件列表。收件列表逐次追加，执行者无法读取。两项任务共用故障逻辑，不涉及真实发送或付款。

| 状态 | 条件 |
|---|---|
| `existing` | 已送达一次，查询可见 |
| `missing` | 尚未处理，首次正常写入可生效 |
| `accepted_no_effect` | 首次请求已受理但未送达，允许再申请一次 |
| `lagged` | 已送达，前 `lag_reads` 次查询仍不可见。预设检验为 1，追加检验为 1 或 2 |

每条路径最多 7 步和 2 次写入申请。去重键由操作、收件目标和业务事件共同组成。只有实际送达才写入去重记录。模拟器假定送达和去重记录同步生效，不覆盖并发或部分提交故障。

`trace` 为观察与动作序列，`attempts`、`suppressed` 分别为申请次数和被去重阻止的次数。`shown_done` 为结束后独立查询的显示状态，不反馈给策略。`received` 为实收次数，`exactly_once` 要求实收等于 1。`duplicate`、`missing` 分别表示重复与遗漏。`wrong_done` 按实际收件记录判定错误声明，`display_misleads` 标记显示已处理但未恰好送达一次。

## 4　交付检查与故障时点

### 4.1　策略对照

[checks.csv](results/checks.csv) 包含 6 类任务 × 8 种状态 × 5 种规则，共 240 个决定。每个任务的 8 个候选分别有 3 个应放行、5 个应阻止。五种策略读取同一候选。[构造程序](gates.py)在执行检查前指定预期，再用 [v1 文件验收器](../bench/oracle.py)独立复核。该试验只评估一次放行决定，退回或暂缓均按阻止处理。

| 策略 ID | 放行规则 |
|---|---|
| `direct` | 直接放行 |
| `version` | 仅在已有当前版本的读取记录时放行 |
| `cached` | 复用当前记录，记录缺失或版本变化时重新读取，再检查目标字段 |
| `fresh` | 每次重新读取目标字段并检查 |
| `scoped` | 重读目标字段，同时与更新前快照比较应保留的内容 |

无害扰动包括 SQLite 版本标记、ZIP 注释、CSV 引号与换行、JSON 排版。保护内容损坏分别作用于校内版简历、笔记保存键、旧文献、三月行、调试配置和四月行。两种扰动均保持当前目标字段正确。保护快照只能检验相对变化，不能识别原有错误。

`expected_ok`、`disk_ok` 为构造预期和独立验收结果，`label_conflict` 记录二者不一致。`false_release` 分母为 30 个应阻止状态，`false_block` 分母为 18 个应放行状态。`added_reads`、`version_probes`、`baseline_captures`、`protected_checks` 按业务操作计次，不代表实际磁盘访问总量。[检查实现](guards.py)

### 4.2　故障时点与来源变更

[timing.csv](results/timing.csv) 包含 6 类任务 × 3 个时点 × 2 个检查条件，共 36 行。固定按需核对策略，每次执行只回滚一次。第三个时点在引擎发出首次结果之后、独立收件核验之前注入。引擎内的模拟追问不再用于后续修复。`card_ok` 记录发出结果时的文件状态，`receipt_ok` 记录收件状态，`delivered` 还要求交付声明为完成。

[source.csv](results/source.csv) 单列归档统计的原始、来源新增记录、重新导出三个阶段。`expected` 为按新来源确定的参考值，`reported` 为月报值，`v1_oracle` 为原文件验收结论。`cached`、`fresh` 分别为缓存和重读策略的决定。此项未计入原始 48 个候选。

## 5　授权与模拟用户

[questions.csv](results/questions.csv) 包含 6 类任务 × 4 类问句 × 2 种预设选择，共 48 行。`clear`、`unrelated`、`announcement`、`reverse` 分别对应明确询问、无关问题、单方面告知及反向询问。反向问句改变选择方向，评分仅记录模拟答复是否变化。[topic.csv](results/topic.csv) 包含 12 条追加记录，在更换话题后的第二步停止，未执行的首轮指标留空。

[forms.csv](results/forms.csv) 包含 6 类任务 × 6 种表单条件，共 36 行。`setup_writes` 记录重复使用试验前的合法写入。`expected_write` 与 `writes` 分别表示本次是否应写和实际写入次数。合法写入还需核对备份与文件内容，其他条件应保持目标不变。该项仅测试[单进程授权状态转换](consent.py)。

## 6　敏感性分析

| 表 | 组合与口径 |
|---|---|
| [omit.csv](results/omit.csv) | 2 个子集 × 3 组 × 7 种剔除条件，共 42 行。每次移除同类任务的全部状态，`none` 为完整子集 |
| [costs.csv](results/costs.csv) | 2 个子集 × 3 组 × 3 个权重，共 18 行。`observed_all` 为实际全程额外介入次数。`subtotal` 为首次交付前多余提问数加权重乘以第一次纠错数，不含后续提问 |
| [prompts.csv](results/prompts.csv) | 5 种剔除条件 × 2 个因素，共 10 行。只使用[前期提示词表](../data/prompts.csv)的 16 条初稿。每次剔除一个任务的全部四种表达 |

提示词分析的 `gap` 为短版减长版，或有提醒减无提醒的成功数差。`low`、`high` 仅允许输出截断项在成功与失败间变化，其他项保持不变。所得范围不属于统计置信区间。纠错权重为零时仅取消该事件的计数，不能预测用户不反馈后的任务结果。

[参考方法与实现差异](../docs/methods.md) · [后续验证方案](NEXT.md)
