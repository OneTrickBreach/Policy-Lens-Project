"""Rebuild the logged baselines from a fresh clone, with one command (E9.3, WC1).

`scripts/reproduce.py` runs this. On any laptop, with no GPU and no API key, in seconds:
1. **The environment:** Python is the version `.python-version` pins; the machine is recorded,
   and the `uv.lock` hash must be the logged runs'.
2. **The data version:** every committed data file matches `data/data_version.json` (WC4).
3. **The split:** every case in the smoke subset's file is assigned to that partition in
   `data/splits/assignment.v1.json` (seeded, patient-level, `data/splits.py`), with its pool or
   as one of the partition's own spares.
4. **The three systems on each smoke-subset suite**, scored by the same runner and metrics:
   `evals/suites/reproduce.json`, validation's 40 silver-labeled cases, and
   `evals/suites/reproduce_gold.json`, its 40 gold-labeled cases (WC12, after the gold settle):
   - **B0**, keyword rules: it calls no model, so it runs as it is;
   - **B1**, one LLM call per case, and **PolicyLens**, the pipeline: the real code, with every
     model output replayed from the suite's recording (`evals/suites/repro/`,
     `evals/suites/repro-gold/`; eval/replay.py, D-046), recorded on the Track C machine.
     Their runs say so: `config.json`'s `replay` names the recording and its digest.
5. **The comparison:** each system's run must equal its logged run in `evals/results/`: the
   same input hashes, models, prompt versions, recording and lock file; every decision (but
   its timestamp and commit); and every number but the wall-clock timing.

It writes to `.cache/reproduce/` (git-ignored), replacing what an earlier check left, so it
can be run again and gives the same numbers. `--log` writes new runs to `evals/results/`, and
rewrites the README's baseline table and the results index from them (`write_tables`).

`record` (Track C machine only) runs B1 and PolicyLens with the live models, keeping every
output, checks that the replay gives the same decisions and numbers, and only then replaces
the recording.
"""

import hashlib
import json
import re
import shutil
from dataclasses import dataclass
from pathlib import Path

from policylens import config, repro
from policylens.data import splits
from policylens.eval import data_version, gate, replay, runner
from policylens.schemas import PARequest

SUITE = config.EVALS_DIR / "suites" / "reproduce.json"
GOLD_SUITE = config.EVALS_DIR / "suites" / "reproduce_gold.json"
SUITES = (SUITE, GOLD_SUITE)  # what the one command checks, in this order
RECORDED = config.EVALS_DIR / "suites" / "repro"
WORK = config.CACHE_DIR / "reproduce"  # git-ignored
SYSTEMS = ("b0", "b1", "pipeline")
REPLAYED = ("b1", "pipeline")
TITLES = {"b0": "B0, keyword rules", "b1": "B1, one LLM call per case (replayed)",
          "pipeline": "PolicyLens pipeline (replayed)"}  # fmt: skip
POOL_NOTES = {
    "silver": "validation's 40 silver cases, labeled from the generator",
    "gold": "validation's 40 gold cases, labeled by people",
}
# What must match a logged run: everything metrics.json holds but cost and latency, which
# are wall-clock seconds.
NOT_COMPARED = ("cost_and_latency",)
SAME_CONFIG = ("system", "tree_sha256", "red_flags", "inputs", "models", "prompt_versions",
               "cases", "pools", "labels_kept", "replay")  # fmt: skip
REFRESH = ("record the reproduce suite again on the Track C machine: "
           "uv run python scripts/reproduce.py record, then --log")  # fmt: skip


