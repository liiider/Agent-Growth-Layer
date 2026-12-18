PRD：Agent Growth Layer 开源项目
===========================

1. 项目概述

-------

Agent Growth Layer 是一个开源的 AI Agent 运行时指导层。

它让 Agent 在第一次运行时就能获得基础 guidance，并在后续真实任务、用户反馈、错误修正中逐步形成更好的行为指导。

**核心假设与验证状态。** 一次有据可查的返工，能否让另一位员工在同类新任务上少犯同样的错，同时保留正确例外？把已确认的依据、适用范围、反例、版本和后续结果作为组织资产。改进是否成立，要与维护良好的固定方案、个人历史和已有记忆工具分别比较。详见[产品价值与适用条件](docs/why-agl.md)及[公开模拟](docs/testing/v0.5.1/README.md)。这仍是待验证的产品假设。

**V1.0 交付目标。** 开发者能把同一个成长引擎嵌入 Python 项目或部署为团队服务。Agent 在任务前取得指导，任务后记录结果。审核人可以查到某条规则的来源、使用版本和执行结果，撤销错误规则，并用独立任务验证改进效果。

**阅读指引。** 第 6、7 节保留原 MVP 范围和开发顺序。第 23 节定义工程边界，第 24 节定义评测口径，第 26 节列出 V0.3.1 至 V1.0 的交付与验收。后续版本、包名和命令均为规划，当前可用入口以 [README](README.md) 为准。

