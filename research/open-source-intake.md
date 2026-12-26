# AGL 应该接入哪些开源项目

2026-12-22 · 历史选型 · 面向有私有化需求的企业技术团队

**2026-12-26 更新。** [V0.8 PRD](../PRD.md) 已改为先集成 OpenViking 官方 SDK，再持续接入企业已有系统。下文保留按工作编号联查的来源分析，供选择具体连接器时参考。

原方案沿用 [V0.7 的 GitHub 读取能力](../docs/architecture/v0.7.md)，再按 OpenProject 社区版、BookStack、SAG-Wiki、Mem0 OSS 的顺序接入。团队按现有系统选用，无需部署全部项目。

评估从一个问题开始。**关掉这个来源，接手人会缺哪条事实、哪项经验，或哪一次必须做的权限判断？** 如果只少了一个来源标签，或者已有工具已经把问题完整解决，就先省掉这项接入。

## 六类系统的名单

业务系统、工作管理、企业知识库和记忆系统保存不同的工作材料。检索用于发现材料，权限决定谁能读取。一个系统可以承担多项职责。

| 职责 | 首选项目 | 用户采用它的主要目的 | AGL 接入后要多回答的问题 |
| --- | --- | --- | --- |
| 企业知识库 | **[BookStack](https://www.bookstackapp.com/)** | 维护企业制度、岗位手册和技术规范 | 团队引用的是哪份原件？正文和修订情况是否已变？ |
| 记忆 | **[Mem0 OSS](https://docs.mem0.ai/open-source/overview)** | 让应用跨会话记住用户偏好、历史选择和上下文 | 上次的例外是为谁、因为什么发生的？这次还有相同依据吗？ |
| 检索 | **[SAG-Wiki](https://github.com/Zleap-AI/SAG-Wiki/blob/main/README-CN.md)** | 在本地资料、代码和笔记中找到相关原文 | 这项需求涉及哪份此前未点名的规范？能否读到它的有效版本？ |
| 权限 | **各源原生权限**，独立授权服务首选 [OpenFGA](https://openfga.dev/docs/getting-started/perform-check) | 管理具体用户对项目、文件、订单等对象的访问关系 | 同一个人能看工单，是否也有权查看关联的账单和历史记录？ |
| 工作流 | **[OpenProject 社区版](https://www.openproject.org/community-edition/)**。正式审批流程另选 [Flowable OSS](https://www.flowable.com/open-source/docs/bpmn/ch14-REST) | 前者管理工作项与依赖，后者运行有明确节点的业务流程 | 代码检查通过后，需求还缺什么？审批到底停在哪一步？ |
| 业务 | 研发自托管选 **[GitLab CE](https://about.gitlab.com/gitlab-community-edition/)**。售后选 **[ERPNext](https://github.com/frappe/erpnext)**，客服单独使用 [Zammad](https://github.com/zammad/zammad) 时再接 | 分别保存代码交付证据、交易凭证、客服处理记录 | 哪个版本实际跑过检查？退货、冲账、退款分别有哪些凭证？ |

因此共有 **4 个首批新增项目、5 个有明确触发条件的项目**。GitHub 是现有入口，不计入开源名单。权限从第一次读取开始生效，贯穿所有来源。

**为什么按这个顺序？** 先通过工作项核对任务要求，按明确引用取得知识库原件。其他资料分散在目录里时再用检索。最后按授权补充已有历史。实施顺序不限制客户的启用组合。

## 首批四个新增项目为什么值得接

### 1. OpenProject 社区版给出任务要求

[DSI Aerospace 的使用案例](https://www.openproject.org/blog/dsi-aerospace-juice-mission/)展示了企业用它做计划、任务拆分和协同的原因。研发交接时，最值得取的是**关于这次变更的要求**。读工作项说明、当前状态、责任人、明确写出的验收条件和可见阻塞关系。保留工作项版本，单独核对关联项。缺少验收条件时直接记录缺失。

官方已经能在工作项中[展示 GitHub、GitLab 的合并请求和检查状态](https://www.openproject.org/docs/use-cases/test-management/)。只想看这些信息的团队，继续用原生集成即可。AGL 的机会在于交班后发现**代码没变，需求或依赖却变了**。旧测试结果仍然可以证明当时跑过的检查，新增的验收要求需要另找证据。

现实中有可用的关联方式。公开 [PR #28008](https://github.com/opf/openproject/pull/28008) 的工单栏指向 OP-18337，[PR #27486](https://github.com/opf/openproject/pull/27486) 指向 COSTS-169。[项目文档](https://www.openproject.org/docs/system-admin-guide/manage-work-packages/work-package-identifiers/)解释了两种编号方式。只采用可信实例中的明确链接或经过核实的编号，保留多对多关系。这两条记录仅证明有人这样关联，未核验对应工单的当前详情。

**可复用入口。** [18.0 社区版的 MCP 服务](https://www.openproject.org/docs/release-notes/18-0-0/)提供[工作项、评论及关系工具](https://www.openproject.org/docs/system-admin-guide/ai/mcp-server/)，包含写操作。[V0.8 设计](../docs/architecture/README.md)为直接取得版本和可见关系，选用[工作项 API](https://www.openproject.org/docs/api/endpoints/work-packages/)和[关联 API](https://www.openproject.org/docs/api/endpoints/relations/)，暂不重复维护两套接法。项目按 [GPL-3.0](https://github.com/opf/openproject) 发布。

### 2. BookStack 提供团队维护的原件

团队用它维护手册、制度和操作步骤。BookStack 可自托管，采用 [MIT 许可并自带搜索](https://www.bookstackapp.com/)。沿用[页面 API](https://demo.bookstackapp.com/api/docs)和[内容权限](https://www.bookstackapp.com/docs/user/roles-and-permissions/)，按页读取正文、更新时间和修订次数。修订次数用来发现变化，制度是否生效还需明确的发布依据。

引用明确时直接读取页面，不需要另建 SAG-Wiki 索引。已使用 [OpenProject 项目 Wiki](https://www.openproject.org/docs/user-guide/wiki/) 的团队无需迁移。该 Wiki 的原件读取不计入本轮 BookStack 实连。

### 3. SAG-Wiki 补充任务没有直接指明的资料

团队维护着若干目录的规范和故障笔记，接手人常常不知道文件叫什么。适合直接复用的是 [SAG-Wiki 的本地检索](https://github.com/Zleap-AI/SAG-Wiki/blob/main/docs-site/content/docs/cli.mdx)，可通过现成的只读 MCP 或命令行获取结果。[SAG2](https://github.com/Zleap-AI/SAG-Benchmark/blob/main/sag2/README.md) 是研究和复现入口。SAG-Wiki 采用 [MIT 许可](https://github.com/Zleap-AI/SAG-Wiki/blob/main/LICENSE)。

研发任务要求支持旧客户端时，检索可以找到兼容性手册中之前没有人点名的例外条款。AGL 要保存命中位置和原件引用，核对适用产品版本、授权和有效期。检索分数无法证明制度有效。已知准确文件和版本时，直接读取原件即可。

**本地使用条件**。先限定用户有权读取的目录和索引，再搜索。优先选本地快速检索。[官方说明](https://github.com/Zleap-AI/SAG-Wiki/blob/main/README-CN.md)列出了深度检索和问答可能发送给模型服务的数据。索引不完整时也要保留提示。V0.7 已有的固定文件匹配仅能佐证位置，这次选型的价值取决于能否找到新材料。

### 4. Mem0 OSS 保留跨会话才存在的线索

[Sunflower 的案例](https://mem0.ai/blog/how-sunflower-scaled-personalized-recovery-support-to-80-000-users-with-mem0)说明了长期服务需要记住用户历程的原因。[Mem0 的记忆机制](https://docs.mem0.ai/core-concepts/how-it-works)可以按用户、Agent、运行和元数据区分历史。优先复用 [Apache-2.0 开源版本](https://github.com/mem0ai/mem0)和[自托管检索过滤能力](https://docs.mem0.ai/open-source/features/metadata-filtering)。

例如团队曾记录“某客户升级延期，临时保留旧格式”。新会话能据此定位当时的例外和审批编号，再向任务系统核实对象、期限和现状。**经验负责提醒查什么，当前凭据决定还能否使用。** 仅有一条私人回忆时，不把它当作团队规则。

**接入条件**。用户身份、团队共享范围和业务对象必须可以核实。元数据过滤只能缩小检索范围。已有历史如果没有可关联的客户、项目或工单，就不把相似文本强挂到当前任务。没有历史时允许为空。[自托管默认配置](https://docs.mem0.ai/open-source/overview)仍可能使用外部模型和嵌入服务，内网部署需分别确认数据流向。

## 有明确场景才接的五个项目

| 项目及开源范围 | 什么情况下值得接 | 复用什么，AGL 多做哪一步 |
| --- | --- | --- |
| [OpenFGA · Apache-2.0](https://github.com/openfga/openfga) | 企业已维护对象和用户关系。[Canonical 的 JAAS](https://canonical.com/juju/docs/jaas/v3/explanation/jaas-architecture/)将身份认证和关系授权分开 | 复用[逐对象授权检查](https://openfga.dev/docs/getting-started/perform-check)，与源系统允许范围取交集。换人时重新查。要考虑[缓存与授权变化](https://openfga.dev/docs/interacting/consistency)，无同步依据时不能保证即时撤权 |
| [GitLab CE · MIT](https://docs.gitlab.com/development/licensing/) | 研发团队把代码、评审和流水线放在自托管 GitLab | 取[合并请求和提交](https://docs.gitlab.com/api/merge_requests/)、[讨论](https://docs.gitlab.com/api/discussions/)和[流水线](https://docs.gitlab.com/api/pipelines/)。把实际验证的版本与外部工作项的要求关联。首批沿用 GitHub，内网团队按需替换 |
| [Flowable OSS · Apache-2.0](https://github.com/flowable/flowable-engine) | 审批、会签或人工任务由流程引擎独立运行 | 用业务键定位[流程实例和当前任务](https://www.flowable.com/open-source/docs/bpmn/ch14-REST)，另查[历史](https://www.flowable.com/open-source/docs/bpmn/ch10-History)。审批通过、任务结束和业务执行分开记录。候选办理人字段不能单独证明读取权限 |
| [ERPNext · GPL-3.0](https://github.com/frappe/erpnext) | 要核对订单、交付、库存和财务结果。[Alphard Golf](https://frappe.io/stories/Alphard%20Golf%20Inc)用它衔接订单、仓储和发票 | 按[当前授权身份](https://docs.frappe.io/framework/user/en/api/rest)读取原单、退货单、贷项通知单和付款记录。AGL 区分承诺、退货入库、财务冲账与付款记账。客户实际到账还需要支付渠道证据 |
| [Zammad · AGPL-3.0](https://github.com/zammad/zammad) | 客服另有独立工单平台。[Nextcloud](https://zammad.com/en/customers/nextcloud)用它集中处理支持请求 | 读取[工单状态和所属组](https://docs.zammad.org/en/latest/api/ticket/index.html)，区分[客户可见消息与内部备注](https://docs.zammad.org/en/latest/api/ticket/articles.html)。用经过确认的订单号关联交易凭证。只有姓名或相似描述时保留未关联状态 |

**能省下的接入**。如果客户已经在 ERPNext 内使用[支持工单](https://docs.frappe.io/erpnext/issue)和[原生审批](https://docs.frappe.io/erpnext/workflows)，先用它们，省去 Zammad 和 Flowable。若企业没有独立授权平台，直接遵守原系统权限，无需为 AGL 再维护一套全员关系。

## 其余选项如何取舍

| 项目 | 用户主要拿它做什么 | 本次决定 |
| --- | --- | --- |
| [Graphiti](https://help.getzep.com/graphiti/getting-started/overview) / [Hindsight](https://hindsight.ai/oss/) | 前者追踪随时间变化的关系，后者提供记忆保存、回忆和反思 | 反复需要回答“当时谁与谁是什么关系”时优先考虑 Graphiti。Zep 的托管服务另行评估。已有 Hindsight 则复用其记忆库，无需再装 Mem0 |
| [OpenViking](https://docs.openviking.ai/en/concepts/context-model) / [MemOS](https://github.com/MemTensor/MemOS) | 前者统一管理资源、记忆和技能，后者整合长期记忆、混合检索与技能复用 | 团队若已选择这类综合平台，就沿用它提供的访问入口。首批避免再引入一套上下文存储 |
| [RAGFlow](https://ragflow.io/docs/http_api_reference) / [OpenSearch](https://docs.opensearch.org/latest/security/access-control/document-level-security/) | 前者适合已解析文档的数据集检索，后者可直接搜索组织已有索引 | 有现成授权知识库时替换本地检索。只有应用日志索引时，不当成企业制度库。底层 [Qdrant](https://github.com/qdrant/qdrant) 已被上层服务管理时，避免绕过它直接查向量 |
| [Keycloak](https://www.keycloak.org/securing-apps/oidc-layers) / [OPA](https://www.openpolicyagent.org/docs/integration) / [SpiceDB](https://github.com/authzed/spicedb) | 企业身份管理、策略判定、关系授权 | 身份优先复用现有登录协议。已有策略或对象授权时复用其判断，避免平行维护。登录成功本身不足以证明可以读取特定对象 |
| [Plane](https://github.com/makeplane/plane) / [Temporal](https://docs.temporal.io/temporal) | 前者管理项目和迭代，后者保证应用代码在故障后继续执行 | 已有 Plane 可替换 OpenProject。只有业务系统能把执行实例明确映射到业务状态时才考虑 Temporal |
| [Gitea](https://github.com/go-gitea/gitea) / [Odoo 社区版](https://github.com/odoo/odoo) / [Frappe Helpdesk](https://github.com/frappe/helpdesk) | 私有代码托管、企业业务管理、客户服务 | 分别是 GitLab CE、ERPNext、Zammad 的替代项。实际客户采用哪套就优先接哪套，暂不为同一职责并行做两套 |

- **应用侧。** [Dify](https://docs.dify.ai/en/cloud/use-dify/build/workflow-chatflow)主要用于搭建 AI 应用，[Letta](https://docs.letta.com/concepts/stateful-agents)用于运行有持续状态的 Agent。优先按 AGL 调用方看待。
- **示例和许可。** [MCP Memory](https://github.com/modelcontextprotocol/servers/blob/main/SECURITY.md)保留为协议示例。[n8n](https://docs.n8n.io/n8n-community-license/)和 [Camunda 8](https://docs.camunda.io/docs/reference/licenses/)有特定许可和生产使用条件，暂不作为这批开源基线。以上许可按链接所指项目与版本记录，未评估打包再分发。

## 用两个问题检查名单

**研发交接。代码没变，上次复核还覆盖现在的要求吗？** GitHub 或 GitLab 给出实际提交与检查。OpenProject 给出变更后的验收范围和阻塞项。BookStack 给出兼容性规范原件。SAG-Wiki 找到目录里的旧客户端故障记录。Mem0 提醒曾有临时例外。某项找不到时明确留下缺口，不能拿另一个来源的相似说法补齐。

**售后交接。客服答应退款，财务实际处理到哪一步？** Zammad 留下沟通记录。ERPNext 的[退货记录](https://docs.frappe.io/erpnext/sales-return)与[贷项及退款处理](https://docs.frappe.io/erpnext/credit-note)反映不同业务动作。只有审批在外部系统时再加 Flowable。此时即使完全没有记忆库和检索库，两套系统也能提供独立价值。

**接入成立的最低条件**。在看不到上一段聊天的新会话里，凭工作编号能找到有明确依据的关联对象。每个来源能给出独有内容或授权判断，保留原件引用、可用版本及读取时间。换人后按新权限读取。无关联、无权、读取失败各自保留状态，对无权者不暴露对象是否存在。

本轮依据官方资料、公开案例、公开 PR 和 AGL 既有文档做选型。案例用于解释采用动机，未将厂商描述视作独立测评。未安装项目、接入企业数据或做效果实验。名单不代表这些连接器已经交付，也不证明 AGL 能减少多少错误或工时。
