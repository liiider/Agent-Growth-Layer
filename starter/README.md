# AGL 企业接入套件

**让接手人或 Agent 在新会话里知道工作进度、当前做法和依据。** 典型场景是客服把订单交给复核员，期间制度或工单状态发生变化。各岗位共用同一条流程，各自在授权范围内重新取数。

## 先看一张单

[Windows x64 试用版与校验文件](https://github.com/liiider/Agent-Growth-Layer/releases/tag/starter-v0.6.0-preview.1) · [源码与测试](https://github.com/liiider/Agent-Growth-Layer/tree/starter-v0.6.0-preview.1)

打开 [index.html](index.html)，选择 Q196。昨天可以登记替换。今天原条款仍有效，但一条优先级更高的新规则要求合单调货。切换 Q503 和 Q112，看看哪些工作应暂停、哪些应该继续。页面是离线回放，切换工单不会调用企业系统。

点击“打印一页说明”，可以把当前选择的工单、三组对照和接入条件一起保存成 PDF。建议使用 A4 纵向，关闭浏览器页眉和页脚。

**适合试点**的工作有明确交接、条件会变化、能够按权限重读原单。只需要找文档时先用搜索。只需要记偏好时先用记忆库。原系统已经统一复查、记录依据与处理结果时，优先继续使用它。

## 三种入口

| 要做的事 | Windows 解压版 | 仓库源码版 |
| --- | --- | --- |
| 验证产品机制 | 双击 `demo.cmd` | 在仓库根目录运行 `python -m starter demo` |
| 读取当前工单 | `.\runtime\python.exe -m starter get Q196` | `python -m starter get Q196` |
| 接入 Agent | `.\runtime\python.exe -m starter mcp-config` | `python -m starter mcp-config` |

解压版在支持 64 位 Python 3.12 的 Windows 主机上运行，先完整解压到可信、可写的独立目录。源码版需 Python 3.11 或更高版本，在仓库根目录执行 `python -m pip install -e ".[mcp]"`。以下命令统一以解压版为例。

### 1. 复跑演示

```powershell
.\runtime\python.exe -m starter demo
```

只使用随包虚构工单。9 个独立进程完成两轮交接和一次旧建议复查。核对 50 次处理中的 49 次接单、1 次暂停。查看 `recheck` 的三行，`missed` 代表漏掉的失效工单，`false_blocks` 代表误拦。逐单结果和三组对照分别写入新建的 `starter/.agl/demo-*/report.json` 和同目录的 `comparison.json`。双击版使用 `demo --summary` 显示中文摘要。

原规则表已能全部算对。AGL 额外提供跨岗位重读、版本复查和回执关联。演示验证这些机制，无法据此推算部署成本、员工节省时间或模型提分。

### 2. 看一份真实返回，再改配置

```powershell
.\runtime\python.exe -m starter doctor
$r = .\runtime\python.exe -m starter get Q196 --expand | ConvertFrom-Json
$r.context
.\runtime\python.exe -m starter recheck $r.run_id
```

Q196 的 `context.policies.rule` 应为“D2@2 · 合单调货”。加上 `--expand`，依据中还应出现核对仓库编号、可用库存和客户确认记录的原文。上一个岗位的个人备注不会出现在结果里。

在演练副本中把 `starter/orders.json` 里 Q196 的 `decision.hold` 改为 `true`。保留旧运行号，重新执行最后一行。旧建议应被拒绝。再次读取 Q196 会得到 `blocked`。另一张单 Q112 仍然可读。改回演示数据后重新读取即可。演示回放独立于这份配置。

**读写边界。** 只将 `ready` 响应中的 `context` 交给执行者。`blocked` 和任何错误都应停止本步并交回原系统核实。命令返回 0 表示正常，1 表示暂停或演示未通过，2 表示配置或请求无效，3 表示资料改变或不可用，4 表示无权访问或找不到，5 表示本地存储问题。Agent 只能读和复查，不能提交、审批或认定成功。

### 3. 连接自己的系统

维护者为一个受信任的执行身份准备一份独立目录。修改 `starter/config.json`，限定组织、流程、人员、岗位和可读单号。调整 `fields` 右侧的点分路径，例如将 `"progress": "order.progress"` 换成 `"progress": "ticket.current"`。字段路径只读 JSON 对象，不执行脚本。配置变化后重启接入进程。

| 你的系统要提供 | 映射后的字段 | 约定 |
| --- | --- | --- |
| 组织与本单 | `workspace`、`workflow`、`subject` | 与绑定范围一致。工单号是字符串 |
| 接手人授权 | `actor`、`role`、`allowed`、`grant` | 原系统认可的人员、岗位、布尔权限和授权版本 |
| 当前状态 | `version`、`progress`、`fact`、`valid_until` | 工单版本、进度、核实的事实、带时区的有效期 |
| 当前决策 | `rules`、`rule`、`hold`、`action`、`basis` | 规则集版本、适用条款、布尔暂停标记、动作和依据。缺少动作或依据会暂停 |
| 可选原文 | `guide` | 经授权的一段原件，含 `origin`、`title`、`detail`。若附 SAG-Wiki 协议 2 的 `hits`，仅展开路径、标题和原文完全一致的命中 |

人员与流程编码使用小写字母开头的短英文标识。三个版本均使用稳定的字符串编号，变更时更新。不要把临时请求号当版本。示例的远期有效日期仅为离线演示。生产应使用原系统给出的真实有效期。单次输入上限 1 MiB，`budget` 控制返回正文的 UTF-8 字节数。

- **本地 JSON** 选 `"source": "json"`。按 `orders.json` 的格式导出以单号为键的对象。该文件只用于本地演练或已隔离的授权快照。每次调用都会重新读取。
- **HTTPS** 选 `"source": "https"`。用宿主密钥管理配置 `AGL_CONTEXT_URL` 和 `AGL_CONTEXT_TOKEN`。地址是固定 HTTPS 端点，不带查询、账号和片段。套件发出 `GET ?subject=Q196`，凭据只放在 Bearer 请求头。服务返回 200 和未压缩的 `application/json`，内容为 `orders.json` 中单张工单对应的对象。拒绝访问、错误、重定向或上游不可用时停止，不改用本地示例。

内网使用企业证书时，可由启动进程设置 `AGL_CONTEXT_CA_FILE`，指向企业维护的 PEM 信任证书包绝对路径。该配置替代默认信任列表，保留主机名和证书校验。证书包变更后重启。保持默认配置可使用 [HTTPX 的默认证书](https://www.python-httpx.org/advanced/ssl/)。套件不自动继承环境代理。

**可以只改配置的前提**是已有接口能返回一份授权、一致、含有效版本的当前判断。多个系统各自保存数据时，企业需在受信任的服务端先聚合。企业规则表负责重算所有适用条款，AGL 负责组装和复查。对外接口必须自己校验身份，不能依赖本地配置文件进行服务器授权。

### 4. 给 Agent 调用

运行 `mcp-config`，把输出合并到客户端已有的 MCP 配置。重启后应只发现两个工具。源码版客户端需支持工作目录 `cwd`，解压版使用包内运行时。移动安装目录后重新生成配置。凭据由启动进程注入，不写入 Agent 提示、示例文件或共享配置。

| 工具 | 示例参数 | 何时调用 |
| --- | --- | --- |
| `get_context` | `{"subject":"Q196","expand":false}` | 新会话或换人时，用接手人的身份按单号读取。需要原文才设为 `true` |
| `recheck_context` | `{"run_id":"上次返回的运行号"}` | 同一身份在原工作区复查旧建议。发生冲突后放弃旧建议，重新读取 |

进程不允许工具调用方指定身份、文件路径、地址或令牌。使用不同的 OS 账户、目录权限或容器隔离不同执行身份。能直接读写目录或执行任意 shell 的进程可以绕开只读工具边界。请限制 Agent 对配置、凭据与本地运行记录的访问。`starter/.agl/` 包含本机工作记录，按企业数据管理。对外分发时只使用未接过业务数据的原始包。

## 怎样从只读走向实际办理

业务写入仍由宿主在同一事务内核对当前动作、工单、授权、制度版本和时效。在真实宿主里使用 Python SDK 的 `adopt` 关联采用的依据，独立队列用 `attest` 报告接单或退回。示例见 [礼品卡宿主](https://github.com/liiider/Agent-Growth-Layer/blob/b4b7176/examples/context_handoff.py)。接单只证明下游收到任务。

先用一条流程比较原做法和试点做法。两组使用相同权限和资料，交接按完整工单计数，包括转人工、未结与失败。检查有无越权或过期误用、有效接单率和退回率。扣除接入与维护成本后，每百次交接净节省工时为正且质量不下降，才值得扩展。
