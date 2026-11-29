# Rule packs {#rulepacks}

A rule pack is a YAML file that turns measurements into findings: each rule names a registered check, its
parameters, a phase, a severity and how it is verified. NeuroGrid ships five packs: `core`, `bids`,
`gbt47127` (the GB/T 47127 multi-modal data format), `gxdsl008` and `yyt2029` (the clause inventory of
YY/T 2029, [The rule pack yyt2029](#yyt2029); [Built-in rules](reference/rules.md)); a
test institute, a manufacturer or the author of a standard can write their own pack without changing code and
load it with `--rulepack <file>` or `[check] rulepacks`.

## Format {#format}

| Key | Meaning |
|---|---|
| `rulepack` | Name of the pack (lower case letters, digits, `_`). Two packs with the same name are an error. |
| `version` | Version of the pack; it appears in `results.json` and in the report next to the SHA-256 of the file. |
| `source` | What the rules are based on (for example a standard and its edition). |
| `source_status` | `final`, `inventory`, `secondary` (values second-hand) or `placeholder` (not based on a norm text). |
| `norm` | `true` if the pack maps a norm: only such packs with `inventory` or `final` get a coverage measure. Default `false`. |
| `rules` | List of rules (at least one). |

Each rule:

| Key | Meaning |
|---|---|
| `id` | Rule ID `PACK-PHASE-NNN`, phase ACQ, PROC, ANN, STO or ACC (e.g. `LABSOP-ACQ-001`). The `core` pack uses `CORE-Mxx-NN` on purpose: its clause is the metric. |
| `clause` | Clause or section of the source; `TBD` while it is not known. |
| `title_zh`, `title_en` | Own short titles; never quote a norm text. |
| `phase` | `acquisition`, `processing`, `annotation`, `storage` or `access`. |
| `check` | A check of the [check registry](reference/checks.md); unknown checks end with exit code 2. |
| `params` | Parameters the check declares, e.g. `{min_hz: 500}`; others are an error. |
| `severity` | `error`, `warning` or `info`. |
| `strict_severity` | Optional severity in strict mode (`--strict`). |
| `verification` | `automatic`, `semi_automatic` or `manual`. Manual rules use the check `evidence.document`. |

The schema of the format is published as [`rulepack.schema.json`](../schemas/rulepack.schema.json). The packs
are read with a safe YAML loader (no aliases, no duplicate keys, size limits) as UTF-8.

## From a norm to rules {#mapping}

The recommended mapping follows the language of Chinese standards: a clause with 应 or 不应 (shall, shall not)
becomes a rule with severity `error`, one with 宜 (should) a `warning`, one with 可 (may) an `info`. Every rule is
assigned to one of the five phases and classified as `automatic` (measurable from data or metadata),
`semi_automatic` (a configuration or a document can be checked) or `manual` (needs an evidence document).

Rule packs contain clause numbers and own short descriptions only, never the wording, tables or figures of a
norm.

## Manual rules and evidence {#evidence}

A manual rule is evaluated from `.neurogrid/evidence.yaml` (or `--evidence`). Without an entry its status is
"evidence open" and it counts with its severity. "Provided" means: evidence filed – the user's statement, not
assessed by NeuroGrid; NeuroGrid only checks that the named document exists, is not a link and matches its
recorded hash. A semi-automatic rule fails when the document is missing or has changed.

## The rule pack yyt2029 {#yyt2029}

Version 0.1 contains no content from YY/T 2029-2026; the rule pack yyt2029 of the later versions follows the clause inventory of the norm, with clause numbers and own short texts, never the wording of the norm.

The pack (version 0.2.0-draft, `source_status: inventory`) has a rule for every requirement of chapters 4 to 7
of the norm: 78 rules for 53 clauses with a shall-requirement. Its coverage measure, the share of these clauses
with an automatic or semi-automatic rule, is 98.1 %. [Built-in rules](reference/rules.md#pack-yyt2029) lists
every rule with its clause.

- **Documents (semi-automatic).** Most clauses ask the dataset's maker to record or describe something, and the
  norm checks them by reviewing the documents. For each such rule, file the document in `evidence.yaml` with the
  status `provided`; one document may serve several rules. NeuroGrid checks that it exists, is no link and
  matches a recorded hash, not what it says ([Manual rules and evidence](#evidence)).
- **Evidence (manual).** Where the norm asks for something done, for example data de-identified, screened and
  cleaned as described, or unauthorised access refused, the status in `evidence.yaml` is your statement.
- **Clauses that do not apply** (invasive or non-invasive electrodes, "where applicable"): the status
  `not_applicable` with a justification.
- **Automatic rules:** metadata format (BIDS or GB/T 47127), signal type, sampling rate and resolution of every
  EEG channel, sex and age of every subject, label values and label times, labels in every data file of an
  annotated dataset, labels outside the declared vocabulary, the role register and the access log of
  NeuroVault.
- **Test methods of chapter 8**, compared with the values you state as rule parameters in `neurogrid.toml`
  ([Configuration](configuration.md#rules)). A parameter left at −1 is not stated: the rule is then not checkable
  and the report shows the measured value.

| Rule | Method | Stated values |
|---|---|---|
| YYT2029-ACQ-014 | Line noise: the largest component at the line frequency and its harmonics, from the Welch spectrum of the whole recording | `max_uvpp` (µVpp), `max_uv2_per_hz` (µV²/Hz) |
| YYT2029-ACQ-015 | Noise floor: RMS after a band-pass near half the sampling rate, clear of the line harmonics | `max_uvrms` (µVrms) |
| YYT2029-ANN-009 | Time difference of the instant labels to their reference times | `max_s` |
| YYT2029-ANN-010 | Onset difference, end difference and deviation rate of the segment labels | `max_onset_s`, `max_offset_s`, `max_rate_percent` |
| YYT2029-PROC-008 | Alignment of two acquisition systems: mean and variance of the error series | `max_abs_mean_s`, `max_variance_s2` |

The reference times and the times of the second system come from columns of the events table that you name in
[`[annotation]`](configuration.md#annotation). The norm examines a sample of at least 10 % of the data files and
labels; NeuroGrid examines all of them, so the result never depends on chance.

```toml
[annotation]
reference_onset_column = "ref_onset"
reference_duration_column = "ref_duration"
alignment_onset_column = "second_onset"

[rules."YYT2029-ACQ-014".params]
max_uvpp = 5.0
```

Clause 7.9 asks the access log for the terminal: every new NeuroVault event records the label set in the
environment variable `NEUROGRID_TERMINAL` ([NeuroVault](vault.md#fields)). Readings that are open to question
are listed under [Feedback on clause interpretations](#feedback).

## Placeholder packs {#placeholder}

A pack with `source_status: placeholder` loads only with `--allow-draft-rulepacks`. Its findings appear in a
separate report section "not evaluated", with the clause marked as a placeholder, and never count for the exit
code, the traffic light or the coverage. No built-in pack is a placeholder; the mechanism is for own packs
whose source has not been read yet.

```bash
neurogrid check DATA --rulepack my_draft.yaml --allow-draft-rulepacks
```

Without `--allow-draft-rulepacks` the command ends with exit code 2 before any data are read, whether the pack
is named with `--rulepack`, by its file path or in `[check] rulepacks`; there is no switch in `neurogrid.toml`.
With it, the result sentence on the console names only the packs that were evaluated, and when only placeholder
packs are loaded, the console and the report say that no rule pack was evaluated (exit code 0).

## Example {#example}

The following pack is executed by NeuroGrid's tests exactly as printed here: on the synthetic fixture `edf_ok`
with `tests/fixtures/documented.toml` the check ends with exit code 0, and the three rule IDs appear in
`results.json`. The manual rule has no evidence, so its status is "evidence open"; as a warning it does not
change the exit code.

<!-- example: rulepack -->
```yaml
rulepack: lab_sop
version: "1.0.0"
source: "SOP EEG-07 of an example laboratory"
source_status: final
rules:
  - id: LABSOP-ACQ-001
    clause: "4.2"
    title_zh: 采样率不低于 250 Hz
    title_en: Sampling rate at least 250 Hz
    phase: acquisition
    check: signal.sampling_rate_min
    params: {min_hz: 250}
    severity: error
    verification: automatic
  - id: LABSOP-ACQ-002
    clause: "4.3"
    title_zh: 每个通道的平直段不超过 1%
    title_en: Flat segments at most 1 % per channel
    phase: acquisition
    check: quality.flatline
    params: {max_fraction: 0.01}
    severity: warning
    verification: automatic
  - id: LABSOP-ACC-001
    clause: "7.1"
    title_zh: 访问权限已记录
    title_en: Access rights documented
    phase: access
    check: evidence.document
    severity: warning
    verification: manual
```

```bash
neurogrid check tests/fixtures/synthetic/edf_ok --config tests/fixtures/documented.toml \
  --rulepack lab_sop.yaml --as-of 2026-10-11
```

## Feedback on clause interpretations {#feedback}

When a clause can be read in more than one way, NeuroGrid records the reading in the decision log and in the
rule's title or parameters. Questions and proposals for another reading go to the issue tracker of the public
repository; the list of interpretation questions below records each such clause.

!!! warning "Placeholder"
    The address of the public repository is `<REPO_URL>`; it is filled in when the repository is published.

<!-- BEGIN GENERATED interpretation questions -->
### Interpretation questions {#questions}

Clauses that can be read in more than one way, with the possible readings, the reading NeuroGrid implements and whom the question was put to (by role, never by name). The list is generated from `docs/_data/interpretation_questions.yaml`; it names no pack of its own, so every rule pack that maps a norm uses it.

#### IQ-001 {#IQ-001}

| | |
|---|---|
| ID | IQ-001 |
| Topic | Spelling of the modality folders |
| Rule pack | gbt47127 |
| Clause | 6.2 |
| Rules | [GBT47127-STO-007](reference/rules.md#GBT47127-STO-007) |
| Question | Clause 6.2 says the modality folders use English lower-case abbreviations, but its list writes EEG, fNIRS, MEG, fMRI, iEEG and uEphys, and the file name suffixes of 7.5.7.1 use the same mixed spelling. Which spelling is required? |
| Possible readings | (a) Only the spelling of the list (EEG, fNIRS …).; (b) Only lower case (eeg, fnirs …).; (c) Both: the spelling of the list or lower case. |
| Reading implemented | (c) The sentence and the list disagree; NeuroGrid accepts both and reports any other spelling. convert writes the spelling of the list, the same as the file name suffix. |
| Status | open |
| Asked (role, date) | – |
| Answer | – |
| Effect on the rules | no change |

#### IQ-002 {#IQ-002}

| | |
|---|---|
| ID | IQ-002 |
| Topic | Special characters in the data set name |
| Rule pack | gbt47127 |
| Clause | 7.2, Table 1 |
| Rules | [GBT47127-STO-002](reference/rules.md#GBT47127-STO-002) |
| Question | Table 1 asks the data set name to avoid special characters and spaces but does not define special characters. Which characters may a name contain? |
| Possible readings | (a) Letters, digits, '.', '_' and '-'.; (b) Letters and digits only.; (c) Any printable character except spaces. |
| Reading implemented | (a) The characters that are safe in file and folder names on every system; the rule is an info only. |
| Status | open |
| Asked (role, date) | – |
| Answer | – |
| Effect on the rules | no change |

#### IQ-003 {#IQ-003}

| | |
|---|---|
| ID | IQ-003 |
| Topic | <matches> of the event table |
| Rule pack | gbt47127 |
| Clause | 7.6 |
| Rules | [GBT47127-ANN-002](reference/rules.md#GBT47127-ANN-002), [GBT47127-STO-008](reference/rules.md#GBT47127-STO-008) |
| Question | Clause 7.6 names an event table <matches>_events.<extension>, where <matches> is the file name of the signal file. Does <matches> include the extension of the signal file? |
| Possible readings | (a) Without the extension (sub-01_task-rest_EEG_events.tsv).; (b) With the extension (sub-01_task-rest_EEG.edf_events.tsv). |
| Reading implemented | (a) The sidecar shares the name without its extension (7.5.7.2), and so do the channel and electrode tables; NeuroGrid reads both forms and reports the second as an info. |
| Status | open |
| Asked (role, date) | – |
| Answer | – |
| Effect on the rules | no change |

#### IQ-004 {#IQ-004}

| | |
|---|---|
| ID | IQ-004 |
| Topic | Structure of a key-value file in XML |
| Rule pack | gbt47127 |
| Clause | 7.1 |
| Rules | [GBT47127-STO-001](reference/rules.md#GBT47127-STO-001), [GBT47127-STO-010](reference/rules.md#GBT47127-STO-010), [GBT47127-ACQ-001](reference/rules.md#GBT47127-ACQ-001) |
| Question | Clause 7.1 allows key-value metadata in XML but gives no structure. How are fields, lists and types written in XML? |
| Possible readings | (a) One root element; each child element is a field named by its identifier; a repeated child is a list; numbers and Booleans are written as text.; (b) Fields as attributes of the root element. |
| Reading implemented | (a) The direct mapping of the JSON form; documents with a DOCTYPE or entity declaration are refused for safety. |
| Status | open |
| Asked (role, date) | – |
| Answer | – |
| Effect on the rules | no change |

#### IQ-005 {#IQ-005}

| | |
|---|---|
| ID | IQ-005 |
| Topic | Values of the optode type |
| Rule pack | gbt47127 |
| Clause | 7.5.2, Table 8 |
| Rules | [GBT47127-ACQ-003](reference/rules.md#GBT47127-ACQ-003) |
| Question | Table 8 says the optode type is a source or a detector. Which values does the column hold? |
| Possible readings | (a) The Chinese terms for source and detector or the English source and detector.; (b) Only the Chinese terms. |
| Reading implemented | (a) The identifiers of the format are English, the definitions Chinese; both forms are accepted, without regard to case. |
| Status | open |
| Asked (role, date) | – |
| Answer | – |
| Effect on the rules | no change |

#### IQ-006 {#IQ-006}

| | |
|---|---|
| ID | IQ-006 |
| Topic | Wording other than shall, should and may |
| Rule pack | yyt2029 |
| Clause | 5.2.5, 6.5.5 |
| Rules | [YYT2029-ACQ-012](reference/rules.md#YYT2029-ACQ-012), [YYT2029-ANN-013](reference/rules.md#YYT2029-ANN-013), [YYT2029-ANN-014](reference/rules.md#YYT2029-ANN-014) |
| Question | Two clauses use the words 'recommended' (5.2.5, 6.5.5) and 'needs to' (6.5.5), which are not among the verbal forms of GB/T 1.1. How binding are they? |
| Possible readings | (a) 'Recommended' as should (warning), 'needs to' as shall (error).; (b) Both as may (info).; (c) 'Needs to' as should (warning). |
| Reading implemented | (a) The verbal form closest in meaning; the severity of the rules shows the reading. |
| Status | open |
| Asked (role, date) | – |
| Answer | – |
| Effect on the rules | no change |

#### IQ-007 {#IQ-007}

| | |
|---|---|
| ID | IQ-007 |
| Topic | Permissions without a rule |
| Rule pack | yyt2029 |
| Clause | 4, 6.4, 6.5.3 |
| Rules | – |
| Question | Some sentences only permit something: a data file may hold several segments, label values may be numbers, letters, symbols or text, the granularity may be instant, segment or whole. Do they need a check of their own? |
| Possible readings | (a) No rule; the clause inventory lists them.; (b) An info rule each that always passes. |
| Reading implemented | (a) A permission states nothing that could be missed; a rule that always passes would only add noise. |
| Status | open |
| Asked (role, date) | – |
| Answer | – |
| Effect on the rules | no change |

#### IQ-008 {#IQ-008}

| | |
|---|---|
| ID | IQ-008 |
| Topic | Sample of at least 10 percent |
| Rule pack | yyt2029 |
| Clause | 8.1, 8.3.2 |
| Rules | [YYT2029-ACQ-014](reference/rules.md#YYT2029-ACQ-014), [YYT2029-ACQ-015](reference/rules.md#YYT2029-ACQ-015), [YYT2029-ANN-009](reference/rules.md#YYT2029-ANN-009), [YYT2029-ANN-010](reference/rules.md#YYT2029-ANN-010) |
| Question | The test methods examine a uniform random sample of at least 10 % of the data files and of the labels. May a tool examine all of them instead? |
| Possible readings | (a) All data files and labels; the result never depends on chance.; (b) A random sample with a recorded seed. |
| Reading implemented | (a) Examining all of them covers at least 10 % and keeps two runs identical. |
| Status | open |
| Asked (role, date) | – |
| Answer | – |
| Effect on the rules | no change |

#### IQ-009 {#IQ-009}

| | |
|---|---|
| ID | IQ-009 |
| Topic | Measuring the line noise |
| Rule pack | yyt2029 |
| Clause | 8.2.2 |
| Rules | [YYT2029-ACQ-014](reference/rules.md#YYT2029-ACQ-014) |
| Question | The method takes the peak amplitude or the power spectral density at the fundamental and its harmonics, but names no window, no band around each harmonic and no rule for combining the harmonics. Which ones apply? |
| Possible readings | (a) Welch spectrum of the whole recording (2-s periodic Hann windows), the largest bin within 1 Hz of each harmonic below half the sampling rate, the largest value over the harmonics.; (b) The fundamental only.; (c) The sum over the harmonics. |
| Reading implemented | (a) The spectrum of NeuroGrid's line noise metric; the largest component is the strictest comparison with the stated value. |
| Status | open |
| Asked (role, date) | – |
| Answer | – |
| Effect on the rules | no change |

#### IQ-010 {#IQ-010}

| | |
|---|---|
| ID | IQ-010 |
| Topic | Band of the noise floor |
| Rule pack | yyt2029 |
| Clause | 8.2.2 |
| Rules | [YYT2029-ACQ-015](reference/rules.md#YYT2029-ACQ-015) |
| Question | The noise floor is the RMS of the signal after a band-pass in an interval near half the sampling rate, which should avoid the line noise and the band of the signal source. Which interval and which filter? |
| Possible readings | (a) The widest interval between 0.75 and 0.95 of half the sampling rate that keeps 2 Hz from every line harmonic; a Butterworth band-pass of order 4 over the whole recording.; (b) A fixed interval set by the dataset's maker. |
| Reading implemented | (a) Near half the sampling rate the EEG holds little brain activity, and the interval avoids the line harmonics without a notch filter. |
| Status | open |
| Asked (role, date) | – |
| Answer | – |
| Effect on the rules | no change |

#### IQ-011 {#IQ-011}

| | |
|---|---|
| ID | IQ-011 |
| Topic | Labels unrelated to the topic |
| Rule pack | yyt2029 |
| Clause | 6.5.2 |
| Rules | [YYT2029-ANN-006](reference/rules.md#YYT2029-ANN-006) |
| Question | Labels unrelated to the topic of the dataset must not occur. How can a tool tell which labels are related? |
| Possible readings | (a) The declared vocabulary (configured, or the event descriptions of the dataset) defines the related labels; without one the rule is not checkable.; (b) Only an expert review can tell (manual rule). |
| Reading implemented | (a) The maker states the topic through the vocabulary; NeuroGrid compares exactly and does not guess. |
| Status | open |
| Asked (role, date) | – |
| Answer | – |
| Effect on the rules | no change |

#### IQ-012 {#IQ-012}

| | |
|---|---|
| ID | IQ-012 |
| Topic | Decision on re-referencing |
| Rule pack | yyt2029 |
| Clause | 6.8 |
| Rules | [YYT2029-PROC-012](reference/rules.md#YYT2029-PROC-012) |
| Question | The maker decides whether to re-reference according to the actual situation. What can be checked? |
| Possible readings | (a) A document that records the decision (semi-automatic).; (b) Evidence with a judgement (manual).; (c) Nothing; it is no requirement to check. |
| Reading implemented | (a) A decision is a fact that a record shows; whether it was right is for the maker. |
| Status | open |
| Asked (role, date) | – |
| Answer | – |
| Effect on the rules | no change |

#### IQ-013 {#IQ-013}

| | |
|---|---|
| ID | IQ-013 |
| Topic | Accessor and terminal in the access log |
| Rule pack | yyt2029 |
| Clause | 7.9 |
| Rules | [YYT2029-ACC-003](reference/rules.md#YYT2029-ACC-003), [YYT2029-ACC-004](reference/rules.md#YYT2029-ACC-004) |
| Question | The access records name the accessor and the access terminal. Does a role or initials suffice for the accessor, and may the terminal be a label set by the user instead of the computer's name? |
| Possible readings | (a) Role or initials, and a terminal label set by the user (NEUROGRID_TERMINAL).; (b) The computer's name, read by the tool.; (c) The terminal only in a document. |
| Reading implemented | (a) NeuroGrid never records personal names or host names (privacy); a label still tells the workstations apart. |
| Status | open |
| Asked (role, date) | – |
| Answer | – |
| Effect on the rules | no change |

#### IQ-014 {#IQ-014}

| | |
|---|---|
| ID | IQ-014 |
| Topic | Which statistic of the time difference |
| Rule pack | yyt2029 |
| Clause | 6.5.3, 8.3.2.1 |
| Rules | [YYT2029-ANN-009](reference/rules.md#YYT2029-ANN-009) |
| Question | The method reports the largest, the smallest and the mean time difference and then compares the granularity with its recorded accuracy. Which statistic is compared? |
| Possible readings | (a) The largest: every label lies within the stated accuracy.; (b) The mean. |
| Reading implemented | (a) The strictest reading; the report shows all three values. |
| Status | open |
| Asked (role, date) | – |
| Answer | – |
| Effect on the rules | no change |

#### IQ-015 {#IQ-015}

| | |
|---|---|
| ID | IQ-015 |
| Topic | Source of the reference times |
| Rule pack | yyt2029 |
| Clause | 8.3.2.1, 8.3.2.2 |
| Rules | [YYT2029-ANN-009](reference/rules.md#YYT2029-ANN-009), [YYT2029-ANN-010](reference/rules.md#YYT2029-ANN-010) |
| Question | The reference times come from the acquisition system where it records them, and for segment labels from features of the EEG or from an expert reading. Where does a tool read them? |
| Possible readings | (a) From columns of the events table that the maker fills in and names in the configuration.; (b) From the trigger channel of the recording. |
| Reading implemented | (a) It works for every source the clauses name; NeuroGrid does not derive reference times itself. |
| Status | open |
| Asked (role, date) | – |
| Answer | – |
| Effect on the rules | no change |

#### IQ-016 {#IQ-016}

| | |
|---|---|
| ID | IQ-016 |
| Topic | Error series of the alignment |
| Rule pack | yyt2029 |
| Clause | 6.6, 8.3.3 |
| Rules | [YYT2029-PROC-008](reference/rules.md#YYT2029-PROC-008) |
| Question | The alignment of two systems uses the differences of their common event markers; their mean and variance shall stay within the stated values. Is the mean compared as an absolute value, and which variance is meant? |
| Possible readings | (a) The absolute mean and the population variance of the series.; (b) The signed mean and the sample variance. |
| Reading implemented | (a) A delay in either direction counts the same; the population variance describes the series itself. |
| Status | open |
| Asked (role, date) | – |
| Answer | – |
| Effect on the rules | no change |

#### IQ-017 {#IQ-017}

| | |
|---|---|
| ID | IQ-017 |
| Topic | Data files as records of the acquisition |
| Rule pack | yyt2029 |
| Clause | 5.2.4, 5.2.7, 5.2.8 |
| Rules | [YYT2029-ACQ-009](reference/rules.md#YYT2029-ACQ-009), [YYT2029-ACQ-016](reference/rules.md#YYT2029-ACQ-016), [YYT2029-ACQ-017](reference/rules.md#YYT2029-ACQ-017) |
| Question | The acquisition clauses are checked by reviewing the documents of the maker. Do the data files and their sidecars count as such documents for the signal type, the sampling rate and the resolution? |
| Possible readings | (a) Yes: NeuroGrid reads them from the layout, the sidecars and the header.; (b) No: a separate document is needed. |
| Reading implemented | (a) The data files are provided by the maker and record these values in a fixed place. |
| Status | open |
| Asked (role, date) | – |
| Answer | – |
| Effect on the rules | no change |

#### IQ-018 {#IQ-018}

| | |
|---|---|
| ID | IQ-018 |
| Topic | A suitable metadata format |
| Rule pack | yyt2029 |
| Clause | 4 |
| Rules | [YYT2029-STO-002](reference/rules.md#YYT2029-STO-002) |
| Question | The maker should use a metadata format fit for chapters 5 to 7; the annex gives an example. Does BIDS or GB/T 47127 count as such a format? |
| Possible readings | (a) Yes, both; a raw folder without sidecars does not.; (b) Only the format of the annex. |
| Reading implemented | (a) The annex is informative; BIDS and GB/T 47127 describe the data, the channels and the events in fixed fields. |
| Status | open |
| Asked (role, date) | – |
| Answer | – |
| Effect on the rules | no change |
<!-- END GENERATED -->
