# V0.5.1 复算与重跑

本页对应[企业交接实验](README.md)。从含有本报告的 Git 工作树根目录运行。语言模型、数据文件、执行数据库和本地生成文本不随仓库分发。需要改分组、提示、模型、候选、标注范围或通过线时，请用新协议与新输出目录保留原结果。

## 只复算已公开的记录

在已安装 `.[dev]` 的 Python 3.12 环境中运行以下 PowerShell 命令。复算不需要下载权重或第三方语料，不训练模型，也不调用服务。

```powershell
$env:PYTHONUTF8 = "1"
$env:PYTHONPATH = (Resolve-Path "sdk/python").Path
$env:AGL_LLM_PROVIDER = "deterministic"
$env:MEM0_TELEMETRY = "False"
python -B -m scripts.value.verify
```

程序检查[清单](manifest.json)中各份公开 JSON 的规范化 SHA-256 和重新统计的结果。内容有变化时直接退出非零。默认只输出文件数、组数和清单状态。同一次运行中共用的检查只做一次，新进程会从头复算。要看一个环节的摘要，可加 `--group` 和下表的一项或多项。分组模式不会检查全局清单。公开题和先前两份模型原始记录的摘要在[决策计分器](../../../scripts/value/decisions.py)中锁定。

| 组 | 重新计算或检查 |
| --- | --- |
| `small` | 48 题的检索与编码对照，两种小模型重新生成的字母、原始顺序、输入摘要与小计 |
| `workflow` | 换岗、撤回、多人意见、批量回执和仓库任务的操作记录 |
| `retrieval` | 五套公开检索的相关位置、折分计数、校准策略、跨来源和标注稀疏性对照、上下文预算 |
| `matched`、`queues` | 等量替换、逐次审核与隔离计数，有限复核次数下的命中和下游检索变化 |
| `inbox` | [本地接口](sdk-review-plan.md)重放 2Wiki 的展示内确认、额外候选、后续检索位置和撤回计数 |
| `challenge`、`lookup` | [等量历史、误判及预算](challenge-plan.md)和[精确查找](lookup-plan.md)的跨轮一致性、计时 |
| `splits` | 依据无内容编号重建[五组问题分配和五组标题分配](split-plan.md)，复算每轮校准、接手题位置、补证和隔离计数。验证标题及题目编号的上游内容需要原始公开文件 |
| `gaps` | 对[原候选缺证](gaps-plan.md)按五种简单对照、校准选优和相近历史重新排队。与短答的交集在 `costs` 结果的 `impact` 下逐来源记录 |
| `roles`、`donors` | 比较[19 个模拟岗位](role-plan.md)的分岗、合用和历史缺失，复算[分别只保留与去掉一个岗位补证](donors-plan.md)的接手变化 |
| `recipient`、`drafts` | 4B 选择、岗位建议交付、纠正草稿和无解输入 |
| `single` | [一次历史观察](single-plan.md)的 36 种排列组合、接手模型和例外比例。使用与 `drafts` 相同的原始选择 |
| `short`、`costs`、`effects` | 短答逐题配对，精确匹配、词项 F1、时长、token、资料集齐和新增错误 |
| `followup` | [有限复核后续验证](queue-answers-plan.md)中五个本地模型的依赖复查和 200 题配对短答 |
| `calendar` | [LoCoMo 时间交接](time-plan.md)的样本排除、240 题七组配对、严格与日期等价计分、逐对话增减 |
| `datecontext` | [官方日期组件与事件选择](calendar-context-plan.md)的 392 次调用、直接取值、选择、回退成本和逐对话增减 |
| `procedures` | 从 400 条历史重建[比较步骤](procedure-plan.md)和每个对照的选择，复算同一问题的正确性和可避免的模型调用 |
| `service` | 按[实际接手演练](service-plan.md)的每个请求核对岗位、字段、审批回执、耗时、直接选择、回退和来源撤回 |
| `operations` | [四轮修改](operations.md)重建历史步骤、逐次选择和回退、漏证与反证、不同停用范围、支持记录和每个步骤的错误 |
| `revisions`、`updates` | [维护成本](maintenance.md)对照逐次撤回、贡献者退出与新结果到达后的全部建议变化。检查四种实现的拟合与历史指纹 |
| `growth`、`disputes` | 把同一批新结果用于后续 200 题，逐项检查原提案、原始字段与另行核实的历史证据、按影响决定的复核顺序 |
| `contrast` | [两条相反案例](contrast.md)与最邻近案例、完整动作菜单和转人工选择的正反向配对、生成成本与新错误 |
| `reading` | [固定材料取值](reading.md)中每道题的候选、校准、直接答题、缺少依据和相同输入的 1,500 个模型对照 |
| `probes`、`panels` | [教学清单](review-cost.md)的分歧覆盖、询问次数、逐次反转和两个来源的实际短答配对 |
| `onboarding`、`allocation` | 还原教学和考试分割、建议、回执、失效、全体题目和实测短答子集的变化 |
| `partitions`、`spending`、`prices` | 两轮各 20 次分组的实际花费，单岗与双岗的资格、强制用完预算和可留余额的差异 |
| `signals`、`schedules` | [异议可见性](signals-plan.md)及漏报、排程 SDK 与历史对照的选择、岗位、实际询问与建议的一致性 |
| `execution`、`visibility` | [同样三条案例](execution.md)上的查表、程序和模型对照，1,000 条短答与八种可见范围重放 |
| `qualification` | [逐岗考试](qualification-plan.md)的岗位凭据、考卷与缺证分支、实际建议、撤回和过期请求 |
| `withdrawal` | [业务凭据失效](withdrawal-plan.md)后按教学与考题定位发布，检查受影响和不受影响的工作流 |
| `work`、`daily` | [日常结案](work.md)在不同可用率下，额外询问数、首次接管、错误和实际短答回退 |
| `ready` | [现成优先](ready-plan.md)与其他三种复用安排，在原分折、换分折中能否以更少核实保留逐单判断 |
| `positive` | [Mem0 检索与重用](positive-plan.md)的分折、关系和投票、配对选择、调用成本和强查询对照 |
| `cacheplans` | [首次理解意图](cache-plan.md)的 112 次生成，核对五折内每次查询、首次生成、缓存命中、回退和写入成本 |
| `context` | [五套同题阅读](context-read-plan.md)的原文选取、输入摘要、交错次序、短答和调用成本 |
| `projection` | [先决定查什么](projection-plan.md)，复算 353 道双对象任务及全体 1,000 题的直接判断和模型回退 |
| `votes` | [按多数表决](votes-plan.md)，逐笔核对 246 和 353 个判断以及放回全体后的成本与正确率 |
| `bridge` | [关联取材](bridge-plan.md)用其余 647 题重建阅读决策，再合入 353 题检查全体 |
| `windows` | [跨窗口交接](windows-plan.md)，逐折检查五个已退出的写入者、35 个新读者和 1,722 个实际请求的摘要 |
| `ceiling` | [提升上限](ceiling-plan.md)在已测输入中逐题选取最有利的结果，单独求保持正确数的最低费用 |
| `sources` | [原话定位](source-plan.md)，从原始发言的位置和字节数重算取材、训练折次与配对开销 |
| `speaker` | [选择该向谁取证](source-choice-plan.md)，检查历史标签是否确实产生了差异，按原件重算查询结果 |
| `routes` | [从未见过的问法](routes-plan.md)，重新切分、学习每棵树、核对实际打开的正文和每笔决定、分摊训练费 |
| `sensitivity` | 逐批接手的改善、退化、[去掉一折后的变化](fold-plan.md)与[按岗位统计](role-trace-plan.md)。明细在清单的 `results.sensitivity.folds` |

