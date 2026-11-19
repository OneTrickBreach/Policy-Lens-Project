"""The CI eval gate on the fast suite (C9.2; PLAN.md §11.2, D-046).

The suite (`evals/suites/fast.json`) is 20 fixed gold validation cases. CI runs the real
pipeline code on them with every model output replayed from `evals/suites/fast/`
(policylens/eval/replay.py), so it needs no API key and no GPU. It fails the build when:
- span validity is below 1.00;
- evidence recall or support precision is more than 0.03 below the last result on main
  (`evals/suites/fast/baseline.json`, as main has it);
- the replay can't answer a call: the code now asks something no recording saw, so the
  suite is recorded again on the Track C machine (`record`).

Gold labels come from `data/gold/dev.jsonl`, kept to the suite's cases, with the D-033
annotators flagged. When those labels change (a settle, a new round), the baseline is
rewritten in the same change with `baseline`, which needs no GPU: the diff shows what moved.
"""

import hashlib
import json
import shutil
from dataclasses import dataclass
from pathlib import Path

from policylens.config import EVALS_DIR, REPO_ROOT
from policylens.eval import replay, runner
from policylens.schemas import CriteriaTree, GoldLabel, PARequest

SUITE = EVALS_DIR / "suites" / "fast.json"
RECORDED = EVALS_DIR / "suites" / "fast"
SPAN_VALIDITY_MIN = 1.0
MAX_DROP = 0.03
GATED = ("evidence_recall", "support_precision")  # each may drop by at most MAX_DROP


@dataclass(frozen=True)
class Suite:
    case_ids: tuple[str, ...]
    cases_file: Path
    labels_file: Path
    unblinded: tuple[str, ...]
    tree: Path
    red_flags_file: Path

    @classmethod
    def load(cls, path: Path = SUITE) -> "Suite":
        d = json.loads(Path(path).read_text(encoding="utf-8"))
        return cls(case_ids=tuple(d["case_ids"]), cases_file=REPO_ROOT / d["cases_file"],
                   labels_file=REPO_ROOT / d["labels_file"], unblinded=tuple(d["unblinded"]),
                   tree=REPO_ROOT / d["tree"],
                   red_flags_file=REPO_ROOT / d["red_flags_file"])  # fmt: skip


def _rows(path: Path, model) -> list:
    text = runner.refuse_holdout(path).read_text(encoding="utf-8")
    return [model.model_validate_json(line) for line in text.splitlines() if line.strip()]


def inputs(suite: Suite) -> tuple[CriteriaTree, list[PARequest], list[GoldLabel], list[str]]:
    """The tree, the suite's cases (gold pool, validation), their gold labels, the red flags."""
    tree = CriteriaTree.model_validate_json(suite.tree.read_text(encoding="utf-8"))
    flags = runner.red_flags_from_file(suite.red_flags_file, suite.tree)
    runner.check_frozen(tree, flags, runner.FROZEN)
    by_id = {c.case_id: c for c in _rows(suite.cases_file, PARequest)}
    if missing := [c for c in suite.case_ids if c not in by_id]:
        raise ValueError(f"suite cases not in {suite.cases_file.name}: {missing[:3]}")
    cases = [by_id[c] for c in suite.case_ids]
    if wrong := [c.case_id for c in cases if c.pool != "gold" or c.split != "dev"]:
        raise ValueError(f"the fast suite is gold dev cases only, not {wrong[:3]}")
    keep = set(suite.case_ids)
    labels = [g for g in _rows(suite.labels_file, GoldLabel) if g.case_id in keep]
    if unlabeled := sorted(keep - {g.case_id for g in labels}):
        raise ValueError(f"suite cases with no gold labels: {unlabeled[:3]}")
    return tree, cases, one_label_each(labels, suite.unblinded), flags


def one_label_each(labels: list[GoldLabel], unblinded=()) -> list[GoldLabel]:
    """One label per (case, criterion), even where annotators disagree and nobody has
    adjudicated yet: the adjudicated label, else a blind annotator's before an unblinded
    one's (D-033), then by name and date, as eval/derive.py breaks ties.

    For regression checks only (this gate, and C9.3 before the settle), which need a fixed
    reference rather than the right one. A reported number never uses it: derive.resolve
    refuses an unadjudicated disagreement. After the settle, every disagreement here has an
    adjudicated label, so this picks what resolve picks."""
    groups: dict[tuple[str, str], list[GoldLabel]] = {}
    for g in labels:
        groups.setdefault((g.case_id, g.criterion_id), []).append(g)
    return [
        min(
            group,
            key=lambda g: (not g.adjudicated, g.annotator in unblinded, g.annotator, g.labeled_on),
        )  # fmt: skip
        for _, group in sorted(groups.items())
    ]


def labels_sha256(labels: list[GoldLabel]) -> str:
    rows = sorted(g.model_dump_json() for g in labels)
    return hashlib.sha256("\n".join(rows).encode("utf-8")).hexdigest()


def measure(pipeline, suite: Suite) -> dict:
    """Run the pipeline on the suite and score it on gold, as the runner scores a dev run."""
    tree, cases, labels, flags = inputs(suite)
    run_inputs = runner.Inputs(tree=suite.tree, cases=[suite.cases_file], red_flags=flags,
                               unblinded=suite.unblinded)  # fmt: skip
    decisions, _ = runner.decide_all("pipeline", cases, tree, run_inputs, client=pipeline.client,
                                     commit="0000000", pipeline=pipeline)  # fmt: skip
    block = runner.score("gold", decisions, cases, tree, labels, red_flags=flags,
                         unblinded=suite.unblinded)  # fmt: skip
    p = decisions[0].provenance
    return {
        "cases": len(cases),
        "labels_sha256": labels_sha256(labels),
        "versions": {**p.prompt_versions, **{f"model:{k}": v for k, v in p.models.items()}},
        "gated": {
            "span_validity": block["span_validity"]["point"],
            "evidence_recall": block["evidence_recall"]["overall"]["point"],
            "support_precision": block["support_precision"]["point"],
        },
        "metrics": block,
    }


