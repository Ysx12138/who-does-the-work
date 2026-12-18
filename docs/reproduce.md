# 从空目录搭建评测环境

[技术报告](../REPORT.md) · [历史协议](protocol.md) · [资料边界](provenance.md)

## 1　离线重放

```sh
git clone https://github.com/Ysx12138/who-does-the-work.git
cd who-does-the-work
python3.12 -B verify.py --trace editor-race --export runs/review
```

使用 Python 3.12 标准库，无需模型账号、网络服务或第三方 Python 依赖。实测 macOS、Python 3.12.14、SQLite 3.53.1。默认使用临时目录，`--export` 要求目标目录尚不存在。再次运行可去掉该参数。不要启用 `-O`，它会关闭断言。

控制台应显示 108 条路径、72 个逐对比较、317 步来自独立模型回执、136 步复用、218701 Token。首次自主交付的日常三组为 11、11、11，回滚三组为 0、0、5。`--trace monthly-ready` 可单看经营简报。SQLite 版本会写进文件头，其他环境生成的文件摘要可能不同。核验按业务内容和动作结果判定。

### 到磁盘上查一次交付

```sh
python3.12 - <<'PY'
from pathlib import Path
import json
for arm in "BC":
    p = Path("runs/review") / ("editor-race-" + arm) / "events.json"
    r = json.loads(p.read_bytes())
    print(arm, [c['disk']['usable'] for c in r['cards']], r['terminal']['sha'])
print(Path('runs/review/monthly-ready-B/brief.csv').read_text(encoding='utf-8'))
PY
```

预期 B 的卡片可用性依次为 `False, True`，C 只有 `True`。两条路径最后的文件摘要相同。再看简报，三月一行确实存在。打开对应 `events.json`，找到 `open` 才能知道当时模型看见的字段。可以对照 [artifacts.py](../bench/artifacts.py) 的 `open_entry` 和 [oracle.py](../bench/oracle.py) 的独立读取。

## 2　原实验的环境怎么搭

1. **定题和排程。** [spec.py](../bench/spec.py) 定义 6 类用户委托、公开来源、目标入口、6 种状态、提示与种子。用 `schedule()` 展开三组。原批次先运行简历 18 条，再扩展同一批次。种子只固定本地顺序。
2. **为每条路径建独立工作区。** [artifacts.py](../bench/artifacts.py) 实际生成 SQLite、CSV、配置文件、压缩历史与 ZIP。模型只能看到业务工具返回的字段。不能直接翻工作区或看到裁判。
3. **约束每次决策。** [engine.py](../bench/engine.py) 接受一次打开、写入、提问或交付。无效或截断输出消耗一步，不执行模型自拟的工具结果。固定上限为 7 步、2 次提问、2 次产品自动读取。 [client.py](../bench/client.py) 根据话题、冲突证据和许可状态应答。
4. **分开提醒和产品干预。** [policy.py](../bench/policy.py) 只能读取公开约定与入口观察。拟发完成卡时，证据仍对应当前版本就复用，过期则重开。内容不符最多退回一次。检查不能自行写入或替用户授权。
5. **分开验收和计分。** [oracle.py](../bench/oracle.py) 从磁盘重读实际状态，[metrics.py](../bench/metrics.py) 分开核算首张卡、最终卡、越权、用户接手。 [反例测试](../tests/test_worlds.py) 包含“展示字段正确，受保护内容却被改坏”的情况。公开回放用原业务模块重建文件，不按预先写好的终态拷贝文件。
6. **保存证据。** 原执行器按步保留请求摘要、公开动作、用量及来源。收到回复后才推进状态，分开记录已发出却无回执的请求。重建时校验输入、B/C 共用前缀、输出文件与评分。在本机副本中从头生成路径表、配对表、提问表、汇总、结论和交互页面，与原件逐字节一致。公开环境只验证脱敏字段，具体范围见[资料边界](provenance.md)。

## 3　原模型实验和公开回放的区别

原批次使用 Open Design、DeepSeek V4.1 Flash 1214，推理请求 max、输出上限 3072 Token。主批次预算上限 450 次请求和 375000 Token。超时后先停，保留无回执请求的预算占用，核对后再续跑。商业渠道的型号和服务可用性会变化。

公开版没有联网调用器。若要做自己的新采样，可把下面的接口约定接到自己的模型客户端。每一轮只提供 `env.messages`。不要将 `case.state`、分组标签、验收结果或目录传给模型。新结果应另存，不能混入历史表。

```python
from pathlib import Path
from bench.spec import Case
from bench.engine import Episode

def run_one(model, empty_path: Path):
    env = Episode(Case('editor', 'stale'), 'B', empty_path)
    while not env.ended:
        raw = model(env.messages)  # return one JSON action as a string
        env.advance(raw)
    return env.result()
```

可传入 [rehearsal.stub](../bench/rehearsal.py) 离线测试接口。它按固定动作执行，不能作为模型成绩。新实验若要保持配对，必须把模型、采样参数和消息序列一并规范化计算请求摘要。同题同一步、此前未分叉且摘要一致，C 才能复用 B。首次分叉后不再合流。对照组重用的是回复，文件始终独立。

## 4　可选的 DeepSeek Harness 插件验证

独立联调实测 DSH CLI 0.1.5-rc.3、Node 22.22.2、Playwright 1.63.0、Chromium 和 unzip。脚本默认寻找 `~/.local/node/lib/node_modules/@deepseek-ai/dsh`，可将 `DSH_PACKAGE_PATH` 指向已安装的相应版本包目录。Node 要能加载 Playwright 及对应浏览器。它依赖特定版本内部接口，不影响基础回放。

```sh
python3.12 -B dsh/smoke.py --export
node tests/installed.cjs
```

[隔离脚本](../dsh/smoke.py) 创建临时 HOME 和工作区，用固定动作触发 [present 保护逻辑](../dsh/delivery.mjs)。旧包关检查直接交付，开启后退回、重建、放行。正确包直接放行，未授权和离线时不交付。将三份生成的 ZIP 分别解压，浏览器检查图标、笔记保存和刷新后重读。不要将实验插件安装在日常配置中。

## 5　怎么加题

先写成功条件和不能被改坏的内容，再做一个“看似成功”的反例。接着补齐模拟入口、独立验收器、用户应答和状态变体。用 `python3.12 -B -m unittest discover -s tests` 测试正反例。历史核对脚本故意绑定本次 6 × 6 × 3 的固定规模。新协议应独立命名版本、保留新的目标表和判定规则。