**能独立核对的范围**　中文选择题公开了逐次字母，可以重建消息和动作。英文短答只保留输入和输出摘要、规范化词序摘要、词项计数与交集。可以检查配对、长度、精确匹配的一致性及重新计算指标，无法由摘要恢复原话或证明某个哈希对应正确的上游内容。检索只公布相关文档的名次，未入前十的候选需要原始语料才能重新判定。标注正确性、来源权限和人工工时不在公开记录的证明范围内。

## 从头重做离线模拟

先在新项目副本中准备开发环境。以下示例为 Windows PowerShell。每次新建一个实验根目录，脚本会在子目录下再生成唯一运行编号。不要将任务、日志、数据库、模型和原始短答提交到 Git。审核人、业务员工和授权均为模拟身份。不要对线上数据库使用这些命令。

```powershell
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = "1"
$base = "data/run-" + [guid]::NewGuid().ToString("N")
$null = New-Item -ItemType Directory -Path $base
$env:AGL_DATABASE_URL = "sqlite:///" + $base + "/project.db"
$env:AGL_SEED_SKILLS_DIR = (Resolve-Path "templates/seed_skills").Path
$env:AGL_RETRIEVAL_STRATEGY = "recency"
$env:AGL_RETRIEVAL_LIMIT = "10"
$env:AGL_PROMPT_BUDGET = "2048"
$doc = "docs/testing/v0.5.1"
function Invoke-AglStudy {
    param([string]$Module, [string[]]$Options = @())
    python -B -m "scripts.value.$Module" @Options
    if ($LASTEXITCODE -ne 0) { throw "Experiment failed ($Module)" }
}
function Get-AglRun {
    param([string]$Directory)
    $runs = @(Get-ChildItem -LiteralPath $Directory -Directory)
    if ($runs.Count -ne 1) { throw "Select one completed run ($Directory)" }
    return $runs[0].FullName
}
foreach ($module in @("handover","contributors","hosts","batches")) {
    Invoke-AglStudy $module @("--out","$base/$module")
}
```

