# Commands {#commands}

`neurogrid [global options] <command> [arguments and options]`. Without arguments `neurogrid` shows the help
and ends with exit code 2. `neurogrid <command> --help` shows the help of one command in the selected language.

Paths on the command line refer to the current folder. Comma lists are accepted only by `report --lang`,
`report --format` and `diff --format`; quote them in PowerShell (`--lang "zh,en"`) or repeat the option.

## Global options {#global}

| Option | Meaning |
|---|---|
| `--lang zh` / `--lang en` | Language of all messages, `--help` included. Without it: the environment variable `NEUROGRID_LANG`, then the system language, else English. An unknown or empty value ends with exit code 2. |
| `--debug` | On an internal error, also show a traceback without control characters, home folder or dataset paths. |
| `--help` | Show the help and exit. |

## scan {#scan}

`neurogrid scan PATH [--out FILE] [--show-paths]`

Inventory of a dataset folder or a single data file: BIDS or raw folder, formats, subjects, recordings, sizes,
unsupported and unreadable files, links that are not followed, and a hint if file names look identifying.

| Argument / option | Meaning |
|---|---|
| `PATH` | Dataset folder or single data file. |
| `--out FILE` | Also write the inventory as JSON ([Output files](reference/outputs.md#scan-json)). |
| `--show-paths` | Show real paths instead of pseudonymous IDs (raw folders). |

| Code | Meaning |
|---|---|
| 0 | inventory written |
| 2 | tool error (path not allowed, output not writable, internal error) |

## convert {#convert}

`neurogrid convert PATH --to bids|gbt47127 --out FOLDER [--config FILE] [--strip-identifying-headers]`

`--to bids` converts a raw folder to EEG-BIDS (MNE-BIDS 0.20.0) and runs the BIDS validator on the result.
Required metadata that is documented nowhere is written as `n/a` and listed; names and authors are never invented.
In a Neuracle session folder the markers of `evt.bdf` are written to the `events.tsv` of `data.bdf`; only `data.bdf`
needs a mapping. Give the folder, not `data.bdf` alone: a single file is read without its marker file. BrainVision
data that cannot be copied and must be written anew are not converted if the unit of a channel is unknown.

`--to gbt47127` writes the EEG recordings of a BIDS dataset, or of a raw folder, in the GB/T 47127 multi-modal
data format: a raw folder is first converted to BIDS in the work folder with the same rules. The output has the
modality folder `EEG`, JSON sidecars and TSV tables with the field names of the format, `Version` names the
format. GB/T 47127 has no run label: several recordings of one task in one session are told apart by the
acquisition time from `scans.tsv` and are not written without it; EEGLAB files of a BIDS input are not written
(convert the raw folder instead). Required values that are documented nowhere are left out and listed, never
invented; the structure checks of the pack `gbt47127` run on the result.

| Argument / option | Meaning |
|---|---|
| `PATH` | Raw data folder or single data file; with `--to gbt47127` also a BIDS dataset (a BIDS dataset with `--to bids` ends with exit code 2). |
| `--to bids\|gbt47127` | Target structure: `bids` or `gbt47127`. |
| `--out FOLDER` | Output folder; must be empty or new and outside the input. |
| `--config FILE` | `neurogrid.toml` (default: `.neurogrid/neurogrid.toml` in the raw folder) with the mapping of files to subject, session, task and run. |
| `--strip-identifying-headers` | Replace identifying header fields (EDF/BDF patient field and recording field, start date, BrainVision comment) by placeholders in the copies. |

| Code | Meaning |
|---|---|
| 0 | every recording converted and the validator (`bids`) or the structure checks (`gbt47127`) report no error |
| 1 | a file was not converted, or the validator or the structure checks report errors |
| 2 | tool error: mapping missing (a template is written), output folder not usable, validator not runnable |

## check {#check}

`neurogrid check PATH [options]`

Checks a dataset against the loaded rule packs and writes `results.json`. The pack `core` is loaded unless
`neurogrid.toml` lists packs in `[check] rulepacks`.

| Argument / option | Meaning |
|---|---|
| `PATH` | Dataset folder or single data file. |
| `--rulepack NAME_OR_PATH` | Built-in pack (`core`, `bids`, `gbt47127`, `gxdsl008`, `yyt2029`) or a YAML file; repeatable. A placeholder pack of your own loads only with `--allow-draft-rulepacks` ([Placeholder packs](rulepacks.md#placeholder)). |
| `--config FILE` | `neurogrid.toml` (default: `.neurogrid/neurogrid.toml` in the dataset). |
| `--out FILE` | Results file (default `results.json`). |
| `--strict` | Strict mode: a missing manifest is an error (CORE-M13-01). |
| `--as-of YYYY-MM-DD` | Reference date for exceptions and dates (default: today); it is part of the result. |
| `--allow-draft-rulepacks` | Allow placeholder rule packs; their rules are shown but never counted. There is no setting for it in `neurogrid.toml`: each run decides. |
| `--show-paths` | Show real paths instead of pseudonymous IDs (raw folders). |
| `--jobs N` | Processes for the signal metrics, 1–64; the result is byte-identical to `--jobs 1`. |
| `--evidence FILE` | `evidence.yaml` (default: `.neurogrid/evidence.yaml` in the dataset). |
| `--manifest FILE` | Manifest to compare with (default: `.neurogrid/manifest.json` in the dataset). |
| `--role ROLE` | Role of this run's access event in the vault: a role name or initials (a letter, then letters, digits, `_`, `.` or `-`, at most 80 characters), over `[vault] role`. An invalid role ends with exit code 2, also without a vault; without a vault the option has no effect and a note says so. |

With a vault (`[vault] path`, by default `.neurogrid/vault`), `check` appends one access event (action `check`,
object `**`) after `results.json` is written; it never reaches `results.json`. An event that cannot be written
(vault locked or read-only, access log missing) is a warning; the exit code stays the same.

| Code | Meaning |
|---|---|
| 0 | no failed error rule and no open evidence for an error rule (placeholder packs do not count) |
| 1 | at least one; also an unreadable or unsupported data file, or a dataset without a readable recording |
| 2 | tool error: configuration, rule pack (also a placeholder pack without `--allow-draft-rulepacks`), validator, path not allowed, a link in the vault path, an invalid `--role`, internal error |

The result sentence on the console names only the packs that were evaluated, never a placeholder pack. When only placeholder packs are loaded, it says that no rule pack was evaluated, and the exit code is 0.

## report {#report}

`neurogrid report RESULTS [--lang zh,en] [--format html,pdf,dossier] [--out FOLDER] [--config FILE]`

Renders the report from `results.json` alone, per language and format: `report.<lang>.html` and
`report.<lang>.pdf` ([Reading the report](report.md)). The command prints the fixed sentence at the end.
With `--format dossier` it also writes `dossier.pdf`, the [evidence dossier](report.md#dossier): an index
part and the zh and the en report in one PDF, always in both languages, whatever `--lang` says.

| Argument / option | Meaning |
|---|---|
| `RESULTS_FILE` | `results.json` written by `check`. |
| `--lang` | Report languages `zh`, `en` (default `zh,en`). |
| `--format` | `html`, `pdf`, `dossier` (default `html`); PDF and the dossier need the [PDF browser](installation.md#pdf-browser). Several formats are written all or nothing. |
| `--out FOLDER` | Output folder (default: the folder of `results.json`). |
| `--config FILE` | `neurogrid.toml` whose vault the report shows: the cover gets the row of the access log (entries, head hash, state of the chain) read before rendering, and the report appends its access event (action `report`) after the files are written. Without `--config` the report reads and writes no vault. |

| Code | Meaning |
|---|---|
| 0 | every requested report written |
| 2 | tool error: unreadable results, unknown language or format, PDF browser or Linux libraries missing (then nothing is written), invalid `--config`, a link in the vault path |

## manifest {#manifest}

`neurogrid manifest PATH [--out FILE] [--show-paths]`

Writes the provenance manifest: SHA-256 and size of every file, the processing steps and the software versions
(M13). Links and special files are listed, never followed.

| Argument / option | Meaning |
|---|---|
| `PATH` | Dataset folder. |
| `--out FILE` | Manifest file (default: `.neurogrid/manifest.json` in the dataset). |
| `--show-paths` | Show real paths instead of pseudonymous IDs (raw folders). |

| Code | Meaning |
|---|---|
| 0 | manifest written |
| 1 | files could not be read, or the dataset has more entries than a manifest lists; nothing written |
| 2 | tool error (for example invalid `.neurogrid/processing_steps.json`) |

## verify {#verify}

`neurogrid verify PATH --manifest FILE [--show-paths]`

Compares a dataset with its manifest: changed, new and missing files, links or special files that changed, and
files that cannot be read.

| Argument / option | Meaning |
|---|---|
| `PATH` | Dataset folder. |
| `--manifest FILE` | `manifest.json` written by `manifest` (required). |
| `--show-paths` | Show real paths instead of pseudonymous IDs (raw folders). |

| Code | Meaning |
|---|---|
| 0 | the dataset matches the manifest |
| 1 | at least one deviation |
| 2 | tool error: the manifest is invalid |

## diff {#diff}

`neurogrid diff OLD NEW [--format text|json|text,json] [--out FILE]`

Compares two `results.json` files of the same dataset by the stable key of each finding (rule × object ×
sub-key). It reads only these two files, no dataset and no vault, and records no access event.

| Category | Meaning |
|---|---|
| new | the key is only in `NEW` |
| fixed | the key is only in `OLD`, and its rule counts a passed result for the same object in `NEW` |
| removed | the key is only in `OLD` otherwise: the rule is no longer loaded or the object is gone |
| changed | the key is in both, with another status, effective severity or measured value (numbers rounded to 6 significant digits) |

Findings of placeholder rule packs are not compared, only counted. Findings of rules on the consent records
(checks `consent.*`, such as CORE-M14-01) are counted per rule and category and never listed, so that no subject
reaches a comparison. The text shows both runs (NeuroGrid version, reference date, rule packs), whether the
configuration changed and a warning when dataset ID or name differ, then at most 200 lines per category (the
JSON lists all), the counted consent rules, a summary and the reason of the exit code. Objects appear as in
`results.json`: pseudonymous in raw folders unless the check ran with `--show-paths`.

| Argument / option | Meaning |
|---|---|
| `OLD` | `results.json` of the earlier run. |
| `NEW` | `results.json` of the later run. |
| `--format` | `text` (default), `json` or `text,json`. `json` alone without `--out` goes to the console instead of the text (the fixed sentence is its field `disclaimer`); `text,json` needs `--out`. |
| `--out FILE` | File for the JSON ([Output files](reference/outputs.md#diff-json)); only with `json` in `--format`. |

| Code | Meaning |
|---|---|
| 0 | no new error finding |
| 1 | at least one key is a counted error finding (not passed or evidence open, severity error) in `NEW` and was none in `OLD`: a new finding or a change into an error, also of a consent rule |
| 2 | tool error: a file is no readable `results.json` (the message names `OLD` or `NEW`), an unknown format, `text,json` without `--out`, `--out` without `json` |

## vault {#vault}

`neurogrid vault <command> [arguments and options]`

The NeuroVault commands work on the vault folder: `[vault] path` in `neurogrid.toml`, relative to the project
root, by default `.neurogrid/vault`. It holds the consent records `consents.yaml` and the hash-chained access
log `access.jsonl` with its lock file `access.jsonl.lock`. Links in the vault path are never followed.
`neurogrid vault consent` groups the commands for the consent records. Without a command, `neurogrid vault`
and `neurogrid vault consent` show their help and end with exit code 2.

File formats, the hash chain and its limits: [NeuroVault](vault.md). Every vault command takes `PATH`, the
dataset folder (default: the current folder; a file is refused), and `--config FILE`, the `neurogrid.toml`
whose `[vault] path` names the vault (default: `.neurogrid/neurogrid.toml` in the dataset). Each ends with the
fixed sentence.

| Code | Meaning |
|---|---|
| 0 | the command did its work; for `vault verify`: the access log is intact |
| 1 | `vault verify`: at least one deviation in the access log, also a missing access log or an expected head hash that is not found |
| 2 | tool error: no vault, a link in the vault path, a vault path that is no folder, the vault locked by another NeuroGrid process or not writable, invalid input (role, purpose, action, object, head hash) |

### vault init {#vault-init}

`neurogrid vault init [PATH] [--config FILE]`

Creates the missing parts of the vault: the folders of the vault path, `consents.yaml` (no consent records yet),
an empty access log `access.jsonl` and its lock file `access.jsonl.lock`, the role register `roles.yaml`, the
risk register `risks.yaml` and the retention periods `retention.yaml` (each empty, with a commented example) and
the drafts of the impact assessment `pia/pia.zh.md` and `pia/pia.en.md` ([NeuroVault](vault.md#folder)).
Existing parts are kept byte for byte, so the command can run again at any time, also on a vault created before the
registers existed, which gets only the new parts; it records no access event (the chain starts at the genesis hash). Run
`neurogrid manifest` again afterwards: `consents.yaml`, the registers and the PIA files are part of the manifest,
the access log and its lock file are not.

| Argument / option | Meaning |
|---|---|
| `PATH` | Dataset folder (default: the current folder). |
| `--config FILE` | `neurogrid.toml`; its `[vault] path` names the vault. |

### vault log {#vault-log}

`neurogrid vault log [PATH] [--config FILE] --action ACTION --objects OBJECT [--objects OBJECT ...] --purpose TEXT [--approval-ref REF] [--role ROLE]`

`neurogrid vault log [PATH] [--config FILE] --show`

Records an access by hand, for example a copy for a reviewer that NeuroGrid does not see. Role and purpose are
required: `--role` over `[vault] role`, `--purpose` over `[vault] purpose`; `--approval-ref` over `[vault]
approval_ref` is optional. In a raw folder an object that names an existing file is recorded by its
pseudonymous file name (as `verify` shows it); the name is looked up as the system reads it before the object
counts as a pattern, so a file name with `[`, `*` or `?` and, on Windows, a name in another case or with
trailing dots or spaces count too. An object that names a link or junction in the dataset, or a path through
one, ends with exit code 2 (links are never followed). Patterns, folders and BIDS paths are recorded as given.
An object, purpose or role that looks like a name or an identification number gives a note and is recorded as
given. The command prints the number and the hash of the new entry.

`--show` prints the newest 200 entries (line, number, time in UTC, role, action, objects, purpose, approval
reference; an unreadable line by its number), how many earlier lines are not shown, the number of entries, the
head hash and the state of the chain. It cannot be combined with the options of an entry and records nothing.

| Argument / option | Meaning |
|---|---|
| `PATH` | Dataset folder (default: the current folder). |
| `--config FILE` | `neurogrid.toml`; its `[vault] path` names the vault. |
| `--action ACTION` | `read`, `check`, `convert`, `report`, `export` or `consent_manage`. |
| `--objects OBJECT` | A dataset-relative path or pattern (`**` = the whole dataset); repeat the option for several objects, a comma is part of the path (at most 1000 objects of 1024 characters). |
| `--purpose TEXT` | Purpose of the access, at most 200 characters (default: `[vault] purpose`). |
| `--approval-ref REF` | Reference of the approval, for example of the ethics committee, at most 120 characters (default: `[vault] approval_ref`). |
| `--role ROLE` | Role name or initials (default: `[vault] role`). |
| `--show` | Show the log instead of recording an entry. |

### vault verify {#vault-verify}

`neurogrid vault verify [PATH] [--config FILE] [--expect-head HASH ...]`

Verifies the hash chain of the access log. It prints the number of entries, the head hash (the hash of the last
entry), each deviation with its line, its kind and its likely cause (changed, inserted, deleted, reordered),
never the content of an entry, the result for each expected head, a hint to record the head hash elsewhere and
the limits of the chain. It records no access event.

| Argument / option | Meaning |
|---|---|
| `PATH` | Dataset folder (default: the current folder). |
| `--config FILE` | `neurogrid.toml`; its `[vault] path` names the vault. |
| `--expect-head HASH` | A head hash recorded earlier outside the vault (64 hexadecimal digits); it must still be part of the intact chain, also after later entries. Repeatable. Only this detects truncation at the end and complete rewriting. |

### vault export {#vault-export}

`neurogrid vault export [PATH] --report FILE [--report FILE ...] --out FILE.zip [--manifest FILE] [--show-paths]
[--config FILE] [--role ROLE] [--purpose TEXT] [--approval-ref REF]`

Writes the export package for an inspection ([NeuroVault](vault.md#export)): one ZIP with exactly the five
parts and `index.json`, written to a temporary file next to `--out` and then moved into place, all or nothing.
Everything is read and checked first; then the access event `export` is appended under the vault lock and the
access log is packed up to and including this event. `index.json` names every part with its SHA-256 and size and
the head hash of the exported log, the hash of the export event: record it outside the vault and check later with
`neurogrid vault verify --expect-head`. Role, purpose and approval reference as for `vault log`; a role is
required. The console prints each part with its size and SHA-256, the head hash and the path of the archive, and
warns about an unedited impact assessment, an empty role register, a broken hash chain (the log is exported as it
is) and an archive inside the dataset.

| Argument / option | Meaning |
|---|---|
| `PATH` | Dataset folder (default: the current folder). |
| `--report FILE` | A NeuroGrid report to include, unchanged as `neurogrid report` wrote it: `report.<lang>.html`, `report.<lang>.pdf` or `dossier.pdf`. Repeat the option for 1 to 5 reports, each kind once; any other file is refused. |
| `--out FILE.zip` | The ZIP file to write; not inside the vault folder. An existing file is replaced. |
| `--manifest FILE` | The manifest to include (default: `.neurogrid/manifest.json` in the dataset); it must be valid. |
| `--show-paths` | Keep the real file names in the exported manifest; in a raw folder it otherwise names the files by their pseudonymous IDs, as `verify` shows them. |
| `--config FILE` | `neurogrid.toml`; its `[vault] path` names the vault. |
| `--role ROLE` | Role in the access event (default: `[vault] role`; without a role exit code 2). |
| `--purpose TEXT`, `--approval-ref REF` | Purpose and approval reference of the access event (default: `[vault] purpose` and `approval_ref`, else none). |

| Code | Meaning |
|---|---|
| 0 | the export package was written, also with a broken hash chain (`index.json` records its state) |
| 2 | refused, nothing written and no access event: a part missing or no regular file, a link, an invalid manifest or role register, a file that is no NeuroGrid report or a report given twice, `--out` in the vault or a folder, no role; after the event only a failed write (the event stays, `--out` is unchanged) |

### Access events of the other commands {#access-events}

`check` (action `check`), `convert` (action `convert`, the vault of the source folder's `neurogrid.toml`) and
`report --config` (action `report`) append one event to the vault of their `neurogrid.toml`, with the role,
purpose and approval reference from `[vault]` (`check --role` over `[vault] role`; without a role the event
records none and a note says so). `scan`, `manifest` and `verify` append an event with action `read` to the
vault at the default location `.neurogrid/vault` only, without role, purpose or approval reference. Every event
is appended after the outputs of the run are written and names the whole dataset (`**`). Not recorded: runs that
end with exit code 2, `report` without `--config`, `vault init`, `vault log --show` and `vault verify`. An
event that cannot be written is a warning and never changes the exit code; for `convert`, `scan`, `manifest`
and `verify` a link in the vault path is such a warning, for `check`, `report --config` and the vault commands
it is exit code 2.

`check`, `convert`, `report --config`, `vault log` and `vault consent add` compare their own access with the role
register `roles.yaml` when they start ([NeuroVault](vault.md#roles)): when the register does not permit it (an
unknown role, an action or an object the role does not have), or when `roles.yaml` cannot be read, they warn and
record the event anyway; the exit code does not change. Only `check` ends with exit code 2 for an invalid
`roles.yaml`, which CORE-NV04-01 reads. Without a register, with `roles: []` and for `scan`, `manifest` and
`verify`, which record no role, nothing is compared.

### vault consent add {#vault-consent-add}

`neurogrid vault consent add PATH --subject S --version N --date YYYY-MM-DD (--uses U[,U] | --withdrawn)
[--ethics-ref R]` records one consent; `neurogrid vault consent add PATH --from consents.tsv` imports a table
([consents.tsv](reference/outputs.md#consents)). `PATH` is the dataset folder; the vault is `[vault] path` of
`neurogrid.toml` (`--config`, default `.neurogrid/neurogrid.toml` in the dataset). Create it first with
`neurogrid vault init`.

| Option | Meaning |
|---|---|
| `--subject` | Pseudonymous subject, with or without `sub-`. |
| `--version` | Version of the consent, a whole number from 1 to 1000000; a change is a new, higher version. |
| `--date` | Date of the consent or the withdrawal, `YYYY-MM-DD`. |
| `--uses` | Permitted uses (repeatable or comma-separated): `training`, `validation`, `publication`, `sharing`, `commercial`. A partial withdrawal is a new version with fewer uses. |
| `--withdrawn` | Full withdrawal from the date on; no `--uses`. |
| `--ethics-ref` | Optional ethics approval reference (no names). |
| `--from` | Import table instead of the single fields; all rows or none are recorded. |
| `--config` | `neurogrid.toml` with `[vault] path` and the defaults of the event fields. |
| `--role` | Role in the access event (a role name or initials); default `[vault] role`; without a role exit code 2. |
| `--purpose`, `--approval-ref` | Purpose and approval reference of the access event; default `[vault] purpose` and `approval_ref`, else none. |

Under the vault lock the command reads the existing records, checks the new complete file (a subject and version
recorded twice, a higher version dated before a lower one, an invalid field: exit code 2, nothing written),
appends the access event `consent_manage` for `consents.yaml` and then replaces the file in one step. If the file
cannot be written after the event, the command ends with exit code 2, the file is unchanged and the log keeps the
attempt. The console names the subject and the version or the number of imported records, never the uses or the
ethics reference. Exit code 0 when recorded, 2 on any refusal.

## Exit codes in general {#exit-codes}

- **0** – no failed error rule and no open evidence for an error rule; warnings alone never change it.
- **1** – findings: a failed error rule, open evidence for an error rule, an unreadable or unsupported data
  file, no readable recording; for `verify` and `vault verify` a deviation, for `convert` a file not converted, for `diff` a new error
  finding.
- **2** – tool errors only: configuration, rule pack, validator, PDF browser, path not allowed, internal error,
  an explicitly given single file of unknown format. Data in the dataset never cause exit code 2.
