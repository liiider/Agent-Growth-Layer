# OpenViking 与 RAGFlow 上游贡献

截至 2026-12-29，OpenViking 已提交 10 项 PR，RAGFlow 已提交 4 项 PR。RAGFlow 的文档修订与 Python SDK 分页接口已合并。AGL 继续使用正式版 [openviking-sdk 0.1.26](https://pypi.org/project/openviking-sdk/0.1.26/) 和独立的 OpenViking 0.6.0，无需安装贡献分支。

## E1 持续贡献上游

### 数据接入和同步

| PR 与提交 | 已复现的问题与贡献 | 合并提交 | 首次可用版本 |
| --- | --- | --- | --- |
| [OpenViking #10096](https://github.com/volcengine/OpenViking/pull/10096) · [0c332c9](https://github.com/volcengine/OpenViking/pull/10096/commits/0c332c9f07b98073c6ebc2a83eaced9d56f398c1) | 资源目录选择器只能显示第一页。按需加载后续目录，进入子目录从头读取，遇到文件后停止翻页。 | 未合并 | 未发布 |
| [OpenViking #10097](https://github.com/volcengine/OpenViking/pull/10097) · [ed5343d](https://github.com/volcengine/OpenViking/pull/10097/commits/ed5343d9353d66aad2ff55523bfd9165a02abb9d) | 监听计划已启用时，首次导入仍可能失败。将最近一次同步结果与计划状态分开显示，支持部分完成。 | 未合并 | 未发布 |
| [OpenViking #10103](https://github.com/volcengine/OpenViking/pull/10103) · [8ef66fc](https://github.com/volcengine/OpenViking/pull/10103/commits/8ef66fc11d3c631375125f66bf60f36a4f343fcb) | 受限目录的示例需保留显式管理权。补充普通用户用 SDK 建目录、在发布前核对生效授权的中英文示例。 | 未合并 | 未发布 |
| [OpenViking #10104](https://github.com/volcengine/OpenViking/pull/10104) · [00cbc63](https://github.com/volcengine/OpenViking/pull/10104/commits/00cbc63716067265fb2492cd7fc6913aa92854a9) | 对齐已回滚的元数据接口，修正中英文文件属性查询字段和 API 目录。 | 未合并 | 未发布 |
| [RAGFlow #24343](https://github.com/infiniflow/ragflow/pull/24343) · [1031403](https://github.com/infiniflow/ragflow/pull/24343/commits/10314033f7c9feead166ddd655765ac54c673ab9) · [d93f341](https://github.com/infiniflow/ragflow/pull/24343/commits/d93f3417239689c59a2aa340445d80bdadca14ad) | Python SDK 增加 `DataSet.iter_documents()`。按总行数继续翻过过滤后的空页和短页，保留调用时选中的文件。原有单页接口保持不变。 | [已合并](https://github.com/infiniflow/ragflow/commit/1a703d87725e4ba522628b14dae8d2669b30a0ad) | 待确认 |
| [RAGFlow #24362](https://github.com/infiniflow/ragflow/pull/24362) · [e0dddc7](https://github.com/infiniflow/ragflow/pull/24362/commits/e0dddc7c888ad8bbfb130b8d41f5a6fc90f468ac) | 文档的主排序字段相同时，按文档 ID 和文件关联 ID 依次排序。同一文档关联多个文件时保留全部关联行。并发写入仍会影响偏移量分页。 | 未合并 | 未发布 |
| [RAGFlow #24421](https://github.com/infiniflow/ragflow/pull/24421) · [fce7b95](https://github.com/infiniflow/ragflow/pull/24421/commits/fce7b953ccf0d9e818b242ed4511dc43d53c8e23) | 只为符合条件的文档查询元数据和流水线事件，每个编号只查一次。保留响应中的全部有效关联、顺序和总行数。 | 未合并 | 未发布 |
| [OpenViking #9938](https://github.com/volcengine/OpenViking/pull/9938) · [3155186](https://github.com/volcengine/OpenViking/pull/9938/commits/315518607a3adf077170e7979633101ede501344) | Watch 返回字段漏列初始的 `null` 和部分导入的 `partial`。中英文说明补充原生导入保留上次检查点、Connector 失败后仍可能回传已保存进度的区别 | 未合并 | 未发布 |
| [RAGFlow #24261](https://github.com/infiniflow/ragflow/pull/24261) · [69b891f](https://github.com/infiniflow/ragflow/pull/24261/commits/69b891f023508cc121e71c985aa13a69ec6ee5ff) · [5bcbc95](https://github.com/infiniflow/ragflow/pull/24261/commits/5bcbc95c1775dd5c682d917919c260dd4869f669) · [966912b](https://github.com/infiniflow/ragflow/pull/24261/commits/966912b39a70e53b496bc7f150d53765b0ba6aae) | 文档列表示例有 4 个字段与 Go 服务不符，拒绝访问的业务码写成了 102。附上同一实例的复现脚本。按评审核对处理逻辑后，补充创建时间过滤发生在计数、分页之后，空页后仍可能有结果。`total` 按关联行计数，同一文档关联多个文件时可能重复出现 | 2026-12-28 · [82722ef](https://github.com/infiniflow/ragflow/commit/82722ef34a35f18ab7c1aa94b8d0b854de9659ee) | 待确认 |

### OpenViking 文档和 Python SDK

| PR 与提交 | 接入时遇到的问题 | 合并提交 | 首次可用的文档或 SDK 版本 |
| --- | --- | --- | --- |
| [#9933](https://github.com/volcengine/OpenViking/pull/9933) · [f17db7c](https://github.com/volcengine/OpenViking/pull/9933/commits/f17db7c2ecc7bb7f604029c8fc5366b70a70d030) | 新账号照中英文示例读文件得到 `NOT_FOUND`。先在私有子目录创建，再列出并读取。实连重复创建得到 `CONFLICT`，原文保留 | 未合并 | 未发布 |
| [#9935](https://github.com/volcengine/OpenViking/pull/9935) · [15b8f3e](https://github.com/volcengine/OpenViking/pull/9935/commits/15b8f3eb2830020daa45e6b1f6422d1038e930a4) | 导入资料时用私有资源根目录批量写入得到 `400 INVALID_ARGUMENT`，换成已有子目录成功。中英文文档补充部分写入后逐项核对再推进游标 | 未合并 | 未发布 |
| [#9936](https://github.com/volcengine/OpenViking/pull/9936) · [4c21739](https://github.com/volcengine/OpenViking/pull/9936/commits/4c2173934c0752dedc86403165afbe83f897d1ed) | 安装官方包后 mypy 看不到批量写入的类型。将 [`py.typed`](https://typing.python.org/en/latest/spec/distributing.html#packaging-type-information) 放进发行包，标注同步构造函数并检查安装结果 | 未合并 | 未发布 |
| [#9937](https://github.com/volcengine/OpenViking/pull/9937) · [ffd768d](https://github.com/volcengine/OpenViking/pull/9937/commits/ffd768d064cc58ad2113add4f23bc1dd03d79a3e) | 同一批 `list[Message]` 在客户端通过，换成会话接口就报参数类型错误。同步、异步入口统一复用客户端类型，同时修正读结果和请求参数的标注 | 未合并 | 未发布 |
| [#9949](https://github.com/volcengine/OpenViking/pull/9949) · [527afda](https://github.com/volcengine/OpenViking/pull/9949/commits/527afda7185db3fb6db25b45777bf4d20ed91b93) | 登录时需要核对账号和用户，SDK 的 `health()` 只返回布尔值。中英文文档说明如何从带凭据的 HTTP `GET /health` 顶层字段取得身份 | 未合并 | 未发布 |

### 复现批量写入的类型问题

在安装了 SDK 和 mypy 的独立环境中，将以下两行保存为 `consumer.py`，无需服务或密钥。

```python
from openviking_sdk import BatchWriteOptions
opts: BatchWriteOptions = {"defer_processing": "false"}
```

| 检查 | 结果 |
| --- | --- |
| 正式版 0.1.26，`python -m mypy --config-file= --strict consumer.py` | `import-untyped`。加 `--ignore-missing-imports` 后错误的字符串也会通过 |
| [#9936](https://github.com/volcengine/OpenViking/pull/9936) 构建的 wheel，运行同一条严格检查 | 报 `typeddict-item`，指出字段需要布尔值。改成 `True` 后通过 |
| 正式版 0.1.26，从 AGL 仓库根目录运行 `python -m mypy consumer.py` | 使用[开发配置](../pyproject.toml)读取 SDK 已有标注，同样能拦住字符串。仅对 `SyncHTTPClient` 放宽未标注调用检查，兼容当前构造函数 |

[#9937 的独立复现](https://github.com/volcengine/OpenViking/pull/9937)直接读取 SDK 源码，无需预先打包。原来两处会话调用报错，修改后都通过。已声明为宽泛 `list[dict]` 的调用方可能需要按客户端约定改为 `list[Message]`。

### 合并和发布后如何更新

- 以 PR 的 `mergedAt` 和 `mergeCommit` 登记合并时间与提交。仅关闭时记录原因。
- 文档记录首次可读的正式页面或版本。SDK 记录实际包含修复的官方发行包。AGL 升级到包含类型标记和构造函数标注的包时，移除上面两项 mypy 兼容配置，用同一示例确认结果。

### 已有上游讨论

[#6349](https://github.com/volcengine/OpenViking/issues/6349) 和候选修复 [#6350](https://github.com/volcengine/OpenViking/pull/6350)、[#6399](https://github.com/volcengine/OpenViking/pull/6399) 涵盖 HTTP 200 返回 HTML 被误读为空结果的问题。AGL 沿用[现有响应检查](../src/agl/connection.py)，未重复提案。

## E2 共建上下文连接器规范

在 OpenViking 已有的 [Accessor RFC #3354](https://github.com/volcengine/OpenViking/discussions/3354#discussioncomment-20767659) 里提交了[两种来源的案例和建议](context-connectors.md)。用同一个空数据集的两次真实请求说明空集合与未知范围的区别，同时提出按范围比较清单、将可续传进度和完整结果分开记录。按邮箱还是整轮比较仍待维护者反馈。讨论与 PR 分别跟踪。

## E3 申请生态合作

尚未提交 [Partner Project](https://github.com/volcengine/OpenViking#partner-projects) 申请。申请时记录公开 Issue、对应的可用版本、安装步骤和实连案例。获得官方确认后再登记合作状态。[产品建设](../PRD.md#产品建设主线)独立推进。
