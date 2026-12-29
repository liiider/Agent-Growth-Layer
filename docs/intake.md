# 让已有系统持续接入工作区

[安装与工作区配置](cli.md) · [四种来源样例](../workspace.sync.example.json) · [已验证范围](prd-coverage.md) · [实现](../src/agl/feeds/)

客服和售后可以共用同一个知识库。把退换货手册修订一次，等下一轮同步，两个视图里的授权成员就能看到同一份新版正文、原件位置和修订历史。客服专用的记忆库只关联客服视图。

使用 [AGL Studio](deployment.md) 时，运维预置连接，管理员在界面填写下面所述的来源范围和授权。后文的配置文件和命令供单独使用 CLI 的部署参考。同一范围只需一个同步进程，运行 Studio 时请勿再开 `agl sync watch`。

## 管理员准备一次

1. 按[工作区说明](cli.md#管理员配置一次)设置独立 OpenViking 实例、开启 ACL、建立工作区共享目录，确认成员的 `agl doctor` 能读取该目录。
2. 在同一账号下增加专用普通用户，例如 `agl-collector`，不加入 `members`，无需给它工作区共享写权限。它在自己的私有资源目录保存来源副本、引用、版本和进度。首次同步会创建子目录，需能完成 OpenViking 的目录初始化。
3. 将[配置样例](../workspace.sync.example.json)的 `sync` 段合入受信的 `workspace.json`，只保留要接入的来源。每一项代表一个来源实例的一个范围。修改地址和范围，准备对应的只读身份。配置只填环境变量名，不填密钥。使用 HTTPS 服务根地址，不带路径、查询参数和用户名。本机回环测试可用 HTTP。
4. 在可信主机上设置 `AGL_WORKSPACE` 为配置的绝对路径。把同步任务、成员读取和管理命令分开授权。普通成员不能拿到宿主终端、任意配置路径、同步账号密钥或其他成员的凭据。

以手册为例，保留以下配置就能单独接入知识库。

```json
{
  "collector": "agl-collector",
  "credential_env": "AGL_COLLECTOR_KEY",
  "interval_seconds": 300,
  "sources": {
    "handbook": {
      "kind": "ragflow",
      "url": "https://ragflow.example.org",
      "scope": "returns-dataset",
      "credential_env": "AGL_RAGFLOW_SYNC",
      "readers": {"alice": "AGL_RAGFLOW_ALICE"},
      "retention": "sealed",
      "agents": ["support", "after-sales"]
    }
  }
}
```

| 宿主执行的命令 | 示例所需凭据 |
| --- | --- |
| `sync watch` 或 `sync once` | 同步账号 `AGL_COLLECTOR_KEY` 和各已选来源的同步只读凭据，如 `AGL_RAGFLOW_SYNC` |
| `sync status`、暂停、恢复、停用 | 同步账号密钥。只向管理员开放这些操作 |
| `inbox` 或 `show` | 宿主保管同步账号密钥，另外注入成员个人 `AGL_OV_KEY` 以及该成员的来源只读凭据，如 `AGL_RAGFLOW_ALICE` |
| `doctor`、`list`、`open`、`save` | 只需要当前个人的 `AGL_OV_KEY` |

这是受信进程调用的 CLI。AGL 不分发登录会话，也不会在共享终端隔离环境变量。宿主需固定工作区配置和允许执行的命令，按已认证的身份注入凭据。每个凭据引用须独立，不能把同一把同步密钥换个名字交给成员。对只提供项目或应用级密钥的系统，先由企业核实该成员确实能读取所选范围。若原系统无法提供权限足够窄的身份或受控只读入口，不要配置该成员。没有 `readers` 映射的成员连目录项也看不到。

## 接入已有 RAGFlow 数据集

以下步骤使用上面的 `handbook` 配置，已在 [RAGFlow v1.1.0](https://github.com/infiniflow/ragflow/releases/tag/v1.1.0) 的 Go 服务上实连。企业可以直接复用已有数据集，无需为 AGL 新建数据库或运行解析任务。

1. 把 `url` 换成能访问 RAGFlow HTTP API 的服务根地址，`scope` 换成数据集 ID。不要在地址中追加 `/api/v1`，也不要用数据集名称代替 ID。
2. 在来源端分别授权同步身份和成员。宿主将各自的 API 密钥原值注入 `AGL_RAGFLOW_SYNC` 和 `AGL_RAGFLOW_ALICE`，AGL 会添加 `Bearer`。只登记引用用 `reference`。要保存原件则使用 `sealed`，两个身份都需能列文档并下载原文件。只授予团队成员资格时，也要确认该数据集实际向团队开放。
3. 管理员启动 `agl sync watch`，看到 `handbook` 的 `last_success` 后，成员通过受信宿主运行 `agl inbox --source handbook`。把返回的 `key` 原样传给 `agl show handbook <key>`。打开时用该成员身份按 `id` 查询文档，复制模式还会核对原文件。目录和同步仍按页读取整个范围。
4. 在 RAGFlow 或它的上游修订原件，等该文档在 RAGFlow 更新，再等 AGL 的下一轮。相同文档 ID、已变化的列表元数据和新正文会形成下一版。重新上传若产生新 ID，会单独建档。同名文件不会合并。若更换为另一个租户或不同授权范围，请为它配置新的来源代号。

**一篇手册关联多个文件。** 同一数据集按文档编号建档。列表重复出现相同编号时，同步端核对该编号的关联总数和元数据，避免把重复页当作完整清单。成员可以按 RAGFlow 返回的文档名或编号查找。打开后选择“交给 Agent”，先预览当前版和出处，再自行复制或下载。引用和二进制原件只带出处与版本。

**读不到手册时先看来源。** 实测同一个空数据集，团队读者收到 HTTP 200、`code=0`、`data.total=0` 和空列表。团队外账号也收到 HTTP 200，业务码却是 `403`。同步时后者返回 `source_forbidden`，保留上次成功时间和记录，暂停展示。成员身份被拒时只返回 `not_visible`，不会改用同步密钥读取。详见[实连复现](../CONTRIBUTING.md#双源实连)和[同步行为提议](context-connectors.md)。

## 启动、暂停和恢复

```sh
agl sync status
agl sync watch
```

`watch` 在前台立即回填，随后各来源在上一轮结束后独立等待 `interval_seconds` 秒，默认 300 秒。按行输出只含进度、覆盖范围和错误的 JSON。每个范围只运行一个工作进程。可由现有进程管理器托管，配置和环境变量在启动时读取，更换凭据或范围后重新启动。停止进程会保留已确认的页，下一次启动自动续传。

在另一个受信终端按需操作。以下命令中的 `handbook` 是配置里的代号。

| 操作 | 作用 |
| --- | --- |
| `agl sync once` | 没有常驻进程时执行一次，可加来源代号。任一运行中的来源失败时返回非零 |
| `agl sync status handbook` | 查看进度，不向来源请求数据 |
| `agl sync pause handbook` | 暂停该来源的新请求和成员读取，保留已确认位置 |
| `agl sync resume handbook` | 恢复该来源，已启动的进程将在下轮继续。没有常驻进程时运行 `once` 或 `watch` |
| `agl sync disable handbook` | 停用来源，切断按来源及 Agent 查看该源的入口。适合在撤下凭据前执行，状态跨进程保留 |
| `agl sync rescan handbook` | 游标失效时放弃未完成的分页位置，从首页重读并保留已接收的版本。先停该范围的常驻进程 |

暂停和停用都不会取消已在途的请求。重新启用前应重新核对成员和保存范围。退役时先停用，再从配置移除并撤销相关密钥。切换工作区、目录、来源代号、范围、保存策略或 Langfuse 起点会建立新的接收范围，旧目录仍按原有授权封存。

## 多个 Agent 共享同一来源

每个授权范围只登记一次。在[示例配置](../workspace.sync.example.json)中，`handbook` 的 `agents` 是 `["support", "after-sales"]`，`preferences` 的 `agents` 是 `["support"]`。假设当前成员能读取这两处来源，每处各有一条记录。

| 操作 | 可见内容 |
| --- | --- |
| `agl inbox` | 一份手册、一条偏好。多处关联的手册只列一次 |
| `agl inbox --agent support` | 手册和偏好 |
| `agl inbox --agent after-sales` | 只有手册 |
| `agl inbox --source handbook` | 同一份手册，返回原件位置、版本和关联列表 |

**变更关联。** 从手册的 `agents` 移除 `after-sales`，保留 `support`。下一次 CLI 调用就会读取新配置，售后视图不再列出或打开这份手册。无需重启同步进程、重新回填或迁移已有记录。清空列表或省略该字段可取消全部关联，仍可按来源查阅。更改凭据、来源范围等同步设置仍需按上节重启。

**权限。** 关联只筛选当前成员本来就有权读取的记录。要撤回某人的读取权限，请撤销来源或工作区授权，或移除对应的 `readers` 映射。受信宿主若要限定在某个视图内查阅，应在列表和详情两次调用中都固定 `--agent`。不能把成员传入的 Agent 名称当作身份凭据。

**兼容性。** 旧的 `"agent": "support"` 仍可使用。改为多个 Agent 共享时，将这个字段替换为 `"agents": ["support", "after-sales"]`。两种写法不能同时出现。代号使用小写字母、数字和分隔用的单个连字符，不超过 48 个字符，同一列表内不能重复。

## 成员查看

```sh
agl inbox
agl inbox --source handbook
agl inbox --agent support
agl inbox --source runs --trace example-trace
agl show handbook document:policy
agl show handbook document:policy --agent after-sales
```

`inbox` 返回当前可见的 `source`、`key`、原件、版本和时间。把实际的 `source` 和 `key` 原样传给 `show`。指定的视图未关联该来源时，列表为空，详情返回 `not_visible`。两条命令都返回记录的完整 `agents` 列表。旧字段 `agent` 仅在恰好关联一个 Agent 时返回该名称，其余情况为 `null`。

运行详情按 Langfuse 的运行编号筛选，逐项打开工具调用及评分。跨系统的同名记录、相近时间或相同裸编号都不会自动合并。

`version` 是 AGL 接收的递增序号。`updated_at` 是源端时间，没有可靠时间时可为空。`received_at` 和 `history` 记录接收时间与修订顺序。原生版本、属性和修订材料随授权正文保留。原件位置可指向受保护的 API，需要原系统授权。只显示通过本次核权的当前版本，不提供旧正文下载入口。若 `partial` 为真，意味着有范围未能完整确认。旧内容、权限不明或未关联的对象统一返回 `not_visible`，错误中不带原件信息。

## 四种来源分别能取得什么

| 来源与只读接口 | 选择范围 | 能取得的材料与限制 |
| --- | --- | --- |
| [Mem0 OSS REST](https://github.com/mem0ai/mem0/blob/01e7109/server/main.py)，`X-API-Key` | `scope` 为一个 `user_id` | 读取 `/memories` 的可见有效记忆、归属及属性，复制模式另取每条 `/history`。单次上限 1,000，无翻页游标。达到上限标为 `limited`，不能推断未返回对象已删除。未适配托管版接口 |
| [RAGFlow HTTP API](https://ragflow.io/docs/dev/http_api_reference)，Bearer | `scope` 为一个数据集 ID | 分页列文档和源更新时间，复制模式下载原件，UTF-8 保存为 `text`，其他字节以 `base64` 保存。不补取接入前未提供的版本。依赖列表元数据随文件变化 |
| [Dify Service API](https://github.com/langgenius/dify/blob/main/api/controllers/service_api/app/conversation.py)，Bearer | `app` 是管理员确认的应用代号，实际应用由专用密钥决定。`scope` 是该应用的终端用户标识 | 按 `last_id` 翻会话，再按 `first_id` 向前取[历史消息](https://github.com/langgenius/dify/blob/main/api/services/message_query_service.py)，按原顺序组合。保留消息中的附件信息，不向外部链接发请求。仅覆盖可列出的聊天会话 |
| [Langfuse Public API](https://langfuse.com/docs/api-and-data-platform/features/public-api)，Bearer 与 `langfuse-project-id` | `scope` 为项目 ID，`since` 为带时区的起点 | 通过 Observations v2 和 Scores v3 获取起点到本轮开始时的调用、输入输出及已有评分。保留接口返回字段及原生关联。接口裁剪的元数据和起点之前的事件不在覆盖范围 |

四种接入均只发 GET。每轮在所选范围内列举，按对象和版本增量保存。Mem0 和 RAGFlow 对未变的列表项复用已保存的副本，Dify 会重新读取获准的会话消息，Langfuse 会重新扫描所选时间范围。会话和观测量大时先限定范围并估算源端配额。每页内容在内存中组装，单页大小受主机内存和目标服务请求限制。这一预览未做大规模吞吐承诺。

## 保存与撤回

- `sealed` 适用于企业批准在隔离区保留修订副本和关联记录的资料。原件删除、不可见或停用后不再向成员提供该版本，私有副本继续封存。到期处理由企业按 OpenViking 存储、快照和备份策略执行。若必须自动物理清除，当前模式不适用。
- `reference` 仅登记获准的编号、定位信息、时间和修订索引，`content` 为空。不请求额外的记忆历史、文档文件或会话消息。列表 API 自带的正文可能经过进程内存，不能允许这一点时请勿接入。切换策略不会追溯清除过去获准的副本。
- 工作区与来源均需当前可读。成员打开时用个人来源授权重读并比对原件，再从隔离区取回匹配的版本。来源不可用时不提供离线副本。完整扫描后缺失的记录记为不可见，接口不能区分删除与撤权时保留这一不确定性。轮询无法还原两轮之间已消失且从未返回的事件。

## 看懂进度与异常

`stored` 是已建档对象数，含封存记录。`withdrawn` 是完整扫描后不再可见的数量。`available` 是可进入成员核权流程的数量，不代表某个成员的权限。`last_success` 为最近一次完整接收时间，`confirmed` 是本次尚未结束的扫描中已确认的对象数，`remaining: unknown` 表示剩余范围未能确认。首次回填前完整接收时间为空。

| 状态或错误 | 下一步 |
| --- | --- |
| `rate_limited`、`source_unavailable` | 按配额调整间隔或暂停。服务恢复后从未确认页继续 |
| `source_credentials`、`source_forbidden` | 核对来源密钥与范围。同步授权失败时该来源的成员读取也会暂停 |
| `incomplete` | 页数、游标或总量不一致。下轮重新从首页读，不把缺页当删除 |
| `source_missing`、`source_rejected`、`source_format` | 核对原件、接口版本和权限。旧游标已失效时使用 `rescan` |
| `stale` | 上游返回了更早的修订，保留已有版本，核对原系统的更新时间 |
| `conflict`、`unavailable` | 核对并发工作进程和目标连接。已提交的同一版本不会再次建档 |
