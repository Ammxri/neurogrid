# Configuration {#configuration}

A dataset is described by `neurogrid.toml`. Its default location is `.neurogrid/neurogrid.toml` inside the
dataset; `--config` names another file. The file is read as UTF-8 (with or without byte order mark) and
validated strictly: an unknown key, a wrong type or an invalid value ends the run with exit code 2 and names the
field.

**Project root.** Paths inside the file are relative to the project root: for a file in a `.neurogrid` folder
the folder above it, for another file inside the dataset the dataset root, otherwise the folder of the file.
`report --config` is given no dataset: it takes as the dataset the nearest folder at or above the file that
holds `.neurogrid`, a `dataset_description.json` or the vault at `[vault] path`, so it finds the vault that
`check` uses with the same file.
Paths must be plain relative paths (no `..`, no drive, network or device path). Links are never followed.

**Precedence.** Metadata: `neurogrid.toml` > BIDS sidecars > file header > not documented (a finding, no stop).
Thresholds: `neurogrid.toml` (`[rules."ID".params]`) > rule pack > default of the check. Every finding names the
effective threshold and where it came from.

## [dataset] {#dataset}

`id`, `name`, `version`, `source`, `license`: the dataset fields of the report and of `results.json`. `name` and
`license` set here take precedence over `Name` and `License` of `dataset_description.json`; that file fills one
of them only when it is not set here. `id`, `version` and `source` come only from this section. Without `id` the
dataset is shown as "unnamed"; the folder name is never used, it could be identifying.

## [check] {#check}