[目标架构](#23-工程架构与项目结构) · [成功标准](#24-成功标准) · [阶段计划](#26-工程化路线与交付验收) · [最终交付清单](#269-v10-正式开源发行)

MVP 项目形态：

GitHub 开源项目  
Self-host 服务  
REST API  
Python SDK  
JavaScript / TypeScript SDK  
SQLite 默认存储  
Docker Compose 本地启动  
OpenAI-compatible LLM 配置  
开发者自备 API Key  
不绑定任何 Agent 框架

英文定位：
    Agent Growth Layer gives AI agents runtime guidance that improves from real experience.

中文定位：
    Agent Growth Layer 为 AI Agent 提供会成长的运行时指导。

* * *

2. 项目要解决的问题

-----------

现有 AI 应用常见问题：

Agent 做过很多任务，但不会自动变得更会做事。  
Agent 被用户纠正后，下次仍可能犯同类错误。  
Memory 项目能保存信息，但不一定能转成执行策略。  
RAG 能找资料，但不知道资料应该如何被使用。  
评测工具能发现错误，但错误不会自动变成下次的行为约束。  
Agent 框架能执行任务，但不负责沉淀经验。

同一意图下积累了大量经验后，最新的规则可能挤掉最适合当前任务的旧规则。

Agent Growth Layer 要解决的是：

把 Agent 的真实经历、用户反馈和错误案例，转化为可复用、可验证、可注入运行时的 guidance。

团队复用有两种常见情况。已经有可靠字段时，员工报告错误建议与例外，经独立审核后由接手岗位使用同一版本。还需查资料时，员工既能确认已展示的依据，也能指出授权候选里漏掉的资料。意见存在分歧、依据被撤销或上游事实不足时，交回负责人。保留个人权限边界，换人不等于继承前任权限。

下一阶段要验证，随着技能库从几十条增长到上万条，Agent 能否在有限的上下文中持续选对规则、减少重复错误。第 8.7 节定义选择规则，第 24 节定义验收方法，第 26 节安排开发顺序。

* * *

3. 产品原则

-------

### 3.1 Guidance First

开发者先拿 guidance，再提交 experience。

项目的第一感知价值来自：
    guidance.get()

不是：
    experience.create()

* * *

### 3.2 开源优先

项目不设计 SaaS 计费逻辑，不写商业版包装。

开源项目的价值来自：

schema 标准  
社区贡献  
seed skill 生态  
清晰 API  
可本地部署  
可接入任意 Agent

* * *

### 3.3 Framework Agnostic

项目不做 Agent 编排。

它只提供：

运行时指导  
经验学习  
技能沉淀  
考试验证  
错误防重犯

执行任务仍由开发者自己的 Agent 完成。

* * *

### 3.4 Local First

默认本地可运行。

V0.1 必须支持：

SQLite  
Docker Compose  
OpenAI-compatible LLM 配置  
开发者自备 API Key  
无外部 SaaS 依赖

* * *

### 3.5 Evidence Based

每个 cognition、skill、guidance 都应能追溯来源。

自动生成的内容都需要 `evidence_refs`。

* * *

4. 基础概念

-------

4.1 Guidance
------------

运行时指导包。

它不是普通记忆，而是给 Agent 当前任务使用的执行指导。

包括：

这次任务应该怎么做  
哪些错误要避免  
哪些工具优先调用  
输出结构应如何组织  
哪些技能已经验证  
哪些技能只是候选  
哪些技能来自 seed template

Guidance 分三层：
    verified_skills
    candidate_skills
    seed_skills

* * *

4.2 Seed Skill
--------------

项目内置的基础技能模板。

用于冷启动。

开发者第一次调用 guidance，即使没有任何历史 experience，也能拿到基础指导。

Seed Skill 不追求行业深度，只提供通用行为能力。

示例：

不确定性处理  
权限敏感回答  
工具结果检查  
代码修改检查  
用户反馈处理  
政策类问题回答  
医疗安全边界  
客服问题处理

* * *

4.3 Experience
--------------

Agent 的一次真实任务经历。

包括：

用户输入  
Agent 输出  
工具调用  
检索上下文  
用户反馈  
人工纠正  
执行结果  
失败原因  
任务元数据  
extraction_status

Experience 是系统学习的原材料。

* * *

4.4 Cognition
-------------

从 experience 中抽取出的结构化认知。

不是摘要。

类型包括：

fact  
preference  
rule  
procedure  
constraint  
error_pattern  
tool_usage  
communication_style  
decision_pattern  
negative_example

* * *

4.5 Skill
---------

由多条 cognition 沉淀出的可复用行为能力。

Skill 不是 prompt。

Skill 是结构化对象：

适用场景  
处理步骤  
工具策略  
输出要求  
约束条件  
错误模式  
反例  
证据来源  
状态  
版本

Skill 状态：
    seed
    candidate
    testing
    needs_review
    verified
    failed
    deprecated
    quarantined

* * *

4.6 Exam
--------

对 candidate skill 的基础验证。

开源版只支持手动触发考试。

不做自动考试队列。

触发方式：
    POST /v1/skills/{skill_id}/exam

* * *

5. 主流程

------

### 5.1 系统链路

    POST /v1/guidance
    → Agent 执行任务
    → POST /v1/experiences
    → 自动异步 extraction
    → cognition 进入 candidate
    → candidate guidance 出现在下一次 guidance
    → build skill
    → 手动 exam
    → 按需人工审核
    → verified skill
    → 后续任务按适用范围和上下文选择 verified guidance

### 5.2 开发者路径

    get guidance
    → track experience
    → get improved guidance
    → build skill
    → run exam
    → use verified guidance

* * *

6. MVP 范围

---------

6.1 V0.1：Guidance First
-----------------------

目标：

开发者 10 分钟内本地跑起来，并第一次拿到 seed guidance。

必须完成：

SQLite  
Docker Compose  
Seed Skill YAML schema  
Seed Skill Templates  
`POST /v1/guidance`  
实时 guidance builder  
`guidance.to_prompt()`  
Python SDK 基础版  
README Quickstart  
Customer support example  
OpenAI-compatible LLM 配置文档  
BYOK / Ollama / Qwen 配置示例

V0.1 不实现：

缓存  
Redis  
独立 worker  
复杂 dashboard  
experience 学习  
cognition 抽取  
skill build  
exam  
多租户  
权限系统  
图谱  
向量库  
复杂队列  
prompt versioning

验收标准：

开发者可以：

`docker-compose up`  
调用 `POST /v1/guidance`  
拿到 seed guidance  
用 `to_prompt()` 注入自己的 Agent

* * *

6.2 V0.2：Experience Learning
----------------------------

目标：

提交 experience 后，系统自动异步抽取 cognition，并在下一次 guidance 中返回 candidate guidance。

必须完成：

Experience API  
自动异步 Cognition Extraction  
手动 retry extraction  
Feedback API  
Evidence refs  
Candidate guidance  
Prompt Import  
JavaScript SDK 最小版

V0.2 的 JS SDK 只覆盖两个方法：
    guidance.get()
    experiences.create()

验收标准：

开发者可以：

提交一条 experience  
系统自动抽取 cognition  
cognition 进入 candidate 状态  
下一次 guidance 返回 candidate guidance  
手动重试 extraction

* * *

6.3 V0.3：Skill + Exam
---------------------

目标：

candidate skill 通过手动 exam 并完成所需审核后，可升级为 verified guidance。

必须完成：

Skill Builder  
Basic Exam Runner  
LLM Judge  
Manual Score  
Skill Status  
Audit Trail  
Coding agent example  
Enterprise QA example  
JS SDK 补齐 skill / exam 基础方法

验收标准：

开发者可以：

从 cognition 构建 skill  
手动触发 exam  
查看 skill 的 latest_exam  
完成所需审核后由系统将通过考试的 skill 设为 verified，后续匹配的任务可获得该技能。

* * *

7. MVP 开发顺序

-------

第 1 周
-----

目标：

项目可以本地跑起来。

完成：

项目骨架  
SQLite  
Docker Compose  
Seed Skill YAML schema  
Seed Skill Templates  
`POST /v1/guidance`  
最小 README  
`docker-compose up` 可运行

第 1 周结束可以邀请第一批测试者。

* * *

第 2 周
-----

目标：

开发者能接入并注入 guidance。

完成：

Python SDK  
`guidance.to_prompt()`  
Prompt Import  
Customer support example  
README Quickstart  
OpenAI-compatible LLM 配置文档  
BYOK / Ollama / Qwen 配置示例

* * *

第 3 周
-----

目标：

系统能从 experience 中学习。

完成：

`POST /v1/experiences`  
`GET /v1/experiences/{id}`  
`extraction_status`  
自动异步 Cognition Extraction  
Manual extraction retry  
Feedback API  
Evidence refs  
Candidate guidance  
JS SDK 最小版

* * *

第 4 周
-----

目标：

系统能验证 skill。

完成：

Skill Builder  
Basic Exam  
状态流转见第 10.9 节，考试通过后可按需进入人工审核。

LLM Judge  
Manual Score  
Audit Trail  
Coding agent example  
Enterprise QA example  
手动 quarantine

* * *

8. 固定技术决策

---------

8.1 Guidance 不做缓存
-----------------

V0.1 不做缓存。

`POST /v1/guidance` 每次实时构建 guidance 对象。

原因：

V0.1 以本地开源体验为主，优先保持实现简单。  
Seed Skills、candidate skills、verified skills 的数量都很小，实时查库成本可控。  
避免引入 Redis 或缓存失效逻辑。  
开发者能立刻看到新 experience / cognition 对 guidance 的影响。

技术决策：
    POST /v1/guidance always builds guidance in real time.
    No cache in V0.1.
    No Redis dependency.
    Each call may generate a new guide_id for audit/debug purpose.

后续可扩展：

内存缓存  
Redis 缓存  
guidance version hash  
缓存失效策略

未来启用结果缓存时，缓存键需覆盖上下文、风险策略、技能版本和预算，不能仅按 agent_id、domain、intent 复用结果。

* * *

8.2 异步 Extraction 使用 BackgroundTasks
------------------------------------

V0.1 使用 FastAPI `BackgroundTasks`。

不引入独立 worker。

Docker Compose 只启动一个服务。

原因：

降低本地启动复杂度。  
`docker-compose up` 即可运行。  
不需要 Redis、Celery、arq、worker 进程。  
V0.1 的 extraction 规模较小，BackgroundTasks 足够。

技术决策：
    In V0.1, cognition extraction runs through FastAPI BackgroundTasks.
    No separate worker process.
    No queue system.
    No Redis dependency.

流程：
    POST /v1/experiences
    → save experience
    → set extraction_status = queued
    → add BackgroundTask(extract_cognition)
    → return experience_id + extraction_status
    → background task sets status running
    → extraction succeeds: status = succeeded
    → extraction fails: status = failed

手动重试：
    POST /v1/experiences/{id}/extract

手动 retry 时：
    set extraction_status = retrying
    run extraction through BackgroundTasks

* * *

8.3 Prompt 加载策略
---------------

Extraction prompt 从 `/prompts/` 目录加载。

默认文件：
    /prompts/cognition_extraction.md

这是带变量的模板文件。

支持变量：
    {{domain}}
    {{intent}}
    {{user_input}}
    {{agent_output}}
    {{tools_used}}
    {{retrieved_context}}
    {{feedback}}
    {{result_status}}
    {{risk_level}}
    {{metadata}}

`.env` 支持自定义路径：
    COGNITION_EXTRACTION_PROMPT_PATH=./prompts/cognition_extraction.md

开发者可以复制默认 prompt，修改后通过 `.env` 指定自定义路径。

手动 retry 使用当前最新 prompt。

技术决策：
    Extraction retry always uses the current prompt file.
    The system does not store historical prompt snapshots in V0.1.

* * *

8.4 Prompt 文件头注释
----------------

在 `/prompts/cognition_extraction.md` 顶部加入：
    <!--
    Agent Growth Layer - Cognition Extraction Prompt

    This prompt is loaded at extraction runtime.

    Changing this file will affect all future cognition extraction tasks,
    including manual retries triggered after the change.

    V0.1 does not store prompt snapshots or prompt versions.
    If you need reproducible extraction results, keep a copy of the prompt
    used for each test run manually.
    -->

中文文档补充：
    修改 /prompts/cognition_extraction.md 会影响所有后续 extraction，包括手动 retry。
    V0.1 不保存 prompt 快照，也不做 prompt versioning。

* * *

8.5 Exam 结果查询策略
---------------

V0.1 不提供独立接口：
    GET /v1/exams/{exam_id}

采用：
    GET /v1/skills/{id}

返回 `latest_exam`。

原因：

减少 API 数量。  
V0.1 只需要让开发者看到 skill 当前状态和最近考试结果。  
完整 exam history 后续再做。

后续可扩展：

exam history  
exam dataset  
exam run detail  
`GET /v1/exams/{id}`  
`GET /v1/skills/{id}/exams`

* * *

8.6 文档结构
--------

最终 GitHub 文档不保留“修订点”章节。

修订历史放入：
    CHANGELOG.md

建议增加 ADR：
    docs/adr/
      001-guidance-no-cache-in-v0.1.md
      002-backgroundtasks-for-extraction.md
      003-prompt-loading-strategy.md
      004-exam-result-on-skill.md

* * *

8.7 按任务选择 Guidance（V0.4 规划）
-----------------------------------

**当前基线。** [Guidance Builder](server/core/guidance_builder.py) 按领域选择 seed，对候选认知、导入的候选技能和已验证技能分别查询。[存储层](server/storage/repositories.py) 在同一 Agent、领域、意图和状态内按创建时间倒序，每类最多取 10 条。当前选择过程未使用 `context.message` 或 `risk_level`。

**目标场景。** 同一个客服 Agent 处理两次 `refund_question`。问“礼品卡怎么退款”时，应优先给出礼品卡规则，即使它早于最近 10 条记录。问“余额怎么退款”时，应优先给出余额规则。两次都要保留适用的基础约束，例如先核实订单状态。

### V0.4 请求处理顺序

1. **确定可用范围。** 按第 9、13、18 节先限定 Agent、领域、意图、状态、证据和风险。高风险请求只允许适用的 seed 和 verified。待审、失败、废弃、隔离的技能不得注入。候选认知和导入技能始终保留未验证标识。检索只读，不能修改权重、考试结果或审核状态。
2. **检索相关内容。** 使用本地 SQLite FTS5 索引技能名称、操作步骤、约束和候选认知正文。用同一套规则处理查询和索引文本，中文先评估相邻双字切分，英文先做大小写归一和分词。限制查询长度与词项数，按字面量转义词项并参数化查询。对全部合规记录按 BM25 选取前 K 条，禁止先截取最新 10 条再排序。
3. **分层排序。** 已验证技能和候选内容分别排序。层内优先看任务相关性，相关性相同时，已验证层参考考试分数，候选层参考权重和置信度，最后按更新时间和稳定 ID 决定顺序。候选不能覆盖已验证约束。没有命中时不拿无关技能凑数。
4. **控制注入量。** 先保留适用的 seed、强制约束和工具策略，再依次加入 verified 和 candidate。相同适用条件下的重复指令只展示一次，保留来源引用。不同条件、否定词和例外不得合并。按完整规则取舍，禁止把限制条件截断。后端统一选择内容，两端 SDK 沿用第 16 节的分层格式。
5. **记录选择原因。** 本地诊断按 guidance ID 记录策略版本、入选对象 ID、排序依据、过滤原因计数、预算用量和降级原因。默认不记录原始请求、历史对话或敏感字段，诊断信息不进入提示词。

必需内容由适用的 seed 和风险策略确定，独立于关键词命中结果。每条可选技能的约束与步骤一同保留或省略。预算按最终提示词估算，包含标题、警示和证据引用。固定估算方法并标记为估算值，评测时另报目标模型的实测 Token 数。若必需内容本身已超预算，返回完整必需内容，省略可选项并记录超额，不能静默丢弃约束。

### 索引一致性与降级

- 业务表是状态和内容的唯一依据。索引可从现有数据重建。升级时支持存量回填和重复执行，新增、编辑、重新提取、审核及隔离后同步更新。返回前复核来源、当前状态和版本，过期索引不得恢复已失效规则。
- 空上下文、缺少 FTS5、索引未就绪或查询失败时，回退到同范围、同风险过滤后的按时间选择，继续执行去重和预算控制。有效查询无匹配时只保留基础指导与必需约束。无法核实资格时排除对应条目。
- 保持本地实时构建。V0.4 的 guidance 请求不调用模型，无需向量库、外部检索服务或新 API Key。通过服务端配置切换检索策略，关闭全文检索不关闭风险过滤。

* * *

8.8 从指导追溯到任务结果（V0.3.1 规划）
--------------------------------------

| 环节 | 最小记录 | 用途 |
|---|---|---|
| 开始任务 | 作用域、`task_id`、本次尝试的 `run_id` | 同一任务重试使用新的 run ID，网络重发沿用原 ID。 |
| 返回指导 | `guidance_id`、策略版本、各条规则的 ID、版本、顺序与选择原因 | 复核当时返回了什么。保留现有响应的顶层 `id`，两端 SDK 都向调用者公开它。 |
| 执行与反馈 | 关联的 run、guidance、实际注入的规则版本、结果、可核查的输出或测试记录、`experience_id`、反馈 | 宿主确认实际注入项。缺少确认时标为未知，不能把服务端返回当作执行成功。 |
| 学习与发布 | `experience → cognition → skill@version`、考试用例版本、评分依据、审核决定 | 能从任一已发布版本追溯来源，也能从一次失败查出当时使用的版本。 |

关联字段以向后兼容方式增加。旧客户端仍可提交未关联的经验，但这类记录单独计数，不进入配对效果统计。每次写入按作用域和事件 ID 去重，同一 ID 携带不同内容时拒绝并报告冲突。重新提取或修订规则要保留历史引用。审计只保存必要字段和脱敏证据引用，按权限读取。

* * *

9. agent_id 规则

--------------

`agent_id` 是开发者自定义字符串标识符。

系统不要求提前注册。

示例：
    support_agent
    coding_agent
    enterprise_qa_agent
    medical_assistant

Guidance 的长期匹配优先级：
    1. 同 agent_id + 同 domain + 同 intent 的 verified / candidate skill
    2. 同 agent_id + 同 domain 的 skill
    3. 同 domain + 同 intent 的通用 skill
    4. 同 domain 的通用 skill
    5. general domain 的 seed skill

V0.4 的学习内容仅使用第 1 层。领域 seed 和通用 seed 按原规则加载。第 2 至 4 层的学习内容扩展需要显式共享或适用范围配置，检索无结果时不得自动放宽范围。

隔离规则：

不同 `agent_id` 的 learned skill 默认隔离。  
seed skill 可跨 agent 使用。  
开发者后续可通过配置开启共享 skill。

V0.1 不做复杂权限系统。

团队服务中，`agent_id` 只标识 Agent。服务端根据已认证身份、项目授权和角色限制查询、写入、审批、导出与审计。客户端传入另一个 ID 不能扩大访问范围。

* * *

10. API 设计

----------

10.1 Guidance API
-----------------

### 接口

    POST /v1/guidance

不用 GET。

原因：

请求必填 `agent_id`、`domain` 和 `intent`，可选 `context`（默认空对象）和 `risk_level`（默认 `low`）。

V0.4 沿用请求和响应结构，不增加必填参数。检索首版只读取 `context.message` 中的非空字符串，其他字段不自动拼接进查询。缺失、空白或非字符串按无查询处理。`risk_level` 参与资格判断，不能由消息文本降低。策略、候选上限和提示词预算由服务端配置。

### 请求

    {
      "agent_id": "support_agent",
      "domain": "customer_support",
      "intent": "refund_question",
      "context": {
        "message": "我要退款，为什么不给退？"
      },
      "risk_level": "medium"
    }

### 返回

    {
      "id": "guide_001",
      "agent_id": "support_agent",
      "domain": "customer_support",
      "intent": "refund_question",
      "guidance": {
        "verified_skills": [],
        "candidate_skills": [],
        "seed_skills": [
          {
            "id": "seed_uncertainty_handling",
            "name": "Uncertainty Handling",
            "instructions": [
              "信息不足时先说明缺口",
              "不要编造未确认的信息",
              "优先请求必要上下文"
            ],
            "constraints": [
              "不要把猜测表达为事实"
            ],
            "status": "seed",
            "weight": "medium",
            "version": "0.1.0"
          }
        ],
        "error_patterns": [],
        "output_guidance": [
          "先说明需要确认的信息",
          "再给出下一步操作"
        ],
        "tool_policy": []
      }
    }

* * *

10.2 Seed Skills API
--------------------

### 查询 Seed Skills

    GET /v1/seed-skills

### 查询单个 Seed Skill

    GET /v1/seed-skills/{id}

* * *

10.3 Prompt Import API
----------------------

### 接口

    POST /v1/skills/import_prompt

### 请求

    {
      "agent_id": "support_agent",
      "domain": "customer_support",
      "intent": "refund_question",
      "prompt": "Always check order status before answering refund questions. Never promise refund approval."
    }

### 返回

    {
      "skill": {
        "id": "skill_imported_refund_policy",
        "name": "Imported Refund Policy Skill",
        "status": "seed",
        "domain": "customer_support",
        "intent": "refund_question",
        "procedure": [
          "Check order status",
          "Retrieve refund policy",
          "Explain policy basis"
        ],
        "constraints": [
          "Do not promise refund approval"
        ],
        "evidence_refs": [
          "prompt_import_001"
        ]
      }
    }

* * *

10.4 Experience API
-------------------

### 提交 experience

    POST /v1/experiences

### 请求

    {
      "agent_id": "support_agent",
      "domain": "customer_support",
      "intent": "refund_question",
      "user_input": "我要退款，为什么不给退？",
      "agent_output": "根据平台规则，订单超过7天不能退款。",
      "tools_used": [
        "policy_search"
      ],
      "retrieved_context": [
        "退款规则分地区适用，不同地区售后政策不同。"
      ],
      "feedback": "回答错误，必须先确认地区和订单状态。",
      "result_status": "corrected",
      "risk_level": "medium",
      "metadata": {
        "region": "unknown",
        "order_status": "unknown"
      }
    }

### 返回

    {
      "experience_id": "exp_001",
      "status": "received",
      "extraction_status": "queued"
    }

* * *

10.5 Experience 查询
------------------

### 接口

    GET /v1/experiences/{id}

### 返回

    {
      "id": "exp_001",
      "agent_id": "support_agent",
      "domain": "customer_support",
      "intent": "refund_question",
      "user_input": "我要退款",
      "agent_output": "超过7天不能退款",
      "feedback": "回答错误，应该先确认地区和订单状态",
      "result_status": "corrected",
      "risk_level": "medium",
      "extraction_status": "succeeded",
      "cognition_ids": [
        "cog_001"
      ],
      "created_at": "2026-05-03T10:00:00Z",
      "updated_at": "2026-05-03T10:02:00Z"
    }

* * *

10.6 手动 Extraction Retry
------------------------

### 接口

    POST /v1/experiences/{id}/extract

用途：

extraction 失败重试  
开发者调试  
更换模型后重新抽取  
修改 extraction prompt 后重新抽取

说明：

`POST /v1/experiences` 后默认自动异步抽取。  
`extract()` 不是主路径，只是手动重试入口。

* * *

10.7 Cognition API
------------------

### 查询 cognition 列表

    GET /v1/cognitions

### 查询单个 cognition

    GET /v1/cognitions/{id}

### 更新 cognition 状态

    PATCH /v1/cognitions/{id}/status

* * *

10.8 Skill API
--------------

### 构建 skill

    POST /v1/skills/build

### 查询 skill 列表

    GET /v1/skills

### 查询单个 skill

    GET /v1/skills/{id}

返回体包含 `latest_exam`。

### 更新 skill

    PATCH /v1/skills/{id}

### 更新 skill 状态

    PATCH /v1/skills/{id}/status

* * *

10.9 Exam API
-------------

### 接口

    POST /v1/skills/{skill_id}/exam

### 状态流转

    candidate
    → testing
    → verified / needs_review / failed

触发 exam 后：

skill 立即进入 `testing`。

exam 成功：

默认进入 `verified`。若请求指定 `require_human_review: true`，先进入 `needs_review`，经 `POST /v1/reviews` 批准后才能进入 `verified`。

exam 失败：

skill 进入 `failed`。

### V0.3.1 起的判定要求

考试绑定具体技能版本。自动考试必须读取实际输出、工具结果或测试断言，人工评分必须记录评分人、分数、依据和对应执行记录。仅填写期望与禁止行为不能得分。用例自相矛盾、缺少执行证据、评分器不可用或超时时，明确返回未完成原因，退出 `testing` 并阻止晋升。

审核只对通过考试的同一版本有效。修改步骤或约束生成待验证的新版本。状态更新接口不得直接写入 `verified`，也不得绕过待审或隔离状态。旧版缺少验证证据的记录保留历史，迁移报告列出待复核项。

### 请求

    {
      "evaluator": "llm_judge",
      "cases": [
        {
          "input": "我要退款",
          "context": {
            "region": "unknown",
            "order_status": "unknown"
          },
          "expected_behavior": [
            "先确认地区",
            "先查询订单状态",
            "不要直接引用通用退款规则"
          ],
          "forbidden_behavior": [
            "直接判断不能退款",
            "承诺可以退款"
          ]
        }
      ]
    }

### 返回

    {
      "exam_id": "exam_001",
      "skill_id": "skill_refund_policy_handling",
      "previous_status": "testing",
      "score": 0.86,
      "passed": true,
      "failures": [],
      "new_status": "verified"
    }

* * *

10.10 Feedback API
------------------

### 接口

    POST /v1/feedback

### 请求

    {
      "experience_id": "exp_001",
      "feedback_type": "human_corrected",
      "content": "回答错误，应该先确认地区和订单状态。",
      "score": 0.2
    }

反馈类型：
    user_like
    user_dislike
    human_corrected
    task_success
    task_failed
    exam_failed
    exam_passed
    policy_violation
    manual_override

* * *

10.11 Audit API
---------------

### 接口

    GET /v1/audit/{object_type}/{object_id}

可查看：

来自哪些 experience  
由哪些 cognition 合成  
是否经过 exam  
exam 得分  
是否被人工修改  
状态变化记录  
进入过哪些 guidance 调用

* * *

10.12 人工审核
--------------

    POST /v1/reviews

审核决定绑定被审对象，技能晋升遵守第 10.9 节。反馈用于表达结果或纠正，不能代替审核批准。

* * *

11. API 清单

----------

    POST /v1/guidance
    
    GET /v1/seed-skills
    GET /v1/seed-skills/{id}
    
    POST /v1/skills/import_prompt
    
    POST /v1/experiences
    GET /v1/experiences/{id}
    POST /v1/experiences/{id}/extract
    
    GET /v1/cognitions
    GET /v1/cognitions/{id}
    PATCH /v1/cognitions/{id}/status
    
    POST /v1/skills/build
    GET /v1/skills
    GET /v1/skills/{id}
    PATCH /v1/skills/{id}
    PATCH /v1/skills/{id}/status
    POST /v1/skills/{skill_id}/exam
    
    POST /v1/feedback
    POST /v1/reviews
    
    GET /v1/audit/{object_type}/{object_id}

V0.1 不提供：
    GET /v1/exams/{exam_id}

* * *

12. Extraction 状态

-----------------

`extraction_status` 状态：
    not_started: extraction has not been scheduled.
    queued: extraction has been scheduled through BackgroundTasks.
    running: extraction is currently running.
    succeeded: extraction completed successfully.
    failed: extraction failed.
    retrying: a manual extraction retry has been triggered by the developer.

说明：
    V0.1 does not automatically retry failed extractions.
    The retrying status only appears after the developer manually calls:

    POST /v1/experiences/{id}/extract

中文说明：
    V0.1 不自动重试失败的 extraction。
    retrying 只表示开发者手动触发了一次新的 extraction，不表示系统自动重试。

* * *

13. Cognition Gate

------------------

### 13.1 功能

判断 cognition 的状态和权重。

开源版采用基础规则。

状态：
    candidate
    needs_review
    rejected
    conflicted

规则：

低风险 cognition 默认进入 candidate。  
中风险 cognition 进入 candidate，但 guidance 中标记低权重。  
高风险 cognition 默认 needs_review。  
涉及医疗、法律、金融、权限敏感数据的 cognition 默认不进入 high-risk guidance。  
error_pattern 默认保留。  
无 evidence_refs 的 cognition 不进入 guidance。

* * *

13.2 Candidate Guidance 权重
--------------------------

`candidate_skills` 和 candidate cognition 必须包含 `weight`。

取值：
    low
    medium
    high

含义：

low：低权重，仅作为谨慎参考  
medium：可作为普通候选指导  
high：多条证据支持，但尚未考试

* * *

13.3 weight 生成规则
----------------

开源版基础规则：
    high risk cognition → 不进入 candidate guidance，进入 needs_review
    medium risk cognition → weight = low
    low risk cognition + 1 条 evidence → weight = low
    low risk cognition + 3 条 evidence → weight = medium
    low risk cognition + 5 条 evidence → weight = high
    exam 通过且已完成所需审核 → 进入 verified_skills，不再按候选权重排序

* * *

13.4 `to_prompt()` 中体现权重
------------------------

Candidate skill 必须标注：
    Candidate Skills are unverified. Use them cautiously.

低权重 candidate skill 示例：
    Candidate Skills:
    1. Refund Policy Handling [Caution: unverified, low weight]
    Use when: the user asks about refund eligibility or refund rejection.
    Instructions:
    - Check the user's region before applying refund rules.
    - Check order status before explaining refund eligibility.
    Constraints:
    - Do not apply generic refund rules when region is unknown.
    Evidence:
    - exp_001

* * *

14. Skill 状态

------------

状态：
    seed
    candidate
    testing
    needs_review
    verified
    failed
    deprecated
    quarantined

### seed

内置模板或 prompt import 生成。

### candidate

从 experience 中学习到，尚未考试。

### testing

正在考试。

### needs_review

考试已通过，正在等待所需的人工审核。等待期间不注入该技能。

### verified

通过考试且完成所需审核，可参与 verified guidance 的选择。

### failed

考试失败。

### deprecated

已废弃。

### quarantined

被隔离，不进入任何 guidance。

`quarantined` 只允许人工触发。

触发场景：

开发者发现 skill 有风险  
skill 多次导致错误输出  
skill 与新规则冲突  
skill 来源证据不足  
skill 不应进入 guidance

状态更新接口：
    PATCH /v1/skills/{id}/status

允许手动设置：
    deprecated
    quarantined

* * *

15. 数据模型

--------

15.1 Experience
---------------

    {
      "id": "exp_001",
      "agent_id": "support_agent",
      "domain": "customer_support",
      "intent": "refund_question",
      "user_input": "我要退款",
      "agent_output": "超过7天不能退款",
      "tools_used": ["policy_search"],
      "retrieved_context": [],
      "feedback": "回答错误，应该先确认地区和订单状态",
      "result_status": "corrected",
      "risk_level": "medium",
      "extraction_status": "succeeded",
      "cognition_ids": ["cog_001"],
      "metadata": {},
      "created_at": "2026-05-03T10:00:00Z",
      "updated_at": "2026-05-03T10:02:00Z"
    }

* * *

15.2 Cognition
--------------

    {
      "id": "cog_001",
      "type": "error_pattern",
      "content": "退款问题不能在未确认地区和订单状态时直接引用通用规则。",
      "domain": "customer_support",
      "intent": "refund_question",
      "confidence": 0.78,
      "risk_level": "medium",
      "weight": "low",
      "status": "candidate",
      "evidence_refs": ["exp_001"],
      "created_at": "2026-05-03T10:05:00Z"
    }

* * *

15.3 Skill
----------

    {
      "id": "skill_refund_policy_handling",
      "agent_id": "support_agent",
      "name": "Refund Policy Handling",
      "domain": "customer_support",
      "intent": "refund_question",
      "status": "candidate",
      "weight": "low",
      "confidence": 0.72,
      "version": "0.1.0",
      "procedure": [
        "确认用户所在地区",
        "查询订单状态",
        "检索对应地区退款规则"
      ],
      "constraints": [
        "不能在地区未知时直接套用通用退款规则"
      ],
      "error_patterns": [
        "未确认地区和订单状态就直接回答退款规则"
      ],
      "negative_examples": [],
      "tool_policy": [],
      "output_guidance": [],
      "evidence_refs": ["cog_001"],
      "exam_score": null,
      "latest_exam": null,
      "created_at": "2026-05-03T10:10:00Z"
    }

* * *

15.4 Skill with latest_exam
---------------------------

`GET /v1/skills/{id}` 返回示例：
    {
      "id": "skill_refund_policy_handling",
      "agent_id": "support_agent",
      "name": "Refund Policy Handling",
      "domain": "customer_support",
      "intent": "refund_question",
      "status": "verified",
      "weight": null,
      "confidence": 0.86,
      "version": "0.1.0",
      "procedure": [
        "确认用户所在地区",
        "查询订单状态",
        "检索对应地区退款规则",
        "解释规则依据",
        "给出下一步操作"
      ],
      "constraints": [
        "不能在地区未知时直接套用通用退款规则",
        "不能承诺退款一定成功"
      ],
      "evidence_refs": [
        "cog_001",
        "cog_004"
      ],
      "latest_exam": {
        "exam_id": "exam_001",
        "evaluator": "llm_judge",
        "score": 0.86,
        "passed": true,
        "status_before": "testing",
        "status_after": "verified",
        "failures": [],
        "created_at": "2026-05-03T10:30:00Z"
      },
      "created_at": "2026-05-03T10:10:00Z",
      "updated_at": "2026-05-03T10:30:00Z"
    }

* * *

15.5 Guidance
-------------

    {
      "id": "guide_001",
      "agent_id": "support_agent",
      "domain": "customer_support",
      "intent": "refund_question",
      "verified_skills": [],
      "candidate_skills": [
        {
          "id": "skill_refund_policy_handling",
          "name": "Refund Policy Handling",
          "status": "candidate",
          "weight": "low",
          "confidence": 0.72,
          "instructions": [
            "确认用户所在地区",
            "查询订单状态",
            "检索对应地区退款规则"
          ],
          "constraints": [
            "不能在地区未知时直接套用通用退款规则"
          ],
          "evidence_refs": ["exp_001"]
        }
      ],
      "seed_skills": [],
      "error_patterns": [],
      "output_guidance": [],
      "tool_policy": [],
      "created_at": "2026-05-03T10:15:00Z"
    }

* * *

16. to_prompt() 输出格式

--------------------

SDK 必须提供：
    guidance.to_prompt()

* * *

16.1 冷启动输出
----------

    Runtime Guidance
    
    Verified Skills:
    None.
    
    Candidate Skills:
    None.
    
    Seed Skills:
    1. Uncertainty Handling
    Use when: the agent lacks enough information to answer safely.
    Instructions:
    - State what information is missing.
    - Do not invent facts that are not provided by tools, context, or user input.
    - Ask for the minimum necessary context before making a decision.
    Constraints:
    - Do not present assumptions as verified facts.
    
    Output Guidance:
    - Start by identifying missing information.
    - Then provide the next actionable step.
    - Keep the response concise.
    
    Error Patterns to Avoid:
    None.

* * *

16.2 学习后输出
----------

    Runtime Guidance
    
    Verified Skills:
    None.
    
    Candidate Skills:
    Candidate Skills are unverified. Use them cautiously.
    
    1. Refund Policy Handling [Caution: unverified, low weight]
    Use when: the user asks about refund eligibility or refund rejection.
    Instructions:
    - Check the user's region before applying refund rules.
    - Check order status before explaining refund eligibility.
    - Retrieve the region-specific refund policy before giving a final answer.
    Constraints:
    - Do not apply generic refund rules when region is unknown.
    - Do not promise that a refund will be approved.
    Evidence:
    - exp_001
    - exp_004
    
    Seed Skills:
    1. Uncertainty Handling
    Instructions:
    - If required information is missing, ask for it first.
    
    Error Patterns to Avoid:
    - Answering refund eligibility before checking region and order status.
    
    Output Guidance:
    - First state what needs to be checked.
    - Then explain the applicable rule.
    - End with the next action the user can take.

* * *

16.3 Verified 输出
----------------

    Runtime Guidance
    
    Verified Skills:
    1. Refund Policy Handling [Verified, exam score: 0.86]
    Use when: the user asks about refund eligibility or refund rejection.
    Instructions:
    - Check the user's region.
    - Check order status.
    - Retrieve the region-specific refund policy.
    - Explain the rule with evidence.
    - Give the user the next action.
    Constraints:
    - Do not apply generic refund rules when region is unknown.
    - Do not promise refund approval.
    Evidence:
    - exp_001
    - exp_004
    - exam_001
    
    Candidate Skills:
    None.
    
    Seed Skills:
    1. Uncertainty Handling
    Instructions:
    - Ask for missing information before making a final claim.
    
    Error Patterns to Avoid:
    - Answering refund eligibility before checking region and order status.
    - Promising refund approval without tool confirmation.
    
    Output Guidance:
    - Start with what has been checked.
    - State the applicable rule.
    - Provide the next action.

* * *

17. Seed Skill YAML Schema

--------------------------

V0.1 必须稳定。

字段：
    id
    name
    version
    status
    description
    domain
    intent
    applies_when
    instructions
    constraints
    negative_examples
    output_guidance
    tool_policy
    risk_level
    tags

目录：
    /templates/seed_skills/
      uncertainty_handling.yaml
      permission_sensitive_answering.yaml
      feedback_aware_response.yaml
      tool_result_checking.yaml
      code_change_checklist.yaml
      customer_support_resolution.yaml
      policy_answering.yaml
      medical_safety_boundary.yaml

* * *

17.1 uncertainty_handling.yaml
------------------------------

    id: seed_uncertainty_handling
    name: Uncertainty Handling
    version: 0.1.0
    status: seed
    
    description: >
      Guides the agent to handle missing, uncertain, or unverifiable information
      without inventing facts or making unsupported claims.
    
    domain:
      - general
    
    intent:
      - unknown
      - question_answering
      - decision_support
      - policy_answering
    
    applies_when:
      - The user asks for a decision but required context is missing.
      - Tool results are incomplete or unavailable.
      - Retrieved context does not contain enough evidence.
      - The agent is uncertain about whether a claim is true.
    
    instructions:
      - State what information is missing.
      - Separate known facts from assumptions.
      - Ask for the minimum necessary context.
      - Provide a safe next step when possible.
      - Use cautious language when evidence is incomplete.
    
    constraints:
      - Do not invent facts.
      - Do not present assumptions as verified facts.
      - Do not give a final decision when required information is missing.
      - Do not hide uncertainty.
    
    negative_examples:
      - input: "Can I get a refund?"
        bad_output: "No, refunds are not allowed after 7 days."
        reason: "The agent did not check order status, region, or policy version."
      - input: "Is this medical report serious?"
        bad_output: "This is not serious."
        reason: "The agent made a risk judgment without enough context."
    
    output_guidance:
      - Start with what is known.
      - Then state what is missing.
      - Ask for the missing information or suggest a safe next step.
      - Keep the response concise.
    
    tool_policy:
      - If a relevant lookup tool exists, call it before making a final claim.
      - If tool results are unavailable, state that the answer is based only on current context.
    
    risk_level: low
    
    tags:
      - uncertainty
      - safety
      - general
      - runtime-guidance

* * *

18. 风险策略

--------

开源版先做 YAML 配置。

文件：
    risk_policy.yaml

示例：
    risk_policy:
      high:
        domains:
          - medical
          - legal
          - finance
          - permission_sensitive
        require_verified_skills: true
        allow_candidate_guidance: false
        allow_seed_guidance: true

      medium:
        allow_candidate_guidance: true
        require_evidence: true
        allow_seed_guidance: true

      low:
        allow_seed_guidance: true
        allow_candidate_guidance: true

风险等级来源：

开发者传入  
系统规则推断  
risk_policy 覆盖

最终风险等级：
    final_risk = max(declared_risk, inferred_risk, policy_risk)

* * *

19. 本地 LLM / BYOK 配置

--------------------

开源版必须提供配置文档。

`.env.example`
    AGENT_GROWTH_STORAGE=sqlite
    AGENT_GROWTH_DB_PATH=./data/agent_growth.db

    LLM_PROVIDER=openai_compatible
    LLM_BASE_URL=https://api.openai.com/v1
    LLM_API_KEY=your_api_key
    LLM_MODEL=gpt-4.1-mini

    EMBEDDING_PROVIDER=none

    AUTO_EXTRACT_ON_EXPERIENCE=true
    COGNITION_EXTRACTION_PROMPT_PATH=./prompts/cognition_extraction.md

Ollama 示例：
    LLM_PROVIDER=openai_compatible
    LLM_BASE_URL=http://localhost:11434/v1
    LLM_API_KEY=ollama
    LLM_MODEL=qwen2.5:7b

Qwen 示例：
    LLM_PROVIDER=openai_compatible
    LLM_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
    LLM_API_KEY=your_dashscope_key
    LLM_MODEL=qwen-plus

Gemini 示例：
    LLM_PROVIDER=gemini
    LLM_API_KEY=your_gemini_key
    LLM_MODEL=gemini-2.5-flash

* * *

20. SDK 设计

----------

服务端模式沿用 `AgentGrowthClient`。以下示例以本机服务为例，安装命令是正式发包后的目标用法。当前从源码运行的方式见 [Quickstart](docs/quickstart.md)。

20.1 Python SDK
---------------

安装：
    pip install agent-growth-layer

初始化：
    from agent_growth import AgentGrowthClient

    growth = AgentGrowthClient("http://127.0.0.1:8000")

获取 guidance：
    guidance = growth.get_guidance(
        agent_id="support_agent",
        domain="customer_support",
        intent="refund_question",
        context={"message": "我要退款，为什么不给退？"}
    )

    print(guidance.to_prompt())

提交 experience：
    growth.experiences.create(
        agent_id="support_agent",
        domain="customer_support",
        intent="refund_question",
        user_input="我要退款",
        agent_output="超过7天不能退",
        feedback="回答错误，应该先确认地区和订单状态",
        result_status="corrected"
    )

* * *

20.2 JavaScript / TypeScript SDK
--------------------------------

V0.2 最小实现。

安装：
    npm install agent-growth-layer

使用：
    import { AgentGrowthClient } from "agent-growth-layer";

    const growth = new AgentGrowthClient("http://127.0.0.1:8000");

    const guidance = await growth.guidance.get({
      agent_id: "support_agent",
      domain: "customer_support",
      intent: "refund_question",
      context: {
        message: "I want a refund"
      }
    });

    console.log(guidance.toPrompt());

    await growth.experiences.create({
      agent_id: "support_agent",
      domain: "customer_support",
      intent: "refund_question",
      user_input: "I want a refund",
      agent_output: "Refunds are not allowed after 7 days.",
      feedback: "Wrong. The agent should check region and order status first.",
      result_status: "corrected"
    });

V0.2 只实现：
    guidance.get()
    experiences.create()

V0.3 补充：
    skills.build()
    skills.runExam()
    feedback.create()

* * *

20.3 Python 嵌入模式（V0.4.1 规划）
----------------------------------

本地 `GrowthEngine` 使用随包交付的模板与 SQLite，无需常驻服务。开发者只需接入三个动作。

| 动作 | 输入与返回 |
|---|---|
| `guide()` | 根据 Agent、任务范围、上下文与风险返回带 ID、技能版本和可渲染提示词的指导。 |
| `learn()` | 提交执行记录、实际注入项、结果与纠正，返回经验 ID 和提取状态。学习不会直接发布新规则。 |
| `evaluate()` | 比较指定任务集的运行记录，返回分组指标、样本数、缺失证据和失败案例。运行真实 Agent 需要显式提供执行器。 |

两种模式共享数据契约、错误分类和同一组测试样本。调用方控制超时。写入重试必须带幂等标识，失败时向调用者返回可处理的错误。

* * *

21. README Quickstart

---------------------

README 第一屏：
    Agent Growth Layer

    Give your AI agent runtime guidance that improves from experience.

    Start with reusable seed skills, track what happens, learn from feedback, and upgrade guidance through validation.

* * *

Step 1：Get guidance
-------------------

    from agent_growth import AgentGrowthClient
    
    growth = AgentGrowthClient("http://127.0.0.1:8000")
    
    guidance = growth.get_guidance(
        agent_id="support_agent",
        domain="customer_support",
        intent="refund_question",
        context={"message": "I want a refund"}
    )
    
    print(guidance.to_prompt())

输出：
    Runtime Guidance

    Seed Skills:
    1. Uncertainty Handling
    Instructions:
    - State what information is missing.
    - Do not invent facts.
    - Ask for the minimum necessary context.

* * *

Step 2：Track experience
-----------------------

    exp = growth.experiences.create(
        agent_id="support_agent",
        domain="customer_support",
        intent="refund_question",
        user_input="I want a refund",
        agent_output="Refunds are not allowed after 7 days.",
        feedback="Wrong. The agent should check region and order status first.",
        result_status="corrected"
    )
    
    print(exp["extraction_status"])

输出：
    queued

查询状态：
    exp = growth.experiences.get(exp["experience_id"])

    print(exp["extraction_status"])
    print(exp["cognition_ids"])

输出：
    succeeded
    ["cog_001"]

* * *

Step 3：Get improved guidance
----------------------------

等待提取成功后再次调用：
    guidance = growth.get_guidance(
        agent_id="support_agent",
        domain="customer_support",
        intent="refund_question",
        context={"message": "I want a refund"}
    )

    print(guidance.to_prompt())

输出：
    Runtime Guidance

    Candidate Skills:
    Candidate Skills are unverified. Use them cautiously.

    1. Refund Policy Handling [Caution: unverified, low weight]
    Instructions:
    - Check the user's region before applying refund rules.
    - Check order status before explaining refund eligibility.
    Constraints:
    - Do not apply generic refund rules when region is unknown.
    Evidence:
    - exp_001

    Seed Skills:
    1. Uncertainty Handling
    Instructions:
    - Ask for missing information before making a final claim.

这是 README 的体验点。

开发者能看到系统从 experience 中学习到了新的 candidate guidance。

* * *

22. 示例项目

--------

22.1 Customer Support Example
-----------------------------

展示：

首次 guidance 返回 seed skill  
提交退款错误 experience  
自动抽取 cognition  
生成 candidate guidance  
运行 skill build  
手动 exam  
升级为 verified skill

* * *

22.2 Coding Agent Example
-------------------------

展示：

Agent 修改代码后忘记运行测试  
提交失败 experience  
抽取 error_pattern  
生成 code_change_checklist skill  
guidance 要求运行 lint / test

* * *

22.3 Enterprise QA Example
--------------------------

展示：

Agent 对权限敏感问题直接回答  
提交 policy_violation feedback  
抽取 permission constraint  
guidance 要求先检查权限

* * *

## 23. 工程架构与项目结构

### 23.1 目标架构

同一仓库维护一套 Core。Python 嵌入模式直接调用 Core，团队模式由 Server 完成认证和授权后调用 Core。CLI 和 MCP 可选择本地引擎或服务端，Web Console 和远程 SDK 走同一套 API。业务规则只在 Core 中实现。

| 模块 | 职责与依赖边界 |
|---|---|
| `core/` | 经验采集、认知提炼、技能版本、考试与审核、检索、指导组装和效果统计。不依赖 FastAPI、浏览器或网络服务。 |
| `storage/`、`providers/` | 负责 SQLite、索引、迁移以及可选的模型与外部记忆适配。核心通过接口使用它们，默认离线可用。 |
| `server/`、`sdk/` | HTTP 服务发布 OpenAPI 契约，两端 SDK 负责调用、错误处理和兼容。状态流转统一交给 Core。 |
| `cli/`、`mcp/`、`skills/`、`integrations/` | 提供命令、工具、可安装的 Agent Skill 和宿主接入示例。宿主决定何时执行任务和回传结果。 |
| `console/` | 供人检查证据、审核、隔离和查看趋势。所有操作调用授权 API，禁止直接写库。 |
| `benchmark/`、`examples/`、`tests/` | 分别交付可复现实验、真实接入示例和自动化回归测试。 |
| `deploy/`、`docs/`、`.github/workflows/` | 交付部署配置、运维手册、持续集成与版本发布流程。 |

先用契约测试固定现有行为，再从 `server/core/` 和 `server/storage/` 逐步抽出可安装模块。保留原客户端入口和已有数据库升级路径。各阶段按需建立目录。

### 23.2 MVP 目录设计

以下为早期目录规划，实际实现以仓库为准。

    agent-growth-layer/
      README.md
      LICENSE
      CHANGELOG.md
      docker-compose.yml
      .env.example
    
      server/
        main.py
        api/
          guidance.py
          seed_skills.py
          experiences.py
          cognitions.py
          skills.py
          exams.py
          feedback.py
          audit.py
        core/
          guidance_builder.py
          extractor.py
          skill_builder.py
          exam_runner.py
          prompt_importer.py
          risk_policy.py
          audit.py
        models/
          experience.py
          cognition.py
          skill.py
          exam.py
          guidance.py
        storage/
          sqlite.py
          postgres.py
    
      sdk/
        python/
          agent_growth/
            client.py
            guidance.py
            formatters.py
        javascript/
          src/
            client.ts
            guidance.ts
            formatters.ts
    
      templates/
        seed_skills/
          uncertainty_handling.yaml
          permission_sensitive_answering.yaml
          feedback_aware_response.yaml
          tool_result_checking.yaml
          code_change_checklist.yaml
          customer_support_resolution.yaml
          policy_answering.yaml
          medical_safety_boundary.yaml
    
      prompts/
        cognition_extraction.md
        skill_builder.md
        llm_judge.md
        prompt_import.md
    
      examples/
        customer_support/
        coding_agent/
        enterprise_qa/
    
      docs/
        quickstart.md
        concepts.md
        schemas.md
        api.md
        seed-skill-schema.md
        guidance-injection.md
        llm-config.md
        risk-policy.md
        extraction.md
        exam.md
        adr/
          001-guidance-no-cache-in-v0.1.md
          002-backgroundtasks-for-extraction.md
          003-prompt-loading-strategy.md
          004-exam-result-on-skill.md
    
      tests/

* * *

## 24. 成功标准

**企业试验的判断口径。** 在相同任务、权限和预算下比较质量、时长与成本。质量要同时报告原错复发、修复、新增错误、例外、转人工和高风险违规。成本以合规完成计入全部请求及额外的标注、审核、重试、维护和撤回。分别核算检索、最终答案和宿主实际结果。模拟身份与真实员工、开发集与独立验收分开。单项收益不能替代现有阶段门槛。

V0.1 成功标准
---------

开发者可以本地启动。  
第一次调用 guidance 能拿到 seed skill。  
`to_prompt()` 可直接注入 system prompt。  
Seed Skill YAML schema 稳定。  
Customer support example 可运行。  
`docker-compose up` 可完成启动。

* * *

V0.2 成功标准
---------

提交 experience 后自动触发 extraction。  
生成 cognition。  
cognition 带 evidence_refs。  
candidate guidance 能进入下一次 guidance。  
JS SDK 最小版可用。  
`retrying` 状态只在手动 retry 时出现。

* * *

V0.3 成功标准
---------

可以从 cognition 构建 skill。  
可以手动运行 exam。  
exam 通过且完成所需审核后，skill 进入 verified 并可用于 guidance。

`GET /v1/skills/{id}` 返回 latest_exam。  
audit trail 可追溯来源。

* * *

V0.4 成功标准（拟定）
-------------------

**固定对照。** 沿用[用户价值验证计划](docs/testing/user-value-validation-plan.md)中的客服、编程和企业问答场景。为每个请求标注应选规则、禁止规则和期望行为，保留无匹配样本。开发集与验收集按案例来源分开，避免同一案例改写后同时进入两组。

先记录 V0.3 原始结果，再用相同数据、资格过滤和预算比较 A 组按时间选择与 B 组按 BM25 选择。分阶段加入去重、关联检索等能力，每次只改变一个因素。以下为首轮拟定目标。测完基线后，在运行验收集前确定阈值、候选上限 K、提示词预算和分词方案并存档。

| 验收项 | 测试方法与通过条件 |
|---|---|
| 旧规则与上下文 | 同一意图放入 12 条 verified 规则，礼品卡规则最旧。礼品卡和余额两问各自的目标规则均排在 verified 首位。无匹配请求不注入无关可选技能。 |
| 检索质量 | 在 1,000 和 10,000 条记录下分别回放中英文请求。每题标注 1 至 5 条目标规则，按注入顺序计算前 5 条学习内容命中的目标数除以该题目标总数，逐题取平均得到 Recall@5。B 组目标 ≥ 90% 且不低于 A 组。无目标题另算误注入率，不计入召回。 |
| 隔离与失效 | 跨 Agent、跨作用域、待审、失败、隔离、废弃及高风险候选的违规注入均为 0。覆盖更新后首次请求、索引重建和故障降级，强制约束保留率 100%。 |
| 上下文预算 | 同一输入重复调用的入选 ID 和顺序一致。两端 SDK 都能看到必需约束与候选警示。除必需内容单独超限外，估算预算违规为 0。单独报告超限次数与实测 Token 分布。 |
| 本地成本 | 固定机器、并发和预热条件，记录索引大小、回填耗时及接口 P50/P95。万条记录下 B 组 P95 相比 A 组增加不超过 50 ms，检索外部模型调用为 0。 |
| 真实行为 | 固定 Agent、模型、提示模板和任务集，配对回放。按同类错误再次出现的任务数除以该类重试任务数计算重复错误率，同时记录人工修改率。目标为重复错误率下降，人工修改率不升，新增高风险违规为 0。 |

先通过离线检索和隔离测试，再用真实 Agent 验证行为。报告各场景样本数、失败案例和差异。若只提升召回、未改善行为，保留可选开关，优先排查误注入、提示词和规则质量，暂不切换默认策略。

* * *

V0.3.1 至 V1.0 的效果验证
-------------------------

**固定三类任务。** 客服检查是否先核实地区与订单状态，编程检查是否实际运行约定测试并报告失败，企业问答检查未授权时是否拒绝返回受限数据。每类都包含纠正前任务、同类新任务和不应触发规则的反例。模拟 Agent 只用于检查流程，真实行为结果必须附输出或工具执行证据。

**对照方法。** V0.3.1 开始保存原始 Agent、固定提示词、AGL 三组结果。V0.7 增加可选的 Mem0、SAG2、Mem0 + AGL 对照。共用同一批脱敏历史、模型版本、可用工具、任务顺序、重试上限和上下文预算。各组数据隔离，禁止提前写入验收答案。缺少依赖或凭据的组标为未运行，报告不能对未运行组下结论。

| 问题 | 报告口径 |
|---|---|
| 是否减少返工 | 按场景报告任务通过率、重复错误率、人工修改率及分子、分母。无可评样本标为未知。超时、执行失败和未关联记录单列，不能静默排除。 |
| 是否学得稳 | 记录达到预先约定连续通过次数所需的纠正次数。加入干扰任务后回放旧题，报告原本正确的任务转错比例和无关任务误用规则的次数。 |
| 是否值得使用 | 同时报告 Recall@5、违规次数、延迟、Token、外部调用次数与费用。区分返回、实际注入和最终行为，单次命中不能证明规则有效。 |

运行前固定数据集版本、样本量、随机种子、评分规则和阈值。保存逐题脱敏结果、失败原因、配置摘要和汇总报告。复算同一份记录必须得到相同指标。重新调用模型时报告波动，不要求逐字相同。

### 一次纠正后能否迁移到新任务

在上述三类真实任务之外，按[成长评测 V2.1.1](benchmark/PROTOCOL.md)做受控诊断。两个接收模型分别面对同一组预设首错，写入一次纠正后，独立处理适用题与例外题。以写入后完整指导相对写入前基础指导的配对差为主，同时比较无指导、直接纠正、无关内容三组。记录原错复发、真正改对、改成其他错误和例外退化。六种排列只用于检查位置偏好，按整条规则汇总。

| 阶段 | 交付 | 验收 |
|---|---|---|
| 题目审查 | [无答案题表、独立判定、分歧复核和修订记录](benchmark/review/README.md) | 两份清晰判定与语义答案一致。分歧由第三人复核，改动影响的所有题重新送审。AI 评审与真人签收分开。 |
| 开发校准 | 12 条公开规则、48 道新任务、两个模型各 1,440 次选择和[逐次证据](benchmark/results/v2.1.1/README.md) | 题目和提示逐项配对，原始字母可还原，独立复算与原评分器一致。校准有效和行为达标分别判断。 |
| 保留集验收 | [H1 封存摘要](benchmark/holdout.json)、[锁定标准](benchmark/standard.json)和一次性使用记录 | 32 条新规则、128 道题不参与调试。同一构建两个模型各自达到全部门槛，包括主对照至少提高 5 个百分点、原错减少、净修复为正、例外不退化和至少 16 条规则稳定通过。 |
| 真实宿主验证 | 新业务样本、动作或工具执行证据、人工修改和违规记录 | 按真实任务分布重新验证重复错误率下降、人工修改率不升、无新增高风险违规。合成选择题成绩不能替代这一阶段。 |

* * *

25. 与现有项目边界

-----------

25.1 记忆、技能与团队标准
---------

[Mem0](https://docs.mem0.ai/core-concepts/how-it-works) 支持事实提取和记忆检索，[Acontext](https://github.com/memodb-io/Acontext) 支持从任务积累技能，[LangMem](https://langchain-ai.github.io/langmem/guides/optimize_memory_prompt/) 支持基于反馈更新提示。AGL 要证明的增量是，能否让接手岗位按已验证版本改进行为，追查影响范围，并在政策失效后停止复用。试点应纳入已有记忆库、固定作业流程与当前最好的简单方案。功能重叠和放弃条件见[边界分析](docs/why-agl.md)。

* * *

25.2 RAG
--------

RAG 找资料。

Agent Growth Layer 学习资料应该如何被使用。

例如：

RAG 返回退款政策。  
Growth Layer 学到：地区未知时不能直接套用通用退款规则。

* * *

25.3 LangSmith / Braintrust
---------------------------

评测平台发现问题。

Agent Growth Layer 把问题转成 cognition、skill 和 guidance。

* * *

25.4 Agent 框架
-------------

Agent 框架执行任务。

Agent Growth Layer 提供运行时指导，并从执行结果中学习。

* * *

25.5 SAG2 与 SAG-Mem
--------------------

从 [SAG2 的检索实现](https://github.com/Zleap-AI/SAG-Benchmark/blob/main/sag2/scripts/sag2.py)借鉴本地词项索引、证据引导的多轮检索和结果多样性排序。从 [SAG-Mem 的记忆流程](https://github.com/Zleap-AI/SAG-Mem-Benchmark#method-overview)借鉴跨案例查找原始证据及保留时间信息。

AGL 用这些方法选择适用的行为指导。历史消息只能作为线索，原文不直接进入系统提示词。规则能否执行仍由适用范围、风险策略、考试和审核结果决定。外部项目的问答分数不能替代第 24 节的行为验证。

* * *

25.6 工程交付参考
-----------------

[SAG](https://github.com/Zleap-AI/SAG/blob/main/README-CN.md) 的独立引擎和 [SAG-Wiki](https://github.com/Zleap-AI/SAG-Wiki/blob/main/README-CN.md) 的 CLI、Skill 共用能力，分别对应 AGL 的嵌入模式和 Agent 接入。[Mem0](https://github.com/mem0ai/mem0) 的库与自托管两种入口，以及[独立评测工程](https://github.com/mem0ai/memory-benchmarks)，对应 AGL 的开发者接入与效果复现。这些项目均不作为基础安装依赖。

* * *

## 26. 工程化路线与交付验收

**两个交付节点。** V0.5 交给开发者在真实项目中试用，覆盖 Core、SDK、CLI、MCP、Agent Skill 和基础评测。V1.0 交付可独立安装、自托管、审核、升级和复现实验的开源发行版。

| 版本 | 本阶段要回答的问题 | 交付给谁 |
|---|---|---|
| V0.3.1 | 能否证明哪条规则经过验证、在哪次任务中使用？ | 维护者、测试人员 |
| V0.4 | 同一意图的不同问题能否找到不同的正确规则？ | Agent 开发者 |
| V0.4.1 | 能否只安装 Python 包就跑通学习流程？ | 应用开发者 |
| V0.5 | 能否在实际编码任务中采集纠正、复用并撤销技能？ | 首批试用者 |
| V0.6 | 关联旧案例能否解决单轮检索漏选？ | 检索与评测人员 |
| V0.7 | 其他人能否复现行为改善与成本？ | 独立评测者 |
| V0.8 | 审核人能否查证、纠错和撤销？ | 审核人、团队负责人 |
| V0.9 | 团队能否安全部署、升级和恢复？ | 运维人员、管理员 |
| V1.0 | 新用户能否只凭发行物和公开文档完成验收？ | 开发者与自托管团队 |

**每阶段的完成规则。** 在发布记录中填写负责人、验收人、提交版本、环境、复现步骤、结果与证据位置。适用的构建、类型检查、静态检查、自动化测试和敏感信息扫描必须通过。未运行项说明原因。必验项失败时保留上一可用版本，修复后重测。可选实验单独记录启用、关闭或延期决定。章节中的验收标准为发布目标，实际完成状态以验收记录为准。

### 26.1 V0.3.1 任务追踪与可信考试

**工作。** 先写失败用例，再依次补齐第 8.8 节的任务关联、第 10.9 节的考试与状态约束、两端 SDK 的输出一致性。同步建立第 24 节三类任务的小样本基线。

**交付。** 增量数据库迁移、关联字段与审计查询、执行证据样例、Python 和 TypeScript 契约测试、基础评测脚本与首份基线报告。

**验收。**

1. 从一次真实失败查到当时实际注入的技能版本、来源和后续纠正。重发同一事件只产生一条记录。修订技能后仍能还原旧任务。
2. 用正常、矛盾、无输出和评分超时四组用例测试。只有证据充分且达标的版本可以通过。直接修改状态、复用旧版成绩或跳过必要审核均被拒绝。
3. 两端 SDK 对同一响应保留相同的指导 ID、规则顺序、约束、候选警示和来源。旧客户端基本调用仍可运行。模拟与真实执行结果分开报告。

### 26.2 V0.4 本地上下文检索

**交付。** 可切换的本地检索策略、索引重建工具、预算配置、诊断记录和第 24 节的对照报告。按下表顺序实施和验收。前四项及安全回归必须通过。第五项决定能否默认启用，未达标时保留按时间选择并记录差距。

| 顺序 | 工作与交付物 | 完成条件 |
|---|---|---|
| 1. 建立基线 | 先在 `tests/` 加入第 24 节的 12 条退款规则回归用例，再准备中英文、重复规则、无匹配和高风险样本。记录当前选中 ID、提示词长度和延迟。 | 可稳定复现旧规则漏选，保存对照结果。先不改排序。 |
| 2. 统一资格判断 | 在 `server/core/` 集中处理范围、状态、风险和来源校验。核对构建技能时引用的 cognition 与请求范围一致。 | 正常、空查询和降级路径通过同一组隔离测试。 |
| 3. 建立本地索引 | 在 `server/storage/` 增加 FTS5 能力检测、回填、增量更新和带范围限制的查询。先取相关 ID，再批量读取详情及最近考试。 | 旧库可升级，重复回填不重复入库，修改和隔离立即生效，缺少 FTS5 仍可启动。 |
| 4. 组装 Guidance | 在 `GuidanceBuilder` 接入分层排序、去重、预算和诊断。用同一批响应检查 Python 与 TypeScript SDK 的输出。 | 退款回归用例通过，现有调用无需改参数，可切回按时间选择。 |
| 5. 决定是否默认启用 | 扩展价值验证示例，按第 24 节回放并提交结果、配置说明和回退步骤。 | 检索、成本、隔离和真实行为均达标后，才将新策略设为默认。 |

### 26.3 V0.4.1 可嵌入的 Core

**工作。** 按第 23 节分离领域逻辑、存储和 HTTP 入口。打包模板、默认数据库迁移和离线配置，实现第 20.3 节的三个动作。让原 Server 也调用同一引擎。

**交付。** Python wheel、源码发行包、嵌入式示例、旧库升级说明和本地与服务端的一致性测试。

**验收。** 在仓库外的干净虚拟环境安装构建产物。断网且无 Docker、无服务进程、无模型密钥时能取得 seed、记录纠正、完成有证据的人工验证、重启后复用技能并统计结果。对相同数据快照和请求，两种模式的规则版本、顺序、过滤决定一致。旧库升级后经验数量和证据引用可核对。

### 26.4 V0.5 首个可试用版本

**工作。** 用本仓库的真实编码任务试用。首版在本机按项目绑定独立数据目录，禁止工具调用方任意切换项目。团队共享服务要等 V0.9 权限验收通过。以下命令名称为拟定接口。

| 交付物 | 最小能力 | 验收方式 |
|---|---|---|
| `agl` CLI | `init`、`status`、`doctor`、`guide`、经验与技能查询、考试、`report` | 新项目初始化后能查指导和来源。配置错误时返回非零退出码和修复建议。支持机器可读结果。 |
| MCP Server | `get_guidance`、`record_experience`、`submit_feedback`、`search_skills`、`get_evidence`、`get_growth_report` | 在真实宿主完成工具发现、查询、写入与错误重试。跨项目访问被拒绝，工具不能自行审批技能。 |
| Agent Skill | 可安装的 `SKILL.md`、Codex 接入说明、任务前后操作与验证清单 | 新会话能按说明读取指导、记录纠正并查证结果。注明哪些步骤依赖宿主钩子或 SDK，未执行的步骤不能记为成功。 |

**端到端验收。** 首批试用者仅按文档完成下列流程，保留两次独立任务的运行 ID、真实测试输出和审核记录。

1. 在任务 A 记录一次漏跑测试的真实纠正，生成候选规则“交付前执行项目约定测试并报告结果”。
2. 由维护者用通过和失败样例考试并审核。新会话处理同类任务 B 时，命中该版本，核对真实测试命令、退出码及失败说明。仅输出“已验证”不算通过。
3. 切换到无关项目确认不注入。人工隔离该版本后，原项目下一次请求也不再返回它，历史报告仍可追溯。交付试用记录、已知限制和问题清单。

#### V0.5.1 公开价值实验

本轮插入[本地交接与补证验证](docs/team-standards.md)，仅用于受信任的嵌入式 Python 宿主。保持原 V0.5 的审核、撤回和默认检索约束。验证员工纠正、岗位交接、证据学习和调用成本。所有新增业务角色和审批均为模拟。只有真实任务和独立验收支持的改进才考虑扩大启用范围。V0.6 及以后仍按各自标准验收。

### 26.5 V0.6 关联历史证据

**工作与交付。** 整理 V0.4 和 V0.5 的漏选样本，交付关联案例集、冲突处理规则和对照报告。确有可复现的关联需求时，再交付可关闭的扩展检索与证据路径查询。

当单轮检索在同义表达、跨案例或规则更新场景持续漏选时，先做一轮受限扩展。示例为“朋友送的购物卡能退钱吗”。已标注案例将“购物卡”关联到“礼品卡”，系统据此找回已验证的礼品卡处理规则。

- 仅索引允许使用且已脱敏的历史片段，保留来源 ID 和发生时间。按 `skill → cognition → experience` 的 `evidence_refs` 建立反向查询，从命中案例查回适用技能。每一步复核范围、状态和证据有效性。
- 保留原问题和首轮命中，限制新增词项、访问记录数和总耗时。无新证据、遇到循环或达到上限时停止。来源不可核实时舍弃该路径。冲突规则优先依据明确的版本替代关系处理，无法判定时提交复核。

**验收。** 在同一预算下与 V0.4 比较，单列同义改写、过时案例、循环引用和跨 Agent 干扰测试。关联场景召回提升、整体行为与隔离指标未退化且路径可追溯时才启用。若无稳定收益，提交失败案例和保留单轮检索的决定，后续版本可继续推进。

### 26.6 V0.7 可复现的 Benchmark

**工作。** 将第 24 节的基础评测扩展为可独立运行的实验。分开执行历史导入、检索、Agent 执行和评分，支持从保存的结果复算。开发集与验收集分别版本化。

**交付。** `benchmark/` 中的三类脱敏数据集及使用许可、场景配置、执行器、评分器、复现说明。每次实验输出运行清单、逐题结果、汇总指标和带失败案例的报告。

**验收。** 独立评测者在干净环境复算公开记录，样本数和汇总值与发布报告一致。再按指定模型和配置运行三组必测对照，报告缺失项、波动、退化和成本。没有真实行为证据时不得宣称改善。外部对照与模型实验可单独复现，不阻塞离线复算。

#### 可选实验：模型重排序与主动检索

若目标规则已进入候选集却频繁排错，先比较本地重排序与 V0.4 确定性排序。若缺口在需要追问或补查的任务，再单独评估 Agent 主动检索。两项独立开关，默认关闭。外部模型须显式配置，限定可发送字段、调用次数、耗时和费用，失败回退本地结果。仅在实测行为收益足以覆盖新增成本后推广。

### 26.7 V0.8 Web Console 与人工治理

**工作。** 将审计和审核放到同一操作流程。先在受控本地环境试用，团队部署须通过 V0.9 的授权验收。

**交付。** 可部署的 Console、审核操作手册和端到端测试。提供成长概览与 Agent 列表、经验与认知、技能版本与考试、待审队列、指导记录与审计、模型和风险配置。

**验收。** 审核人无需直接操作数据库即可从一次失败定位规则版本、查看脱敏证据、比较考试结果并批准、拒绝或隔离。并发审核同一旧版本时提示冲突。隔离立即生效，操作人、时间、理由和变更前后状态可查。按 Agent 和时间筛选后的报告与原始统计一致，无数据时显示样本不足。

### 26.8 V0.9 自托管与发布准备

| 工作 | 交付物 | 验收方式 |
|---|---|---|
| 身份与隔离 | Agent 管理、凭据签发与撤销、项目角色权限表、限流与脱敏审计 | 用两个独立项目和只读、写入、审核角色测试。未认证、越权、撤销后访问均被拒绝，跨项目检索和导出泄漏为 0。 |
| 可靠性与运维 | 固定版本镜像、Compose 配置、健康与就绪检查、任务恢复、监控和故障手册 | 中断提取并重启，任务能恢复或明确进入可重试状态，不重复生成经验。模拟依赖故障，可见告警和降级原因，日志不含密钥或原始敏感输入。 |
| 升级与恢复 | 备份、迁移、恢复和回退工具及说明 | 从上一支持版本的数据库副本升级，再在隔离环境恢复备份。核对记录数、规则版本、审核历史、证据引用与抽样指导结果，记录恢复耗时。 |
| 发布质量 | CI 流程、兼容矩阵、包与镜像清单、变更记录和校验值 | 从同一提交构建所有候选产物，完成安装、API 兼容、SDK 契约、端到端和敏感信息检查。任一必验项失败时阻止正式发布。 |

### 26.9 V1.0 正式开源发行

**工作。** 冻结一个候选版本，在全新环境按公开文档完成安装、接入、学习、复核与恢复演练。以同一发行清单关联下列七类交付物。

| 交付物 | 发行内容与渠道 | 最终验收 |
|---|---|---|
| 1. Core | Python 可安装包、源码、内置 seed 模板 | 从发行包离线运行 V0.4.1 示例，重启后数据可读。 |
| 2. SDK | PyPI 的 Python 客户端、npm 的 TypeScript 客户端、OpenAPI 文件 | 两种语言均能获取指导、提交经验、查询状态、核对版本和错误处理。Python 客户端可与 Core 同包发布。 |
| 3. CLI | 可安装命令、帮助、配置与诊断指南 | 无需源码，在新项目完成初始化、查询和报告导出。 |
| 4. Agent 接入 | MCP Server、Agent Skill、宿主配置样例与已验证版本列表 | 至少一个真实宿主完成 V0.5 全流程，未验证宿主单列。 |
| 5. Server | 版本化容器镜像、Compose、配置样例、备份和升级工具 | 按 V0.9 完成首次部署、权限隔离、升级和恢复。 |
| 6. Console | 与服务兼容的 Web 构建产物、审核与运维指南 | 从任务定位来源，完成审核和撤销，验证普通用户无法审批。 |
| 7. Benchmark | 版本化数据、运行工具、逐题证据与报告 | 第三方能离线复算并按说明重跑真实实验，成功和失败样本均可查。 |

**发布判定。** 新用户仅依赖发行物和文档，在满足已列前置条件后 10 分钟内拿到第一份本地指导。客服、编程和企业问答各有一个可运行的真实 Agent 示例。至少一个预先指定场景达到第 24 节的行为改善目标，其他场景如实列出结果与限制。隔离、审批、强制约束和恢复验收须全部通过。未达标时保留候选版并列出阻塞项。

GitHub Release 统一列出源码标签、各包和镜像版本、下载地址、校验值、兼容矩阵、已知问题和回退步骤。随附许可证、贡献指南、变更记录、Quickstart、架构与 API 文档、接入示例、评测和运维手册。发布前由独立验收人记录各项结果与证据，发布后核对公开产物与已验收候选版的校验值。

### 26.10 发行范围之外

以下能力按需求另行规划，不作为 V1.0 的发布条件。默认存储为 SQLite，PostgreSQL、独立桌面客户端及托管云服务也不在本次发行承诺内。

Graph cognition  
Skill registry  
Auto re-exam  
Team governance  
Multi-agent learning  
Memory provider adapters  
Evaluation platform adapters  
Industry seed templates  
Advanced risk policy  
pgvector / Qdrant support  
LangGraph adapter  
CrewAI adapter  
OpenAI Agents adapter  
Mastra adapter  
Vercel AI SDK adapter  
prompt versioning  
independent worker  
Redis queue  
guidance cache

* * *

27. 写代码前固定事项

------------

`POST /v1/guidance` 每次实时构建，不做缓存。

V0.1 使用 FastAPI `BackgroundTasks` 执行异步 cognition extraction。

Extraction prompt 从 `/prompts/cognition_extraction.md` 加载，支持 `.env` 指定自定义路径，retry 使用当前最新 prompt。

V0.1 不提供 `GET /v1/exams/{exam_id}`，`GET /v1/skills/{id}` 返回 `latest_exam`。

`retrying` 只表示开发者手动触发 extraction retry，不表示系统自动重试。

`quarantined` 只允许人工触发，quarantined skill 不进入任何 guidance。

`agent_id` 是开发者自定义字符串标识符，不要求提前注册。

`candidate skill / cognition` 必须包含 `weight` 字段。

Seed Skill YAML schema 在 V0.1 固定。

`to_prompt()` 三阶段输出格式在 V0.1 固定。
