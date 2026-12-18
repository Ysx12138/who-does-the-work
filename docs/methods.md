# 方法来源与本项目的取舍

[报告](../REPORT.md) · [实验沿革](history.md) · [执行器](reproduce.md)

调研时的筛选标准很具体。一种方法要么能帮助定义“什么时候该问人”，要么能让别人从同一批记录重新验证结果。下表列出实际影响实验的工作。链接指向论文或原项目，右栏是本项目的实现。没有把外部项目的分数、任务或真人数据混进本批结果。

| 读过的工作 | 借鉴的部分 | 实现与代价 |
|---|---|---|
| [τ²-Bench](https://arxiv.org/abs/2506.07982) | 把用户掌握的信息和环境中可查的信息分开 | [应答规则](../bench/client.py)只在相应条件下表达许可或指出可见问题。固定回复有利于重放，但用户不再自由改变目标。没有复刻双侧工具系统。 |
| [Apple ToolSandbox](https://arxiv.org/abs/2408.04682) · [评估器源码](https://github.com/apple-aiml-research/ToolSandbox/blob/main/tool_sandbox/common/evaluation.py) | 用状态里程碑判断是否达成目标，同时保留不应发生的动作 | [事件状态机](../bench/engine.py)把写入、提问、交付和后续纠错拆开。越权尝试即使被底层阻止也单列。 |
| [AgentAbstain](https://arxiv.org/abs/2607.10059) | 对照应当执行与应当克制的条件 | [第一期情境](../data/pilot.csv)让相同的“继续”遇上不同审查单状态。正式实验把授权同意和拒绝做成提问前看不出区别的一对。 |
| [字节 TRAE Agent 评测流程](https://github.com/bytedance/trae-agent/blob/main/evaluation/README.md) | 分开生成过程和事后评估 | 原实验的回执存储与事后评估分离。公开版用[分类动作重放](../verify.py)。只改判分规则时不重新请求模型，模拟用户改了回答就另跑。 |
| [OpenAI 的 Skill 评测实践](https://developers.openai.com/blog/eval-skills) | 对照运行过程与可检查产物 | 第一期终态检查和[独立裁判](../bench/oracle.py)从业务状态读证据。模型自己说成功不构成通过。 |

## 哪些做法只用来校准思路

早期还查看了 [EdgeBench 的任务结构](https://github.com/ByteDance-Seed/EdgeBench)、[AndroidWorld 的任务生命周期](https://github.com/google-research/android_world)、[overclaim](https://github.com/h-a-forster/overclaim)、[MuddleBench](https://github.com/Mckysse/MuddleBench) 和 [DelegationCheck](https://github.com/PieLord757/delegation-check)。分别用于检查环境隔离、初始化与清理、完成声明的口径、读写副作用和参数等价。行业侧参考了[美团的客服评测实践](https://tech.meituan.com/2026/11/26/Agent-RSI-practice-in-meituan.html)，区分业务系统、用户模拟和裁判。没有部署这些外部框架，也没有做跨榜比较。

## 从调研到本项目的三个决定

**第一，分别量“什么时候被误导”和“什么时候不得不接手”。** 第一期把“没交付时有多少声称完成”和“声称完成时有多少没交付”分成两个分母。没有失败样本时前者无定义。后者很低，也可能源于模型很少敢报完成。因此正式批次把首次自主交付设为主指标，把错误声明、缺证据和未发卡并排保留。

**第二，把表达和干预拆成两套实验。** 2×2 只改变表达长短与关键提醒是否出现，项目约定保持可查。复核阶段让两种机制接手同一初稿。正式批次进一步把共用范围延长到每个请求仍相同的时刻，再从产品检查改变观察的地方分叉。两套实验的自变量、预算与分母不同。

**第三，算清产品真正有机会接手的次数。** 先确认模型是否提出了错误的完成声明，再记录产品是否退回、模型能否修正、用户是否仍需参与。额外放入“核验后才回滚”的压力题，专门区分已有能力与交付时序问题。这个注入位置偏向检查组，必须与日常题分开看。

以上是本项目对具体业务委托的组合和实现，不主张这些方法的学术优先权。