@dataclass(frozen=True)
class Suite:
    cases_file: Path
    pool: str
    labels_file: Path
    tree: Path
    red_flags_file: Path
    b0_rules: Path
    logged: dict  # system -> its logged run folder (repo-relative), or None
    recording: Path = RECORDED  # B1's and the pipeline's recorded model outputs
    # Annotators who saw the generation manifests (D-033): a blind annotator's spans first
    unblinded: tuple[str, ...] = ()
    path: Path | None = None  # the suite file, which --log rewrites

    @classmethod
    def load(cls, path: Path = SUITE) -> "Suite":
        d = json.loads(Path(path).read_text(encoding="utf-8"))
        root = config.REPO_ROOT
        return cls(cases_file=root / d["cases_file"], pool=d["pool"],
                   labels_file=root / d["labels_file"], tree=root / d["tree"],
                   red_flags_file=root / d["red_flags_file"], b0_rules=root / d["b0_rules"],
                   logged=d.get("logged", {}),
                   recording=root / d.get("recording", "evals/suites/repro"),
                   unblinded=tuple(d.get("unblinded", ())), path=Path(path))  # fmt: skip


def suites() -> list["Suite"]:
    """Every suite the one command checks."""
    return [Suite.load(p) for p in SUITES]


def inputs(suite: Suite) -> runner.Inputs:
    flags = runner.red_flags_from_file(suite.red_flags_file, suite.tree)
    return runner.Inputs(tree=suite.tree, cases=[suite.cases_file], red_flags=flags,
                         labels={suite.pool: suite.labels_file}, b0_rules=suite.b0_rules,
                         pools=[suite.pool], unblinded=list(suite.unblinded))  # fmt: skip


def recording_digest(recorded: Path) -> str:
    """One SHA-256 over the recording: every file's path and contents, in path order."""
    h = hashlib.sha256()
    for f in sorted(p for p in Path(recorded).rglob("*") if p.is_file()):
        h.update(f.relative_to(recorded).as_posix().encode("utf-8") + b"\0")
        h.update(hashlib.sha256(f.read_bytes()).digest())
    return h.hexdigest()


def _repo_rel(path: Path) -> str:
    path = Path(path).resolve()
    try:
        return path.relative_to(Path(config.REPO_ROOT).resolve()).as_posix()
    except ValueError:
        return path.as_posix()


# ---- The checks before any run ----------------------------------------------------------------


def check_environment() -> tuple[str, list[str]]:
    ok, running = repro.python_matches()
    env = repro.environment()
    line = (f"Python {env['python']} on {env['os']} {env['machine']}; "
            f"uv.lock {str(env['uv_lock_sha256'])[:12]}")  # fmt: skip
    return line, [] if ok else [f"Python {running} runs this, but .python-version pins another"]


def check_data() -> tuple[str, list[str]]:
    found = data_version.problems()
    n = len((data_version.read() or {}).get("files", {}))
    return f"{n} committed data files match data/data_version.json", found


def check_split(suite: Suite, assignments=None) -> tuple[str, list[str]]:
    """Every case in the smoke subset's file sits in that partition in the committed split,
    with its pool. The partition is the file's name (validation.jsonl). A case may also be one
    of the partition's own spares: a rejected case's slot is filled by the same partition's
    next spare, never by another partition's patient (docs/specs/cases-splits.md)."""
    partition = suite.cases_file.stem
    rows = runner.refuse_holdout(suite.cases_file).read_text(encoding="utf-8").splitlines()
    cases = [PARequest.model_validate_json(r) for r in rows if r.strip()]
    assigned = {a.case_id: a for a in (splits.load() if assignments is None else assignments)}
    wrong, spares = [], 0
    for c in cases:
        a = assigned.get(c.case_id)
        if a is None or a.partition != partition or a.pool not in (c.pool, "spare"):
            wrong.append(c.case_id)
        elif a.pool == "spare":
            spares += 1
    line = (f"{len(cases)} {partition} cases, each assigned to {partition} in "
            f"data/splits/assignment.v1.json (seed {splits.SEED}), patient-level; "
            f"{spares} are {partition}'s own spares, filling rejected slots")  # fmt: skip
    return line, [f"cases not where the split puts them: {wrong[:3]}"] if wrong else []


# ---- Runs -------------------------------------------------------------------------------------