| Key | Meaning |
|---|---|
| `rulepacks` | Rule packs to load (names or relative paths); replaces the default `core`, so list `core` as well. `--rulepack` adds more. An empty list is invalid. A placeholder pack listed here loads only with `--allow-draft-rulepacks`, otherwise the run ends with exit code 2 ([Placeholder packs](rulepacks.md#placeholder)). |
| `strict` | Strict mode like `--strict` (default `false`). |
| `seed` | Seed of the sampled metrics (default 20261011, 0 to 2^63−1). |
| `as_of` | Reference date `YYYY-MM-DD` (default: today); `--as-of` wins. |

## [sampling] {#sampling}

M06 and M09 run on a sample: `mode = "sample"` takes `segments` (default 10) segments of `segment_s` (default
60) seconds in the middle of equal parts; recordings up to 10 minutes are used whole. `mode = "full"` uses the
whole recording ([Metrics](metrics.md#M06)).

## [quality] {#quality}

| Key | Default | Meaning |
|---|---|---|
| `flat_tolerance_uv` | 0.1 | Peak-to-peak below this value (µV) counts as flat in floating-point formats (M08). |
| `plateau_samples` | 10 | Equal samples at the extreme that count as clipping where the range is unknown (M08). |
| `min_seconds` | 60 | Data needed for M06/M09. |
| `min_channels` | 16 | EEG channels needed for M06/M09. |

## [rules."ID".params] {#rules}

Overrides the parameters of one rule, addressed by its ID, for example `[rules."CORE-M07-01".params]` with
`max_ratio = 0.35`. Only the parameters the check declares are accepted ([Check registry](reference/checks.md)).

## [[exceptions]] {#exceptions}

A justified exception removes matching findings from the exit code and the traffic light; they stay visible in
the report appendix.

| Key | Meaning |
|---|---|
| `rule` | Rule ID (required). |
| `object` | Pattern over the object: relative POSIX path or pseudonymous ID; `**` any number of segments, `*` one segment, case-sensitive. |
| `subkey` | Sub-key, for example a field name, a channel or a validator code. |
| `reason` | Justification (required, not empty; missing → exit code 2). |
| `approved_by` | A role or initials, never a full name. |
| `valid_until` | Last day of validity; after `as_of` the exception no longer applies and a warning says so. |

## [metadata] {#metadata}

| Key | Meaning |
|---|---|
| `defaults.electrode_type` | `wet` or `dry`; only here. Without it the impedance threshold is not checkable; for `dry` it is not applicable. |
| `defaults.line_frequency_hz` | Line frequency of the recordings (M07 otherwise uses 50 Hz). |
| `defaults.device` | Device name. |
| `defaults.reference` | EEG reference (EEG-BIDS `EEGReference`). |
| `defaults.software_filters` | Software filters (EEG-BIDS `SoftwareFilters`, `n/a` is valid). |
| `mixed_sampling_rates_reason` | Justification for recordings with different sampling rates (M03). |
| `channel_map` | Channel label → standard position name for labels that differ from 10-20/10-10/10-05 (M04). |

## [convert] {#convert}

Mapping of raw files to subject, session, task and run for `convert` (and subjects for `scan`):

- `pattern`: a regular expression with the named groups `subject` and `task` (required) and `session`, `run`
  (optional), matched against the relative path or the file name. Labels must be letters and digits, `run` a
  number. Expressions with back-references or nested repetitions are refused (exit code 2).
- `[[convert.files]]` with `path`, `subject`, `session`, `task`, `run`: a table, which wins over the pattern.

## [annotation] {#annotation}

| Key | Meaning |
|---|---|
| `mode` | `events` (default) or `continuous` (sleep stages and other gap-free scoring). |
| `epoch_s` | Grid of κ; default 30 s continuous, 1 s events. |
| `vocabulary` | Allowed codes (exact match); without it the `Levels` of `events.json` apply. |
| `annotators` | Patterns (`*`, `?`) over annotator IDs that take part. |
| `files` | `[[annotation.files]]` with `path`, `recording` and optional `annotator`: annotation-only files (for example hypnograms) and the recording they belong to. Not needed for the `evt.bdf` of a Neuracle session with one `data.bdf` in the same folder. |
| `reference_onset_column` | Column of the events table with the reference time of each label, in seconds (yyt2029: time difference and deviation of the labels, [Rule packs](rulepacks.md#yyt2029)). |
| `reference_duration_column` | Column with the reference duration of each segment label, in seconds. |
| `alignment_onset_column` | Column with the time of the same event in the second acquisition system, in seconds; compared with `onset`. |

## [ai] {#ai}

| Key | Meaning |
|---|---|
| `labels` | Source of the class labels of M11: `events:<column>`, `participants:<column>` or `annotations`. Without it CORE-M11-01 is not applicable. |
| `splits` | Split file (columns `recording`, `split` with train, val, test); default `.neurogrid/splits.tsv`, else a column `split` in `participants.tsv`. |

## [consent] and [vault] {#consent-vault}

`[consent]` says which uses of the consent M14 checks ([Metrics](metrics.md#M14)):

| Key | Meaning |
|---|---|
| `split_use` | Use per split: `train`, `val`, `test`, each mapped to one use or a list of uses (`training`, `validation`, `publication`, `sharing`, `commercial`). Defaults: train → training, val → validation, test → validation; a key replaces only the default of its own split. |
| `dataset_uses` | Uses every signal recording of the dataset needs, in a split or not, for example `["sharing"]`. |

An unknown split, an unknown use, an empty list or a use named twice ends the run with exit code 2. A section with
`split_use` or `dataset_uses` set counts as configured: M14 without consent data, or a recording without a known
subject, is then an error, as with `--strict`. `effective_settings` in `results.json` shows the uses as lists in
the order above.

`[vault]` keys: `path` (the vault folder, relative to the project root; default `.neurogrid/vault`; it also keeps
the vault's access log out of the manifest), `role`, `purpose`, `approval_ref`.

| `[vault]` key | Meaning |
|---|---|
| `path` | The vault folder, relative to the project root (default `.neurogrid/vault`); a plain relative path without `..`. |
| `role` | Role of the access events of `check`, `convert` and `report --config`, and the default of `vault log`: a role name or initials matching `^[A-Za-z][A-Za-z0-9_.-]{0,79}$` (no spaces, no personal name); otherwise exit code 2. `check --role` overrides it for one run. |
| `purpose` | Purpose of these events, 1 to 200 characters without control characters; the default of `vault log --purpose`. |
| `approval_ref` | Approval reference of these events (for example of the ethics committee), 1 to 120 characters without control characters; the default of `vault log --approval-ref`. |

The terminal of the events comes from the environment variable `NEUROGRID_TERMINAL` (a label of the same form as a role, never a host name); there is no `[vault]` key for it, because a project file is shared by several computers.

Without `role` an automatic event records no role and the command says so. An empty `purpose` or
`approval_ref`, or one with a control character (a tab, a line break), is an invalid value like a `role` off
the pattern: every command that reads the file ends with exit code 2 and names the field, with or without a
vault, before the data are read ([NeuroVault](vault.md#events)).

## Example {#example}

<!-- example: neurogrid.toml -->
```toml
[dataset]
id = "example-eeg"
name = "Example EEG study"
license = "CC0"

[check]
rulepacks = ["core", "bids", "gxdsl008"]
strict = false
as_of = 2026-11-20

[sampling]
mode = "sample"
segments = 10
segment_s = 60

[rules."CORE-M07-01".params]
max_ratio = 0.35

[[exceptions]]
rule = "CORE-M04-01"
object = "sub-07/**"
subkey = "X1"
reason = "Electrode 'X1' is a documented auxiliary sensor (SOP-12)."
approved_by = "QA lead"
valid_until = 2027-06-30

[metadata.defaults]
electrode_type = "wet"
line_frequency_hz = 50
device = "ExampleAmp 64"
reference = "Cz"

[annotation]
mode = "continuous"
epoch_s = 30
vocabulary = ["W", "N1", "N2", "N3", "R"]

[ai]
labels = "events:trial_type"
splits = ".neurogrid/splits.tsv"
```

## Further files in .neurogrid/ {#files}

| File | Content |
|---|---|
| `evidence.yaml` | Evidence for manual and semi-automatic rules: `format_version: 1`, `evidence: {rule ID: {status, document, sha256, reviewer, date, comment, justification}}`; status `open`, `provided`, `partial` or `not_applicable` (justification required). NeuroGrid computes the SHA-256 of each document and compares it with a recorded one. `reviewer`: a role or initials, never a full name; give `document` a neutral file name and name no person in `comment` and `justification`. These four fields appear as written in `results.json` and in the report, also in raw folders without `--show-paths` ([Privacy](privacy.md#outputs)). |
| `splits.tsv` | Columns `recording` (relative path or pseudonymous ID) and `split` (train, val, test). |
| `provenance.yaml` | `processing_steps` and `software` (CORE-M13-03); `processing_steps: []` documents "no processing". |
| `manifest.json` | Written by `manifest` ([Output files](reference/outputs.md#manifest)). |
| `vault/` | The vault at the default `[vault] path`: `consents.yaml`, the access log, the registers `roles.yaml`, `risks.yaml` and `retention.yaml` and the impact assessment `pia/` ([NeuroVault](vault.md#folder)). |
