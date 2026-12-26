# V0.6.0 跨会话、跨岗位验收

2026-12-20 · [V0.6 PRD](../../archive/prd-v0.6.md) · [R1–R5 对照](../../prd-coverage.md#v060-交付与验收) · [逐单结果](replay.json)

**本地模拟通过。** 25 张虚构工单在两版制度下共办理 50 次，49 次有模拟接单回执，1 次按规定暂停。旧建议复查另计 25 次。业务判断由原有规则表提供。该结果检验材料交接、失效拦截与回执关联，无法证明真实企业的工时节省、模型提升或真实退款成功。

## 怎样复跑

在仓库根目录用 Python 3.11 或以上版本。安装后，验收无需联网、模型或搜索服务。每轮指定一个不存在的输出目录，避免沿用旧库。

```powershell
python -m pip install -e ".[dev]"
python -m pytest -q tests/test_context_assembly.py tests/test_context_workspace.py tests/test_live_handoff.py tests/test_context_handoff_example.py tests/test_context_replay.py research/context_assembly
python -m scripts.verify_context data/replay-01
```

脚本退出码 0 表示逐单结果和复查全部吻合。输出目录中的 `report.json` 可与[本次结果](replay.json)逐项比较。输出还含临时工作库、来源有效期和两份队列记录，这些文件仅留本机。完整回归另跑 `python -m pytest`，持续集成配置见 [CI](../../../.github/workflows/ci.yml)。

## 复查与回执

[回放器](../../../scripts/verify_context.py)复用[零售试验](../../../research/handoff/README.md)的 5 类业务、订单、手册、规则表、历史凭据与模拟提交工具。每版制度分别启动发起、接收、提交和队列确认四个进程。另一个进程将第一版待办放在第二版制度下只读复查。两版提交各用独立库。共 9 个进程，岗位间不传会话文本。

各单从另一岗位交到原定岗位。接手人用自己的权限和工具重新取数。提交仅记录实际分流，确认进程按下游队列记录回填回执。所有办理进程退出后，评分端才比对既有答案中的制度版本、动作、接单台和工具。应暂停的单必须没有动作及回执。漏测、漏拦和误拦均判失败。

| 接手岗位 | 处理次数 | 有回执 | 按规定暂停 | 符合预期 |
| --- | ---: | ---: | ---: | ---: |
| 复核员 | 24 | 24 | 0 | 24 |
| 受理员 | 26 | 25 | 1 | 26 |
| 合计 | 50 | 49 | 1 | 50 |

- 32 次涉及规则重叠或排除条件的处理全部符合预期，已计入上表。
- 25 份旧建议中，应变更的 9 份全部被拦截，其余 16 份全部可继续使用，漏检 0 份。
- `Q392` 的依据由 `A2@1` 改为 `A2@2`，办理从“查联营账”变为“核对混合账”。`Q503` 在第二版暂停，没有把旧版“申请转寄”继续发给受理员。

## 回放以外的检查

[礼品卡样例](../../../examples/context_handoff.py)使用独立的工单库和上下文库。[宿主测试](../../../tests/test_context_handoff_example.py)在新进程中接单，覆盖未核销和交接期间核销，比较断开检索、旧段落与正反排序。另在复查之后、写入之前分别改变工单、制度与授权，要求原系统拒绝写入。

[实时工作区测试](../../../tests/test_live_handoff.py)还检查无权访问、过期、矛盾、必读原文、字节预算、撤回、新增例外、无回执、并发重复回执、退回、冲正和争议。被拦截的尝试保留历史。负责人可查修订提案，发布仍由原审批系统负责。

## 试用版与 MCP Memory 的同机对照

[面向决策的结论](../../competitive-assessment.md) · [版本和全部计时样本](starter-timing.json) · [只读套件验收](../../handoffs/2026-12-20-enterprise-starter.md)

**复查效果。** 在未连接企业系统的源码副本中安装 `.[mcp]`，运行 `python -m starter demo`。用结果中的 `comparison.json` 检查只查旧依据、原表完整重算、AGL 接原表三组。Memory 是单独运行的外部对照，没有捆绑到产品里。

1. 另建空目录，使用 Node 24，在目录内安装 [官方 Memory 2.2.4](https://www.npmjs.com/package/@modelcontextprotocol/server-memory/v/2.2.4)。使用 stdio 服务和一个新的绝对路径 `MEMORY_FILE_PATH`，只存公开模拟数据。服务端和客户端版本见计时样本。
2. 对每版制度，使用 [desk.prepare](../../../research/handoff/desk.py) 的 `T` 方式加载现有规则表，逐份调用 `Case.suggest`。第一版结果以工单号为实体名，类型为 `order`，每条观察是 JSON 字符串 `[版本号, {source,action,desk,tool}]`。用 `create_entities` 一次写入 25 个实体，退出进程。
3. 新进程用 `open_nodes` 按名称读取 25 个实体，与原记录逐字段比较。外部程序按第二版规则重新计算全部工单，只给发生变化的 9 单用 `add_observations` 追加观察。再次退出并从新进程读取。两个时点都由客户端选版本号最大的观察。最后才用[既有答案](../../../research/handoff/expected.json)核对条款、动作、接单台和工具。两个时点分别有 16 份和 25 份符合新制度。
4. 对照完整重算的作用。第一种用法直接沿用旧记录，第二种额外提供更新程序和当前结果。Memory 在两种用法中都正确保存数据。AGL 也必须由业务源提供完整重算，无法自己推断新规则。

**单次耗时。** 在本地保持两个 MCP 进程和客户端连接。读取已同步的 Q196 节点时有两版观察。AGL 使用[默认样例](../../../starter/orders.json)中的两张授权单和本地 SQLite。每轮依次测量下列操作，预热 3 轮后记录 50 轮，单客户端串行，不含创建客户端和服务初始化。

| 样本字段 | 计时范围 |
| --- | --- |
| `source_load` | 预先创建 [Source](../../../starter/source.py) 实例，调用 `load("Q196")`，重读配置和数据，映射为授权记录 |
| `memory_open` | `open_nodes` 仅传名称列表 `["Q196"]`，取得响应。外部同步和解释版本不计时 |
| `agl_get` | `get_context` 传 Q196 和 `expand=false`。每轮生成新运行号并保存记录 |
| `agl_recheck` | 立即用本轮运行号调用 `recheck_context`。核对返回与本轮读取相同 |
| `agl_pair` | 从本轮读单开始到复查结束。只对每轮合计取分位数 |

计时器为 `time.perf_counter`，MCP 调用计至 Python 客户端取得结构化内容。时间以毫秒保存到小数点后三位。另记一次 AGL 服务启动至列出工具的耗时，单独测一次展开原文和一次拒绝。另用 `cProfile` 在 1 次预热后记录同一 [Gateway](../../../starter/gateway.py) 连续 10 次 `get_context`，统计 SQLite 提交时间，不含 MCP 传输。该组只用来定位本机耗时，不能外推到其他存储与网络环境。
