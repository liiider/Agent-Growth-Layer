# V0.7 实测 · 接手 GitHub PR 时，哪份证据还能用？

2026-12-20 · [预先登记的协议](protocol.md) · [逐单核对](#逐单核对) · [复跑方法](#复跑方法) · [接入命令](../../../skills/agl-handoff/references/github.md)

**只需要查 CI 状态时，沿用 GitHub 或简单脚本。** 20 张真实 PR 的两次观察共 120 个作业状态，三种方法给出的状态一致。AGL 额外提供按身份交接、明确覆盖范围、旧简报拒用和原始作业追溯。这些功能需要更多请求和本地写入，尚未证明能减少实际错单或净工时。

| 现场问题 | 观察结果 |
| --- | --- |
| 新会话能否独立接手 | 20 个开发者命令行进程与 20 个复核人 MCP 服务进程分开启动。各用独立身份配置和新库，复核人只收到 PR 号。20 次都得到完整清单 |
| 结论变化后能否识别旧简报 | 开发者另开进程复查自己的旧运行。20/20 拒绝沿用，同一时点重取与复核人一致。重复接收后共 60 条终态回执 |
| 交接时需更新多少项 | 主试验从 90 秒到 15 分钟，60 项全变。补充观察从 6 分钟到 15 分钟，仅 22 项变化，19 项成功与 19 项失败保持原判断 |
| 真的拦住错误了吗 | 观察到 20 次旧运行失效。没有观察使用者是否本会据此操作，无法计算避免事故数、节省工时或投资回报 |
| 能否证明更强 | 本批三种方法状态相同。所有 PR 在第 15 分钟都失败于同一个作业，没有真实的全部齐备样本。规则变化、撤权和完整通过由固定用例另验 |

## 这批数据检验到了什么

| 观察时点 | 成功 | 明确失败 | 等待 | 未判定 | 三项全部成功的 PR |
| --- | ---: | ---: | ---: | ---: | ---: |
| 90 秒 | 0 | 0 | 60 | 0 | 0 |
| 6 分钟，仅补测 | 19 | 19 | 22 | 0 | 0 |
| 15 分钟 | 40 | 20 | 0 | 0 | 0 |

**主试验的 60 项变化都是等待转终态。** 因此能验证“不提前报通过、交接时发现新结果”，无法从这些样本估计把旧成功误当成新成功的概率。补测中，19 项成功一直有效，另外 19 项仍然失败。已有结论可以保留，等待中的 22 项需要更新。AGL 仍须重读资料核对，不能把这 38 项算成减少的请求或免跑的测试。

若团队主要担心错放行，下一步应在实际多人交接中追踪有过成功后又更换提交、改清单、重跑失败或撤权的 PR，同时保留未变化的对照。记录原流程是否真的会沿用错误证据，以及双方的处理、等待和维护人时。只看到变化次数，无法决定是否应该采购或推广。

## 样本与复核边界

先提交[协议 5b57e4b](https://github.com/liiider/Agent-Growth-Layer/commit/5b57e4bb8d929390f1feb26a321fb820ab2dec98)，再按创建顺序取 [mainmatter/mainmatter.com 自 10 月 20 日起的公开 PR](https://github.com/mainmatter/mainmatter.com/pulls?q=is%3Apr+created%3A%3E%3D2026-10-20+sort%3Acreated-asc) 前 20 张，无替换。冻结清单为工作流 373261 的 Crawl Links、Gravity、Performance。三项[明确检出源提交](https://github.com/mainmatter/mainmatter.com/blob/c266ece42b11b1e97ebb5090c754a407f8f736ef/.github/workflows/ci.yml)，其余检查不计。清单是试验约定。

- **采集。** 首次采集在完成前 4 张后中断。随后从第一张开始取回相同的连续 20 张，于 2026-12-20 12:07:28 至 12:09:46 UTC 逐条写入。两次重叠的 4 张只有采集时刻不同。采用完整的第二份记录，未补人造结果。
- **历史回放。** 固定每张 PR 采集时的源提交。锚点为该提交上此工作流的首次 PR 运行创建时间。只把截至观察点可见的作业交给新进程。当天的目标分支、草稿、历史授权和当时是否允许合并没有可核实的完整快照，全部留作未知。没有回放讨论、员工行为或 AI 聊天。两种角色由宿主模拟，使用真实进程和协议。
- **直接和间接证据。** 两张运行保留 PR 编号和提交，对应 12 项直接观察。其余 18 张的关联列表为空，核对同库、同源分支、同一提交及运行创建时唯一匹配的 PR，对应 108 项间接观察。若组织只接受直接关联，后者全部待核，不能按 120 项直接确证报告。
- **对照。** GitHub 历史页面不能回到任意一秒，历史对照按 Checks / Actions 的同源字段重建。简单脚本按提交、工作流、最新尝试和作业名取状态。另在线对照 20 次 [gh pr checks](https://cli.github.com/manual/gh_pr_checks)、20 次简单脚本和 40 次两岗位读取，20 张的源提交未变。没有测量浏览器点击或真实人员判断。
- **独立复算。** [验算程序](../../../scripts/pr_evidence.py)直接从原始时间和结果计算，不导入 AGL。另用 PowerShell 逐项复算三个时点、原始执行轮次与 60 条 GitHub 作业链接。未获得独立人员签核。第 6 分钟是看到主样本过于单一后追加的诊断，不能并入主分或当作新 PR。

## 一个确实影响产品设计的问题

[PR #2926](https://github.com/mainmatter/mainmatter.com/pull/2926) 的工作流在 15:36:47 UTC 开始。第二轮 15:48:59 启动，真正重新执行的是 [Validate sitemap](https://github.com/mainmatter/mainmatter.com/actions/runs/43050095719/job/130631719033)。另三项有新的记录编号，却保留了第一轮的执行时间。以 Performance 为例，[第二轮记录](https://github.com/mainmatter/mainmatter.com/actions/runs/43050095719/job/130631783674)在 15:49:08 创建，结束时间却为 15:44:31，对应[第一轮原件](https://github.com/mainmatter/mainmatter.com/actions/runs/43050095719/job/130624513623)。

初版 [caa50e7](https://github.com/liiider/Agent-Growth-Layer/commit/caa50e7078266e3630a54eadcb013227f3faf543) 把它当作时间冲突，安全拒绝并中断了首次回放。核对 [GitHub 部分重跑说明](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/re-run-workflows-and-jobs)后，[a5790e4](https://github.com/liiider/Agent-Growth-Layer/commit/a5790e4d90eb4a12c839f6f0ed7ad80dd3b87a4b) 改为向前核实相同作业的执行时间与结论，缺原件仍停止。全部 20 张重新运行，样本、判定时点和状态计分不变。**修复后的结果属于回归验证。** 本例的新增价值是能指出实际执行的轮次，并避免重复计收回执。三种方法的通过与失败判断仍然相同。

**事后核对同一张 PR 的三次记录。** 沿用同一开发者的回执库，分别在每轮三项记录均已创建且有结果后一秒取证。各轮均另开进程，在同一时间快照下复查并重复读取。三次复查都保持可读，累计回执数始终是 3。这个单例只解释追溯能力，不计入主试验。

| 观察时点 UTC | 最新工作流轮次 | GitHub 累计不同作业号 | AGL 认定的实际执行轮次 | 本地累计终态回执 |
| --- | ---: | ---: | ---: | ---: |
| 15:44:32 | 1 | 3 | 1 | 3 |
| 15:49:11 | 2 | 6 | 1 | 3 |
| 17:01:30 | 3 | 9 | 1 | 3 |

每轮沿用的三份原件为 [Crawl Links 失败](https://github.com/mainmatter/mainmatter.com/actions/runs/43050095719/job/130624513962)、[Gravity 成功](https://github.com/mainmatter/mainmatter.com/actions/runs/43050095719/job/130624514258)、[Performance 成功](https://github.com/mainmatter/mainmatter.com/actions/runs/43050095719/job/130624513623)。简单脚本按最新轮次给链接，并未实现累计记账。这里不能说它犯了 6 次错误，也没有减少 GitHub 执行的测试次数。

## 逐单核对

每格依次为 **Crawl Links、Gravity、Performance**。过表示成功，败表示明确失败，等表示尚未完成。锚点为 2026 年 UTC，链接指向运行。变化数只比较第 6 与第 15 分钟，现状来自另一次在线读取。

| PR | 运行锚点 | 关联 | 90 秒 | 6 分钟补测 | 15 分钟 | 变化数 | 采集时现状 |
| --- | --- | --- | --- | --- | --- | ---: | --- |
| [#2921](https://github.com/mainmatter/mainmatter.com/pull/2921) | [10-27 15:59:47](https://github.com/mainmatter/mainmatter.com/actions/runs/40536508556) | 间接 | 等 等 等 | 败 过 等 | 败 过 过 | 1 | 已合并 |
| [#2922](https://github.com/mainmatter/mainmatter.com/pull/2922) | [10-21 15:08:04](https://github.com/mainmatter/mainmatter.com/actions/runs/39622942182) | 间接 | 等 等 等 | 败 过 等 | 败 过 过 | 1 | 已合并 |
| [#2923](https://github.com/mainmatter/mainmatter.com/pull/2923) | [11-15 13:14:46](https://github.com/mainmatter/mainmatter.com/actions/runs/43717981475) | 间接 | 等 等 等 | 败 过 等 | 败 过 过 | 1 | 已合并 |
| [#2924](https://github.com/mainmatter/mainmatter.com/pull/2924) | [10-21 21:29:19](https://github.com/mainmatter/mainmatter.com/actions/runs/39679183713) | 直接 | 等 等 等 | 等 过 等 | 败 过 过 | 2 | 草稿 |
| [#2925](https://github.com/mainmatter/mainmatter.com/pull/2925) | [10-28 08:09:28](https://github.com/mainmatter/mainmatter.com/actions/runs/40654789009) | 间接 | 等 等 等 | 败 过 等 | 败 过 过 | 1 | 已合并 |
| [#2926](https://github.com/mainmatter/mainmatter.com/pull/2926) | [11-11 15:36:47](https://github.com/mainmatter/mainmatter.com/actions/runs/43050095719) | 间接 | 等 等 等 | 败 过 等 | 败 过 过 | 1 | 已合并 |
| [#2927](https://github.com/mainmatter/mainmatter.com/pull/2927) | [10-30 11:07:19](https://github.com/mainmatter/mainmatter.com/actions/runs/41045761581) | 间接 | 等 等 等 | 败 过 等 | 败 过 过 | 1 | 已合并 |
| [#2928](https://github.com/mainmatter/mainmatter.com/pull/2928) | [11-18 10:28:16](https://github.com/mainmatter/mainmatter.com/actions/runs/44285704615) | 间接 | 等 等 等 | 败 过 等 | 败 过 过 | 1 | 已合并 |
| [#2929](https://github.com/mainmatter/mainmatter.com/pull/2929) | [11-24 14:08:52](https://github.com/mainmatter/mainmatter.com/actions/runs/45410854734) | 直接 | 等 等 等 | 败 过 等 | 败 过 过 | 1 | 开放 |
| [#2930](https://github.com/mainmatter/mainmatter.com/pull/2930) | [11-11 12:20:51](https://github.com/mainmatter/mainmatter.com/actions/runs/43019539832) | 间接 | 等 等 等 | 败 过 等 | 败 过 过 | 1 | 已合并 |
| [#2931](https://github.com/mainmatter/mainmatter.com/pull/2931) | [11-12 13:55:02](https://github.com/mainmatter/mainmatter.com/actions/runs/43231888580) | 间接 | 等 等 等 | 败 过 等 | 败 过 过 | 1 | 已合并 |
| [#2932](https://github.com/mainmatter/mainmatter.com/pull/2932) | [11-12 13:44:31](https://github.com/mainmatter/mainmatter.com/actions/runs/43230186771) | 间接 | 等 等 等 | 败 过 等 | 败 过 过 | 1 | 已合并 |
| [#2934](https://github.com/mainmatter/mainmatter.com/pull/2934) | [11-24 14:16:47](https://github.com/mainmatter/mainmatter.com/actions/runs/45412310700) | 间接 | 等 等 等 | 败 过 等 | 败 过 过 | 1 | 已合并 |
| [#2935](https://github.com/mainmatter/mainmatter.com/pull/2935) | [12-13 10:37:49](https://github.com/mainmatter/mainmatter.com/actions/runs/49099266514) | 间接 | 等 等 等 | 败 过 等 | 败 过 过 | 1 | 已合并 |
| [#2936](https://github.com/mainmatter/mainmatter.com/pull/2936) | [11-26 13:21:51](https://github.com/mainmatter/mainmatter.com/actions/runs/45828412756) | 间接 | 等 等 等 | 败 过 等 | 败 过 过 | 1 | 已合并 |
| [#2937](https://github.com/mainmatter/mainmatter.com/pull/2937) | [11-26 15:59:14](https://github.com/mainmatter/mainmatter.com/actions/runs/45854426655) | 间接 | 等 等 等 | 败 过 等 | 败 过 过 | 1 | 已合并 |
| [#2938](https://github.com/mainmatter/mainmatter.com/pull/2938) | [12-08 17:45:12](https://github.com/mainmatter/mainmatter.com/actions/runs/48122037854) | 间接 | 等 等 等 | 败 过 等 | 败 过 过 | 1 | 已合并 |
| [#2939](https://github.com/mainmatter/mainmatter.com/pull/2939) | [12-03 11:39:41](https://github.com/mainmatter/mainmatter.com/actions/runs/47098064405) | 间接 | 等 等 等 | 败 过 等 | 败 过 过 | 1 | 已合并 |
| [#2940](https://github.com/mainmatter/mainmatter.com/pull/2940) | [12-03 13:58:29](https://github.com/mainmatter/mainmatter.com/actions/runs/47121427457) | 间接 | 等 等 等 | 败 过 等 | 败 过 过 | 1 | 已合并 |
| [#2941](https://github.com/mainmatter/mainmatter.com/pull/2941) | [12-08 08:18:23](https://github.com/mainmatter/mainmatter.com/actions/runs/48018322153) | 间接 | 等 等 等 | 败 等 等 | 败 过 过 | 2 | 已合并 |

主试验每张均有三项，首次等待 3 项，第二次等待 0 项。按上述关联标准，每张的已知过期证据误用、必查漏项、误报补查、作业状态未判定及因证据冲突需人工核实均为 0。明确失败计为待修复，真实转交或采用次数未知。最终有 18 张已合并、1 张开放、1 张草稿，进一步说明不能由试验清单推断真实合并资格。

## 时间与成本

同一台 Windows 主机。每格为中位数 / P95，P95 取从小到大第 ⌈0.95 × 次数⌉ 个。正文计紧凑 UTF-8 JSON 字节，不含客户端格式、MCP 信封或模型输出。这里没有模型调用，也没有测量员工工作时间。

### 在线读取当前状态

| 入口 | 次数 | GET 次数 | 秒 | 正文字节 |
| --- | ---: | ---: | ---: | ---: |
| GitHub CLI `gh pr checks` | 20 | 未测 | 1.55 / 1.93 | 未测 |
| 简单脚本 | 20 | 3 / 3 | 3.22 / 5.09 | 441 / 441 |
| AGL 开发者 | 20 | 10 / 10 | 10.94 / 14.33 | 1336 / 1336 |
| AGL 复核人 | 20 | 10 / 10 | 10.64 / 13.37 | 1455 / 1455 |

[原生 CLI](native.jsonl)记整条命令耗时，筛取同工作流的三项。[在线对照](live.jsonl)的其余三行使用 [同一个 GitHub CLI 转发器](../../../scripts/live_pr.py)，每个 GET 都另起 `gh api`，不导出令牌。计时从子进程内开始读取到得到结果，含 AGL 创建本地记录。两岗位共 40 次，耗时中位数 **10.90 秒**，共 400 次 GET，每次 8 至 14 次。额外读取用于核实定义、PR 关联和前后版本，#2926 还需追查部分重跑。三项状态在所有入口都一致。直接比较速度时，应对照简单脚本和 AGL，原生 CLI 的请求方式不同。

在线批量计时用 [a5790e4](https://github.com/liiider/Agent-Growth-Layer/commit/a5790e4d90eb4a12c839f6f0ed7ad80dd3b87a4b)。[454a513](https://github.com/liiider/Agent-Growth-Layer/commit/454a5139f9e70c265e16a4c580489338d94b6365) 新增源站 ETag 条件读取，完成下方直连验收和主回放。转发器不传 ETag，以上数据不能推算直连速度或缓存收益。

### 离线回放

| 时点与岗位 | AGL 读取与记录，毫秒 | 进程端到端，秒 | AGL 正文 | 脚本正文 | 作业行原文 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 90 秒，开发者 CLI | 251.14 / 378.57 | 1.84 / 3.20 | 1135 / 1135 | 432 / 432 | 792 / 792 |
| 15 分钟，复核人 MCP | 315.31 / 431.54 | 2.61 / 4.79 | 1368 / 1368 | 441 / 441 | 855 / 855 |

第一列时间计服务初始化后的 `Review.call`，含 SQLite。两组分别向本地回放数据读了 78 和 79 次，未联网。脚本只在内存内取状态和编码，对每张 PR 重复 101 次取中位数，跨 PR 分别为 0.00665 / 0.01220 与 0.00670 / 0.01300 毫秒。它没有核权、落库或启动 MCP。公共数据采集独立进行，未摊入各组。作业行是按时点裁剪的字段，不能当作 GitHub 页面大小。

## 干净安装和可选来源

**从 [GitHub 交付提交 22a54ea](https://github.com/liiider/Agent-Growth-Layer/commit/22a54eacbb9d45aa02722258b73a5ec4e4a1e92d) 全新克隆后，按安装说明从创建环境到复查完成用时 74.50 秒。** 浅克隆另用 8.93 秒。独立目录内安装，使用本机依赖缓存，无需模型或 GitHub 令牌。两次试用均直连公开接口，匿名读取无需审批。以下各列为一次实际运行的累计秒数，未计等待匿名额度、下载依赖、企业审批与人工评审时间。两次负载不同，不能用来比较安装方式的快慢。

| 到达的步骤 | GitHub 源码安装 | 预构建 wheel 安装 |
| --- | ---: | ---: |
| 创建环境 | 11.59 | 18.51 |
| 安装完成 | 45.42 | 43.55 |
| 版本与依赖检查 | 51.19 | 47.33 |
| 发现 #2921 的候选和指引 | 66.15 | 63.58 |
| 按试验清单确认三项，限定复核人只读 #2921 | 66.81 | 81.99 |
| 首次读取 | 71.32 | 86.98 |
| 另开进程复查 | **74.50** | **90.70** |

核实 [Performance](https://github.com/mainmatter/mainmatter.com/actions/runs/40536508556/job/122303115796) 与 [Gravity](https://github.com/mainmatter/mainmatter.com/actions/runs/40536508556/job/122303115822) 成功、[Crawl Links](https://github.com/mainmatter/mainmatter.com/actions/runs/40536508556/job/122303115396) 失败。请求 #2922 退出 4，无正文。源码版直接读取和复查分别用 4.51 秒、3.18 秒，预构建版本分别为 4.99 秒、3.71 秒。不能把单张直连结果外推到 20 张。

另用已安装的 MCP 入口接入本地 `@modelcontextprotocol/server-memory` 2.2.4 和 SAG-Wiki 协议 2 的搜索结果文件。用公开指引构造团队线索、过期与无关记录。展开时两种有效来源均定位到授权原件，正文 1946 字节。停用后重启，在新会话复查同一运行，正文 1916 字节，作业判断不变。只验证本地记忆进程和检索输出适配，没有接入完整的 SAG 服务或企业私有权限系统。[安装、接自己的仓库与停用](../../../skills/agl-handoff/references/github.md)

## 如何读逐单记录

每个文件一行对应一张 PR，按 `pr` 与采集记录的 `number` 对齐。主试验内的 `developer` 和 `reviewer` 分别取第 90 秒和第 900 秒。依次比较 `truth`（按时间独立复算）、`checks`（重建可见作业）、`script` 和 `states`（AGL）。`attempt` 为工作流轮次，`execution` 为每项的实际执行轮次。`changed` 只算状态变化，`receipts` 是开发者库中去重后的终态记录数。

以 #2926 为例，第 15 分钟的工作流为第 2 轮，`execution` 的三项都为 1。另一次在线采集已经是第 3 轮。[原生 CLI 记录](native.jsonl)的链接指向最新轮次，按[采集记录](evidence.jsonl)可复核三轮的作业号和原始执行时间。两次测量不能互换。

## 复跑方法

在本分支根目录的独立 Python 3.11+ 环境执行。输出目录每次须使用新名称。前两次回放只读[采集记录](evidence.jsonl)，按 LF 归一后的 SHA-256 为 `8799b15b386bad7336e0c7e9317d17cb060f7af82f5d86c093aff016eee730ab`。结果可与[主试验](results.jsonl)和[第 6 分钟补测](six-minutes.jsonl)逐项对比，时间与运行号会变化。

```sh
python -m pip install -e ".[dev]"
python -m scripts.verify_pr data/pr-90-new
python -m scripts.verify_pr data/pr-360-new --six-minute
python -m pytest -q tests/test_pr.py tests/test_pr_capture.py tests/test_pr_replay.py
```

以下为可选在线检查，需已登录的 GitHub CLI 和足够的只读额度。本次 `live_pr` 共用 460 次 GET。重新采集还需额外额度。GitHub 的现状和记录保留期会变，请保留冻结文件。

```sh
gh pr checks 2926 --repo mainmatter/mainmatter.com --json name,state,workflow,link
python -m scripts.live_pr data/pr-current-new
python -m scripts.capture_pr data/pr-recapture.jsonl
```

[最终程序 c1778a2](https://github.com/liiider/Agent-Growth-Layer/commit/c1778a2a2e44df63e8dae5208070463f0be46436) 已复跑主试验和补测。两份文件逐行比较，除 `ms`、`process_ms`、`script_ms` 外的全部字段相同。两轮共用第 15 分钟的观察，合计 180 个不同的作业时点，主试验分母仍是 120。

[工程验收记录](../../handoffs/2026-12-20-v0.7-delivery.md) · [需求覆盖](../../prd-coverage.md#v07-验收口径) · [技术边界](../../architecture/README.md#已实现的边界)
