# 数据模型

NeuroGrid 的公开格式（results.json、规则包、neurogrid.toml）使用英文标识符。数据模型沿用产品规格（§10）中的
十个对象；本页列出每个原始字段名对应的英文字段名（决定 D-03）。标注为“从不输出”的字段只在进程内使用。

## Dataset（数据集）

| 规格字段 | 字段 |
|---|---|
| id | id |
| name | name |
| version | version |
| quelle | source |
| lizenz | license |
| regelpakete | rulepacks |
| manifest_hash | manifest_hash |

补充字段：`is_bids`。

## Subject（受试者）

| 规格字段 | 字段 |
|---|---|
| pseudo_id | pseudo_id |
| alter_gruppe | age_group |
| geschlecht | sex |
| diagnose_code | diagnosis_code（从不输出） |
| consent_ref | consent_ref |

原始年龄仅用于划分年龄组，从不写出。

## Recording（记录）

| 规格字段 | 字段 |
|---|---|
| id | id |
| subject | subject |
| session | session |
| task | task |
| format | format |
| pfad | path（相对路径，从不输出） |
| abtastrate_hz | sampling_rate_hz |
| dauer_s | duration_s |
| geraet | device |
| elektrodentyp | electrode_type（wet/dry） |
| referenz | reference |
| netzfrequenz_hz | line_frequency_hz |

补充字段：`run`、`streamable`、`discontinuous`、`metadata_sources`（各取值的来源）、`channels`。

## Channel（通道）

| 规格字段 | 字段 |
|---|---|
| name | name |
| typ | type |
| einheit | unit |
| position | position |
| impedanz_kohm | impedance_kohm |
| status | status（good/bad） |

补充字段：`recording_id`、`sampling_rate_hz`、`resolution`、`physical_range`。

## Annotation（标注）

| 规格字段 | 字段 |
|---|---|
| onset_s | onset_s |
| dauer_s | duration_s |
| code | code |
| label | label |
| annotator_id | annotator_id |
| quelle | source |

补充字段：`recording_id`。

## Split（数据划分）

| 规格字段 | 字段 |
|---|---|
| name | name（train/val/test） |
| recording_ids | recording_ids |

## ProcessingStep（处理步骤）

| 规格字段 | 字段 |
|---|---|
| schritt | step |
| werkzeug | tool |
| version | version |
| parameter | parameters |
| eingabe_hash | input_hash |
| ausgabe_hash | output_hash |

## Finding（检查结果）

| 规格字段 | 字段 |
|---|---|
| regel_id | rule_id |
| klausel | clause |
| schweregrad | severity |
| status | status |
| messwert | measured_value |
| schwelle | threshold |
| objekt | object |
| belege | details |

补充字段：`key`、`rulepack`、`rulepack_version`、`source_status`、`phase`、`subkey`、`file`、`channel`、
`params`（生效阈值及其来源）、`time_ranges`、`time_ranges_total`、`time_ranges_duration_s`、`message_key`、
`reason`。

## ConsentScope 与 AccessEvent

这两个对象属于 NeuroVault，在 0.2 版中加入（[NeuroVault](vault.md)）。

### ConsentScope {#consent-scope}

vault 中 `consents.yaml` 的一条知情同意记录（[输出文件](reference/outputs.md#consents)）。

| 规格字段 | 字段 |
|---|---|
| subject | subject |
| version | version |
| datum | date |
| erlaubte_nutzungen | permitted_uses |
| widerruf | withdrawn |
| ethikvotum_ref | ethics_approval_ref |

`permitted_uses` 的取值：training → `training`，validierung → `validation`，veroeffentlichung → `publication`，
weitergabe → `sharing`，kommerziell → `commercial`。

### AccessEvent {#access-event}

访问日志 `access.jsonl` 中的一行；JSON schema 为 [`access_event.schema.json`](../schemas/access_event.schema.json)。

| 规格字段 | 字段 |
|---|---|
| zeit | time（UTC） |
| rolle | role |
| aktion | action |
| objekte | objects |
| zweck | purpose |
| genehmigung_ref | approval_ref |
| vorheriger_hash | previous_hash |
| hash | hash |

补充字段：`format_version`、`seq`（在哈希链中的位置）、`tool_version`，以及自格式版本 2 起的 `terminal`
（`NEUROGRID_TERMINAL` 中的标识）。事件中不含用户名、计算机名、进程 ID 和绝对路径（[字段和对象命名空间](vault.md#fields)）。

## Role 与 RetentionItem

这两个对象属于 NeuroVault，在 0.2 版中加入（[NeuroVault](vault.md)）。规格要求提供附有伦理审批编号的角色登记册，
以及至少三年的保存期限；字段由 NeuroGrid 规定。

### Role {#role}

角色登记册 `roles.yaml` 中的一个条目（[NeuroVault](vault.md#roles)）；JSON schema 为
[`roles.schema.json`](../schemas/roles.schema.json)。字段：`role`、`description`、`actions`（访问事件的操作）、
`objects`（路径和模式，与事件的对象相同）、`ethics_approval_ref`（伦理审批编号）。

### RetentionItem {#retention-item}

`retention.yaml` 中的一个条目（[NeuroVault](vault.md#retention)）；JSON schema 为
[`retention.schema.json`](../schemas/retention.schema.json)。字段：`object`、`created`、`min_until`、`review_at`。
## Risk（风险） {#risk}

对产品规格书中各对象的补充：vault 中风险登记册 `risks.yaml` 的一项风险（[NeuroVault](vault.md#risks)）；JSON
schema 为 [`risks.schema.json`](../schemas/risks.schema.json)。其字段由 NeuroGrid 自行定义：`id`、`date`、
`description`（从不输出）、`affected_uses`（取值同 `permitted_uses`）和 `min_consent_version`。CORE-M14-02 将知情同意
版本与之比较。

## Results（结果）

`results.json` 包含上述对象以及本次运行的上下文：规则包和规则、生效配置、各记录及其指标和抽样、检查结果
及按次数统计的通过项、提示、证明材料记录、例外、重复组、汇总的 AI 结构（`ai`）和清单比对结果。字段列于
[输出文件](reference/outputs.md#results-json)；JSON schema 为 [`results.schema.json`](../schemas/results.schema.json)。

## DiffResult（版本比较） {#diff-result}

`neurogrid diff` 对两次运行的比较（[命令](commands.md#diff)）；不属于产品规格书中的对象。它列出两次运行、只在其中一次
运行中加载的规则、各类别的数量以及新增、已消除、已移除或已变化的检查结果；针对知情同意记录的规则只按规则和类别
计数。字段列于[输出文件](reference/outputs.md#diff-json)；JSON schema 为 [`diff.schema.json`](../schemas/diff.schema.json)。