def compare(current: dict, baseline: dict | None) -> list[str]:
    """Why the gate fails, or nothing if it passes."""
    problems = []
    validity = current["gated"]["span_validity"]
    if validity is None or validity < SPAN_VALIDITY_MIN:
        problems.append(f"span validity is {validity}, below {SPAN_VALIDITY_MIN:.2f}")
    if baseline is None:
        return problems
    for metric in GATED:
        now, before = current["gated"][metric], baseline["gated"][metric]
        if before is not None and (now is None or now < before - MAX_DROP):
            problems.append(f"{metric} fell from {before:.3f} on main to "
                            f"{'none' if now is None else f'{now:.3f}'}, more than "
                            f"{MAX_DROP} (PLAN.md §11.2)")  # fmt: skip
    return problems


def replay_pipeline(recorded: Path = RECORDED):
    """The pipeline on recorded outputs only: no network, no GPU, no weights."""
    from policylens.pipeline import Pipeline
    from policylens.retrieval.hybrid import HybridRetriever

    store = replay.Store(recorded / "models.json")
    vectors = replay.RecordedEmbeddingCache(recorded / "embeddings")
    retriever = HybridRetriever(replay.ReplayEmbedder(store), replay.ReplayReranker(store),
                                cache=vectors)  # fmt: skip
    return Pipeline(retriever, replay.ReplayNLI(store), client=replay_client(recorded))


def replay_client(recorded: Path = RECORDED):
    """The LLM client on recorded answers only: offline, so a miss fails instead of calling."""
    from policylens.llm import OpenRouterClient

    return OpenRouterClient(cache=replay.RecordedDiskCache(recorded / "llm"), offline=True)


def record(
    suite: Suite,
    recorded: Path = RECORDED,
    *,
    embedder=None,
    reranker=None,
    nli=None,
    llm_cache=None,
    embedding_cache=None,
    client_kwargs: dict | None = None,
) -> dict:
    """Track C machine only: run the live models on the suite, keeping every output, then
    check that the replay reproduces the live run exactly before replacing the recording.
    Returns the measurement. Tests pass fake models, caches and an HTTP transport."""
    from policylens.llm import OpenRouterClient
    from policylens.llm.cache import DiskCache
    from policylens.pipeline import Pipeline
    from policylens.retrieval.dense import EmbeddingCache
    from policylens.retrieval.hybrid import HybridRetriever

    if embedder is None:
        from policylens.retrieval.dense import SentenceTransformerEmbedder

        embedder = SentenceTransformerEmbedder()
    if reranker is None:
        from policylens.retrieval.rerank import CrossEncoderReranker

        reranker = CrossEncoderReranker()
    if nli is None:  # D-056: the verifier stage 2 gates with
        from policylens.verify.nli import gating_nli

        nli = gating_nli()
    fresh = recorded.with_name(recorded.name + ".new")
    if fresh.exists():
        shutil.rmtree(fresh)
    store = replay.Store(fresh / "models.json")
    tee = replay.TeeEmbeddingCache(embedding_cache or EmbeddingCache(),
                                   replay.RecordedEmbeddingCache(fresh / "embeddings"))  # fmt: skip
    retriever = HybridRetriever(replay.RecordingEmbedder(embedder, store),
                                replay.RecordingReranker(reranker, store), cache=tee)  # fmt: skip
    llm = replay.TeeDiskCache(llm_cache or DiskCache(), replay.RecordedDiskCache(fresh / "llm"))
    client = OpenRouterClient(cache=llm, offline=False, **(client_kwargs or {}))
    live = measure(Pipeline(retriever, replay.RecordingNLI(nli, store), client=client), suite)
    store.save()
    again = measure(replay_pipeline(fresh), suite)
    if again != live:
        raise RuntimeError("the replay doesn't reproduce the live run; nothing was replaced")
    old = recorded.with_name(recorded.name + ".old")
    if old.exists():
        shutil.rmtree(old)
    if recorded.exists():
        baseline = recorded / "baseline.json"
        if baseline.exists():
            shutil.copy2(baseline, fresh / "baseline.json")
        recorded.rename(old)
    fresh.rename(recorded)
    shutil.rmtree(old, ignore_errors=True)
    return live


def write_baseline(result: dict, recorded: Path = RECORDED) -> Path:
    path = recorded / "baseline.json"
    path.write_text(json.dumps(result, indent=1, sort_keys=True) + "\n", encoding="utf-8",
                    newline="\n")  # fmt: skip
    return path


def summary(result: dict, baseline: dict | None) -> str:
    lines = [f"fast suite: {result['cases']} gold validation cases, replayed"]
    for metric, now in result["gated"].items():
        before = baseline["gated"].get(metric) if baseline else None
        lines.append(f"  {metric:<18} {now if now is None else f'{now:.3f}'}"
                     + ("" if before is None else f"  (main: {before:.3f})"))  # fmt: skip
    if baseline and baseline.get("labels_sha256") != result["labels_sha256"]:
        lines.append("  the gold labels changed since main's baseline: if that is this change, "
                     "rewrite it here with `fast_gate.py baseline`")  # fmt: skip
    return "\n".join(lines)
