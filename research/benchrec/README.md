# BenchRec 补查上限实验

按[研究方案](../first-check.md)第 4、5 节执行。2026-12-20，基准提交 `42665a0`。本目录只有离线研究程序。程序不导入产品包，不执行配对、记账、训练或外部模型调用。

[结论和数字](results.md) · [聚合结果](result.json) · [读取及只读回放](replay.py) · [预算和上限](bounds.py)

## 计算前确定的口径

数据来自 Operartis 发布的 [BenchRec 第 3 版](https://www.kaggle.com/datasets/benchmarkteam/benchrec-real-world-cash-reconciliation-dataset)，[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。仅在本地以训练 CSV 计算聚合统计。使用发布者的归属键集合，不重新分发原表。只读此文件，禁用测试输入、解答和第三方提交。文件 SHA-256 为 `a7d66dc4a2fcf65abc1047d9f60905dfd248bad9db4c34920c3a9c86e6fadefb`。方案原文件 SHA-256 为 `8068bb817c299e647e7bf9129362015a08ef614a616068be8b271630b5a76850`。

1. 接入检查显示 A 正额对应 CR、负额对应 DR，B 恰好相反。使用同一带符号金额精确相等，不取绝对值。只按日期模拟可见性，A 导入日不晚于 B 导入日，两者生效日相差最多七天，含两端。绝不借用历史配对来剔除已结清记录。
2. A 归属键只在本次候选内判等。参考字段只做首尾去空白和大小写统一，保留内部空格与标点。基础建议按每键最近日期，补查按每键最大三字符集合 Jaccard 分数，唯一正最高者胜，无胜者保留基础建议。两份建议固定后才比较标签。历史配对组只交叉核对导出一致性。
3. 一笔 B 一次机会，提议单个键。命中指这个键属于非空认可集合。错荐指有可判标签却给错键。未给建议记放弃。空标签给出建议另记未核实，既不算正确也不悄悄计入放弃。另报只认可完整集合的结果。多笔 B 可指向同一键，不能把建议当作全局可行的匹配。
4. 仅多键且 B 参考字段够长的记录有补查机会。B 的可用标志在来源计算，单列其读取代价。每次补查计 B 和所有候选 A 的原参考字段 UTF-8 字节数，另报 A 行数。按次计、无缓存。原表只需顺序读入一次，模拟字节并非实测网络流量。
5. 每天单独取可选数的一半向下取整，不能跨日调剂。同预算对照包括不查、只查最近日期并列、按日期差档从小到大查。两种排序都在同档优先选择至少三个键的类别。其余同档以相同概率分配。全查仅作预算外参照。
6. 逐单上限只挑能修复的单，超预算均分。条件上限按每日各格净增益率从高到低挑正收益格，收益率相同的记录均分。预期计数用精确分数计算。上限暂不强制错荐约束。只有上限高到值得继续，才需证明真实策略也能做到。两道上限都偷看了本日答案。
7. 对照按命中最多、错荐最少、参考字节最少、补查最少选择。继续研究须相对同预算最强对照每千笔全部 B 至少多命中 10 笔、有标签漏项至少减少 25%，且错荐不增加。若未知标签有可能改变结论，保留未决。禁止根据结果调整候选、补查、分组或门槛。

## 复现

从项目根目录运行。程序只用 Python 标准库。训练 CSV 放在 Git 已忽略的 `data/benchrec-v3/`。如果本地还没有，可单独获取版本 3 的这一份文件。以下 PowerShell 命令不会覆盖同名文件。

```powershell
$file = 'data/benchrec-v3/BenchRec_cash_v1.0_train.csv'
if (-not (Test-Path -LiteralPath 'data/benchrec-v3')) {
    New-Item -ItemType Directory -Path 'data/benchrec-v3'
}
if (-not (Test-Path -LiteralPath $file)) {
    curl.exe --fail --silent --show-error --location --proto '=https' --proto-redir '=https' --max-filesize 80000000 --no-clobber --output $file 'https://www.kaggle.com/api/v1/datasets/download/benchmarkteam/benchrec-real-world-cash-reconciliation-dataset/BenchRec_cash_v1.0_train.csv?datasetVersionNumber=3'
}
Get-FileHash -Algorithm SHA256 -LiteralPath $file
python -B -m research.benchrec.run
```

入口先校验文件摘要，失败就停止。输出为标准输出上的 JSON。以分数计算，最后展示时小数保留至多八位。与[保存的结果](result.json)比较 JSON 内容，忽略不同操作系统的换行差异。文件内 `audit` 的计数缺项表示零，`cells` 中的 `keys3` 和 `gap2` 分别代表三个以上含三个、两天以上含两天。`today1` 表示生效日距离为零。

## 验证记录

本机使用 Python 3.12.10。以下命令限定在这次新建的目录，不收集产品测试或其他研究数据。覆盖率工具来自现有开发环境，设置 `COVERAGE_FILE` 指向忽略目录中的新文件。普通测试也可用 `python -B -m pytest -p no:cacheprovider -q research/benchrec` 单独运行。

```powershell
python -m compileall -q research/benchrec
pyright research/benchrec
ruff check research/benchrec
ruff format --check research/benchrec
python -B -m coverage run --branch --source=research/benchrec --omit='*/test_*.py' -m pytest -p no:cacheprovider -q research/benchrec
python -B -m coverage report -m --fail-under=80
```

以上命令退出码均为 0。18 项测试通过，包含对 729 种六笔样本得失组合穷举所有符合预算的组内选择数量。含分支覆盖率为 94%。Pyright 无错误或警告。单元测试使用虚构记录，真实入口另做两次整表运行。

首跑后用独立的临时只读计算复核，不调用本目录函数。SQLite 内存表按整数分和日期范围关联双方，先生成两份建议，再通过历史配对组重建归属集合。每个条件组的平均净增益展开成等价的单次额度，按日取最高的正值。复算得到 469,418 个候选行对、1,696 笔逐单上限增量、约 1,458.42336 笔条件上限增量。六组中核对的 44 项汇总与首跑一致。此复算检验实现一致性，不能增加独立业务证据。

随后将复算得到的候选内命中、放弃、错荐三项诊断加到 `audit`，复跑后其余字段与首跑完全一致。未动候选范围、分数、预算、分组和裁决门槛。输入有结构冲突时程序报错停止。本次没有冲突或缺日期的记录。
