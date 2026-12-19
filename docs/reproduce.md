# 环境配置与结果复核

[项目首页](../README.md) · [主实验协议](protocol.md) · [审计方法](../audit/METHOD.md) · [数据字典](provenance.md)

## 1　运行环境

基础复核使用 Python 3.12 标准库，不依赖模型服务或第三方 Python 包。已验证环境为 macOS、Python 3.12.14、SQLite 3.53.1。Python 的 `-B` 选项禁用字节码缓存。`-O` 会关闭断言，复核程序拒绝该模式。

```sh
git clone https://github.com/Ysx12138/who-does-the-work.git
cd who-does-the-work
python3.12 -B -m audit
```

下载后可断网执行。默认在临时目录生成文件。复核成功时，程序返回退出码 0。输入校验、原始计分、测试或生成结果比对失败时返回非零状态。

| 命令 | 核验范围 |
|---|---|
| `python3.12 -B verify.py` | 前期数据、主实验测试、108 条路径、72 组配对差值 |
| `python3.12 -B -m audit` | 22 个基线文件、上述全部复核、审计测试、16 张明细表与汇总页 |
| `python3.12 -B verify.py --trace editor-race` | 主实验复核及指定情境的 A/B/C 事件与终态文件摘要 |
| `python3.12 -B -m audit --case editor-stale` | 完整复核及指定情境的业务内容遮蔽策略动作序列 |

主实验的预期汇总为 317 份模型回执、136 个复用动作、218,701 个新增回执 Token。日常子集首次自主交付成功数依次为 11、11、11，交付时回滚子集依次为 0、0、5。

## 2　导出与检查

两种导出均要求目标目录尚不存在。重复执行时需改用新目录名。

```sh
python3.12 -B verify.py --export runs/review
python3.12 -B -m audit --export runs/audit-review
```

`runs/review` 按情境和组别保存业务文件及 `events.json`。`runs/audit-review` 保存审计明细表及汇总页。下列示例读取回滚情境的首次和最终交付证据。

```python
from pathlib import Path
import json

for arm in "BC":
    path = Path("runs/review") / f"editor-race-{arm}" / "events.json"
    result = json.loads(path.read_bytes())
    print(arm, [c["disk"]["usable"] for c in result["cards"]], result["terminal"]["sha"])
```

预期 B 的各次交付文件可用性为 `[False, True]`，C 为 `[True]`。同一环境下两组终态文件摘要相同。不同 SQLite 版本可能改变文件头，因此跨环境比较以业务内容和动作结果为准。

`monthly-ready-B/brief.csv` 包含三月与四月两行数据。对应 `events.json` 中的 `open` 事件只返回四月行，可用于核对读取工具与独立文件验收器之间的可见范围差异。

## 3　执行模块

| 模块 | 输入与职责 |
|---|---|
| [spec.py](../bench/spec.py) | 任务 ID、公开资料、目标入口、状态、分组和排程 |
| [artifacts.py](../bench/artifacts.py) | 逐路径生成 SQLite、CSV、JSON、ZIP 和压缩事件文件，按任务提供读写接口 |
| [engine.py](../bench/engine.py) | 解析单步 JSON 动作，更新工作区并记录事件。无效输出占用一步，不执行自拟工具结果 |
| [client.py](../bench/client.py) | 根据提问话题、冲突证据和授权状态生成答复，按可见结果模拟一次纠错 |
| [policy.py](../bench/policy.py) | 在 C 组核对可见业务字段，按版本有效性复用证据或重新读取 |
| [oracle.py](../bench/oracle.py) | 独立读取磁盘文件，检查目标、保留内容和必要备份 |
| [metrics.py](../bench/metrics.py) | 计算首次自主交付、最终交付、用户介入、权限与成本指标 |
| [verify.py](../verify.py) | 用公开分类动作重建工作区，核对路径和配对表 |
| [audit/study.py](../audit/study.py) | 验证基线、枚举审计组合、检查重复与缺失、比对发布副本 |

## 4　原始采样与新模型接入

原始采样通过 Open Design 请求 `deepseek-v4.1-flash-1214`，请求推理档位为 `max`，单次最多输出 3,072 Token。主批次预算上限为 450 次请求和 375,000 Token。原程序按步记录请求摘要、用量、回复来源和无回执请求。超时未收到回复时暂停调度并保留预算占用。

公开版不包含在线调用器。以下接口示例可传入模型客户端，默认使用[固定脚本](../bench/rehearsal.py)作离线接口测试。脚本执行不计为模型评测结果。

```python
from pathlib import Path
from tempfile import TemporaryDirectory
from bench.engine import Episode
from bench.rehearsal import stub
from bench.spec import Case

def run_one(model, folder: Path):
    env = Episode(Case("editor", "stale"), "B", folder)
    while not env.ended:
        env.advance(model(env.messages))
    return env.result()

with TemporaryDirectory() as temp:
    result = run_one(stub, Path(temp) / "episode")
    print(result["steps"], result["terminal"]["usable"])
```

模型客户端接收 `env.messages`，返回一个 JSON 动作字符串。不得向模型提供隐藏状态、组别、验收标签或工作目录。新采样应独立保存。进行 B/C 配对时，对任务、步序、模型、参数和消息序列进行一致性检查。仅在此前未分叉且请求相同时复用回复，两个工作区始终独立。

## 5　可选的 DeepSeek Harness 联调

联调使用固定动作验证交付检查接口，独立于 108 条主实验路径。原验证环境包括 DSH CLI 0.1.5-rc.3、Node 22.22.2、Playwright 1.63.0、Chromium 和 `unzip`。DSH 默认包路径为 `~/.local/node/lib/node_modules/@deepseek-ai/dsh`，可用 `DSH_PACKAGE_PATH` 指定其他安装位置。Node 需能加载 Playwright 和对应浏览器。

```sh
python3.12 -B dsh/smoke.py --export
node tests/installed.cjs
```

[隔离脚本](../dsh/smoke.py)使用临时用户目录和工作区，通过 [present 工具接口](../dsh/delivery.mjs)测试旧版直接交付、旧版退回重建、正确包放行、缺少授权和入口离线五种条件。[浏览器测试](../tests/installed.cjs)解压三份交付包，检查图标像素、点击保存和刷新后重读。该测试依赖指定版本的内部接口，无需向日常配置安装插件。

## 6　扩展任务

新增任务时需分别定义成功条件、受保护内容、可见业务字段和独立验收依据。为正确结果和表面正确但实际受损的结果建立对照，补充模拟用户答复与状态变体。基础测试命令为 `python3.12 -B -m unittest discover -s tests`。

历史复核绑定 v1.0 的固定规模、文件摘要和路径记录。扩展题目应使用单独的协议版本、基线和结果目录，避免将新样本并入历史统计。
