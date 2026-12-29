# Limitations {#limitations}

!!! note "Fixed sentence"
    Pre-check with NeuroGrid. Not a conformity assessment within the meaning of NMPA regulations.

## What a result means {#meaning}

NeuroGrid is a pre-check. A result says whether a dataset passes the checks of the loaded rule packs, nothing
more; conformity is assessed by test institutes and the NMPA. NeuroGrid evaluates datasets only, never people,
and it is not a medical device. It gives no legal advice.

## Rule packs and thresholds {#thresholds}

- **gxdsl008** takes its five start values second-hand: the norm text of T/GXDSL 008-2025 was not accessible,
  every clause is "unknown", and no coverage measure is computed. All its rules are warnings.
- **Calibrated thresholds** (M06, M07, M09) are the 95th percentile over five public OpenNeuro data sets
  (22 recordings, 1050 channels). They may not fit other devices, montages or populations; check and override
  them with a justification.
- Version 0.1 contains no content from YY/T 2029-2026; the rule pack yyt2029 of the later versions follows the clause inventory of the norm, with clause numbers and own short texts, never the wording of the norm.
- A semi-automatic rule of yyt2029 checks only that the filed document exists, is no link and matches its
  recorded hash, never what it says. The pack measures the system noise on the recordings by the method
  of the norm, not on a short-circuited input; the reference and second-system times of the annotation
  and alignment methods come from columns of the events table that you fill in ([Rule packs](rulepacks.md#yyt2029)).

## Methods {#methods}

- M06 and M09 run on a sample (10 × 60 s by default); local disturbances outside the sample are not seen by them.
  M07 and M08 always use the full recording. `[sampling] mode = "full"` uses the whole recording.
- M09: autoreject often rejects 0 % on clean data, and the ICLabel share depends on the number of components;
  both are hard to compare between devices.
- M12 finds exact duplicates only, no partial ones.
- The signal metrics (M06, M07, M09) take values without a unit, or with one NeuroGrid does not know, as µV, and
  version 0.2.1 does not report that; if the unit is another one, the values are wrong by a factor of 1000 or more.
- `convert` lists a BrainVision recording as not converted if its data would have to be written anew and the unit
  of a channel is unknown.
- EEGLAB data sets with the data embedded in the `.set` file cannot be read in blocks; their memory use is about
  the size of the file.
- The BIDS validator 3.0.2 validates against its bundled schema (BIDS 1.11.1), while the current specification
  is BIDS 1.11.2. HED schemas newer than 8.4.0 are not available offline and give a finding of their own.
- Mapping patterns in `[convert] pattern` with adjacent overlapping repetitions are not detected and can make a
  run very slow (Ctrl+C ends it).

## Consent records {#consent}

- NeuroGrid records the user's statement about a consent (version, date, uses, withdrawal, ethics reference) and
  checks the uses of the splits against it; it does not judge whether a consent is legally valid.
- The consent findings of `results.json` name pseudonymous subjects together with the reason (for example a
  withdrawal); treat `results.json` like the data it describes. The report shows them only aggregated.
- `vault consent add` rewrites `consents.yaml` in a canonical form; comments added by hand are lost.
- Without a split and without `[consent] dataset_uses`, M14 is not applicable, also with `--strict`.
- CORE-M14-02 compares consent versions with the risk register; whether a new consent is needed is decided by
  the ethics committee. A risk is judged from its date on; a subject without a valid consent is left to
  CORE-M14-01.

## Platforms {#platforms}

Windows 11 is verified locally. In the CI the offline bundle is verified on Windows Server (Windows PowerShell 5.1
and PowerShell 7), Debian 12, Ubuntu 22.04 and Ubuntu 24.04, and the test suite with Python 3.11–3.13 on Windows
Server and Ubuntu 24.04; the CI does not run the test suite on Debian 12 and Ubuntu 22.04. Windows 10, PowerShell 7
on Windows 11 and Ubuntu releases after 24.04 are not verified; other Linux distributions and ARM64 are not
supported ([Installation](installation.md#platforms)).

## NeuroVault {#neurovault}

NeuroVault is partly available: the vault folder, the consent records, the hash-chained access log with
`vault init`, `vault log` and `vault verify`, the role register, the retention periods, the risk register and the
impact assessment and the export package ([NeuroVault](vault.md)). Since format version 2 every new
access event records the terminal set in `NEUROGRID_TERMINAL`; NeuroGrid never reads a host name.

- The hash chain detects changing, inserting, deleting and reordering entries inside the chain. Truncation at
  the end and complete rewriting are detected only with `vault verify --expect-head` against a head hash
  recorded elsewhere.
- Only accesses through NeuroGrid are recorded. Runs that end with exit code 2 record nothing; `scan`,
  `manifest` and `verify` record their access only in the vault at the default location `.neurogrid/vault`;
  `report` records only with `--config`. Event times come from the local clock and are not verified.
- The vault lock keeps NeuroGrid processes apart, not other programs; roles are advisory, not enforced.
  Access rights are governed by the operating system.
- CORE-NV04-01 judges only events before 00:00 UTC of the day before the reference date: the accesses of the
  last day enter a later result. With a reference date more than one day in the future, a run's own event can
  enter the next run's result.
- The impact assessment templates are placeholders and no legal advice; a legal adviser admitted in the
  People's Republic of China reviews them before their first real use. That `pia` and `access_log` need a
  retention entry is NeuroGrid's reading of the PIPL. NeuroGrid deletes nothing and sets no retention period
  for EEG data.
- The export package holds the access log up to the export event as NeuroGrid read it under its lock; the
  chain state in `index.json` is verified the way `vault verify` reads the log. In a raw folder the archived
  manifest names data files by pseudonymous IDs, so its `manifest_hash` no longer matches the copy. The same files
  and clock give the same archive on one computer, not necessarily on another platform (compression).

## CI integration {#ci}

- The GitHub Action and the GitLab template are meant for self-hosted runners only. The action tells a
  self-hosted runner from a GitHub-hosted one by GitHub's `runner.environment`; the template relies on the
  runner tag alone ([CI integration](ci.md#self-hosted)).
- The repository's workflow `ci-integration.yml` runs the action on GitHub-hosted runners with synthetic data;
  a run on a self-hosted runner is not verified yet.
- The GitLab template has not run on GitLab: not verified, also not whether GitLab expands the variable in
  `tags`.

## Not part of version 0.1 {#not-in-v01}

- `diff` (comparison of two results), NeuroVault (consent, roles, access log, M14) and the evidence dossier
  are not part of version 0.1. Version 0.2 adds them: the consent records, M14, the roles, the access log, the
  registers, the export package, `diff` and the evidence dossier ([above](#neurovault)).
- GB/T 47127: the pack `gbt47127` checks the metadata of all six modalities of the format; it compares
  sidecars with the signal only for EEG and iEEG files in a format NeuroGrid reads, and `convert --to gbt47127`
  writes EEG only. The readings of open questions of the norm are listed on the rule pack page.
- The documentation is published inside the offline bundle and as a build artefact; a website for it is decided
  with the publication.
