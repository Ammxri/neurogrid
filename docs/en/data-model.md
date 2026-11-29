# Data model

NeuroGrid's public formats (results.json, rule packs, neurogrid.toml) use English identifiers. The data model
follows the ten objects of the product specification (§10); this page maps each original field name to its
English name (decision D-03). Fields marked *never in output* stay inside the process.

## Dataset

| Specification field | Field |
|---|---|
| id | id |
| name | name |
| version | version |
| quelle | source |
| lizenz | license |
| regelpakete | rulepacks |
| manifest_hash | manifest_hash |

Supplement: `is_bids`.

## Subject

| Specification field | Field |
|---|---|
| pseudo_id | pseudo_id |
| alter_gruppe | age_group |
| geschlecht | sex |
| diagnose_code | diagnosis_code (never in output) |
| consent_ref | consent_ref |

The raw age is used only to form age groups and is never written.

## Recording

| Specification field | Field |
|---|---|
| id | id |
| subject | subject |
| session | session |
| task | task |
| format | format |
| pfad | path (relative, never in output) |
| abtastrate_hz | sampling_rate_hz |
| dauer_s | duration_s |
| geraet | device |
| elektrodentyp | electrode_type (wet/dry) |
| referenz | reference |
| netzfrequenz_hz | line_frequency_hz |

Supplements: `run`, `streamable`, `discontinuous`, `metadata_sources` (where each value came from), `channels`.

## Channel

| Specification field | Field |
|---|---|
| name | name |
| typ | type |
| einheit | unit |
| position | position |
| impedanz_kohm | impedance_kohm |
| status | status (good/bad) |

Supplements: `recording_id`, `sampling_rate_hz`, `resolution`, `physical_range`.

## Annotation

| Specification field | Field |
|---|---|
| onset_s | onset_s |
| dauer_s | duration_s |
| code | code |
| label | label |
| annotator_id | annotator_id |
| quelle | source |

Supplement: `recording_id`.

## Split

| Specification field | Field |
|---|---|
| name | name (train/val/test) |
| recording_ids | recording_ids |

## ProcessingStep

| Specification field | Field |
|---|---|
| schritt | step |
| werkzeug | tool |
| version | version |
| parameter | parameters |
| eingabe_hash | input_hash |
| ausgabe_hash | output_hash |

## Finding

| Specification field | Field |
|---|---|
| regel_id | rule_id |
| klausel | clause |
| schweregrad | severity |
| status | status |
| messwert | measured_value |
| schwelle | threshold |
| objekt | object |
| belege | details |

Supplements: `key`, `rulepack`, `rulepack_version`, `source_status`, `phase`, `subkey`, `file`, `channel`,
`params` (effective thresholds with their origin), `time_ranges`, `time_ranges_total`, `time_ranges_duration_s`,
`message_key`, `reason`.

## ConsentScope and AccessEvent

Both objects belong to NeuroVault and are added in version 0.2 ([NeuroVault](vault.md)).

### ConsentScope {#consent-scope}

One consent record of `consents.yaml` in the vault ([Output files](reference/outputs.md#consents)).

| Specification field | Field |
|---|---|
| subject | subject |
| version | version |
| datum | date |
| erlaubte_nutzungen | permitted_uses |
| widerruf | withdrawn |
| ethikvotum_ref | ethics_approval_ref |

Values of `permitted_uses`: training → `training`, validierung → `validation`, veroeffentlichung →
`publication`, weitergabe → `sharing`, kommerziell → `commercial`.

### AccessEvent {#access-event}

One line of the access log `access.jsonl`; the JSON schema is
[`access_event.schema.json`](../schemas/access_event.schema.json).

| Specification field | Field |
|---|---|
| zeit | time (UTC) |
| rolle | role |
| aktion | action |
| objekte | objects |
| zweck | purpose |
| genehmigung_ref | approval_ref |
| vorheriger_hash | previous_hash |
| hash | hash |

Supplements: `format_version`, `seq` (the position in the chain), `tool_version` and, since format version 2,
`terminal` (the label of `NEUROGRID_TERMINAL`). An event holds no user name, computer name, process ID or
absolute path ([fields and object namespaces](vault.md#fields)).

## Role and RetentionItem

Both objects belong to NeuroVault and are added in version 0.2 ([NeuroVault](vault.md)). The specification asks
for a role register with a reference to the ethics approval and for retention periods of at least three years;
the fields are NeuroGrid's.

### Role {#role}

One entry of the role register `roles.yaml` ([NeuroVault](vault.md#roles)); the JSON schema is
[`roles.schema.json`](../schemas/roles.schema.json). Fields: `role`, `description`, `actions` (the actions of the
access events), `objects` (paths and patterns, as the objects of the events), `ethics_approval_ref` (the
reference to the ethics approval).

### RetentionItem {#retention-item}

One entry of `retention.yaml` ([NeuroVault](vault.md#retention)); the JSON schema is
[`retention.schema.json`](../schemas/retention.schema.json). Fields: `object`, `created`, `min_until`,
`review_at`.
## Risk {#risk}

A supplement to the objects of the product specification: one risk of the risk register `risks.yaml` in
the vault ([NeuroVault](vault.md#risks)); JSON schema [`risks.schema.json`](../schemas/risks.schema.json).
The fields are NeuroGrid's own: `id`, `date`, `description` (never in output), `affected_uses` (the values
of `permitted_uses`) and `min_consent_version`. CORE-M14-02 compares the consent versions with it.

## Results

`results.json` carries the objects above together with the run's context: the rule packs and rules, the
effective configuration, the recordings with their metrics and sample, the findings and the counted passed
checks, notices, the evidence records, the exceptions, the duplicate groups, the aggregated AI structure
(`ai`) and the manifest comparison. The fields are listed on [Output files](reference/outputs.md#results-json);
the JSON schema is [`results.schema.json`](../schemas/results.schema.json).

## DiffResult {#diff-result}

The comparison of two runs by `neurogrid diff` ([Commands](commands.md#diff)); not an object of the
specification. It names both runs, the rules loaded in only one of them, the counts per category and the
findings that are new, fixed, removed or changed; findings of rules on the consent records only as counts per
rule and category. The fields are listed on [Output files](reference/outputs.md#diff-json); the JSON schema is
[`diff.schema.json`](../schemas/diff.schema.json).
