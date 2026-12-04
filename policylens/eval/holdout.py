"""The guarded holdout loader and the scheduled reads (C9.4; PLAN.md §11.3, D-008, D-031).

The holdouts are read twice, by the evaluation steward, at the scheduled reads. This module
is the only code that opens them, and it opens nothing unless every one of these holds:

1. **The read is named twice.** The caller passes `read-1` or `read-2`, and the person sets
   `POLICYLENS_HOLDOUT_READ` to the same value in their own shell.
2. **Not inside Claude Code.** The steward runs the read by hand (§11.3, step 2). Claude
   Code's shells carry `CLAUDECODE`, so a call from one is refused. (The PreToolUse hook is
   the first wall; this is the second.)
3. **The read is pre-registered.** `evals/preregistration/<read>.md` exists and is no longer
   a draft (§11.3, step 1).
4. **The working tree is clean,** so the commit in the log is the code that ran.
5. **Each file is the frozen one.** Its SHA-256 matches Track B's freeze record
   (`data/splits/holdout_hashes.v1.json`, B9.3). A file the record doesn't list, or one
   whose bytes changed, is refused.

Every file opened appends one line to `evals/holdout_reads.log`: when, which read, which
file and its hash, and the commit. The log is committed with the read's results, so a
reviewer can see every time the holdout was opened.

`run` is the read itself. Read #1 computes retrieval and citation metrics only, and writes
the citations without any status or outcome. Read #2 computes everything, under both stage-2
modes its pre-registration names (C12.1):
- **advisory** (D-047), the reported mode: a would-be approval escalates;
- **gate**, the pipeline as frozen (D-056), reported beside it.

One run makes both. The pipeline runs gated, and each decision's advisory outcome comes from
the same criterion results through `decide.case_outcome`, the rule the pipeline itself applies.
Read #2 also opens the frozen injection manifests, for silver's near-miss catch rate. Before
it opens anything, it checks every card row against the row freeze (`evals/row_freeze.json`)
and refuses on any difference (`check_freeze`), so the three systems it runs are as frozen.

    POLICYLENS_HOLDOUT_READ=read-1 uv run python scripts/holdout_read.py read-1
"""

import hashlib
import json
import os
import subprocess
from collections.abc import Mapping
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path

from policylens import config as paths
from policylens import decide
from policylens.config import EVALS_DIR, REPO_ROOT
from policylens.eval import metrics, row_freeze, runner
from policylens.schemas import CriteriaTree, Decision, GoldLabel, InjectionManifest, PARequest

READS = ("read-1", "read-2")
# Read 2's stage-2 modes, the reported one first (its pre-registration, C12.1).
MODES = ("advisory", "gate")
# Read 2 reports PolicyLens beside B0 and B1 (specification §4; card F3, field 4), as frozen
# (`evals/row_freeze.json`): the holdout is opened only twice, so they run in the same read.
BASELINES = ("b0", "b1")
B0_RULES = REPO_ROOT / "policylens" / "baselines" / "rules" / "b0_rules.v2.json"
ENV = "POLICYLENS_HOLDOUT_READ"
CLAUDE_CODE_ENV = "CLAUDECODE"
LOG = EVALS_DIR / "holdout_reads.log"
HASHES = paths.DATA_DIR / "splits" / "holdout_hashes.v1.json"  # Track B's freeze record
PREREGISTRATION_DIR = EVALS_DIR / "preregistration"
# The files a read can open, all from config.py (never retyped).
CASES = paths.CASES_HOLDOUT_DIR / "holdout.jsonl"
LABELS = {"gold": paths.GOLD_HOLDOUT, "silver": paths.SILVER_HOLDOUT}
# Re-frozen with the B9.2 rules on Nov 14 (D-053). Read 2 opens it, for silver's near-misses.
MANIFESTS = paths.CASES_HOLDOUT_DIR / "manifests.jsonl"


class HoldoutRefused(PermissionError):
    """A holdout read was refused before any holdout file was opened."""


