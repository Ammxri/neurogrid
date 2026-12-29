# 局限 {#limitations}

!!! note "固定声明"
    使用 NeuroGrid 进行的预检。不构成国家药品监督管理局（NMPA）法规意义上的符合性评价。

## 结果的含义 {#meaning}

NeuroGrid 是一个预检工具。结果只说明数据集是否通过已加载规则包的各项检查，不说明其他内容；符合性评价由检验机构和
国家药品监督管理局（NMPA）进行。NeuroGrid 只评价数据集，从不评价任何个人；它不是医疗器械，也不提供法律意见。

## 规则包与阈值 {#thresholds}

- **gxdsl008** 的五个初始值为转引：无法获取 T/GXDSL 008-2025 的标准原文，所有条款均为“未知”，也不计算覆盖率。
  其所有规则都是警告。
- **已校准的阈值**（M06、M07、M09）是五个公开 OpenNeuro 数据集（22 条记录、1050 个通道）上的第 95 百分位数。它们
  可能不适用于其他设备、导联或人群；请加以核查，并附理由覆盖。
- 0.1 版不包含 YY/T 2029-2026 的任何内容；之后版本中的规则包 yyt2029 依据该标准的条款清单编制，仅含条款号和自拟的简短说明，从不引用标准原文。
- yyt2029 的半自动规则只检查所提交的文件存在、不是链接且与记录的哈希值一致，从不评判其内容。该规则包按
  标准的方法在记录上测量系统噪声，而不是在短接的输入端测量；标注和对齐测试方法所需的参考时间和第二系统时间取自您
  填写的事件表列（[规则包](rulepacks.md#yyt2029)）。

## 方法 {#methods}

- M06 和 M09 基于抽样片段运行（默认 10 × 60 秒）；抽样之外的局部干扰不会被它们发现。M07 和 M08 始终使用整条记录。
  `[sampling] mode = "full"` 使用整条记录。
- M09：对干净数据，autoreject 常常拒绝 0%，ICLabel 比例则取决于成分数量；两者都难以在不同设备之间比较。
- M12 只能发现完全相同的重复，不能发现部分重复。
- 数据嵌入 `.set` 文件中的 EEGLAB 数据集无法分块读取；其内存占用约等于文件大小。
- 博睿康（Neuracle）会话若分为多个部分（`data.bdf`、`data.1.bdf` 等），则共用一个标记文件，而文件头给出的各部分开始时间只精确到
  秒。因此 NeuroGrid 不把标记归属于任何部分，而是报告该文件。
- BIDS 验证器 3.0.2 按其自带的 schema（BIDS 1.11.1）验证，而当前规范为 BIDS 1.11.2。高于 8.4.0 的 HED schema 无法离线
  获得，会作为单独的检查结果列出。
- `[convert] pattern` 中相邻且相互重叠的重复不会被检出，可能使运行非常缓慢（Ctrl+C 可结束运行）。

## 知情同意记录 {#consent}

- NeuroGrid 记录用户关于知情同意的说明（版本、日期、用途、撤回、伦理审批编号），并据此检查数据划分的用途；它不判断
  知情同意在法律上是否有效。
- `results.json` 中的知情同意检查结果列出假名化受试者及原因（例如撤回）；请像对待其所描述的数据一样对待 `results.json`。
  报告只以汇总形式显示这些结果。
- `vault consent add` 以规范格式重写 `consents.yaml`；手工添加的注释会丢失。
- 既无数据划分也无 `[consent] dataset_uses` 时，M14 不适用，使用 `--strict` 时也是如此。
- CORE-M14-02 将知情同意版本与风险登记册比较；是否需要重新取得知情同意由伦理委员会决定。风险自其日期起才被判断；没有
  有效知情同意的受试者由 CORE-M14-01 处理。

## 平台 {#platforms}

Windows 11 已在本地验证。离线安装包已在 CI 中于 Windows Server（Windows PowerShell 5.1 和 PowerShell 7）、Debian 12、
Ubuntu 22.04 和 Ubuntu 24.04 上验证，测试套件已在 CI 中用 Python 3.11–3.13 于 Windows Server 和 Ubuntu 24.04 上验证；
CI 不在 Debian 12 和 Ubuntu 22.04 上运行测试套件。Windows 10、Windows 11 上的 PowerShell 7 以及 24.04 之后的 Ubuntu
版本未验证；其他 Linux 发行版和 ARM64 不受支持（[安装](installation.md#platforms)）。

## NeuroVault {#neurovault}

NeuroVault 目前部分可用：vault 文件夹、知情同意记录、带 `vault init`、`vault log` 和 `vault verify` 的哈希链访问
日志、角色登记册、保存期限、风险登记册、个人信息保护影响评估和检查包（[NeuroVault](vault.md)）。访问日志中取决于
自格式版本 2 起，每个新的访问事件都记录 `NEUROGRID_TERMINAL` 中设置的终端；NeuroGrid 从不读取主机名。

- 哈希链可以发现哈希链内条目的修改、插入、删除和重新排序。末尾截断和整体重写只能通过 `vault verify --expect-head`
  对照在别处记录的链头哈希值发现。
- 只记录通过 NeuroGrid 进行的访问。以退出码 2 结束的运行不作记录；`scan`、`manifest` 和 `verify` 只在默认位置
  `.neurogrid/vault` 的 vault 中记录其访问；`report` 只有在指定 `--config` 时才记录。事件时间取自本地时钟，未经核实。
- vault 锁只能使 NeuroGrid 进程彼此错开，不能约束其他程序；角色只作参考，不强制执行。访问权限由操作系统管理。
- CORE-NV04-01 只评判早于基准日期前一天 00:00 UTC 的事件：最后一天的访问会进入之后的结果。基准日期比当前日期晚
  一天以上时，一次运行自身的事件可能进入下一次运行的结果。
- 个人信息保护影响评估模板是占位文本，不构成法律意见；在首次实际使用前，由在中华人民共和国获准执业的法律顾问审核。
  `pia` 和 `access_log` 需要保存期限条目，这是 NeuroGrid 对 PIPL 的理解。NeuroGrid 不删除任何内容，也不为 EEG 数据
  设定保存期限。
- 检查包包含 NeuroGrid 在其锁下读取的、到导出事件为止的访问日志；`index.json` 中的哈希链状态按 `vault verify`
  读取日志的方式校验。在原始数据文件夹中，归档的清单以假名化 ID 命名数据文件，因此其 `manifest_hash` 与副本不再一致。
  在同一台计算机上，相同的文件和时钟得到相同的归档，在其他平台上则不一定（压缩）。

## CI 集成 {#ci}

- GitHub Action 和 GitLab 模板只用于自托管运行器。Action 依据 GitHub 的 `runner.environment` 区分自托管运行器和
  GitHub 托管的运行器；模板只依靠运行器标签（[CI 集成](ci.md#self-hosted)）。
- 仓库中的工作流 `ci-integration.yml` 用合成数据在 GitHub 托管的运行器上运行 Action；在自托管运行器上的运行尚未验证。
- GitLab 模板尚未在 GitLab 上运行过：未验证，GitLab 是否展开 `tags` 中的变量也未验证。

## 不属于 0.1 版的内容 {#not-in-v01}

- `diff`（比较两次结果）、NeuroVault（知情同意、角色、访问日志、M14）和证明材料汇编不属于 0.1 版，均由 0.2 版
  加入：知情同意记录、M14、角色、访问日志、登记册、检查包、`diff` 和证明材料汇编（[上文](#neurovault)）。
- GB/T 47127：规则包 `gbt47127` 检查该格式全部六种模态的元数据；仅对采用 NeuroGrid 可读格式的 EEG 和 iEEG 文件，将附属元数据文件
  与信号进行比较；`convert --to gbt47127` 只写出 EEG 记录。标准中尚有疑问之处的解读列在规则包页面上。
- 本文档随离线安装包和构建制品发布；其网站将在正式发布时决定。
