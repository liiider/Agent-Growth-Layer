# Agent Growth Layer · 换人或换 Agent，按编号接手工作

**V0.7 先解决一个具体问题。换人复核 GitHub PR 时，只给编号，就能按当前权限查明哪些检查已通过、哪些要等、哪些旧结果已经失效。**

开发者和复核人各自读同一份检查清单。AGL 核对提交、工作流版本和作业轮次，给人一份简报，给 Agent 一份带原始链接的结构化结果。准备沿用旧判断时再读一次。GitHub 全程只读，无需模型密钥、向量库或自建聚合接口。

[20 张真实 PR 的结果与成本](docs/testing/v0.7/README.md) · [如何安装和停用](skills/agl-handoff/references/github.md) · [与现成工具的差异](docs/competitive-assessment.md) · [V0.7 架构与边界](docs/architecture/v0.7.md) · [V0.6 工单](starter/README.md)

**V0.8 正在规划企业上下文统一管理。** 先集成 OpenViking 官方 Python SDK，再让企业为已有来源配置一次，自动回填历史并持续同步记忆、知识、会话和执行记录。下方安装说明仍适用于 V0.7。[五阶段路线图](PRD.md#五阶段路线图) · [整体架构](docs/architecture/README.md) · [验收口径](docs/prd-coverage.md#v08-验收口径)

## 把这段话发给你的智能体

适用于能够运行终端并安装项目依赖的智能体。以下授权范围只覆盖公开样例。

```text
请在当前项目独立环境试用 Agent Growth Layer V0.7，保留已有配置，不做全局安装。
按 https://github.com/liiider/Agent-Growth-Layer/blob/codex/enterprise-context-v0.7/skills/agl-handoff/SKILL.md 的 GitHub 接入步骤执行。
只读 mainmatter/mainmatter.com 的 PR #2921。只授权样例复核人。
核对工作流 373261 和指南指定的文件版本，只确认 Performance、Crawl Links、Gravity 三项源提交检查。
不要执行 PR 代码、写 GitHub 或索取令牌。验证一次读取、一次复查和一次越界拒绝。
若支持项目级 MCP，保留现有条目并接入这两个工具。说明实际已验证的能力、尚需重载的步骤及如何停用。
```

**安装后能做什么？** 客户端重载后，在新会话发“接手 PR #2921，哪些检查仍有效？给出作业链接，只读核对。” 也可以直接运行 `agl-pr --home .agl/review get 2921 --summary`。应以实时结果为准。[验收当日的这张 PR](https://github.com/mainmatter/mainmatter.com/pull/2921) 已合并，Performance 和 Gravity 通过，Crawl Links 失败。AGL 仅展示历史，不能用合并状态补成三项通过。

| 何时用 | Agent 的调用 | 返回值怎样读 |
| --- | --- | --- |
| 换人或开新会话 | `get_context({"subject":"2921"})` | 新运行号、当前版本、检查清单、依据及下一步。需要核准原文可加 `expand=true` |
| 同一身份沿用旧简报 | `recheck_context({"run_id":"本人运行号"})` | 重查来源。变化时停止沿用，按编号重取。撤权或资料不足时不发正文 |

`ready` 表示可以读这份简报。`context.complete` 只表示已确认的检查项都找到了成功证据。**AGL 没有批准、合并或重跑权限，也无法拦截绕开它的写入。** 换到自己的仓库前，维护者须核准检查项并分别绑定使用者。客户端是否自动调用工具，取决于其项目配置。

## 什么时候值得接

| 团队需要 | 建议 |
| --- | --- |
| 一个人偶尔查看 CI 是否通过 | 直接用 GitHub Checks 或 `gh pr checks`。已有简单脚本就沿用 |
| 几个岗位和 Agent 轮流接手，需要同一清单、运行号复查和每项来源 | 试用 `agl-pr`。开发者先看待补项，复核人先看覆盖数和核准的工作流版本 |
| 记住偏好、搜索文件或执行审批 | 由原记忆、检索或审批系统处理。AGL 可读取授权线索，不代替这些系统 |

**实际对比。** 同一公开仓库连续 20 张 PR，两个时点共 120 个作业状态，AGL、GitHub 可见字段和简单脚本的结果一致。20 份已经变化的旧简报都被拦下。第 6 分钟的额外核对中，38 项到交接时保持不变，22 项更新。

**为什么还要核对证据？** [PR #2926](https://github.com/mainmatter/mainmatter.com/pull/2926) 部分重跑后，三项检查在三轮中出现 9 个作业号。AGL 追到首次执行的 3 份原始结果，重复接收后仍只记 3 份回执。[逐轮证据](docs/testing/v0.7/README.md#一个确实影响产品设计的问题)

只看状态，简单脚本更省。在线对照经同一 GitHub CLI 转发，单次读取请求中位数为脚本 3 次、AGL 10 次。样本在第二时点都失败于同一作业，未证明准确率或净人时优势。清单由试验指定，与仓库真实合并条件分开。[逐单数据、首次失败和完整计时](docs/testing/v0.7/README.md)

## 从源码安装 V0.7

在本分支仓库根目录和独立 Python 3.11+ 环境中执行。对接自己的仓库需另选宿主目录。

```sh
python -m pip install ".[mcp]"
agl-pr --home .agl/review discover mainmatter/mainmatter.com 2921 --guide README.md
```

核实候选后执行 `confirm`，再用 `get`、`recheck` 或 `mcp-config`。[完整命令与身份隔离](skills/agl-handoff/references/github.md) · [V0.7 PRD](docs/archive/prd-v0.7.md) · [验收清单](docs/prd-coverage.md#v07-验收口径)

## 原有工单和 SDK

V0.6 的工单入口、HTTPS 字段映射、Python SDK 和两个只读工具继续可用。工单由业务系统按权限提供当前规则判断。用 [25 张虚构工单](docs/testing/v0.6/README.md) 验证两版制度时，9 份旧建议需变化，16 份保持不变。AGL 与完整重算都没有漏拦或误拦。

<details>
<summary>复跑模拟工单 Q196</summary>

在本版本仓库根目录、独立 Python 环境中执行。每条命令都能在新进程运行。

```sh
python -m pip install -e ".[mcp]"
python -m starter doctor
python -m starter get Q196 --expand
python -m starter mcp-config
```

复制实际返回的运行号，执行 `python -m starter recheck 运行号`。运行 `python -m starter demo --summary` 复现工单对照。更多细节见[安装步骤](skills/agl-handoff/references/install.md)和[接入架构](docs/architecture/v0.6.md)。

</details>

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