def run(system: str, suite: Suite, out_root: Path, *, name: str, recorded: Path | None = None,
        client=None, pipeline=None) -> Path:  # fmt: skip
    """One system on the smoke subset. B1 and the pipeline replay `recorded` unless a live
    client or pipeline is passed (record); a replayed run names its recording."""
    recorded = Path(recorded or suite.recording)
    replayed = None
    if system == "b1" and client is None:
        client, replayed = gate.replay_client(recorded), recorded
    if system == "pipeline" and pipeline is None:
        pipeline, replayed = gate.replay_pipeline(recorded), recorded
    source = None
    if replayed is not None:
        source = {"recording": _repo_rel(replayed), "sha256": recording_digest(replayed),
                  "note": "every model output replayed from this recording; cost_and_latency "
                          "is the replay's timing, not the models'"}  # fmt: skip
    return runner.run(system, inputs(suite), name=name, out_root=out_root, client=client,
                      pipeline=pipeline, replay=source)  # fmt: skip


def _read(folder: Path, name: str) -> dict:
    return json.loads((Path(folder) / name).read_text(encoding="utf-8"))


def numbers(folder: Path) -> dict:
    """A run's numbers: metrics.json without its wall-clock seconds."""
    return {k: v for k, v in _read(folder, "metrics.json").items() if k not in NOT_COMPARED}


def decisions(folder: Path) -> list[dict]:
    """A run's decisions without what differs on every run: when, and at which commit."""
    out = []
    for line in (Path(folder) / "decisions.jsonl").read_text(encoding="utf-8").splitlines():
        d = json.loads(line)
        d["provenance"] = {k: v for k, v in d["provenance"].items()
                           if k not in ("created_at", "git_sha")}  # fmt: skip
        out.append(d)
    return out


def compare(folder: Path, logged: Path) -> list[str]:
    """Why a run doesn't reproduce a logged one, or nothing."""
    if not (Path(logged) / "metrics.json").exists():
        return [f"its logged run {_repo_rel(logged)} isn't there"]
    out = []
    now, then = _read(folder, "config.json"), _read(logged, "config.json")
    for k in SAME_CONFIG:
        if now.get(k) != then.get(k):
            out.append(f"its {k} differ from the logged run's")
    lock = (now.get("environment") or {}).get("uv_lock_sha256")
    if lock != (then.get("environment") or {}).get("uv_lock_sha256"):
        out.append("its uv.lock differs from the logged run's: not the same environment")
    if decisions(folder) != decisions(logged):
        out.append("its decisions differ from the logged run's")
    if numbers(folder) != numbers(logged):
        out.append("its numbers differ from the logged run's")
    return out


def _frac(p: dict) -> str:
    return f"{p['successes']}/{p['n']}"


def _rate(p: dict) -> str:
    return "n/a" if p["point"] is None else f"{p['point']:.3f} ({_frac(p)})"


def headline(folder: Path, pool: str) -> str:
    m = _read(folder, "metrics.json")["pools"][pool]
    return (f"coverage {_frac(m['coverage'])}, decision accuracy "
            f"{_frac(m['decision_accuracy']['overall'])}, evidence recall "
            f"{_rate(m['evidence_recall']['overall'])}, support precision "
            f"{_rate(m['support_precision']).replace('n/a', 'n/a (no stage 2)')}")  # fmt: skip


def check(suite: "Suite | list[Suite]", *, work: Path | None = None,
          recorded: Path | None = None,
          systems=SYSTEMS) -> tuple[list[str], list[str]]:  # fmt: skip
    """Every check and every system, on each suite, compared with its logged run. Returns
    (report lines, problems). `recorded` overrides the recording (tests, one suite)."""
    many = isinstance(suite, (list, tuple))
    group = _group(suite)
    lines, problems = [], []
    checks = [("Environment", check_environment()), ("Data version", check_data())]
    split_files = []
    for s in group:
        if s.cases_file not in split_files:
            split_files.append(s.cases_file)
            checks.append(("Split", check_split(s)))
    for title, (line, found) in checks:
        lines.append(f"{title}: {line}" + ("" if not found else "  FAILED"))
        problems += [f"{title}: {p}" for p in found]
    out_root = Path(work or WORK) / "check"
    shutil.rmtree(out_root, ignore_errors=True)
    for n, s in enumerate(group):
        if many:
            lines.append(f"\n{s.pool.capitalize()} labels ({POOL_NOTES.get(s.pool, s.pool)}):")
        tag = f"{s.pool}: " if many else ""
        for system in systems:
            folder = run(system, s, out_root / f"{n}-{s.pool}", name=system, recorded=recorded)
            logged = s.logged.get(system)
            if not logged:
                lines.append(f"{TITLES[system]}: {headline(folder, s.pool)}  (no logged run)")
                problems.append(f"{tag}{system}: the suite names no logged run to compare with")
                continue
            found = compare(folder, config.REPO_ROOT / logged)
            mark = "matches" if not found else "DIFFERS from"
            lines.append(f"{TITLES[system]}: {headline(folder, s.pool)}\n    {mark} {logged}")
            problems += [f"{tag}{system}: {p}" for p in found]
    return lines, problems


