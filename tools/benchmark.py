"""Runtime measurement NG-N02 (A-50, D-12, D-14): `neurogrid check` on a 1 GB EDF, 64, 128, 256 channels.

Measured is the wall time of the real process (start, imports, discovery, all core rules, writing
results.json) and the peak resident memory of the process and its children (sampled every 0.1 s). The check
runs with ``--jobs 4`` (A-50: "with 4 cores"). Limits (D-14): 150 s up to 128 channels, the PRD bound of
300 s above. A run counts only if every sample metric was computed and the peak stays below 16 GB.

``--runner`` is the measurement on a CI runner with 4 vCPU and 16 GB (D-12, D-14, workflow perf.yml): the
limit is 300 s for every channel count, the machine must have 4 logical cores and at most 16 GiB of memory,
and each run and each problem is printed as a GitHub annotation, so the numbers are readable without a login.

Usage:
    python tools/benchmark.py [--channels 64 128 256] [--jobs 4] [--size-gb 1.0] [--runner]
                              [--out .local/perf/benchmark.json]
"""

from __future__ import annotations

import argparse
import io
import json
import platform
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import psutil

ROOT = Path(__file__).resolve().parent.parent
WORK = ROOT / ".local" / "perf"
JOBS = 4  # A-50: the reference is a machine with 4 cores
SAMPLE_KEYS = ("M06", "M09a", "M09b")  # the sample metrics of one recording (tests/perf/test_ng_n02.py)
MEMORY_MB = 16_000  # NG-N02: a laptop with 16 GB RAM
RUNNER_CORES = 4  # D-12: the CI runner has 4 vCPU ...
RUNNER_MEMORY_BYTES = 16 * 2**30  # ... and 16 GB
RUNNER_MEMORY_FLOOR_BYTES = 12 * 2**30  # the runner class, not a smaller machine


def limit_s(channels: int, runner: bool = False) -> float:
    """D-14: 150 s here for up to 128 channels; above, the PRD bound of 5 minutes (NG-N02). On the CI runner
    with 4 vCPU/16 GB the PRD bound holds for every channel count (D-12, D-14)."""
    if runner:
        return 300.0
    return 150.0 if channels <= 128 else 300.0


def machine() -> dict[str, Any]:
    memory = psutil.virtual_memory().total
    return {
        "platform": platform.platform(),
        "physical_cores": psutil.cpu_count(logical=False),
        "logical_cores": psutil.cpu_count(),
        "ram_gb": round(memory / 1e9, 1),
        "ram_bytes": memory,
    }


def runner_problems(found: dict[str, Any]) -> list[str]:
    """D-12: the runner measurement counts only on a machine of the class 4 vCPU/16 GB."""
    problems = []
    if found["logical_cores"] != RUNNER_CORES:
        problems.append(f"the runner has {found['logical_cores']} logical cores, not {RUNNER_CORES}")
    if not RUNNER_MEMORY_FLOOR_BYTES < found["ram_bytes"] <= RUNNER_MEMORY_BYTES:
        problems.append(f"the runner has {found['ram_bytes']} bytes of memory, not 16 GB")
    return problems


def row_passes(row: dict[str, Any]) -> bool:
    """A-50: exit 0 or 1 (never a tool error), every sample metric computed (not cut short by a precondition
    or a failing method), peak below 16 GB and wall time below the limit."""
    return bool(
        row["exit_code"] in (0, 1)
        and row["sample_states"] == dict.fromkeys(SAMPLE_KEYS, "measured")
        and row["peak_rss_mb"] < MEMORY_MB
        and row["wall_s"] < row["limit_s"]
    )


def _tree_rss(process: psutil.Process) -> int:
    total = 0
    try:
        total += process.memory_info().rss
        for child in process.children(recursive=True):
            try:
                total += child.memory_info().rss
            except psutil.Error:
                continue
    except psutil.Error:
        pass
    return total


def run_one(edf: Path, jobs: int = JOBS) -> dict[str, Any]:
    out = edf.with_suffix(".results.json")
    command = [
        sys.executable,
        "-m",
        "neurogrid",
        "check",
        str(edf),
        "--out",
        str(out),
        "--as-of",
        "2026-10-21",
        "--jobs",
        str(jobs),
    ]
    start = time.perf_counter()
    process = subprocess.Popen(command, cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    watched = psutil.Process(process.pid)
    peak = 0
    while process.poll() is None:
        peak = max(peak, _tree_rss(watched))
        time.sleep(0.1)
    wall = time.perf_counter() - start
    stderr = process.stderr.read().decode("utf-8", "replace") if process.stderr else ""
    results = json.loads(out.read_text(encoding="utf-8")) if out.is_file() else {}
    recording = (results.get("recordings") or [{}])[0]
    return {
        "file": edf.name,
        "jobs": jobs,
        "size_bytes": edf.stat().st_size,
        "exit_code": process.returncode,
        "wall_s": round(wall, 1),
        "peak_rss_mb": round(peak / 1e6),
        "duration_s": recording.get("duration_s"),
        "channels": recording.get("n_eeg_channels"),
        "sample_states": {
            k: v.get("state")
            for k, v in (recording.get("metrics") or {}).items()
            if isinstance(v, dict) and "state" in v
        },
        "sample_values": {
            k: v.get("value")
            for k, v in (recording.get("metrics") or {}).items()
            if isinstance(v, dict) and "state" in v
        },
        "stderr_tail": stderr[-300:],
    }


def main(argv: list[str] | None = None) -> int:
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--channels", type=int, nargs="+", default=[64, 128, 256])
    parser.add_argument("--size-gb", type=float, default=1.0)
    parser.add_argument("--jobs", type=int, default=JOBS)
    parser.add_argument("--out", type=Path, default=WORK / "benchmark.json")
    parser.add_argument("--runner", action="store_true", help="on a CI runner with 4 vCPU/16 GB (D-12)")
    args = parser.parse_args(argv)
    sys.path.insert(0, str(ROOT / "tools"))
    from gen_large_edf import write

    found = machine()
    problems = runner_problems(found) if args.runner else []
    for problem in problems:
        print(f"::error title=NG-N02 runner::{problem}")
    rows = []
    for channels in args.channels:
        edf = WORK / f"ng_n02_{channels}ch.edf"
        if not edf.is_file():
            write(edf, channels, args.size_gb)
        row = run_one(edf, args.jobs)
        row["limit_s"] = limit_s(channels, args.runner)
        row["within_limit"] = row_passes(row)
        rows.append(row)
        peak = row["peak_rss_mb"]
        line = f"{row['wall_s']:.1f} s (limit {row['limit_s']:.0f} s), peak {peak} MB"
        line += f", exit {row['exit_code']}"
        print(f"{channels:4d} channels: {line}")
        if args.runner:
            kind = "notice" if row["within_limit"] else "error"
            where = f"{found['logical_cores']} vCPU, {found['ram_gb']} GB, {found['platform']}"
            samples = row["sample_states"]
            print(f"::{kind} title=NG-N02 {channels} channels::{line}, samples {samples}; {where}")
    report = {"machine": found, "runner": args.runner, "runner_problems": problems, "runs": rows}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
    return 0 if all(row["within_limit"] for row in rows) and not problems else 1


if __name__ == "__main__":
    sys.exit(main())
