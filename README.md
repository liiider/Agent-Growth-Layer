# Agent Growth Layer · 企业 Agent 的上下文交接

**换一个人、一个 AI，或者开一个新会话，只给工单号，也能按当前权限接着办。**

AGL 把企业已有的工单、授权和规则判断接到统一的只读接口。接手时重新取数，沿用昨天的建议前再查一次。业务系统继续负责规则计算、审批和写入。

[竞品、效果与性能](docs/competitive-assessment.md) · [给智能体的说明](skills/agl-handoff/SKILL.md) · [接入真实数据](starter/README.md) · [Python SDK 示例](examples/context_handoff.py)

> **当前可用的是 V0.6 工单交接。** V0.7 计划支持 GitHub PR 交接，按当前版本说明哪些检查可复用、哪些待补查。见[交付目标](PRD.md)、[五类系统接入设计](docs/architecture/README.md)和[验收口径](docs/prd-coverage.md#v07-验收口径)。下方安装提示仍用于 V0.6。

## 把这段话发给你的智能体

适用于能访问 GitHub、运行终端并修改当前项目的编程智能体。首次试用需要 Git、Python 3.11+ 和可用的 Python 依赖源，无需模型 API 密钥。

```text
请在当前项目安装 AGL 只读工单助手。
按 https://github.com/liiider/Agent-Growth-Layer/blob/starter-v0.6.0-preview.1/skills/agl-handoff/SKILL.md 操作。
只用虚构数据和独立环境，保留已有配置，不改全局设置。
让新会话能按工单号接手和复查。验证一次正常读取、一次复查和一次拒绝。
告诉我哪些功能已生效，哪些还需要重启或授权。
```

安装会在当前项目建立隔离环境。支持项目技能的客户端可按任务触发，支持 MCP 的客户端可注册两个只读工具。只有终端时可用同等命令。**安装不会自动接通企业系统、读取全部聊天或改变模型权重。**

重新加载客户端，开一个新会话，发这句话。

> 接手模拟工单 Q196。上一班说要登记替换，请按当前信息复查，告诉我下一步和依据，先不要执行。

预期答复是“客户已同意换货。按 D2@2 应合单调货。先核对备用仓可用量，再交调度南台。尚未实际调货。”

**为什么变了？** 昨天引用的 D3 条款仍然有效。今天企业放宽了优先级更高的 D2 条款，导致同一张单要改派。只检查旧引用还在不在，会漏掉这次变化。

## 智能体实际做了什么

| 时机 | 调用 | 得到什么 |
| --- | --- | --- |
| 换人、换岗或开始新会话 | `get_context({"subject":"Q196"})` | 按接手人的身份重读进度、事实、当前动作和依据。需要原文时加 `expand=true` |
| 同一身份准备沿用建议 | `recheck_context({"run_id":"上次的运行号"})` | 再读一次。建议仍适用就继续，冲突时丢弃旧建议，资料不足或无权时停下 |
| 需要实际提交和确认 | 企业应用接入 [Python SDK](sdk/python/agent_growth/context.py) | 提交时由业务系统核对版本，关联采用的依据和下游接单、退回或冲正回执 |

接手者用自己的身份和工单号读取。上一个人的运行号、聊天记录和私人备注都不是授权凭证。工具是否被调用取决于客户端和指令，关键操作必须在业务系统强制校验。

## 哪些团队值得用

- **售后轮班**。受理后礼品卡发生核销，下一班改查余额账本和冲正记录。若仍未核销，继续查购卡支付记录。
- **跨岗位复核**。转寄渠道停用时暂停转寄，其他符合条件的运费复核照常继续。
- **多个 Agent 共用同一流程**。团队维护一份授权接口和字段映射，换一个客户端仍用同样的读单、复查约定。

只想记住用户偏好，优先看 [Mem0](https://docs.mem0.ai/core-concepts/how-it-works)。只想检索文件，优先看 [SAG-Wiki](https://github.com/Zleap-AI/SAG-Wiki)。现有系统已在交接时统一核权、重算并追溯结果，继续沿用即可。

**AGL 最值得比较的是自己写一层接口的成本。** 如果已有系统能按身份返回一致的工单快照和规则判断，改[字段映射](starter/config.json)即可试点。若权限、订单和制度分散，仍需企业先在可信服务端聚合。[查看逐项对比和本机测量](docs/competitive-assessment.md)

## 已验证到什么程度

在[25 张虚构工单](research/handoff/README.md)上更换制度，有 9 份旧建议需要改变，另外 16 份应保留。

| 复查方式 | 应拦的 9 份中漏了几份 | 应保留的 16 份中误拦几份 |
| --- | ---: | ---: |
| 只查原引用和动作 | 4 | 0 |
| 原规则表完整重算 | 0 | 0 |
| AGL 接入原规则表 | 0 | 0 |

**AGL 与完整重算打平。** 实测 [MCP Memory](https://github.com/modelcontextprotocol/servers/tree/main/src/memory) 也能读回全部旧记录。外部程序重算并更新 9 份后，取最新版本同样全对。AGL 把按身份读取、复查和追溯做成多个岗位可复用的流程，代价是本机需要保存运行记录。[看同机耗时与适用范围](docs/competitive-assessment.md)

两版制度下共 50 次跨进程办理，49 次接单、1 次暂停。接单只表示下游收到任务。暂无真实企业工时或通用模型准确率提升的证据。[逐单验收](docs/testing/v0.6/README.md)

## 开发者从源码运行

在本版本仓库根目录、独立 Python 环境中执行。每条命令都能在新进程运行。

```sh
python -m pip install -e ".[mcp]"
python -m starter doctor
python -m starter get Q196 --expand
python -m starter mcp-config
```

复制实际返回的运行号，执行 `python -m starter recheck 运行号`。运行 `python -m starter demo --summary` 复现上表。更多细节见[安装步骤](skills/agl-handoff/references/install.md)和[接入架构](docs/architecture/v0.6.md)。

<details>
<summary>用 Python SDK 跨进程接手礼品卡工单，验证业务写入和回执</summary>

### 用新会话接手一张工单

在仓库根目录用 Python 3.11 或更高版本运行。每条命令启动独立进程。每次演练选一个新目录，不需要模型、搜索服务或 API 密钥。

```powershell
python -m pip install -e .
python -m examples.context_handoff data/gift-01 intake
python -m examples.context_handoff data/gift-01 redeem
python -m examples.context_handoff data/gift-01 review
python -m examples.context_handoff data/gift-01 confirm
```

复核时应得到 `pending` 和 `balance`。换目录跳过 `redeem`，应得到 `pending` 和 `paid`。队列确认后变为 `accepted`，重发同一回执只记一次。这里的接单只表示进入复核队列，示例没有退款权限。

把[示例宿主](examples/context_handoff.py)的 `read` 换成企业的授权读取，在实际提交处同时核对工单、规则和授权版本。仅把 `Packet.text` 与允许的工具给执行者。详见[接入约定](docs/architecture/v0.6.md)。

执行 `python -m scripts.verify_context data/replay-01` 可用[既有虚构工单](research/handoff/README.md)复跑两版制度下的 50 次交接。[验收报告](docs/testing/v0.6/README.md)列出例外、暂停和旧建议复查结果。没有企业工时或生产收益数据。

</details>

[V0.6 产品范围](docs/archive/prd-v0.6.md) · [验收与构建](docs/handoffs/2026-12-20-enterprise-starter.md) · [文档目录](docs/index.md) · [可选离线包](https://github.com/liiider/Agent-Growth-Layer/releases/tag/starter-v0.6.0-preview.1)

[旧版开发者预览](docs/archive/developer-preview-v0.5.1.md) · [历史研究](docs/testing/v0.5.1/README.md) · [参与贡献](CONTRIBUTING.md) · [MIT 许可证](LICENSE)