def log(suite: Suite, *, work: Path | None = None, recorded: Path | None = None,
        systems=SYSTEMS, suffix: str = "") -> dict:  # fmt: skip
    """Run every system, then move each folder into evals/results/ as a logged run.
    - Refused on a dirty tree (a logged run names the commit that produced it), or when the
      data version or the split check fails.
    - All of them run before any is moved, outside the tree, so no run sees another's new
      folder as an uncommitted change and records itself as dirty."""
    if runner._dirty():
        raise RuntimeError("the tree has uncommitted changes: commit them, then log, so each "
                           "logged run names the commit that produced it")  # fmt: skip
    if suffix and not re.fullmatch(r"-[A-Za-z0-9._-]+", suffix):
        raise ValueError(f"suffix {suffix!r}: a leading '-' then letters, digits, '.', '_', '-'")
    if found := check_data()[1] + check_split(suite)[1]:
        raise RuntimeError(f"not logged, the checks fail first: {found[:3]}")
    out_root = Path(work or WORK) / "log"
    shutil.rmtree(out_root, ignore_errors=True)
    folders = {system: run(system, suite, out_root, recorded=recorded,
                           name=f"{system}-validation-{suite.pool}{suffix}")
               for system in systems}  # fmt: skip
    if taken := [f.name for f in folders.values() if (config.RESULTS_DIR / f.name).exists()]:
        raise FileExistsError(f"{taken} exist in evals/results/; a logged run is never overwritten")
    logged = {}
    for system, folder in folders.items():
        dest = config.RESULTS_DIR / folder.name
        shutil.move(str(folder), str(dest))
        logged[system] = dest.relative_to(config.REPO_ROOT).as_posix()
    return logged


# ---- The tables the docs show, written from the logged runs ---------------------------------

ROW_TITLES = {"b0": "**B0**, keyword rules, no model", "b1": "**B1**, BM25 and one LLM call",
              "pipeline": "**PolicyLens**"}  # fmt: skip


def _group(suite) -> list["Suite"]:
    return list(suite) if isinstance(suite, (list, tuple)) else [suite]


def baseline_table(suite: "Suite | list[Suite]") -> str:
    """The README's table of the logged runs' headline numbers: per suite, per system."""
    rows = ["| System | Labels | Coverage | Decision accuracy | Evidence recall "
            "| Support precision | Logged run |", "|---|---|---|---|---|---|---|"]  # fmt: skip
    for s in _group(suite):
        for system in SYSTEMS:
            folder = s.logged[system]
            m = _read(config.REPO_ROOT / folder, "metrics.json")["pools"][s.pool]
            support = _rate(m["support_precision"]).replace("n/a", "n/a (no stage 2)")
            cells = [ROW_TITLES[system], s.pool, _frac(m["coverage"]),
                     _frac(m["decision_accuracy"]["overall"]),
                     _rate(m["evidence_recall"]["overall"]), support, f"`{folder}`"]  # fmt: skip
            rows.append("| " + " | ".join(cells) + " |")
    return "\n".join(rows)