def _repo_path(path: Path) -> str:
    return Path(path).resolve().relative_to(REPO_ROOT.resolve()).as_posix()


def _git(*args: str) -> str:
    out = subprocess.run(["git", *args], cwd=REPO_ROOT, capture_output=True, text=True,
                         check=True)  # fmt: skip
    return out.stdout.strip()


def _dirty(log: Path) -> list[str]:
    """Uncommitted changes, apart from the read log itself."""
    lines = _git("status", "--porcelain").splitlines()
    mine = _repo_path(log) if log.resolve().is_relative_to(REPO_ROOT.resolve()) else None
    return [line for line in lines if line[3:].strip('"') != mine]


def authorize(
    read: str,
    *,
    environ: Mapping[str, str] = os.environ,
    preregistration_dir: Path = PREREGISTRATION_DIR,
) -> None:
    """Refuse, before anything is opened, unless the read is named, run by hand outside
    Claude Code, and pre-registered."""
    if read not in READS:
        raise HoldoutRefused(f"{read!r} isn't a scheduled read; the reads are {READS}")
    if environ.get(CLAUDE_CODE_ENV):
        raise HoldoutRefused(
            "refused inside Claude Code: the evaluation steward runs holdout reads by hand, "
            "in their own terminal (PLAN.md §11.3, step 2)"
        )
    if environ.get(ENV) != read:
        raise HoldoutRefused(
            f"set {ENV}={read} in your own shell to run {read}; it is {environ.get(ENV)!r}"
        )
    prereg = Path(preregistration_dir) / f"{read}.md"
    if not prereg.exists():
        raise HoldoutRefused(f"{read} isn't pre-registered: {prereg.name} isn't merged yet")
    status = next((line for line in prereg.read_text(encoding="utf-8").splitlines()
                   if line.lstrip("- ").startswith("**Status:**")), "")  # fmt: skip
    if not status or "draft" in status.lower():
        raise HoldoutRefused(
            f"{prereg.name} is still a draft; it is merged with all three approvals first"
        )


def frozen_hashes(path: Path = HASHES) -> dict[str, str]:
    """Track B's freeze record: repo path → SHA-256 of every frozen holdout file."""
    if not Path(path).exists():
        raise HoldoutRefused(f"no holdout freeze record at {Path(path).name} (B9.3)")
    return json.loads(Path(path).read_text(encoding="utf-8"))["files"]


