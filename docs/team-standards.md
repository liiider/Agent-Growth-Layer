# 在本机演练换人、改规则和补证据

这三个例子只使用 Python 基础包。前两个分别写入独立 SQLite 文件，第三个在内存中计算。所有人物、授权和审核结果均为模拟数据，不执行退款、发信或修改业务系统。首次安装和打开数据库前请阅读[升级说明](quickstart.md#upgrading-an-existing-database)。请在可信项目的新环境运行。

```powershell
python -m pip install .
python examples/team_standard.py ("data/standard-" + [guid]::NewGuid().ToString("N") + ".db")
python examples/reviewed_sources.py ("data/sources-" + [guid]::NewGuid().ToString("N") + ".db")
python -m examples.comparison_reviews
```

前两个程序都拒绝使用已有文件。可查看[完整岗位示例](../examples/team_standard.py)、[完整补证示例](../examples/reviewed_sources.py)和[教学与考试示例](../examples/comparison_reviews.py)。安装后的 `agent_growth` 无需模型服务、网络或排序训练库。示例脚本在仓库和源码发行包内。

## 1. 一笔退款，两个岗位

系统有两条真实可核验的支付状态。已核销要查余额账本，只购买未使用要查支付记录。第一位同事纠正了一个错误，另一位提供了必须保留的例外。模拟维护者逐项测试、审批、发布。接手的客服又报告流程变更，要求由专员复核已核销交易。

| 输出字段 | 应看到的结果 | 说明 |
| --- | --- | --- |
| `first`、`before_review` | `check_ledger` | 提交纠正和创建草稿不会立即改写其他同事的标准 |
| `requested_field`、`stale_blocked` | `payment`、`true` | 先询问需要的字段。取数期间发生换版时，旧请求不能产生新决定 |
| `lost_exam_role`、`evidence_stopped` | `quality`、`true` | 质检的一份考题凭据失效，接单人随即也不能再用依赖该凭据的版本 |
| `after_review` | `route_to_specialist` | 新会话的质检岗位取得已审批的新版本 |
| `exception` | `check_payment` | 保留只购卡这一分支 |
| `unknown`、`withdrawn` | `null` | 缺失事实或当前版本被隔离后，交回宿主处理 |
| `corrected_runs` | `["refund-1"]` | 可查到触发修订的原任务 |
| `suggestions_to_review` | `["refund-2", "only"]` | 隔离后可以按版本查到收到建议的后续任务 |
| `without_suggestion` | `["missing"]` | 此任务使用了该版本检查条件，但没有得到动作建议 |

```python
from agent_growth import GrowthEngine

engine = GrowthEngine(path)
book = engine.standards(agent_id="demo_desk", domain="support", intent="gift_card")
job = dict(
    run_id="new-incident", actor="worker_7", role="quality",
    facts={"payment": "redeemed"}, risk_level="medium",
    allowed_actions=["check_ledger", "check_payment", "route_to_specialist"],
)
decision = book.decide(**job)
audit = book.trace(job["run_id"])
```

`path` 为宿主绑定的项目库。这个片段只读已发布标准并写入决定回执。空库与示例结束后的隔离库都不会给出动作。用新 run ID 表示新请求。重试必须带回相同请求，当前版本与资格也必须一致。返回的 `action` 是建议，交易服务需在实际操作前重新鉴权。缺证、冲突、权限不足和高风险请求均不执行。历史回执不能授权操作。

### 先查询当前岗位需要提供的字段

退款示例为每个岗位分别组卷。首次调用 `propose` 传入 `require_role_exams=True`，`examine` 的每条考题同时声明 `role`。每岗各测所有取值和缺证，不能把同一个执行编号用作多道考题。一次考试最多 100 项。岗位和考题必须来自宿主认证的真实流程。仅设置不同编号不能证明执行相互独立。

下列片段在标准生效期间使用。只有当前通过逐岗考试、已审批并启用的版本，才可能返回 `field` 与 `revision`。高风险、岗位不符或无可用动作时不申请字段。宿主仍需独立检查本次对数据源的读取权限。示例里的 `state` 代表核验后取得的业务状态。

```python
from agent_growth import ConflictError

context = dict(run_id="case-21", actor="demo_d", role="quality",
               allowed_actions=["check_payment", "check_ledger", "route_to_specialist"])
need = book.required_fact(**context)
suggestion = None
if need and need.field == "payment" and permitted_to_read:
    state = read_authorized_payment_state()
    facts = {} if state is None else {"payment": state}
    try:
        result = book.decide(**context, facts=facts, expected_revision=need.revision)
        suggestion = result.action
    except ConflictError:
        # 暂停本次操作，交由宿主重新确认请求与当前版本。
        suggestion = None
```

`permitted_to_read` 和 `read_authorized_payment_state` 由宿主实现。取数和调用 `decide` 前都要复查当前权限。接口不会持有跨取数过程的数据库锁。`expected_revision` 也适用于 `decide_many` 的整批请求，版本失效或变化时不写入任何新回执。它不是权限凭据。每项建议仍独立核对风险、岗位与可执行动作。

未指定逐岗考试时沿用通用考试，兼容原版本和 `decide`。这个模式不提供 `required_fact` 提示。历史回执 `trace` 的 `role_exams` 表示对应标准采用的考核方式。反馈修订沿用原版本的逐岗要求。已有通用版本要在新提案中明确指定逐岗考试，重新考试、审批和激活。[已核对的记录](testing/v0.5.1/maintenance.md)包括取数范围、直接建议和停用后的复查。

### 从纠正到下一个版本

1. 用 `contribute` 记录已核实的一次执行。只传给定流程的事实码、观察到的动作、期望动作、贡献者和真实执行凭据 ID。首次 `propose` 需 2 至 64 条不同的有效证据，同一个字段、至少两种不同动作、授权岗位 1 至 32 个。当前只支持单字段枚举，例如 `payment=redeemed`。无法明确表达的多条件政策继续由宿主处理。
2. 用 `examine` 输入独立样例。覆盖每个状态与缺失事实，各用不同的执行凭据。不能重用提案依据。考试只对照已给定的状态与预期动作，无法证明上游事实真实或政策合理。通过后仍待审核。
3. 由贡献者以外的维护者核实原始证据和适用范围，在可信管理流程中明确同意后才调用 `approve`。审批绑定当前提案指纹和考试。首次 `activate` 不传 `previous`，替换时传当时看到的旧指纹。并发发布只允许一份成功。
4. 对一条确实已返回的建议，原接收人用 `correct` 和同一请求、另一项获准动作、新凭据报告纠正。`pending_changes()` 列出当前版本各岗位的提交、去重后的任务与分歧。请对冲突逐项查证，必要时通过 `engine.review` 明确拒绝或隔离无效来源。没有多数票自动发布。
5. `propose_changes` 保留未触及的分支和岗位。再次考试、审核和发布。反馈在审批后又发生改变时，需要重新检查。超过证据容量不会自动丢弃早期或少数意见。无法形成有效提案时，继续维持旧版并交由负责人复核。
6. 停用时隔离确切的技能版本。下一次决定重新查验证据、审核与版本，不回落到更旧的表。`trace` 仍返回历史版本、来源、考试、审核与关联纠正。要恢复规则需要另行复核并发布新的有效版本。

有多项同流程输入时可用 `book.decide_many([job1, job2])`。每批 1 至 64 项，各有独立角色、事实和权限。整批在单次写事务内固定一个版本。运行 ID 冲突会回滚本批新增回执，不为凑批推迟单件请求。

### 如果失效的是一份业务凭据

有时负责人只知道哪份凭据已不再可信。先在当前工作流查询 `book.evidence_impact(evidence)`。它会回查包括旧版在内的每次发布，列出直接引用该执行编号的版本、技能、考卷，以及凭据用于教学还是考试。逐岗考试还会列出岗位。`latest` 只表示最新一次发布，实际可用性由每次决定重新检查。查不到已发布的引用不等于草稿或外部系统没有用过。

**只有完成鉴权并核实撤回的宿主管理员才应调用下列写入。** 示例中的编号仅用于独立试用库。上报异议请用 `correct`，由负责人另行查证。写入会永久禁止这个工作流的标准使用该执行编号，即使它尚未发布。请分配永久唯一、稳定且避免含有个人信息的编号。

```python
record = book.withdraw_evidence(
    "v2-quality-mixed", event_id="confirmed-loss",
    reviewer="demo_owner", reason="source_unavailable",
)
report = book.evidence_impact(record.evidence)
for use in report.uses:
    print(use.revision, use.kind, use.role)
```

写入保留事件、审核人、时间和原因代码。重试必须保持同一事件和全部参数。此后任何一条必要凭据失效，依赖它的整份标准就停止提供新建议。历史回执仍在。该编号下的待处理纠正也不再计入提案。要恢复服务需使用仍获授权的独立依据，重做考试和审批，明确替换最新版本。

这项限制只覆盖当前项目库中的 `agent_id`、`domain`、`intent` 组合和已登记的直接依赖。它不会更改一般技能状态，也不负责撤回已经发出的动作。宿主要立即停用受影响的其它流程、旧客户端、缓存和外部系统，并按要求隔离对应技能。不要在同一库继续运行不识别该记录的旧客户端。若历史考试损坏，影响查询会报错。此时先阻断相关请求，另行核查，不能解释成没有影响。

### 版本出错后怎样复查

先隔离版本，再由本地负责人按记录顺序查询。下例中的 `revision` 是 `activate` 返回的完整指纹。同一次重试只有一张回执。只取收到过动作建议的任务，随后用运行 ID 去宿主核对真实执行记录。缺失事实的回执保留为 `unknown`。权限不符、风险过高和已经停用时没有绑定该版本的回执。

```python
after = None
while True:
    page = book.receipts(revision, after=after, limit=50)
    for item in page.items:
        if item.reason == "matched":
            print(item.run_id, item.role, item.action)
    after = page.next_after
    if after is None:
        break
```

每页最多 64 项，游标只能用于同一工作流和版本。已记录的动作可能对应多个事实。没有宿主日志时，不能从建议推断当时的原始输入、交易状态或真实事故数。

## 2. 员工补出漏掉的依据

在[补证示例](../examples/reviewed_sources.py)中，原始五项没有核销账本。账本已在允许检索的候选池内。一线员工可以补出它。模拟复核后，演示排序把账本放在最前，演示用的两条历史校准记录建议保留账本与政策。示例分值由宿主手写，不用于证明效果。

| 接口 | 宿主应提供的事实 | 可复核的边界 |
| --- | --- | --- |
| `engine.confirmations(**scope).record` | 原运行 ID、员工、岗位、排序或目录版本的 SHA-256、当时已授权的 1 至 256 个候选和实际展示的至多五个 ID | 固定候选边界与顺序。数据库只保存清单指纹，宿主须保留原清单以便复核 |
| `confirm` | 原收件人、候选 ID、宿主执行证据 ID | 标记展示内确认或漏证。相同任务和来源不重复计数。若原清单没有该资料，先在宿主重新授权和检索 |
| `pending`、`approve` | 原清单、待审记录、另一位审核者和事件 ID | 区分独立确认与通用审核。相同提交重复请求得到相同结果 |
| `approved` | 原清单以及**当前允许用于训练**的来源 ID | 重新检查范围、执行凭据、有效状态和准确的审核记录。无权、未核实或已隔离的来源不会输出 |
| `review_queue` | 原清单、来自其他同事历史的候选分数、模型摘要、贡献者及原员工当前可查的来源 | 每单最多返回一份未展示过的待查资料。不会直接写入新确认或执行建议 |

本地适配器存储的是不含文档正文的标识与证据关系。请使用无业务内容的内部编号，避免把姓名、密钥、交易内容写进标识。宿主须为每人绑定唯一员工编号，以小写英文字母开头，仅含小写英文字母、数字、下划线和连字符，最多 64 字符。读取历史审核时也会检查编号格式，并排除提交者自己的审核。SDK 无法核实两个不同编号是否实际属于同一人。

第一次打开收件箱会建立按工作流和原清单指纹查找反馈的部分索引。已有大量历史时请预留首次建索引的写入时间和磁盘空间。

### 哪一份资料最值得请同事核对

前提是一个历史任务已经有展示内的有效确认。任务的原员工仍有权限查看该确认和新的候选。宿主按同一工作流和原排序版本分批，提供用其他同事已展示记录训练的候选分数。以下代码可放在[补证示例](../examples/reviewed_sources.py)的首次审核之后。

```python
batch = [{
    "receipt": receipt, "trained_by": ["demo_b", "demo_c"],
    "model": model_digest, "scores": {"policy": 996, "ledger": 820},
    "authorized": ["policy", "ledger"],
}]
suggestions = owner.review_queue(batch, limit=50)
```

分数是宿主提供的 0 至 1,000 整数，批内需要可比。示例分数为模拟值。`policy` 已展示过，所以这里选择 `ledger`。每单同分按来源 ID，跨任务同分按运行 ID 的稳定摘要排序。已提交待审或已接纳的补证不会再排进队列。结果不预留任务，宿主需要管理已看过但未发现问题的任务及重复提醒。

宿主须核实训练者、分数和身份。代码可以拒绝声明中包含本人历史的打分，无法从模型反推出真实训练者。下发时只向原有授权员工展示对应条目，并再次检查当前权限。确认一条有用依据仍需要原运行的独立执行凭据和另一人审核。查看许可、用于训练的许可与新任务的文档权限是三项独立检查。批次查找只读 SQLite，不会自动训练模型。具体训练和对照见[复核实验](testing/v0.5.1/retrieval.md)。

### 哪些排序模型用了这次纠正

在宿主完成离线训练后，登记模型及配置的 SHA-256 和用到的全部已审核反馈。下例中的 `inbox` 是工作流的 `EvidenceInbox`，`label` 是实际用于训练的 `approved` 结果中的一条，`receipt` 是原始候选清单。多条依赖都要列出。宿主另行保管模型、清单、审批证据与其它训练数据的来源。

```python
uses = [{"receipt": receipt, "label": label, "authorized": allowed_at_training}]
inbox.register_artifact(model_digest, dependencies=uses)

# 部署或复用前由宿主重新查询权限，并重算当前模型与配置的摘要。
now = [{"receipt": receipt, "label": label, "authorized": allowed_now}]
eligible = inbox.artifact_current(current_digest, dependencies=now)
affected = inbox.affected_artifacts(label.cognition_id)
```

同一流程下，同一摘要只能绑定一组反馈。程序将来源 ID 和整组审核证据的摘要写入索引。换人后按完整依赖在同一次数据库读取中复查，顺序可以变，漏一条或改一条都不能通过。撤销训练权限或隔离任何一条记录，复查会失败。`affected_artifacts` 在隔离后仍可供管理员查找需处置的模型。示例中 `artifact_allowed` 为真，`after_permission_loss` 和 `after_withdrawal` 都为假。

这只检查宿主登记的依赖。SDK 无法从模型权重推断训练者有没有漏报，不能替代对新任务候选的授权，也不会远程停机。遇到复查返回假、抛出异常或权限服务不可用时，宿主应停止使用相关模型和缓存，改用仍获授权的固定方案或交给负责人，重新训练并验证。仅撤回记录不能抹去已经训练到模型里的影响。

## 3. 用历史命中位置提出资料预算

`from agent_growth.evidence import review_budget` 接收同一工作流、同一评分版本的独立校准记录。每项包括 `workflow`、`revision`、`run_id`、所需资料总数 `required`、固定方案命中数 `reference_hits`、候选分值 `scores` 和按 1 起算的正确位置 `hits`。重复任务和跨流程混合会报错。分值为 0 到 1,000 的整数，长度最多五项。版本摘要应覆盖评分模型、特征与检索配置。历史标签由可靠的审核流程提供，未标注不等于错误。

`review_budget` 默认要求集齐率比原方案高至少 200 个基点，也就是 2 个百分点，平均召回不降。它按校准记录计算一个阈值，保留覆盖所有高分项的最短前缀。非空列表至少留一项。用 `proposal.preview(workflow=..., revision=..., scores=...)` 试算新任务，只传当前分值。没有合格阈值时返回 `None`，应继续使用原方案。

这是离线建议，需在未参与拟合和校准的任务上重新测量。校准样本很少时误差会很大。必读材料、合规策略与工具权限应单独保留。核心包不内置公开实验所用的 LightGBM 模型，也不会自动改变普通 `guide` 请求。

## 4. 怎样从已核实的选择复用一个比较步骤

两家仓库按同一流程挑先处理的批次。一处能直接读到承诺交付时间，另一处要从订单取回。两处都能核实两项的先后顺序，也能事后确认最后应该先处理哪项。只给出大小关系和已核验的选择，可以测试是承诺日期还是入库日期更能解释原来的做法。

```python
from hashlib import sha256
from agent_growth.comparisons import review_comparisons

scope = dict(
    workflow="pick.batch",
    revision=sha256(b"example:delivery-vs-intake:v1").hexdigest(),
)
history = [
    dict(**scope, run_id="a", signs={"due": "lt", "intake": "lt"}, winner="left"),
    dict(**scope, run_id="b", signs={"due": "gt", "intake": "lt"}, winner="right"),
    dict(**scope, run_id="c", signs={"due": "lt", "intake": "gt"}, winner="left"),
]
plan = review_comparisons(history)
assert plan.preview(**scope, signs={"due": "gt", "intake": "gt"}) == "right"
assert plan.preview(**scope, signs={"intake": "lt"}) is None
assert plan.preview(**scope, signs={"due": "eq"}) is None
```

`lt`、`gt`、`eq` 分别代表左项小于、大于、等于右项。缺失的字段不传。`winner` 可以是 `left`、`right` 或两边都不正确的 `neither`。这三个样例得到的步骤是取较早的承诺日期。真实接入时按同一口径比较数值和时间。稳定的版本摘要应包括单位、时区、字段定义、来源与读取逻辑。只接收可信宿主已核实的任务，原证据和权限仍在宿主保存。

[本地计算](../sdk/python/agent_growth/comparisons.py)在最多 16 个字段中尝试取较小或较大。每种做法只在该字段已知且不相等时计数。至少有 3 项、左右都当过正确选择且没有反例，才进入候选。相同任务不重复计数。取支持数最高的一组做法。并列时，任何一种无法比较或有分歧，试算都不返回建议。如果两个选项从来都保持相对次序，就没有证据区分它们。

`plan` 是离线提案，不能充当授权。保留 `history_sha256`、来源凭据和提案内容。另用每个岗位的独立任务检验方向、例外和缺证。可以像[隔离演练](../scripts/value/service_book.py)那样，把有唯一解释的步骤按版本绑定到一个事实字段，以 `lt` 和 `gt` 为两种状态，经前述标准表的考试和审核后交接。任何来源被撤回后停用依赖它的版本、重新计算提案。[比较步骤预案](testing/v0.5.1/procedure-plan.md)未收齐后续回答。

## 5. 预算只够问七次，如何留下独立的岗位考题

[仓库与调度示例](../examples/comparison_reviews.py)中，两个岗位都要按同样口径安排出库先后。调度岗只有两份可比记录。如果拿来教系统，就没有材料考核该岗位。系统从仓库岗中找出可区分“较早承诺交付”和“较早入库”的三笔旧单。两岗各留两条用于独立考试。所有案例只作模拟。宿主必须先确认两岗确实共用这条标准，且有权在此范围内复用材料。

```python
from agent_growth.comparison_review import schedule_comparisons

schedule = schedule_comparisons(rows, limit=7)
teaching = [q.answer(verified[q.run_id]) for q in schedule.teaching]
questions = schedule.exams(rows, teaching)
exam = [q.answer(verified[q.run_id]) for q in questions]
findings = schedule.assess(rows, teaching, exam, known=other_verified)
```

- `rows` 每条提供 `workflow`、`revision`、`role`、`run_id`、`signs`。后者是上节的大小关系。不得附上结果。宿主先限定单个可信项目范围，每项任务编号在整批唯一。同一流程只用一个版本，最多 16 个比较字段、32 个岗位。
- `limit` 是教学加考试的总询问上限。`reserved` 是计划数。每个候选流程的三笔教学案例必须有望区分字段和方向，还要留出独立考题。按历史可比任务数与新增询问数之比优先安排，每个拟考岗位两条。每次选用的三个例子可以来自不同岗位。字段关系和岗位完全相同的案例，只用其中最多三个作教学候选。每个流程最多枚举 32 条候选的三项组合，触及截取时列入 `restricted_workflows`。未入选的任务仍可参加考试。大批量时须另测代表性和延迟。
- `verified` 表示宿主经独立证据核实的选择。在生产里按实际需要分两次取得。只有一项做法能解释教学记录时才出考题。先核实来源和权限再提交结果。每道题绑定批次，考试还绑定这个流程的教学结果。少一笔、重复提交、材料变化、错用其他批次或旧答案都会报错。重排相同输入不会改变分配。
- `other_verified` 是其它已核实的记录，每项包含同批次的 `run_id` 和 `winner`，没有则传空列表。宿主需主动提供全部已知反例。对已形成唯一提案的流程，任何已知的相反结论都会使整条流程的 `roles` 为空，`conflicts` 列出相关任务。字段缺失时无法用该项确认方向。没有核验的投诉应由负责人另行调查。旧单被撤回或权限变化时停用对应版本，再以当前获准的材料重算。
- `findings` 只提供离线候选。例子中 `requested=7`、`roles=["dispatch", "warehouse"]`。第三方证据推翻一条选择后，`after_conflict=[]`，建议复查 `new-1`。这些记录无法证明相对大小本身是否读对、上报人是否有权或每个例外都有人报告。实际采用前，仍要补做缺证、例外和权限检查并走第 1 节的考试、独立人审与发布程序。

### 撤回前后，哪些任务需要查证

```python
from agent_growth.comparisons import index_comparisons

index = index_comparisons(received_cases)
report = index.compare(before=previous_proposal, after=None)
affected = [(c.run_id, c.role, c.before, c.after) for c in report.changes]
```

`received_cases` 使用相同五个字段，只限一个工作流、一个版本，包含曾经没有收到建议的案例。比较两个同口径提案时也可以传入 `after=new_proposal`。同样的大小关系只试算一次，再还原所有任务的差异。必须核对索引的完整性与访问许可。只要口径、输入读取或授权范围发生变化，这份索引就不能代表新状态。

这里计算的是同一输入下的建议变化。来源撤销时，所有依赖版本仍需处置，即使这张差异清单为空。不要据此自动恢复建议或重做订单。详见[教学与考试的实测](testing/v0.5.1/review-cost.md)和[维护与异议](testing/v0.5.1/maintenance.md)。

## 接入限制

仅限受信任的 Python 宿主和隔离的项目库。调用方传入的身份字符串无法证明本人身份。请从已认证会话和业务系统取得身份、权限、事实与实际运行记录。不要把审核、激活、查询他人证据等接口直接暴露给模型。SQLite 文件的访问控制、备份、审计日志保管和密钥保护由宿主负责。启用本页功能会在项目库按需新建相应表。尚无共享团队服务、远程审批、自动执行或对接外部模型的撤回服务。

详见[实测与限制](testing/v0.5.1/README.md)和[为何选择这个方向](why-agl.md)。