def current_runs(suite: "Suite | list[Suite]") -> str:
    """The results index's table of the current runs."""
    rows = ["| Run | System | Labels | Logged at | Replayed from |", "|---|---|---|---|---|"]
    for s in _group(suite):
        for system in SYSTEMS:
            c = _read(config.REPO_ROOT / s.logged[system], "config.json")
            source = (f"`{c['replay']['recording']}`" if c.get("replay")
                      else "(no model to replay)")  # fmt: skip
            state = "dirty" if c["git_dirty"] else "clean"
            cells = [f"`{Path(s.logged[system]).name}`", ROW_TITLES[system], s.pool,
                     f"`{c['git_sha'][:7]}`, {state}", source]  # fmt: skip
            rows.append("| " + " | ".join(cells) + " |")
    return "\n".join(rows)


def _block(name: str) -> re.Pattern:
    return re.compile(rf"(<!-- BEGIN {name} -->\n)(.*?)(\n<!-- END {name} -->)", re.S)


def block(path: Path, name: str) -> str:
    m = _block(name).search(Path(path).read_text(encoding="utf-8"))
    if not m:
        raise ValueError(f"{path.name} has no {name} block")
    return m.group(2)


def write_block(path: Path, name: str, text: str) -> None:
    old = Path(path).read_text(encoding="utf-8")
    new, n = _block(name).subn(lambda m: m.group(1) + text + m.group(3), old)
    if n != 1:
        raise ValueError(f"{path.name} needs exactly one {name} block")
    Path(path).write_text(new, encoding="utf-8", newline="\n")


def write_tables(suite: "Suite | list[Suite]") -> None:
    """The README's baseline table and the results index's current runs, from the suite's
    logged runs. A test holds both to them, so a re-log can't leave the docs stale."""
    write_block(config.REPO_ROOT / "README.md", "BASELINES", baseline_table(suite))
    write_block(config.RESULTS_DIR / "README.md", "CURRENT RUNS", current_runs(suite))


def record(suite: Suite, *, work: Path | None = None, recorded: Path | None = None, embedder=None,
           reranker=None, nli=None, llm_cache=None, embedding_cache=None,
           client_kwargs: dict | None = None) -> dict:  # fmt: skip
    """Track C machine: B1 and the pipeline with the live models, keeping every output; then
    the replay must give the same decisions and numbers before the recording is replaced.
    Returns each system's numbers. Tests pass fakes."""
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
    work, recorded = Path(work or WORK), Path(recorded or suite.recording)
    fresh = recorded.with_name(recorded.name + ".new")
    shutil.rmtree(fresh, ignore_errors=True)
    store = replay.Store(fresh / "models.json")
    llm = replay.TeeDiskCache(llm_cache or DiskCache(), replay.RecordedDiskCache(fresh / "llm"))
    client = OpenRouterClient(cache=llm, offline=False, **(client_kwargs or {}))
    kept = replay.RecordedEmbeddingCache(fresh / "embeddings")
    vectors = replay.TeeEmbeddingCache(embedding_cache or EmbeddingCache(), kept)
    retriever = HybridRetriever(replay.RecordingEmbedder(embedder, store),
                                replay.RecordingReranker(reranker, store),
                                cache=vectors)  # fmt: skip
    live_pipeline = Pipeline(retriever, replay.RecordingNLI(nli, store), client=client)
    live_root, again_root = work / "record-live", work / "record-replay"
    for d in (live_root, again_root):
        shutil.rmtree(d, ignore_errors=True)
    live = {"b1": run("b1", suite, live_root, name="b1", client=client),
            "pipeline": run("pipeline", suite, live_root, name="pipeline",
                            pipeline=live_pipeline)}  # fmt: skip
    store.save()
    for system, folder in live.items():
        again = run(system, suite, again_root, name=system, recorded=fresh)
        if numbers(again) != numbers(folder) or decisions(again) != decisions(folder):
            raise RuntimeError(f"{system}: the replay doesn't reproduce the live run; nothing "
                               "was replaced")  # fmt: skip
    old = recorded.with_name(recorded.name + ".old")
    shutil.rmtree(old, ignore_errors=True)
    if recorded.exists():
        recorded.rename(old)
    fresh.rename(recorded)
    shutil.rmtree(old, ignore_errors=True)
    return {system: numbers(folder) for system, folder in live.items()}