class HoldoutRead:
    """One authorized read. Each `open_text` checks the file against the freeze record and
    logs it before returning its text."""

    def __init__(
        self,
        read: str,
        *,
        environ: Mapping[str, str] = os.environ,
        log: Path = LOG,
        hashes: Path = HASHES,
        preregistration_dir: Path = PREREGISTRATION_DIR,
        now=lambda: datetime.now(UTC),
    ):
        authorize(read, environ=environ, preregistration_dir=preregistration_dir)
        self.read, self.log, self.now = read, Path(log), now
        self.frozen = frozen_hashes(hashes)
        if dirty := _dirty(self.log):
            raise HoldoutRefused(
                f"commit or stash your changes first ({len(dirty)} uncommitted, e.g. "
                f"{dirty[0][3:]}): the log records the commit that ran"
            )
        self.commit = _git("rev-parse", "HEAD")

    def open_text(self, path: Path) -> str:
        name = _repo_path(path)
        if name not in self.frozen:
            raise HoldoutRefused(f"{name} isn't in the holdout freeze record, so it isn't read")
        data = Path(path).read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        if digest != self.frozen[name]:
            raise HoldoutRefused(f"{name} isn't the frozen file: its SHA-256 changed since B9.3")
        entry = {"at": self.now().isoformat(), "read": self.read, "file": name,
                 "sha256": digest, "git_sha": self.commit}  # fmt: skip
        self.log.parent.mkdir(parents=True, exist_ok=True)
        with self.log.open("a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(entry, sort_keys=True) + "\n")
        return data.decode("utf-8")

    def _jsonl(self, path: Path, model) -> list:
        lines = self.open_text(path).splitlines()
        return [model.model_validate_json(line) for line in lines if line.strip()]

    def cases(self, path: Path = CASES) -> list[PARequest]:
        cases = self._jsonl(path, PARequest)
        if wrong := sorted(c.case_id for c in cases if c.split != "holdout"):
            raise ValueError(f"cases outside the holdout split in {path.name}: {wrong[:3]}")
        return cases

    def labels(self, labels: Mapping[str, Path] = LABELS) -> dict[str, list[GoldLabel]]:
        """Each pool's labels, for the pools the freeze record lists: gold holdout exists only
        once Track B has labeled it (B9.1)."""
        return {pool: self._jsonl(path, GoldLabel) for pool, path in labels.items()
                if _repo_path(path) in self.frozen}  # fmt: skip

    def manifests(self, path: Path = MANIFESTS) -> list[InjectionManifest]:
        """What the generator planted in each holdout case, for silver's near-miss catch rate.
        Only read 2 opens it."""
        return self._jsonl(path, InjectionManifest)


class _Recording:
    """The pipeline's retriever, keeping each case's top-k hits for retrieval recall."""

    def __init__(self, inner):
        self.inner, self.hits = inner, {}

    @property
    def name(self) -> str:
        return self.inner.name

    def retrieve(self, case, tree, mode):
        got = self.inner.retrieve(case, tree, mode)
        self.hits[case.case_id] = got.hits
        return got


def _table(proportions: Mapping) -> dict:
    return {k: asdict(v) for k, v in proportions.items()}


def read_1_metrics(
    decisions: list[Decision],
    labels: list[GoldLabel],
    cases: list[PARequest],
    retrieved: Mapping,
) -> dict:
    """Read #1's metrics for one pool (pre-registration, "What read #1 measures"): retrieval
    and citation only. No outcome, coverage or false-approval number is computed."""
    return {
        "cases": len(cases),
        "evidence_recall": _table(metrics.evidence_recall(decisions, labels, cases)),
        "span_validity": asdict(metrics.span_validity(decisions, cases)),
        "support_precision": asdict(metrics.support_precision(decisions, labels, cases)),
        "refuting_citation_precision": asdict(
            metrics.refuting_citation_precision(decisions, labels, cases)
        ),
        "retrieval_recall": _table(metrics.retrieval_recall(retrieved, labels, cases)),
    }


def citations(decision: Decision) -> dict:
    """What read #1 shows of a decision: its citations, without statuses or the outcome."""
    return {
        "case_id": decision.case_id,
        "citations": [
            {"criterion_id": r.criterion_id, "document_id": e.span.document_id,
             "start_char": e.span.start_char, "end_char": e.span.end_char,
             "stance": e.stance, "span_verified": e.span_verified,
             "support_verdict": e.support_verdict, "support_score": e.support_score,
             "verifier": e.verifier}
            for r in decision.criterion_results for e in r.evidence
        ],
    }  # fmt: skip


def advisory(
    decision: Decision, tree: CriteriaTree, *, red_flags, threshold: float | None
) -> Decision:
    """A gated decision as stage 2 advisory makes it (D-047), from the same criterion results:
    `decide.case_outcome` with `stage2="advisory"`. A would-be approval escalates, and nothing
    else changes. C11.1's ablation ran the pipeline in both modes on 160 logged cases, and this
    gives its advisory arm's decisions exactly."""
    outcome, missing = decide.case_outcome(
        tree, decision.criterion_results, red_flags=red_flags, stage2="advisory",
        confidence=decision.confidence, threshold=threshold,
    )  # fmt: skip
    if outcome != decision.outcome and decision.outcome != "AUTO_APPROVE":
        raise ValueError(f"{decision.case_id}: advisory changed a {decision.outcome} decision")
    versions = decision.provenance.prompt_versions | {"stage2_mode": "advisory"}
    return decision.model_copy(update={
        "outcome": outcome,
        "missing_documentation": decide.missing_items(tree, missing),
        "provenance": decision.provenance.model_copy(update={"prompt_versions": versions}),
    })  # fmt: skip


def _calls(trace) -> dict:
    """Extraction calls answered from the LLM cache and made fresh, from the trace: a list per
    case for the pipeline's samples, one flag per case for B1's single call."""
    flags = [t.get("cached", []) for t in trace]
    cached = [bool(x) for f in flags for x in (f if isinstance(f, list) else [f])]
    return {"calls": len(cached), "cached": sum(cached), "made": len(cached) - sum(cached)}


def _write(path: Path, text: str) -> None:
    path.write_text(text, encoding="utf-8", newline="\n")


def check_freeze(
    record: Path = row_freeze.ROW_FREEZE, root: Path = REPO_ROOT, *, b0_rules: Path | None = None
) -> None:
    """Read 2 runs the card rows as frozen (its pre-registration, "The system read"). Refused,
    before any holdout file opens, if a row isn't frozen, a frozen file is gone or changed, or
    B0's rules aren't the ones its row froze."""
    problems = row_freeze.check(record, root)
    problems += [f"{row}: not frozen" for row in row_freeze.missing(record)]
    if b0_rules is not None:
        frozen = row_freeze.load(record)["rows"].get("F3/b0", {}).get("files", {})
        if not any((Path(root) / name).resolve() == Path(b0_rules).resolve() for name in frozen):
            problems.append(f"F3/b0: {Path(b0_rules).name} isn't one of its frozen files")
    if problems:
        raise HoldoutRefused(
            "read 2 runs the card rows as frozen (evals/row_freeze.json): " + "; ".join(problems)
        )


def run(
    hr: HoldoutRead,
    *,
    tree: Path,
    red_flags_file: Path,
    out_root: Path | None = None,
    pipeline=None,
    client=None,
    frozen: Path = runner.FROZEN,
    now: datetime | None = None,
    baselines: tuple[str, ...] = BASELINES,
    b0_rules: Path = B0_RULES,
    freeze: Path = row_freeze.ROW_FREEZE,
    freeze_root: Path | None = None,
) -> Path:
    """Run PolicyLens on the holdout for `hr.read` and write `evals/results/<date>-<read>/`.

    Read #1 writes its metrics and the citations only. Read #2 writes, under `systems`:
    PolicyLens's every metric under each of `MODES`, then each of `baselines` (B0 and B1, as
    frozen, card F3), with the extraction calls cached and made and the cost and latency. It
    writes each system's decisions; PolicyLens's are the gated ones, from which `advisory`
    gives the reported ones. `pipeline` and `client` replace the real models (tests pass fakes).
    Read #2 first checks the row freeze `freeze` against the files under `freeze_root` (the
    repository by default).
    """
    now = now or datetime.now(UTC)
    out = Path(out_root or runner.RESULTS_DIR) / f"{now.date().isoformat()}-{hr.read}"
    if out.exists():
        raise FileExistsError(f"{out} exists; a read is never overwritten")
    if hr.read == "read-2":  # before the models load and any holdout file opens
        check_freeze(freeze, freeze_root or REPO_ROOT,
                     b0_rules=b0_rules if "b0" in baselines else None)  # fmt: skip
    flags = runner.red_flags_from_file(red_flags_file, tree)
    criteria = CriteriaTree.model_validate_json(Path(tree).read_text(encoding="utf-8"))
    decide.check_red_flags(criteria, flags)
    entry = runner.check_frozen(criteria, flags, frozen)
    inputs = runner.Inputs(tree=Path(tree), cases=[], red_flags=flags)
    pipeline = pipeline or runner.default_pipeline(inputs, client)
    if hr.read == "read-2" and pipeline.stage2 != "gate":  # refused before any holdout file opens
        raise ValueError("read 2 runs the pipeline gated (D-056); advisory comes from it")
    cases, labels = hr.cases(), hr.labels()
    if not labels:
        raise HoldoutRefused("the freeze record lists no holdout labels yet (B9.1, B9.3)")
    manifests = hr.manifests() if hr.read == "read-2" else []
    pipeline.retriever = recording = _Recording(pipeline.retriever)
    decisions, trace = runner.decide_all("pipeline", cases, criteria, inputs, client=client,
                                         commit=hr.commit, pipeline=pipeline)  # fmt: skip
    pools = {}
    by_mode = {"advisory": [advisory(d, criteria, red_flags=flags, threshold=pipeline.threshold)
                            for d in decisions],
               "gate": decisions} if hr.read == "read-2" else {}  # fmt: skip
    for pool, rows in labels.items():
        mine = [c for c in cases if c.pool == pool]
        ids = {c.case_id for c in mine}
        if hr.read == "read-1":
            theirs = [d for d in decisions if d.case_id in ids]
            pools[pool] = read_1_metrics(theirs, rows, mine, recording.hits)
            continue
        retrieval = _table(metrics.retrieval_recall(recording.hits, rows, mine))
        planted = manifests if pool == "silver" else ()  # near-misses are silver's (C9.1)
        for mode in MODES:
            block = runner.score(pool, by_mode[mode], cases, criteria, rows, red_flags=flags,
                                 manifests=planted)  # fmt: skip
            pools.setdefault(mode, {})[pool] = block | {"retrieval_recall": retrieval}
    config = {
        "read": hr.read,
        "system": "pipeline",
        "created_at": now.isoformat(),
        "git_sha": hr.commit,
        "tree_version": criteria.tree_version,
        "tree_sha256": decide.tree_sha256(criteria),
        "tree_frozen_on": entry["frozen_on"] if entry else None,
        "red_flags": sorted(flags),
        "holdout_files": dict(sorted(hr.frozen.items())),
        "models": decisions[0].provenance.models,
        "prompt_versions": decisions[0].provenance.prompt_versions,
        "cases": {p: sum(c.pool == p for c in cases) for p in sorted(labels)},
    }
    result = {"read": hr.read, "pools": pools}
    written = {"decisions.jsonl": decisions}
    if hr.read == "read-2":
        ids = [c.case_id for c in cases]
        config["stage2_modes"] = {"reported": MODES[0], "beside_it": MODES[1],
                                  "threshold": pipeline.threshold}  # fmt: skip
        cost = metrics.cost_and_latency(trace, ids)
        systems = {"pipeline": {"modes": pools, "extraction": _calls(trace),
                                "cost_and_latency": cost}}  # fmt: skip
        config["baselines"] = {}
        for system in baselines:  # the same cases and labels, opened once
            rules = runner.refuse_holdout(Path(b0_rules)) if system == "b0" else None
            mine = runner.Inputs(tree=Path(tree), cases=[], red_flags=flags, b0_rules=rules)
            got, got_trace = runner.decide_all(system, cases, criteria, mine, client=client,
                                               commit=hr.commit)  # fmt: skip
            blocks = {pool: runner.score(pool, got, cases, criteria, rows, red_flags=flags,
                                         manifests=manifests if pool == "silver" else ())
                      for pool, rows in labels.items()}  # fmt: skip
            cost = metrics.cost_and_latency(got_trace, ids)
            systems[system] = {"pools": blocks, "cost_and_latency": cost}
            if system != "b0":
                systems[system]["extraction"] = _calls(got_trace)
            config["baselines"][system] = {
                "models": got[0].provenance.models,
                "prompt_versions": got[0].provenance.prompt_versions,
            } | ({"rules": {runner._portable(rules): runner._sha256(rules)}} if rules else {})
            written[f"decisions-{system}.jsonl"] = got
        result = {"read": hr.read, "systems": systems}
    out.mkdir(parents=True)
    _write(out / "config.json", json.dumps(config, indent=2) + "\n")
    _write(out / "metrics.json", json.dumps(result, indent=2) + "\n")
    if hr.read == "read-1":
        rows = (json.dumps(citations(d), sort_keys=True) for d in decisions)
        _write(out / "citations.jsonl", "".join(r + "\n" for r in rows))
    else:
        for name, ds in written.items():
            _write(out / name, "".join(d.model_dump_json() + "\n" for d in ds))
    return out
