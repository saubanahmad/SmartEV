"""Resumable, rate-limited 15-case formal V2 experiment runner (90s cooldown)."""

from __future__ import annotations

import csv
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

from dotenv import load_dotenv


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    load_dotenv(root / ".env", override=True)

    cases_path = root / "data" / "evaluation_cases_v2.json"
    cases = json.loads(cases_path.read_text(encoding="utf-8"))["cases"]
    out_root = root / "results" / "formal_run_v2"
    cases_dir = out_root / "cases"
    cases_dir.mkdir(parents=True, exist_ok=True)

    total = len(cases)
    for idx, case in enumerate(cases, start=1):
        cid = case["case_id"]
        cdir = cases_dir / cid
        cdir.mkdir(parents=True, exist_ok=True)

        existing_raw = list(cdir.glob("raw_*.jsonl"))
        existing_csv = list(cdir.glob("per_case_*.csv"))
        if existing_raw and existing_csv:
            print(f"[{idx}/{total}] {cid}: already completed, skipping.", flush=True)
            continue

        while True:
            print(f"[{idx}/{total}] {cid}: starting...", flush=True)
            proc = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "smartev.experiment",
                    "--cases",
                    str(cases_path),
                    "--case-id",
                    cid,
                    "--live",
                    "--confirm-live-costs",
                    "--output-dir",
                    str(cdir),
                ],
                env=os.environ,
                capture_output=True,
                text=True,
            )
            if proc.returncode == 0:
                print(f"[{idx}/{total}] {cid}: completed.", flush=True)
                break

            combined = (proc.stdout or "") + "\n" + (proc.stderr or "")
            if "PerDay" in combined or "daily" in combined.lower():
                print(f"[{idx}/{total}] {cid}: daily quota reached. Stopping gracefully.", flush=True)
                return 2

            if "429" in combined or "RESOURCE_EXHAUSTED" in combined or "503" in combined:
                m = re.search(r"retry in (\d+(?:\.\d+)?)s", combined, re.IGNORECASE)
                wait_s = int(float(m.group(1))) + 10 if m else 65
                print(f"[{idx}/{total}] {cid}: rate-limited/unavailable, waiting {wait_s}s before retry...", flush=True)
                time.sleep(wait_s)
                continue

            print(f"[{idx}/{total}] {cid}: failed with exit code {proc.returncode}:\n{combined[-800:]}", flush=True)
            return proc.returncode

        if idx < total:
            for rem in range(90, 0, -30):
                print(f"  Cooldown before next case: {rem}s...", flush=True)
                time.sleep(30)

    # Merge all 15 per-case outputs
    raw_out = out_root / "raw_formal_v2.jsonl"
    csv_out = out_root / "per_case_formal_v2.csv"
    raw_lines: list[str] = []
    csv_rows: list[dict[str, str]] = []
    fieldnames: list[str] = []

    for case in cases:
        cid = case["case_id"]
        cdir = cases_dir / cid
        for rf in sorted(cdir.glob("raw_*.jsonl")):
            raw_lines.extend(rf.read_text(encoding="utf-8").splitlines())
        for cf in sorted(cdir.glob("per_case_*.csv")):
            with cf.open("r", encoding="utf-8", newline="") as f:
                reader = csv.DictReader(f)
                if not fieldnames and reader.fieldnames:
                    fieldnames = list(reader.fieldnames)
                csv_rows.extend(reader)

    raw_out.write_text("\n".join(raw_lines) + "\n", encoding="utf-8")
    if fieldnames:
        with csv_out.open("w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(csv_rows)

    print(f"All {total} V2 cases completed and merged into {out_root}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
