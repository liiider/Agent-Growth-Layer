# 交付目标与验收记录

## V0.8 验收口径

[产品建设](../PRD.md#产品建设主线) · [开源生态](../PRD.md#开源生态主线) · [统一管理架构](architecture/README.md) · [V0.7 已验证范围](../archive/v0.7/docs/prd-coverage.md#v07-验收口径)

**[0.8.0a15](https://github.com/liiider/Agent-Growth-Layer/releases/tag/v0.8.0a15) 支持[个人资料转入共享](#2026-12-29-个人资料转入共享)、[本机启动引导](#2026-12-29-本机启动引导)、[文件直达与交接](#2026-12-29-文件直达与交接)、[读者续用与撤权](#2026-12-29-读者续用与撤权)、[本机首次共享](#2026-12-29-本机首次共享)、[常用文件导入](#2026-12-28-常用文件导入)和[个人资料交接](#2026-12-28-个人资料交接)，沿用 [P4 管理界面与部署预览](#p4-管理界面与部署)。** OpenViking、RAGFlow 和 Mem0 OSS 使用独立服务，Dify 和 Langfuse 仍用模拟响应。[P5 真实企业试用](../PRD.md#p5-真实企业试用)仍待独立团队参与。

旧路线的第一、二阶段对应 P1、P2，第三至第五阶段对应 E1、E2、E3。原第四阶段补做的双源实连计入 P2，相关 PR 计入 E1，同步提议计入 E2。下文保留各次交付时的版本和证据。

### P1 连接并管理 OpenViking 上下文

| 场景 | 交付条件 |
| --- | --- |
| 配置一次 | 管理员按说明连接已有实例，限定工作区和目标目录。重启后配置仍可用。能区分服务故障、凭据失效、范围未授权和授权范围内无数据 |
| 浏览与更新 | 授权成员能从统一入口打开已有资源、记忆和会话。在指定目录保存一份获准的资料，再更新同一对象。重新打开后可核对来源、原件、当前版本和变更记录，无需先做摘要或检索 |
| 隔离与兼容 | 换身份或工作区后按当前权限展示。撤权或无法确认权限时，正文和受限元数据均不可见。诊断不含凭据。未启用集成时，V0.6、V0.7 仍可独立使用 |

#### 2026-12-26 工作区实连

**实连。** Windows、Python 3.12.10、AGL 0.8.0a1 wheel、官方 `openviking-sdk` 0.1.26、独立 `openviking` 0.6.0。运行[实连脚本](../tests/live_openviking.py)，每次 CLI 调用都是新进程。使用本地存储、虚构账号和测试文本。目录初始化的嵌入端点用本机固定向量代替，真实服务负责鉴权、ACL、存储与会话。未评估检索效果。

- 写入者通过 `doctor`，私有资源目录显示 `empty`。分别列出并打开共享手册、私有记忆和会话。另一位成员看不到前者的记忆和会话。
- 同一原件保存第 1 版再更新到第 2 版。读者重新打开后读到第二版正文、原件链接及两条历史。撤销读者目录权限后，原路径返回 `forbidden`，没有正文或原件信息。错误密钥返回 `credentials`。
- 首次准备测试目录时，嵌入服务不可用，创建请求成功但生效授权仍然过宽，写入被拒。配置可用的测试端点并等服务完成目录索引，核对实际授权后才放入示例资料。此步骤只用于准备测试环境，产品不自动改权或重试。

**模拟和兼容。** [20 个测试](../tests/test_workspace.py)经官方 SDK 使用模拟 HTTP 响应，含分支覆盖率 88%。覆盖工作区切换、重复与冲突、仅引用、目录边界、服务故障及诊断脱敏。[归档工程](../archive/v0.7/README.md)在未安装 OpenViking SDK 的独立环境中运行 `python -m starter doctor` 和 `agl-pr --help`，相关打包、工单、复核测试共 30 个通过。

**边界。** 本版要求管理员提供可信配置，使用个人 API 密钥、显式用户 ACL、递增版本号和 UTF-8 文本或获准引用。未接企业身份平台和实际来源，未承诺源端自动撤权、企业工时收益或完整会话导出。

### P2 让企业来源持续同步

以已有记忆库和知识库为例，管理员分别授权后，AGL 自动接收两边的历史资料。更新一条偏好并修订一份手册，无需重新配置或指定工作编号。每个来源按其声明的能力单独交付。

| 场景 | 交付条件 |
| --- | --- |
| 历史与增量 | 能找到各来源独有的材料和原件位置。新记录和修订按配置自动进入，保留版本和同步时间。仅能导入快照的来源明确显示为一次导入 |
| 中断和重试 | 同一批重复投递不重复建档。中断后从已确认的位置继续。限流、缺页或授权失效时显示最后成功时间、未覆盖范围和可执行的恢复动作 |
| 跨系统关联 | 有明确映射的记录可从同一 Agent 查看，保留各自出处。同名但未关联的记录可在各自来源找到，不自动合并。不同租户的相同编号互不影响 |
| 撤权、删除和停用 | 受影响的内容和关联入口停止对外提供，副本依保留策略处理。不能确认删除或权限变化时明确提示并限制访问。停用后该源无新请求，独立来源继续同步，原系统不被改写 |

#### 2026-12-26 首次交付

**持续接收。** 使用 Windows、Python 3.12.10、AGL 0.8.0a2 wheel、官方 SDK 0.1.26 和独立 OpenViking 0.6.0。一个前台进程同时接收两处来源。测试发布者在第一轮完成后修改原件，不更换配置。新进程按同一 Agent 读回两个来源各自的第 2 版和出处。

| 来源 | 取得的材料 | 证据边界 |
| --- | --- | --- |
| Mem0 OSS | 已有偏好、用户归属和修订历史。独立发布者将短信偏好改成语音，接收端保留了首次接入前的修订及最新纠正 | 运行[官方 REST 路由与 Memory 实现](https://github.com/mem0ai/mem0/tree/01e7109/server)，使用两个单独密钥。本机 Qdrant、SQLite 和固定测试向量替代生产存储与模型。未验证企业 SSO 或角色管理 |
| RAGFlow | 手册从 7 天改为 14 天，保留文档原件、两个版本和时间。另测二进制、只存引用、缺页、限流和撤权 | 0.8.0a2 使用本机模拟文档 HTTP 服务，实际写入 OpenViking。0.8.0a3 补齐[双源实连](#p2-双源实连) |
| Dify | 读取多页会话，合并按时间先后返回的消息，拒绝混入其他会话的消息 | 按聊天服务 API 模拟。未实连应用，未下载外部附件 |
| Langfuse | 接收多个运行的调用、工具输出和评分。仅按 `traceId` 关联，不把同编号会话的评分归给运行 | 按 Observations v2 和 Scores v3 模拟，含空页仍有游标的情况。未实连项目 |

**隔离与恢复。** [实连脚本](../tests/live_intake.py)中，普通成员用原生 SDK 直接读同步账号文件被拒。未映射成员看不到目录项。撤销来源或工作区权限后均读不到原记录。停用知识库后没有新增知识库请求，记忆来源继续接收。[自动化测试](../tests/test_intake.py)覆盖分页位置、回执丢失、重复版本、授权失败、历史截断、暂停恢复和仅引用。[会话与运行测试](../tests/test_activity.py)单独覆盖消息顺序与运行关联。

**成本与适用范围。** 使用前台轮询，每个范围保留一个私有进度文件，单页在内存中处理。打开副本需要来源在线，能复核当前授权和内容。原生服务可直接查看单一资料，AGL 增加的是跨来源接收、统一查阅和停用能力。未测企业负载、节省工时或对 Agent 答案的改善。具体凭据与保留规则见[接入指南](intake.md)。

### P2 双源实连

2026-12-26 · [复现步骤](../CONTRIBUTING.md#双源实连) · [该版本的 CI](https://github.com/liiider/Agent-Growth-Layer/actions/runs/51947376539)

**双源实连。** 在 Windows 上安装 AGL 0.8.0a3 wheel。用 [RAGFlow v1.1.0](https://github.com/infiniflow/ragflow/releases/tag/v1.1.0) 官方镜像的 Go 服务、[Mem0 OSS](https://github.com/mem0ai/mem0/tree/01e7109/server)、OpenViking 0.6.0 和 SDK 0.1.26 跑通[双源脚本](../tests/live_sources.py)。同一常驻进程首轮收到两份资料后，独立的测试脚本分别更新来源。第二轮后每次查看都启动新的 CLI 进程。未改变工作区配置，也未手工指定工作编号。

| 核对项 | 观察结果 |
| --- | --- |
| RAGFlow 手册 | 原生 PostgreSQL 连接器按同一行主键接收正文和时间戳变化。AGL 通过 RAGFlow 列表和下载接口收到 7 天版、14 天版。未直接查询数据库 |
| Mem0 偏好 | 测试发布者把同一条记忆从短信改为语音。按 `support` 查到手册与偏好各一条，两个对象均为第 2 版，各有两条历史，编号与原件链接保持不变 |
| 权限与空库 | 没有成员映射的用户查到零项。用无权读取数据集的来源账号打开已存手册，返回 `not_visible`，无正文输出。另对同一个空库实测，团队读者与团队外账号同为 HTTP 200，业务码分别为 0 和 403 |
| 同步行为 | [自动化用例](../tests/test_intake.py)模拟先拒绝、再恢复授权读到空库。拒绝时保留成功时间与已存记录，完整空清单才撤下旧条目。单份文档按成员凭据和文档 ID 打开。总计 35 个测试通过，含分支覆盖率 88% |

**边界。** 使用本机隔离环境和虚构资料。为让 RAGFlow 连接本机专用测试数据库，仅在无外网的测试后端启用开发选项 `ALLOW_ANY_HOST=1`，生产接入无需此设置。OpenViking 目录初始化与 Mem0 使用固定测试向量。没有检验企业 SSO、大规模负载、检索质量或业务收益。RAGFlow 接入依赖稳定文档编号和可观察的列表变化，轮询没有跨页快照保证。[配置及复现](../CONTRIBUTING.md#双源实连)。

**多文件关联。** [上游评审](https://github.com/infiniflow/ragflow/pull/24261#pullrequestreview-6514371107)指出，一篇文档关联多个文件时，[列表查询](https://github.com/infiniflow/ragflow/blob/229eb4dcff41d67b3548c4960edbb5e2cf904054/internal/dao/document.go#L258-L294)可能返回多行相同编号。2026-12-29 在隔离的 RAGFlow v1.1.0 测试库为两份虚构文档额外构造一条文件关联。真实 API 返回 3 行，[连接器](../src/agl/feeds/knowledge.py)接收 2 篇，另一读者分别打开两篇，内容指纹与同步端一致。构造关联用到测试库，AGL 只访问 HTTP API。[回归用例](../tests/test_intake.py)另覆盖跨页恢复、修订、重复页和同编号元数据冲突。偏移量分页无法提供并发写入时的一致快照。

### P3 多 Agent 共享

2026-12-26 · AGL 0.8.0a4 wheel · [配置与命令](intake.md#多个-agent-共享同一来源) · [复现步骤](../CONTRIBUTING.md#双源实连)

**本机实连。** 沿用 P2 的隔离环境。一个同步进程接收一份 RAGFlow 手册和一条 Mem0 偏好。独立发布者把手册从 14 天改为 21 天，把偏好从短信改为语音。[实连脚本](../tests/live_sources.py)用同一成员身份在新的 CLI 进程中打开两个视图。

| 操作 | 结果 |
| --- | --- |
| 在两轮同步后分别查看客服和售后 | 两个视图的手册编号、原件、正文和历史一致。第二轮后都看到第 2 版。客服还能打开偏好，售后视图即使指定偏好的记录编号也无法打开 |
| 仅解除手册与售后的关联，直接重新查询 | 售后列表为空，原记录在该视图下返回 `not_visible`。客服仍能打开第 2 版 |
| 使用未映射成员或无权读取手册的来源身份 | 前者的目录为空，后者在客服视图打开手册时返回 `not_visible`，无正文输出 |

**模拟覆盖。** [自动化测试](../tests/test_intake.py)从旧的单 Agent 配置开始，给已有手册增加售后关联，无需再扫描就能打开。修订一次只新增一份副本。解除售后关联后，客服继续收到第 3 版。撤销一名成员的来源授权后，该成员从两个视图及原记录地址都无法读取，另一名获授权成员仍能打开手册。

**边界。** Agent 关联只筛选记录，查询仍需使用成员的当前授权。增加视图不会增加同步任务，每次打开仍需要向来源核权。实连使用虚构资料，覆盖成员在命令行切换视图。尚未验证企业跨岗使用或 Agent 自动采用这些资料。

### P4 管理界面与部署

2026-12-26 · AGL 0.8.0a5 · [部署与首次接入](deployment.md) · [复现步骤](../CONTRIBUTING.md#工作区界面实连) · [架构](architecture/README.md#p4-工作区服务与部署)

**双身份实连。** 在本机安装含界面的 wheel，连接独立的 OpenViking 0.6.0、RAGFlow v1.1.0 Go 服务及 Mem0 OSS。运维预置连接地址和分开的只读凭据。管理员和另一位成员分别用普通用户身份、独立浏览器会话操作。

| 操作 | 实际结果 |
| --- | --- |
| 从空工作区登录，在界面添加售后成员，接入两处来源 | 两名成员都能从各自视图打开同一份 21 天版手册。短信偏好只对客服开放 |
| 停止 AGL，由独立发布者把同一份手册改为 28 天，偏好改为语音 | 重启服务并重新登录后，两人看到同一个手册原件、第 2 版和两条修订记录。偏好仍只对客服可见。没有手改工作区文件或再次接入来源 |
| 在界面解除售后关联，再单独撤回售后成员的读取凭据 | 第一步后售后视图不再列出手册，按来源仍可查看。第二步后该成员从来源也无法打开。客服仍能查看新版 |

**部署检查。** 独立构建 Docker 镜像，使用 Compose 在本机启动。容器以非特权用户运行，首页、静态资源和健康检查可访问，匿名管理请求返回 401。重启后继续使用卷中已有配置。双源实连使用 wheel，容器检查使用独立的空工作区。

**自动化覆盖。** [服务测试](../tests/test_server.py)检查首次创建、身份隔离、成员移除、连接绑定、配置冲突和停用后重启。[浏览器测试](../web-studio/e2e/workspace.spec.ts)通过模拟上游完成两处来源接入、独立成员查阅、停用后刷新，覆盖 375、768、1024 和 1440 像素宽度。

**边界。** 单工作区、单进程。运维预置服务地址和密钥，接入新实例或轮换密钥需重新加载环境。实连沿用 [P2 隔离条件](#p2-双源实连)，使用虚构资料和测试向量。未由外部企业管理员独立部署，尚无真实采用或工时收益证据。

#### 2026-12-27 V0.8 对外预览

[0.8.0a6](https://github.com/liiider/Agent-Growth-Layer/releases/tag/v0.8.0a6) 将 V0.8 设为 `main` 的产品入口。[English](../README.md) 和[中文](../README_CN.md)首页提供同一套安装步骤。保留 V0.7 归档以及[切换前的 main 快照](https://github.com/liiider/Agent-Growth-Layer/tree/b0af583b3da2005e40089ffb24bde5b743102695)。

[三项配置](deployment.md#用-docker-compose-部署)即可创建默认工作区。独立目录中的本机 AMD64 容器以普通用户启动，健康检查、首页和脚本均可访问。服务端测试用模拟 OpenViking 响应完成首次登录与已有配置重启。浏览器用例覆盖未登记来源时的操作指引。上面的双源实连记录仍对应 0.8.0a5。

[预览版 CI](https://github.com/liiider/Agent-Growth-Layer/actions/runs/52116142709) 和[双架构发布](https://github.com/liiider/Agent-Growth-Layer/actions/runs/52116338184)均对应提交 [65f4bbd](https://github.com/liiider/Agent-Growth-Layer/commit/65f4bbdcd698dbedaae6c9442f64b4c373f71921)。Linux AMD64 和 ARM64 分别在原生环境构建并启动。[公开镜像](https://github.com/liiider/Agent-Growth-Layer/pkgs/container/agent-growth-layer)可匿名拉取，跨架构摘要为 `sha256:bbcd08cd19c4eca1b15119c24f1f73fd97ecbdb40b08953c2899c2798bcf09fd`。从公开 Release 下载的 AMD64 安装包与 wheel 通过 SHA-256 核对。安装包可直接启动，内含的两份配置与在线下载文件一致。

#### 2026-12-27 P0 首次体验与接入

- **体验路径**。[在线 Demo](https://liiider.github.io/Agent-Growth-Layer/)、单文件 HTML 与 `agl demo` 使用同一示例。浏览器断网打开 HTML，Alice 发布手册第 2 版后 Bob 可见，撤回读取权后不可见，重置后回到第 1 版。另从空白示例接入 `policies`，显示三份文档。示例身份为模拟，数据只在当前标签页发生变化。
- **首次部署**。在浏览器生成 `studio.env` 与 `compose.yaml`，前者只含工作区初始值，后者与发行模板一致。实际登录和目录授权在用户自己的服务上完成。
- **接入向导**。[工作区浏览器用例](../web-studio/e2e/workspace.spec.ts)通过真实 Studio 路由与模拟上游接入手册和记忆，并切换到独立成员。另用本机 RAGFlow v1.1.0 的隔离读者实连新增的数据集列表接口，返回两个数据集，包含目标手册。未配置管理员专用读取身份时只手填 ID。上述结果不计入企业试用。

#### 2026-12-28 个人试用与首次查阅

- **个人资料**。在[个人工作区](https://liiider.github.io/Agent-Growth-Layer/?lang=zh-CN#try)打开本仓库 0.8.0a6 的中文 README 和项目复盘，再加入 0.8.0a8 的同名 README。搜索「单文件体验版」可定位到第 2 版，回看第 1 版时该内容尚未出现。按当前列表导出 TXT 只得到新版 README。该操作使用公开仓库资料。
- **再次打开**。[浏览器用例](../web-studio/e2e/personal.spec.ts)断网保存明文工作区、重新打开并读到原有历史和 Agent 关联。复制功能用替代剪贴板检查所选版本。[文件夹用例](../web-studio/e2e/folder.spec.ts)以浏览器私有文件系统的真实目录句柄替代操作系统选取弹窗，观察连续修订和停止读取，未覆盖各设备的系统授权弹窗。
- **首登查阅**。本机独立 OpenViking 的共享目录由原件所有者放入公开 README。仅配置地址、账号和管理员 ID，使用对该目录只读的普通用户从 Studio 登录，未配置同步身份和来源便打开了正文。索引使用本地测试嵌入端点。成员接口另覆盖路径限制和撤权。
- **部署与反馈**。从网页下载三项配置的启动包，通过 Compose 解析。附加 RAGFlow 的包只生成凭据空位。中英文界面提供公开反馈草稿和本地文字模板，均不自动附加用户资料或服务设置。以上是开发方操作，尚未取得独立团队的使用记录。

#### 2026-12-28 个人资料交接

- [浏览器用例](../web-studio/e2e/handoff.spec.ts)用自带文件在 Alice 和 Bob 之间模拟共享、发布新版和撤权。关闭演练后，个人工作区的版本和正文保持原样。
- 交接内容经替代剪贴板和真实 Markdown 下载检查。按 Agent 划分进度，过滤旧版和未选中的资料。只记录用户准备了哪些版本。未调用外部模型，尚无实际采用记录。
- 开启浏览器保存后可重开历史和交接进度，关闭后清除浏览器副本。手机英文界面可编辑、下载反馈，公开链接不带用户填写的文字。系统分享由设备提供，未向第三方发送测试资料。

#### 2026-12-28 常用文件导入

- [离线导入用例](../web-studio/e2e/documents.spec.ts)覆盖 Word 表格、同名更新、交接新版、CSV 原文和两页 PDF 搜索。无文字的 PDF 和损坏的 Word 会给出提示，先前版本保留。
- [目录用例](../web-studio/e2e/folder.spec.ts)在同一文件夹放入上述三种文件，授权后只读取顶层非隐藏的 Markdown 或 TXT。新格式需要主动选择或拖入。

#### 2026-12-29 个人试用版发布记录

- [0.8.0a10](https://github.com/liiider/Agent-Growth-Layer/releases/tag/v0.8.0a10) 的[持续集成](https://github.com/liiider/Agent-Growth-Layer/actions/runs/52321395504)和[发布流程](https://github.com/liiider/Agent-Growth-Layer/actions/runs/52321913059)已通过。本机通过 19 个浏览器用例和 50 个 Python 测试，Python 覆盖率 89%。
- 用 Edge 在[在线版](https://liiider.github.io/Agent-Growth-Layer/?lang=zh-CN#try)导入两版同名 Word、文字 PDF 和 CSV，查找正文、演练交接、下载 Markdown。保存后在断网的[单文件版](https://github.com/liiider/Agent-Growth-Layer/releases/download/v0.8.0a10/agl-studio-demo.html)重开，能查阅两个版本。使用合成文件，导入和交接过程未观察到上传请求。
- [公开镜像](https://github.com/liiider/Agent-Growth-Layer/pkgs/container/agent-growth-layer)已发布 Linux AMD64 与 ARM64。用在线版生成的启动包在本机匿名拉取 AMD64 镜像，首页和脚本返回 200，未登录访问管理接口返回 401。此处只检查启动，独立团队试用仍待开展。

#### 2026-12-29 本机首次共享

- 在无预设工作区的独立 [Compose 项目](../deploy/local/compose.yaml)中运行官方 OpenViking v0.6.0。[实连脚本](../tests/live_local.py)使用一份公开 README，负责人发布，读者接受邀请并打开相同正文。重复使用登录链接、读者写入和邀请、用旧成员范围发布均被拒绝。
- 从体验页下载 ZIP，用 Windows 启动器打开负责人会话，导入合成 Word。另一浏览器会话以读者身份查阅正文。试过文字 PDF 预览、粘贴文字和停止后重开。服务与两个账号真实运行，未有独立试用者参与。
- [0.8.0a11](https://github.com/liiider/Agent-Growth-Layer/releases/tag/v0.8.0a11) 已通过[主线 CI](https://github.com/liiider/Agent-Growth-Layer/actions/runs/52443772640)和[双架构实连与发布](https://github.com/liiider/Agent-Growth-Layer/actions/runs/52444118313)。公开启动包、AMD64 安装包和离线 HTML 摘要匹配，在线版与离线 HTML 一致。下载的 Windows 启动器在新项目中运行成功。

#### 2026-12-29 读者续用与撤权

- 从上一版启动包的隔离工作区升级后，原有 README 和读者仍在。[读者测试](../tests/test_readers.py)检查未启用地址、主机与来源匹配、7 天有效期、退出登录和撤权。[实连脚本](../tests/live_local.py)检查正文更新、过期写入拒绝、取消邀请、撤权与重新邀请。
- 在仅监听回环地址的 HTTPS 代理下，用桌面中文界面发布正文，手机宽度的英文浏览器以只读身份接受邀请并读取同一份资料。负责人更新后读者重开可查看新版。服务重启后读者无需邀请即可续读。撤权后读者不能再读，关闭入口后负责人仍能从本机访问。使用同一台机器的独立 Edge 上下文和虚构资料，未连接公网或真实团队网络。

[0.8.0a12 发布](https://github.com/liiider/Agent-Growth-Layer/releases/tag/v0.8.0a12)后从公开地址核对启动包、HTML、AMD64 安装包校验和和 Pages。安装包中的镜像可本机启动，GHCR 镜像可匿名拉取。

#### 2026-12-29 文件直达与交接

- [浏览器用例](../web-studio/e2e/reader.spec.ts)检查邀请说明、含空格和加号的文件名、登录前不读取、登录后清除邀请凭据、链接版本提示和仅导出这份文件。
- 本机 OpenViking 配合独立的 HTTPS 读者会话，接受邀请后直达文件。负责人更新，读者从旧书签重开，再下载含新正文、版本、来源和任务的 Markdown。使用虚构的交班须知，没有把资料提交给外部模型。

[0.8.0a13](https://github.com/liiider/Agent-Growth-Layer/releases/tag/v0.8.0a13) 发布的[工作流](https://github.com/liiider/Agent-Growth-Layer/actions/runs/52449973295)在 AMD64 和 ARM64 运行共享、更新和撤权。

#### 2026-12-29 本机启动引导

- [离线页面](../web-studio/e2e/demo.spec.ts)从本机包下载进入独立引导，核对 ZIP 中的启动文件与源码一致。返回后仍可配置已有实例。
- Windows 和 POSIX 脚本用模拟 Docker 命令覆盖缺少 Docker、远程环境、引擎已启动、唤起成功和唤起失败。未停止用户的 Docker Desktop。真实启动验证使用已运行的引擎。

[0.8.0a14 的发布流程](https://github.com/liiider/Agent-Growth-Layer/actions/runs/52450966685)在 AMD64、ARM64 直接运行 POSIX 启动脚本并执行共享、更新和撤权。

#### 2026-12-29 个人资料转入共享

- 在 [0.8.0a13 离线版](https://github.com/liiider/Agent-Growth-Layer/releases/tag/v0.8.0a13)中加入两份虚构资料，为其中一份关联 Agent 并记录新版。保存后，使用 Windows 启动器在已运行的 Docker 中打开本机工作区，[选择一份资料](select-cn.png)，核对并发布第 2 版正文。
- 独立读者接受邀请后[直接打开所选文件](reader-cn.png)，目录仅有这一份资料。[请求检查](../web-studio/e2e/reader.spec.ts)覆盖无效存档、预览前后的请求范围和发布内容。实际运行也确认旧正文、未选标题与正文、Agent 代号和存档文件名都未传入本机服务。仍为开发方在同一机器上的操作。

### 2026-12-29 从本机共享进入来源管理

- [技术收敛](https://github.com/liiider/Agent-Growth-Layer/commit/d715ee5)保留已选范围，刷新只查询所选来源和 Agent。管理状态一次请求共用一个同步连接。共用单文件写入与目录导航。历史工作流独立运行，重复构建的本机界面脚本由六份收敛到一份。
- [集成用例](../tests/test_local.py)覆盖保留本机读者、来源授权和撤权，[浏览器用例](../web-studio/e2e/reader.spec.ts)覆盖无密钥配置模板、切回共享目录和原有邀请。
- 开发方使用隔离的 OpenViking 0.6.0、RAGFlow 1.1.0 和一份虚构手册。先发布文件并邀请独立读者，再通过本机回环只读代理接入已批准数据集。重新启动后，记住浏览器的读者仍能查阅原文件。分配独立的来源凭据后，负责人和读者从两个 Agent 视图读取相同版本、出处和正文。撤回读者后，该会话失效，负责人继续查阅。

### P5 待交付

| 阶段 | 已有基础 | 何时登记为已交付 |
| --- | --- | --- |
| [P4 独立部署确认](../PRD.md#p4-企业管理界面与部署交付) | Compose、wheel、部署指南与双身份实连 | 试用方管理员独立按说明部署，在界面接入一个来源并管理成员，无需开发者操作 |
| [P5 企业试用](../PRD.md#p5-真实企业试用) | [首次共享指南](first-share.md) · 两人独立登录和撤权已在本机跑通 | 真实团队独立完成跨岗位查阅和变更处理，记录新增成本、错误及是否继续使用的决定 |

### E1 上游贡献

交付一组其他 SDK 使用者能独立复现、维护者能分别合入的改进。问题、提交、合并和首次可用版本见[上游贡献记录](upstream.md)。企业身份、来源权限与同步策略继续留在 AGL。

#### 2026-12-26 首批四项贡献

- **接入文档。** [#9933](https://github.com/volcengine/OpenViking/pull/9933) 修正新账号的首次读写示例。[#9935](https://github.com/volcengine/OpenViking/pull/9935) 补充批量写入的目录限制和部分提交后的恢复方式。两项问题来自 P1 和 P2 实连。后者的 API 文档检查、一致性检查和站点构建在本机通过。
- **SDK。** [#9936](https://github.com/volcengine/OpenViking/pull/9936) 让安装包携带类型信息。隔离安装后，批量写入布尔字段误传字符串会报错。[#9937](https://github.com/volcengine/OpenViking/pull/9937) 修正 SDK 内部类型不一致，两个会话调用的误报消失，SDK 源码的 mypy 报错从 17 个降到 0 个。Windows 上两个分支分别通过 133 和 138 个独立 SDK 测试，均有 1 个符号链接权限测试跳过。
- **AGL。** 在正式版 SDK 0.1.26 上启用上述字段检查，手工保存和同步进度复用同一写入条件。[回归测试](../tests/test_workspace.py)区分空文件和未创建的文件。33 个测试通过，含分支覆盖率 88%。没有新增运行时依赖或网络请求。
- **首批提交情况。** 四项 PR 均已提交，上游工作流等待维护者批准，尚无合并或可用版本。P1 和 P2 的 [工作区](https://github.com/liiider/Agent-Growth-Layer/actions/runs/51934652564) 和 [持续接收](https://github.com/liiider/Agent-Growth-Layer/actions/runs/51938982526) 独立交付。

#### 2026-12-26 两项同步文档贡献

[OpenViking #9938](https://github.com/volcengine/OpenViking/pull/9938) 通过 API 引用检查、双语文档检查与站点构建。[RAGFlow #24261](https://github.com/infiniflow/ragflow/pull/24261) 的复现脚本在同一真实服务下与原示例对照失败、修订后通过。两项独立文档 PR 当时均待评审，未改动上游运行时代码。

#### 2026-12-26 管理界面接入时的上游贡献

[OpenViking #9949](https://github.com/volcengine/OpenViking/pull/9949) 在中英文文档中说明 SDK 健康检查返回布尔值，核对登录身份需读取带凭据的 HTTP 响应。API 引用、双语一致性和文档站构建通过。[RAGFlow #24261](https://github.com/infiniflow/ragflow/pull/24261) 根据评审和查询实现补充多文件关联对总数的影响。两项均为独立文档变更，未修改上游运行逻辑。

#### 2026-12-28 RAGFlow 首项合并

[RAGFlow #24261](https://github.com/infiniflow/ragflow/pull/24261) 已合并至上游，合并提交 [82722ef](https://github.com/infiniflow/ragflow/commit/82722ef34a35f18ab7c1aa94b8d0b854de9659ee)。此次改动只涉及文档和复现示例，尚未确认首个包含修订的正式版本。

#### 2026-12-29 首次接入和分页

- [OpenViking #10096](https://github.com/volcengine/OpenViking/pull/10096) 和 [#10097](https://github.com/volcengine/OpenViking/pull/10097) 分别通过目录选择和监听相关测试（含翻译检查）26 项、48 项，两个 Studio 分支均通过类型检查和构建。在 Edge 中用模拟响应选中第二页的目录，并确认已启用的计划首次同步失败时显示「失败」。
- [RAGFlow #24343](https://github.com/infiniflow/ragflow/pull/24343) 在本机 v1.1.0 实例按创建时间筛选 3 份资料，每页 1 条。第一页为空，迭代器继续读到后两页的两份文档。按评审意见固定调用时选中的 ID 后，20 项独立 SDK 测试通过。
- [RAGFlow #24362](https://github.com/infiniflow/ragflow/pull/24362) 在 SQLite 中用 3 份文档和 4 条文件关联逐页读取。相同时间的记录在原查询中未按 ID 排序，修订后升序和降序均通过，保留全部关联。在 Ubuntu 24.04 上运行上游构建脚本，DAO 包和两组原生测试均通过。
- [RAGFlow #24421](https://github.com/infiniflow/ragflow/pull/24421) 在一次请求中排除不符合条件的行，再按文档编号去重元数据与流水线事件查询。回归样例的两组查询编号分别由 2 个和 3 个降至各 1 个，响应仍保留两条关联及原有总数。上游的 handler 包和原生测试通过。

#### 2026-12-29 本机共享期间的独立贡献

- [OpenViking #10103](https://github.com/volcengine/OpenViking/pull/10103) 用两个普通账号确认受限目录上的管理和读取权。在其基线，API 检查还会报告已回滚的元数据路由。
- [OpenViking #10104](https://github.com/volcengine/OpenViking/pull/10104) 单独修订该路由及属性响应字段。修正后 API 检查覆盖 236 条已挂载路由。两个分支分别通过 76 个主题测试、一致性检查、站点构建和 929 页链接检查。

### E2 连接器同步约定

已向 [OpenViking RFC #3354](https://github.com/volcengine/OpenViking/discussions/3354#discussioncomment-20767659) 提交[空集合、缺页和续传案例](context-connectors.md)。案例来自 P2 的来源接入。尚未收到维护者对比较范围的确认。

### E3 生态合作申请

尚未申请。按[上游贡献记录](upstream.md#e3-申请生态合作)分别登记申请和认可。