`hosts` 运行固定的仓库检查，内部包含预期退出码 1 的失败样本和 5 的零收集样本。外层程序检查这些情况是否被正确识别。耗时随机器、缓存、存储和并行负载变化。建议在专用机器上重测吞吐。

### 检索、反馈与短答输入

按[原始数据说明](../../../benchmark/README.md)和[八个文件的校验清单](../../../benchmark/sources.json)准备 `data/benchmarks`。采用 [HippoRAG 2 固定修订](https://huggingface.co/datasets/osunlp/HippoRAG_2/tree/5ec05b38deecc3318bb432c69865959c56058990)、[LoCoMo](https://github.com/snap-research/LoCoMo) 与 [LongMemEval-S](https://huggingface.co/datasets/xiaowu0162/longmemeval-cleaned) 的指定文件。使用前检查上游许可和适用范围。

安装独立实验依赖 `lightgbm==4.6.0 numpy==2.3.5 scipy==1.16.3`。每个后续实验会使用仓库已封存的对照和参数，核对来源哈希或原始位置。首次复现建议先比对训练结果，再进入下游步骤。独立执行 `--replay 文件` 可对照某一步生成的公开统计文件。

```powershell
$env:OMP_NUM_THREADS = "2"
$env:OPENBLAS_NUM_THREADS = "1"
$env:MKL_NUM_THREADS = "1"
foreach ($module in @("transfer_evidence","robust_study","budgets","sparse",
                       "amend_study","review_study","adaptive_study","effect_study","queue_study",
                       "challenge_study","role_study","donors","peer_trial","split_study",
                       "time_study")) {
    Invoke-AglStudy $module @("--out","$base/$module")
}
$first = Get-AglRun "$base/robust_study"
$second = Get-AglRun "$base/adaptive_study"
$third = Get-AglRun "$base/effect_study"
$fourth = Get-AglRun "$base/queue_study"
$dates = Get-AglRun "$base/time_study"
Invoke-AglStudy gaps @("--out","$base/gaps")
Invoke-AglStudy source_study @("--out","$base/source_study")
Invoke-AglStudy source_choice @("--out","$base/source_choice")
```

`gaps` 只重用本报告中封存的数值和缺证标记，无需训练库。其它步骤需要上面的原始数据或各步骤指定的依赖。

`source_study` 只打开指定的 LongMemEval-S 文件。用原折次与依赖重训时，比对 `source-turns.json` 的 `rows`、`meta` 和 `models` 中的 `artifact`。计时不参与重跑一致性核对。按时间、单个空格、角色、冒号、单个空格、原话和两个 LF 计算一条发言的 UTF-8 字节数。话语保留原有换行。相同输入也逐次计费。

`source_choice` 只需原始 LongMemEval-S 文件和既有 `source-turns.json`。比对 `source-choice.json` 的 `routes` 以及 `fits` 里的模型摘要和历史摘要。离线命令 `verify --group speaker` 不依赖训练包或原文，使用已记录的选择。

五个输入目录分别包含独立的问题资料文件和判卷文件。输入文件中的候选片段按问题截取。原始语料、标注或排序发生变化会导致校验失败。对于本轮短答，生成端先逐题落盘，在关闭对应的模型进程以后才加载判卷文件。这里只是评测程序的数据分离，没有操作系统级答案隔离。

复现两次收件箱试验时，分别在提交 `a9eef08` 和 `8fc9854` 的独立项目副本运行 `peer_trial`。两次都生成 `peer.json`。归档时第二份命名为 `indexed.json`，保留旧版输出以便核对。实验脚本只写本次新建目录。后续版本另行核实历史审核人的编号格式。

### 模型与记忆库

按[运行器和两款小模型来源](../../../benchmark/TRANSFER.md)准备 `data/transfer-runtime/llama/llama-server.exe`、动态库、`qwen.gguf`、`gemma.gguf`。再准备[中文 BGE F16](routing-plan.md)与 [Qwen3 4B Q4_K_M](strong-plan.md)。下面用 `bge.gguf`、`strong.gguf` 作为这两份额外权重的本地文件名。代码校验内容摘要，允许用不同文件名传入。请只使用有权使用的模型与数据。

| 文件 | SHA-256 |
| --- | --- |
| llama.cpp b13417 Windows CPU x64 启动器 | `5e1a9f59b820bff6b8a5a1b5269326ca1075b2b2b8e3c15753896c08b07567f1` |
| 同目录动态库合并摘要 | `c66f818d1ecb7900773f553cb6edfb87ef8617b67197ede8932d835c063fcfed` |
| Qwen2.5 0.5B Instruct | `74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db` |
| Gemma 3 1B IT | `8ccc5cd1f1b3602548715ae25a66ed73fd5dc68a210412eea643eb20eb75a135` |
| BGE-small-zh-v1.5 | `ab9b81d9cd329c712eee379cf0068eabe6a5e2a01d0def61535eba9384085e2c` |
| Qwen3-4B-Instruct-2507 | `2fde00ce69dd4899c70d020845e2638353015bba0fdf161b3eb965f2bca4464e` |

Mem0 实验另装 `mem0ai==1.0.11 qdrant-client==1.20.1` 到独立目录。先前小模型对照使用[公开开发版 V2.1.1 的完整输入和记录](../../../benchmark/results/v2.1.1/README.md)。仅用该版本的公开 48 题，不重新组卷。运行步骤如下。

```powershell
$runtime = "data/transfer-runtime"
$bge = "$runtime/bge.gguf"
$model = "$runtime/strong.gguf"
$originalPath = $env:PYTHONPATH
try {
    $env:PYTHONPATH = "$runtime/mem0lib;$originalPath"
    Invoke-AglStudy memory @("--out","$base/memory")
    Invoke-AglStudy semantic @("--bge",$bge,"--out","$base/semantic")
} finally {
    $env:PYTHONPATH = $originalPath
}
Invoke-AglStudy models @("--memory","$doc/memory.json","--models","both","--out","$base/models")
Invoke-AglStudy fact_baseline @("--bge",$bge,"--out","$base/facts")
Invoke-AglStudy strong @("--weights",$model,"--out","$base/recipient")
$recipient = Get-AglRun "$base/recipient"
Invoke-AglStudy field_replay @("--recipient","$recipient/recipient.json","--out","$base/field")
foreach ($name in @("qwen","gemma","strong")) {
    Invoke-AglStudy authors @("--model",$name,"--weights",$model,"--out","$base/drafts")
}
```

`models` 复用已封存的 `memory.json`，也可将 `--memory` 指向前一步的新输出。其他使用归档编码和先前计分的环节以本报告所在目录为参照。复现差异应单独保存，不覆盖原记录。

### 逐题生成和独立复核

```powershell
Invoke-AglStudy answers @("--weights",$model,"--inputs",$first,"--out","$base/answers")
Invoke-AglStudy effect @("--weights",$model,"--inputs",$third,"--out","$base/effect")
foreach ($name in @("hotpotqa","2wikimultihopqa","musique","locomo","longmemeval")) {
    $round = Get-AglRun "$base/answers/$name"
    Invoke-AglStudy cost_trial @("--source",$name,"--original","$round/$name-answers.json",
                                "--weights",$model,"--inputs",$first,"--out","$base/cost")
}
Invoke-AglStudy adaptive_answers @("--weights",$model,"--inputs",$second,"--out","$base/adaptive")
Invoke-AglStudy queue_answers @("--weights",$model,"--inputs",$fourth,"--out","$base/queue")
Invoke-AglStudy time_answers @("--weights",$model,"--inputs",$dates,"--out","$base/time")
```

每种来源、每个实验只接受完整的一轮记录。若进程失败，保留未完成的目录并按原条件重新开始受影响的整组。不能只挑错误题补跑。统一预算试验仅新增与原来不同的调用，用 `--original` 锁定同一批的基线。在某个来源不缩短且没有新调用时也输出计分文件。

本机复核使用 `scripts.value.local_answers` 比对**同一次**运行的本地原件和公开副本，再用独立的 Unicode 分词、整数交集和分数比较逐题计分。示例命令为 `python -B -m scripts.value.local_answers --stage answers --inputs $first --out "$base/answers"`，另有 `effect`、`cost`、`adaptive`、`queue` 与 `time`。最后一组还从原始短答与参考中重新计算日期摘要。新实验的时长和审核 ID 等会变化，用新实验与本次公开副本比较应当报错。公开复算无法替代这一步。

这条命令还在 `answers`、`effect` 和 `queue` 输出[片段变化统计](passages-plan.md)。两个字母依次是对照组和待评组。`count` 记录片段的顺序和内容变化。`gained` 和 `lost` 只计精确匹配发生变化的题，同时按材料变化、参考词是否出现和未匹配一侧的输出特征分类。这三类统计不能相加。没有输出的计数项为零。

### 复用已验证的比较步骤

前面的四组常规英文输入准备好后，第一个程序从 400 道历史题学习，按[预先方案](procedure-plan.md)冻结所有接手题的选择。第二个程序才合并接手题的答案。第三个程序产生[换班演练](service-plan.md)的教学清单。三个阶段各自写入新目录。代码只把仓库内已封存的选择和计分作为下一步的公开对照。

```powershell
$materials = @("--answers",$first,"--adaptive",$second,"--effect",$third,"--queue",$fourth)
Invoke-AglStudy procedure_inputs ($materials + @("--out","$base/procedures"))
$choices = Get-AglRun "$base/procedures"
Invoke-AglStudy procedure_scores ($materials + @("--local",$choices,"--out","$base/procedure-scores"))
Invoke-AglStudy service @("--prepare","--out","$base/roster")
```

重做时本地准备、读取和选择的耗时会变化。第二步保留新时间，并核对除时间外的每项内容与[已归档的选择](procedures.json)一致。计分文件绑定归档的摘要，以便逐字节比较[已归档的计分](procedure-scores.json)。第三步只用历史与主比较建立审核范围。运行端校验[教学清单](service-roster.json)的内容摘要。

完成前面的模型测量后，再独立运行下面这组 200 题。它共处理 600 次请求，有步骤可用时直接答题。原先的复查短答不受影响。

```powershell
Invoke-AglStudy service @("--weights",$model,"--inputs",$fourth,"--out","$base/service")
```

要核对同一次运行的原件，可用 `python -B -m scripts.value.service --inputs $fourth --verify-run (Get-AglRun "$base/service")`。它会读取本次的逐条输出，单独复核标题选择、模型答案、时间和规范化匹配。只有产生公开记录的那次运行才能与它完整一致。

### 从整条路径到反例复核

复用上面的 `$materials`。按[路径拆分](operation-plan.md)、[只确认结果](selection-plan.md)、[区分缺证](partial-plan.md)以及[比较支持集合](support-plan.md)的顺序修改。第一组为诊断，第二组和跨来源组的选择在四版冻结后才合并计分。这里的复算不训练模型，也不产生新的推理。

```powershell
foreach ($split in @("first","check","other")) {
    Invoke-AglStudy step_inputs ($materials + @("--split",$split,"--out","$base/steps-$split"))
}
Invoke-AglStudy outcome_study @("--out","$base/outcome-orders")
Invoke-AglStudy operation_audit @("--out","$base/operation-lock")
foreach ($split in @("first","check","other")) {
    $work = Get-AglRun "$base/steps-$split"
    Invoke-AglStudy step_scores ($materials + @("--split",$split,"--local",$work,
                                            "--out","$base/step-scores-$split"))
}
Invoke-AglStudy verify @("--group","operations")
```

`step_scores` 在计分前比较本次输入与已归档记录，忽略准备时长。它再用本机原文核实候选摘要，输出可与同分组的公开记录比较。复算时 `operation_audit` 和 `verify` 都使用仓库原始记录，不能用这两个命令给新模型生成的回答打分。[选择锁](operation-lock.json)覆盖接手题、候选、复核顺序和各个版本的选择。`outcome_study` 重跑时保留新的准备时间。原始特征、选择和审批序列均需一致。

### 维护、冲突与接手结果

前两个程序只需要公开的比较记录。第三个使用原始公开数据中的教学依据，另需前文两组英文输入。用它核对两份字段清单及复核人能确认的相对关系。只保存脱敏关系和判断摘要。第四条命令重算已归档记录的后续成效。

```powershell
Invoke-AglStudy revision_study @("--out","$base/revision")
Invoke-AglStudy incremental @("--out","$base/incremental")
Invoke-AglStudy fact_study @("--effect",$third,"--queue",$fourth,"--out","$base/fact-review")
Invoke-AglStudy verify @("--group","revisions","updates","growth","disputes")
```

### 让新同事看到经过核实的两种相反情形

使用已封存的 BGE 特征和 4B 归档作为对照。新运行包括 [3,744 次选择](contrast-plan.md)。原背景与不同背景分开处理。无答案题没有参与教学。运行器对模型给出的第一个字母计分。

```powershell
Invoke-AglStudy contrast_study @("--weights",$model,"--out","$base/contrast")
Invoke-AglStudy verify @("--group","contrast")
```

### 询问什么、谁来考试、如何应用

以下步骤与上方检索用同样的五套公开文件。先重建固定材料和候选。接下来的模拟使用已归档的候选、分折与历史输入。每次组卷独立分配教学、考试和接手任务。选单后才根据所选编号取得结果。三个隔离演练分别使用本次新创建的数据库。禁止把模拟身份当作业务审批。

```powershell
Invoke-AglStudy reading_study @("--out","$base/reading")
Invoke-AglStudy reading_diagnostics @("--local",(Get-AglRun "$base/reading"),
                                    "--out","$base/reading-audit")
foreach ($module in @("probe_study","panel_study","onboard_run","allocation_study",
                       "partition","spending_study","signals","visibility","qualification",
                       "withdrawal")) {
    Invoke-AglStudy $module @("--out","$base/$module")
}
Invoke-AglStudy verify @("--group","reading","probes","panels","onboarding","allocation",
                         "partitions","spending","prices","schedules","signals","visibility",
                         "qualification","withdrawal")
```

`prices` 和 `schedules` 直接重算冻结的分组与排程，无需准备新数据。新增 400 题五段短答，以及 237 个请求、两种方法、两种顺序的 948 次单字母选择使用以下命令。第一个命令逐折核对获准操作和撤回后的状态，第二个命令在同一组输入上调用模型。用原模型首 600 道五段答复补齐分母。

```powershell
Invoke-AglStudy execution @("--prepare","--out","$base/execution-inputs")
$approved = Get-AglRun "$base/execution-inputs"
Invoke-AglStudy execution @("--inputs",$approved,"--weights",$model,"--out","$base/execution")
Invoke-AglStudy verify @("--group","execution")
```

要复核生成归档的同一轮本地记录，运行 `python -B -m scripts.value.execution --inputs $approved --verify-run (Get-AglRun "$base/execution")`。它从当轮回执、实际单字母选择、短答和判卷文件重新建立输出，再和归档逐一比较。重新运行的版本号、审核 ID 和时长与旧记录不同。所有 `verify` 命令只核对仓库中已发布的版本。

### 从日常结案记录学习

两项模拟都只使用已经公开的历史、条件与计分。第一项改变安排额外询问的方式。第二项不向接手人提问，先做判断才揭示日常结果。复算第二项的模型回退时还要用上一节的 `execution` 归档。

```powershell
Invoke-AglStudy work_study @("--out","$base/work")
Invoke-AglStudy daily @("--out","$base/daily")
Invoke-AglStudy verify @("--group","work","ready","daily")
```

### 在成熟检索与记忆上验证增量

沿用前文定义的环境与模型变量。第一次准备需要联网读取 [SAG2 的指定留存结果](context-read-plan.md)。`context_study` 用固定修订号与 SHA-256 核对三份文件，目录已包含原文件时可省去 `--download`。另外两套用同一批本地公开数据和原来的排序。后续复算只访问本地文件。

```powershell
$sag = "$base/sag"
Invoke-AglStudy context_study @("--sag",$sag,"--download","--out","$base/context-data")
$reading = Get-AglRun "$base/context-data"
Invoke-AglStudy projection_inputs @("--sag",$sag,"--out","$base/paths")
$paths = Get-AglRun "$base/paths"
Invoke-AglStudy route_trial @("--inputs",$paths,"--out","$base/routes")
try {
    $env:PYTHONPATH = "$runtime/mem0lib;$originalPath"
    Invoke-AglStudy positive_inputs @("--runtime",$runtime,"--bge",$bge,"--sag",$sag,
                                       "--out","$base/memory-data")
} finally {
    $env:PYTHONPATH = $originalPath
}
$memories = Get-AglRun "$base/memory-data"
Invoke-AglStudy positive_study @("--weights",$model,"--inputs",$memories,"--out","$base/positive")
$observations = Get-AglRun "$base/positive"
$operator = @("--inputs",$paths,"--memory",$memories,"--reader",$observations)
Invoke-AglStudy operator_study ($operator + @("--weights",$model,"--out","$base/operators"))
$reader = @("--weights",$model,"--inputs",$reading,"--out","$base/context","--source")
Invoke-AglStudy context_answers ($reader + @("2wikimultihopqa"))
Invoke-AglStudy projection_run @("--weights",$model,"--inputs",$paths,"--out","$base/projection")
Invoke-AglStudy bridge_run @("--inputs",$paths,"--prepare","--out","$base/bridge-data")
Invoke-AglStudy bridge_run @("--weights",$model,"--inputs",$paths,"--out","$base/bridge")
Invoke-AglStudy window_pack @("--inputs",$paths,"--out","$base/windows-data")
$transfer = Get-AglRun "$base/windows-data"
Invoke-AglStudy window_run @("--inputs",$transfer,"--weights",$model,"--out","$base/windows")
Invoke-AglStudy window_run @("--inputs",$transfer,"--verify-run",(Get-AglRun "$base/windows"))
Invoke-AglStudy context_answers ($reader + @("hotpotqa","musique","locomo","longmemeval"))
Invoke-AglStudy votes_run @("--sample","memory","--out","$base/votes-memory")
Invoke-AglStudy votes_run @("--sample","articles","--out","$base/votes-articles")
Invoke-AglStudy verify @("--group","positive","context","projection","routes","cacheplans","votes","bridge","windows","ceiling")
```

- [同量记忆](positive-plan.md)先按折写入 Mem0 并查询，生成 246 组配对输入。第二条相关命令在同一份输入上调用 492 次，计分绑定这一次查询。重跑检索时的计时、实例标识会变。
- [缓存操作](cache-plan.md)独立生成 112 次。脚本先校验去掉对象名后的问法与预先锁定的全部提示指纹。复核同一次运行时执行 `Invoke-AglStudy operator_study ($operator + @("--verify-run",(Get-AglRun "$base/operators")))`。合并全量 1,000 道题的结果放在 `projection` 的 `cache` 项。
- [同题阅读](context-read-plan.md)核对本次输入与封存的 `context-read.json`。共 3,300 次生成，分两段执行。用 `context_answers.inspect` 对同一轮输入、原始调用记录和已存成绩逐项比对。训练和准备时长与新运行不同。新调用与旧归档不可混合。
- [判断阅读路径](projection-plan.md)的 1,000 次原流程作答中，100 次与上一项的 2Wiki B 组共用，另 900 次新增。`projection_run` 在生成前检查输入与已归档的 `projection-inputs.json` 一致。同一轮原件可用 `python -B -m scripts.value.projection_run --inputs $paths --verify-run (Get-AglRun "$base/projection")` 核对。全量复算还会校验共用的 100 次以及与 Mem0 组合的每一项。
- [组合工作步骤](routes-plan.md)使用同一份输入，锁定三种划分下的决定。`routes` 用原工作记录和词项摘要重建每个流程。词项是否来自对应问题的原文还需要用本机输入重做 `route_trial` 确认。
- [表决对照](votes-plan.md)复用仓库已封存的读取、查询与答案，两次计算只重新计时。`votes` 在重算时采用封存耗时，先核对每一票与最后决定，再计入原本的读取成本。
- [关联取材](bridge-plan.md)在封存的 `bridge-inputs.json` 上核对所有 647 题的计划与生成次序。`--prepare` 另存一套新时间，在同一份内容上重跑使用归档时间。新增 1,670 次短答，63 次 P 与原同题阅读共用，208 次 L 与 P 同提示共用。复核原件执行 `Invoke-AglStudy bridge_run @("--inputs",$paths,"--verify-run",(Get-AglRun "$base/bridge"))`。本机用原始资料重建词序定位，公开版只重放位置、摘要、耗时和选择。
- [跨窗口交接](windows-plan.md)先在子进程写入三折已结案关系。退出后才在本折接手目录提供当前问题。每个读者只加载该组获准的本机文件，使用新的模型服务。发送前核对请求正文，禁用提示缓存。新运行只允许写入进程标记和计时变化，输入内容、实际检索命中、模型配置和提示摘要都要相符。`--verify-run` 校验本机同一次原件。`verify --group windows` 复算已发表的成绩。不能把本地重跑的计时替换到原比较里。
- 以上命令把新结果保留在本机。最后的 `verify` 重算仓库的封存对照。若要给一整套新归档计分，应在独立副本中同时绑定对应输入、模型记录及上游摘要。不能把已发布的时间、历史和新测量混用。

### 直接接入 SAG-Mem 的日期组件

本轮单独使用[固定版本](https://github.com/Zleap-AI/SAG-Mem-Benchmark/tree/d72551e648e90575b3ec21d7e77d24891145f9ff)的解析器。先在新建的本地目录取原脚本和许可证。首次需要联网。运行器在加载脚本前核对源码的 SHA-256，在生成前再核对 392 份提示的联合摘要。时间试验的输入目录沿用 `$dates`。每个新运行使用独立的输出目录。

```powershell
$revision = "d72551e648e90575b3ec21d7e77d24891145f9ff"
$url = "https://raw.githubusercontent.com/Zleap-AI/SAG-Mem-Benchmark/$revision"
$datesCode = "$base/sagmem"
$null = New-Item -ItemType Directory -Path $datesCode
Invoke-WebRequest -UseBasicParsing -Uri "$url/LICENSE" -OutFile "$datesCode/LICENSE"
$file = "$datesCode/relative_time.py"
Invoke-WebRequest -UseBasicParsing -Uri "$url/src/harness/relative_time.py" -OutFile $file
$expected = "278da5b2ac21a0de613c45bbfe1414df1685c6880be79322ce1b99790dcdda05"
if ((Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash -ne $expected) {
    throw "Unexpected SAG-Mem resolver"
}
$dated = @("--inputs",$dates,"--resolver",$file)
Invoke-AglStudy calendar_study ($dated + @("--weights",$model,"--out","$base/calendar"))
Invoke-AglStudy verify @("--group","datecontext")
```

原件核对命令为 `Invoke-AglStudy calendar_study ($dated + @("--verify-run",(Get-AglRun "$base/calendar")))`，只适用于生成已发布分数的同一次调用。它读取原输入与日期脚本、核对每个消息选项和模型回复、用第二种分词方式验算得分。无模型的复算只重放已归档的得分和判定。

## 实测环境与限制

- Windows 11 x64，AMD Ryzen 9 6900HX，16 个逻辑处理器。CPython 3.12.10，SQLite 3.49.1，Pydantic 2.14.4，HTTPX 0.29.0，FastAPI 0.168.3。
- 生成进程使用 CPU 六线程、单并发、4,096 上下文，不复用提示缓存，温度 0，种子 42。中文选择限制一个字母，英文短答最多 32 个 token。推理服务仅监听回环地址。当前脚本使用短期认证并检查无凭据请求会被拒绝。原始运行器日志不公开。
- 耗时取调用或传递过程的墙钟计时。计入相应请求，不含下载和模型装载。各程序串行调用生成模型，部分时间同机有测试或排序任务。配对结果报告实测值，无法推断生产时延或付费模型账单。
