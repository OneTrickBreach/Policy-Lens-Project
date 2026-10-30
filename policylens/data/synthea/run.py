"""Generate the seeded LBP cohort with Synthea, and check it (B6.1).

Two runs, one per age band (docs/specs/synthea-lbp-module.md, "Cohort"), each with its own
seed and output folder, restricted to our two modules. Writes, under data/synthea/output/
(git-ignored; regenerated from this script, D-019):

    run_config.json      Synthea release and jar SHA-256, every argument, the module hashes
    age_66_90/fhir/*.json, age_41_64/fhir/*.json   one bundle per patient
    facts.jsonl          every patient's facts, recomputed from their bundle (cohort.py)
    cohort_summary.json  realized rates against the targets, Bonferroni-corrected Wilson

    uv run python -m policylens.data.synthea.run [--jar PATH] [--scale 0.01]

Synthea needs Java 17. The jar is not committed: download the pinned release into
.cache/synthea/v4.0.0/ and check its SHA-256 against JAR_SHA256 below.
"""

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

from policylens import config
from policylens.data.synthea import build_modules, cohort

SYNTHEA_VERSION = "v4.0.0"
JAR_SHA256 = "ed43c20ad40ba5c3bc724503a5af032715fe3c491620b766148e7c2361e6ecc1"
DEFAULT_JAR = config.CACHE_DIR / "synthea" / SYNTHEA_VERSION / "synthea-with-dependencies.jar"
OUTPUT_DIR = config.DATA_DIR / "synthea" / "output"
REFERENCE_DATE = "20261015"  # -r: the day the cohort ends (spec, "Timing")
MODULES = ("lbp_mri", "lbp_background")
# (folder, age range, patients, seed). Seeds are fixed here and never changed to make a run
# pass; a failed check means a module fix and a rerun with the same seeds (spec, "On a miss").
RUNS = (
    ("age_66_90", "66-90", 480, 20261030),
    ("age_41_64", "41-64", 120, 20261031),
)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def synthea_args(jar: Path, out: Path, ages: str, patients: int, seed: int) -> list[str]:
    return [
        "java", "-jar", str(jar),
        "-s", str(seed), "-cs", str(seed),
        "-p", str(patients), "-a", ages, "-r", REFERENCE_DATE,
        "-d", str(build_modules.HERE), "-m", ":".join(MODULES),
        f"--exporter.baseDirectory={out}/",
        "--exporter.fhir.export=true", "--exporter.csv.export=false",
        "--exporter.years_of_history=0",  # keep the whole history: it reaches back 3.5 years
        "--generate.thread_pool_size=1",  # single-threaded, so the output is deterministic
    ]  # fmt: skip


def relative_args(args: list[str]) -> list[str]:
    """Arguments as recorded: paths relative to the repo, so the record names no local
    folder or user (Phase 1 review)."""
    root = str(config.REPO_ROOT)
    return [a.replace(root, ".") for a in args]


def run(jar: Path, out_root: Path, scale: float = 1.0) -> dict:
    if sha256_file(jar) != JAR_SHA256:
        raise SystemExit(f"{jar} is not Synthea {SYNTHEA_VERSION} (SHA-256 mismatch)")
    for path in build_modules.write():  # the committed JSON is what runs
        print(f"module {path.name} sha256 {sha256_file(path)[:12]}")
    if out_root.exists():
        shutil.rmtree(out_root)
    out_root.mkdir(parents=True)
    runs = []
    for folder, ages, patients, seed in RUNS:
        n = max(1, round(patients * scale))
        args = synthea_args(jar, out_root / folder, ages, n, seed)
        subprocess.run(args, check=True, cwd=out_root, stdout=subprocess.DEVNULL)
        runs.append({"folder": folder, "ages": ages, "patients": n, "seed": seed,
                     "args": relative_args(args[3:])})  # fmt: skip

    all_facts, ids = [], set()
    with open(out_root / "facts.jsonl", "w", encoding="utf-8", newline="\n") as f:
        for r in runs:
            for path in cohort.bundle_paths(out_root / r["folder"] / "fhir"):
                pf = cohort.facts(cohort.load(path))
                if pf.patient_id in ids:
                    raise cohort.CohortError(f"patient {pf.patient_id} appears in two runs")
                ids.add(pf.patient_id)
                all_facts.append(pf)
                f.write(json.dumps({"bundle": str(path.relative_to(out_root)), **pf.to_json()})
                        + "\n")  # fmt: skip
    summary = cohort.summarize(all_facts)
    config_record = {
        "synthea_version": SYNTHEA_VERSION,
        "jar_sha256": JAR_SHA256,
        "java": subprocess.run(["java", "-version"], capture_output=True, text=True).stderr
        .splitlines()[0],
        "reference_date": REFERENCE_DATE,
        "onset_start": str(build_modules.ONSET_START),
        "history_start": str(build_modules.HISTORY_START),
        "modules": {p.name: sha256_file(p) for p in sorted(build_modules.HERE.glob("lbp_*.json"))},
        "scale": scale,
        "runs": runs,
    }  # fmt: skip
    (out_root / "run_config.json").write_text(json.dumps(config_record, indent=1) + "\n",
                                               encoding="utf-8", newline="\n")  # fmt: skip
    (out_root / "cohort_summary.json").write_text(json.dumps(summary, indent=1) + "\n",
                                                   encoding="utf-8", newline="\n")  # fmt: skip
    return summary


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--jar", type=Path, default=DEFAULT_JAR)
    ap.add_argument("--out", type=Path, default=OUTPUT_DIR)
    ap.add_argument("--scale", type=float, default=1.0, help="fraction of each run, for tests")
    a = ap.parse_args()
    summary = run(a.jar, a.out, a.scale)
    for row in summary["rates"]:
        mark = "ok " if row["ok"] else "MISS"
        print(f"{mark} {row['rate']:<28} {row['successes']:>4}/{row['n']:<4} target "
              f"{row['target']:.2f}  [{row['low']:.3f}, {row['high']:.3f}]")  # fmt: skip
    print(f"{summary['patients']} patients; passed: {summary['passed']}")
    sys.exit(0 if summary["passed"] else 1)


if __name__ == "__main__":
    main()
