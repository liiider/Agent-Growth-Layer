# Agent Growth Layer · 企业上下文统一管理

企业把一份退换货手册接入 AGL，客服和售后就能按各自的权限查到同一份原件、当前版本和修订记录。客户偏好可以只交给客服。新增 Agent 时，关联已有来源即可，手册只同步一次。

**0.8.0a5 管理界面预览**　[部署 AGL Studio](docs/deployment.md) · [接入指南](docs/intake.md) · [产品建设](PRD.md#产品建设主线) · [开源生态](PRD.md#开源生态主线) · [架构](docs/architecture/README.md) · [验收与限制](docs/prd-coverage.md) · [上游贡献](docs/upstream.md) · [旧版独立工程](archive/v0.7/README.md)

![AGL Studio 来源管理页，示例手册供两个 Agent 共用，记忆仅关联客服](docs/studio.png)

上图使用模拟来源。管理员可接入来源、查看同步进度、暂停或停用接收，分别管理 [Agent 关联](docs/intake.md#多个-agent-共享同一来源)和成员读取权限。成员用自己的 OpenViking 个人密钥登录，在上下文目录里按来源或 Agent 查阅资料。

## 部署 AGL Studio

准备启用目录 ACL 的 OpenViking 和来源只读凭据。在本分支根目录执行以下命令。首次部署时，复制样例并按[部署说明](docs/deployment.md)填写服务地址、账号和密钥。已有环境文件请保留。

```powershell
Copy-Item deploy/studio.env.example deploy/studio.env
# 填好 deploy/studio.env 后启动
docker compose -f deploy/compose.yaml up -d --build
```

打开 [本地工作区](http://127.0.0.1:8765)，依次进入“成员权限”和“来源管理”。也可以安装[内置界面的 wheel](docs/deployment.md#从-wheel-启动或沿用旧工作区)。当前每个工作区运行一个进程，服务已包含定时同步，无需另开 `agl sync watch`。

[双身份实连](docs/prd-coverage.md#p4-管理界面与部署)使用独立的 OpenViking、RAGFlow 和 Mem0 OSS 服务。服务离线期间，测试发布者把手册从 21 天改为 28 天。重启后，客服和售后都读到了第 2 版，只有客服能看到改为语音的客户偏好。Dify 会话和 Langfuse 运行记录目前只测过模拟响应。

## 单独使用命令行

使用 Python 3.11+ 和独立虚拟环境，在本分支仓库根目录安装。仅安装源码时不会自动构建浏览器界面。客户端使用官方 `openviking-sdk==0.1.26`，独立服务基线为 OpenViking 0.6.0。已有实例无需重装，客户端无需模型密钥。

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install .
Copy-Item workspace.example.json workspace.json
```

复制配置只需做一次，已有文件请直接编辑。以下命令假定已激活这个环境，也可用 `.\.venv\Scripts\agl.exe` 代替 `agl`。

### 管理员配置一次

1. 在 OpenViking 使用 `api_key` 模式，按[账号配置](https://github.com/volcengine/OpenViking/blob/v0.6.0/docs/zh/reference/api/admin.md)启用 `acl.enabled`，准备专用的共享子目录。禁止把根目录当作工作区目标。
2. 配置[目录 ACL](https://github.com/volcengine/OpenViking/blob/v0.6.0/docs/zh/reference/api/acl.md)。例如将 `viking://resources/support` 设为 `restricted`，给 `user:alice-ov` 授予 `manage`，给 `user:bob-ov` 授予 `read`。新目录需先完成服务端的目录索引。管理员用 `client.acl_get("viking://resources/support")` 核对 `effective_entries` 后再放资料。若仍包含 `user:*`，先检查服务端嵌入配置和索引任务。写入者需要能查看实际 ACL，通配符、未映射的用户和组授权会阻止写入。账号管理员仍有上游固有的共享区管理权限。
3. 编辑[配置样例](workspace.example.json)的副本，填入服务地址、账号、工作区、目录、密钥环境变量名和成员映射。成员名对应 `user` 指定的 OpenViking 个人账号。只有显式设为 `true` 的 `private` 和 `write` 才开放本人的私有区和共享写入。远端使用 HTTPS，本机回环地址可使用 HTTP。
4. 由宿主保护配置，每位成员只注入本人的普通用户密钥到 `AGL_OV_KEY`。管理员为宿主设置 `AGL_WORKSPACE` 指向配置的绝对路径。也可以显式传入 `agl --config <可信配置路径> doctor`。配置决定密钥发送到哪里，不能从不可信项目或对话加载。

```powershell
$env:AGL_WORKSPACE = (Resolve-Path -LiteralPath .\workspace.json).Path
agl doctor
```

`doctor` 只读检查，显示成员、服务和 SDK 版本、四个可读范围及写入权限。下列命令可以分别在新进程运行。新终端需由宿主提供相同的环境变量。

## 持续接收已有系统的变化

在可信主机上，按[来源接入指南](docs/intake.md)配置单独的普通同步账号。从[完整样例](workspace.sync.example.json)中只保留企业需要的来源。未配置 `sync` 的工作区保持原有行为。

接入 [RAGFlow 数据集](docs/intake.md#接入已有-ragflow-数据集)和 Mem0 OSS 后，可以用下面的命令单独运行同步进程。

```sh
agl sync status
agl sync watch
```

`watch` 在前台立即回填，此后按来源独立轮询。另一个受信进程可以查看进度或暂停某个来源。成员视图由受信宿主注入当前成员的个人密钥和来源授权，**不得将同步账号密钥交给成员**。

```sh
agl inbox --source handbook
agl inbox --agent support
agl inbox --agent after-sales
agl show handbook document:policy --agent after-sales
```

用列表里的 `source` 和 `key` 替换样例值。授权失效、原件已变或无法确认当前内容时，旧副本停止展示。同步使用隔离的私有目录，手工保存的共享资料仍按工作区目录 ACL 读取。

## 查找并打开上下文

```sh
agl list shared
agl list shared policies
agl open shared policies/returns.md
agl list resources
agl list memories
agl open memories preference.md
agl list sessions
agl open sessions demo
```

用实际返回的 `path` 替换示例路径。共享区以配置目录为根，`resources`、`memories` 和 `sessions` 分别指当前成员的私有资源、记忆和会话。目录每页最多 100 项，若 `next_offset` 非空，带 `--offset` 继续。会话默认返回服务的当前上下文，可能受令牌预算限制；已知存档号可用 `agl open sessions demo --archive archive_001` 读取指定存档。

## 保存一份获准共享的资料

下例中 `kb` 表示知识库实例，`refund` 是原件的稳定代号。准备两份有权复制给该目录全部读者的 UTF-8 文本，按原件版本提交。链接仅用于回查，AGL 不请求该地址。

```sh
agl save kb refund --version 1 --original https://kb.example.org/rules/27 --file v1.md
agl save kb refund --version 2 --original https://kb.example.org/rules/27 --file v2.md
agl open shared support--kb--refund.agl.json
```

换成读者的独立终端运行最后一条命令。应看到 `original`、`version: 2`、第二版正文和两条 `history`。已知原件更新时间时加 `--updated-at 2026-12-26T09:00:00+08:00`。代号使用小写字母、数字和单个连字符，版本采用递增正整数。相同版本和内容重复提交返回 `unchanged`，不同内容或倒退版本返回 `conflict`。

仅获准共享链接时，使用独立的引用记录。原件链接须为不含凭据、查询参数或片段的 HTTPS 地址。

```sh
agl save kb handbook --version 1 --original https://kb.example.org/handbook --reference-only
```

手工保存的引用不接收正文，也不会清除已保存的历史快照。`save` 适用于明确批准共享的资料。需要跟踪来源授权变化时，请使用上面的来源接入流程。

## 排查与停用

| 结果 | 处理 |
| --- | --- |
| `available` / `empty` / `partial` | 有可见项、该范围无可见项、当前页无可见项但仍有下一页 |
| `disabled` | 该成员未启用此范围 |
| `credentials` | 核对个人密钥注入和有效期 |
| `forbidden` / `not_visible` | 检查账号、成员映射、私有区开关、目标目录与服务 ACL。后者也可能是路径不存在 |
| `unavailable` | 检查服务、网络或响应格式。写入结果不明时先打开目标核对 |
| `invalid` / `conflict` | 检查参数、配置或原件版本，冲突后先看已有记录 |

用 `agl sync disable handbook` 停用指定来源，或停止前台 `watch` 进程结束整轮调度。停止进程仍允许按当前授权读取。退役工作区时撤下配置和密钥，在 OpenViking 撤销访问权，并按保留政策处理远端副本与快照。不要将不同成员的命令输出写入共享日志。

## 历史版本

[V0.6 工单交接](archive/v0.7/starter/README.md)和 [V0.7 PR 复核](archive/v0.7/README.md)完整保存在 `archive/v0.7/`。进入该目录，在另一套独立 Python 环境中按旧版说明安装，否则同名命令会相互覆盖。旧版无需安装 OpenViking。

[项目复盘](docs/project-lessons.md) · [开发与验证](CONTRIBUTING.md) · [MIT 许可证](LICENSE)
