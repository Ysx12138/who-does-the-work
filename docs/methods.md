# 方法来源与实现差异

[主实验报告](../REPORT.md) · [评测协议](protocol.md) · [前期实验](history.md) · [审计方法](../audit/METHOD.md)

本项目参考交互式 Agent 评测、工具调用状态验证和行为测试中的方法。任务、工作区与结果均来自本项目，未引入外部基准的题目、用户数据或评分，未进行跨基准排名。

## 1　主实验

| 参考工作 | 采用的方法 | 本项目中的实现与限制 |
|---|---|---|
| [τ²-Bench](https://arxiv.org/abs/2506.07982) | 区分用户持有的信息与环境中可查询的状态 | [模拟用户](../bench/client.py)在指定条件下表达授权或指出可见问题。答复固定，未实现双侧工具系统或自由目标变更 |
| [ToolSandbox](https://arxiv.org/abs/2408.04682) · [评估器](https://github.com/apple-aiml-research/ToolSandbox/blob/main/tool_sandbox/common/evaluation.py) | 通过状态变化与禁止行为共同验收 | [执行引擎](../bench/engine.py)分别记录写入、提问、交付和纠错。即使底层阻止写入，越权尝试仍计入合规指标 |
| [AgentAbstain](https://arxiv.org/abs/2607.10059) | 构造执行与暂停的配对条件 | [预实验](../data/pilot.csv)改变审查单状态。正式实验对授权同意与拒绝使用相同初始输入，在询问后才暴露选择 |
| [TRAE Agent 评测流程](https://github.com/bytedance/trae-agent/blob/main/evaluation/README.md) | 分离模型生成、轨迹存储与事后评分 | [公开回放器](../verify.py)使用分类动作重建状态。仅修改判据时可重评，若模拟答复变化则需从分叉点重新采样 |
| [OpenAI Skill 评测实践](https://developers.openai.com/blog/eval-skills) | 联合检查执行过程和可验证产物 | [文件验收器](../bench/oracle.py)直接检查交付文件和备份，分开记录完成声明与验收结果 |

## 2　评测有效性审计

| 参考工作 | 方法 | 应用范围 |
|---|---|---|
| [CheckList](https://aclanthology.org/2020.acl-main.442/) | 基本功能、不变性与方向性测试 | [检查策略对照](../audit/gates.py)区分无害格式变化、内容损坏和检查时点变化，分别统计误拦与漏放 |
| [SWE-bench Verified](https://openai.com/index/introducing-swe-bench-verified/) | 复核题目约束与验收逻辑的一致性 | [来源变化试验](../audit/results/source.csv)检查固定答案对新增数据的适用性。未实施外部人工复核 |

## 3　其他参考资料

以下资料用于确定实验需要控制的变量，未部署相应框架。

| 关注点 | 参考资料 |
|---|---|
| 任务环境隔离、初始化与清理 | [EdgeBench](https://github.com/ByteDance-Seed/EdgeBench) · [AndroidWorld](https://github.com/google-research/android_world) |
| 完成声明与实际结果的偏差 | [overclaim](https://github.com/h-a-forster/overclaim) |
| 写入副作用和委托参数等价性 | [MuddleBench](https://github.com/Mckysse/MuddleBench) · [DelegationCheck](https://github.com/PieLord757/delegation-check) |
| 业务系统、用户模拟和验收器的分离 | [美团客服 Agent 评测实践](https://tech.meituan.com/2026/11/26/Agent-RSI-practice-in-meituan.html) |

## 4　分析口径

**完成声明的条件概率**　未完成任务中错误宣告完成的比例，与所有完成声明中实际未完成的比例具有不同分母。前者在没有失败样本时无定义，后者受声明频率影响。主实验同步报告首次自主交付、错误声明、证据缺失及未交付情况。

**表达与系统干预的区分**　前期 2×2 实验改变用户消息长度与关键约束提醒，保持项目规则可查。复核阶段以同一初稿作对照。主实验固定任务，仅改变系统提醒与产品检查条件。两阶段的自变量、预算和分析单位不同。

**干预机会的识别**　对相同的候选交付，按错误提议、检查退回、自主修正和用户纠错四个事件判定。回滚发生在首次提议之后、产品检查之前，属于对该检查机制有利的压力条件，单独报告。
