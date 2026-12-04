"""A13.1: one dev case at the showcase, the one the originator names on the day.

Specification §7: "The originator picks the cases and citations on the day, from the dev pool,
without seeing them in advance." Nothing here picks, lists or suggests a case.

    uv run --extra serve python scripts/demo_case.py CASE_ID
    uv run --extra serve --extra track-c python scripts/demo_case.py CASE_ID --live

It finds the case in the frozen system's logged runs on the dev pool (`LOGGED`): C11.1's
advisory arms, which decided every validation and dev-test case, and the adversarial pool's
run, which decided B10.1's 35 scored copies (acceptance criterion 5). It writes the case's
review page to `.cache/demo/<case>.html` (git-ignored), opens it, and prints the outcome, the
records requested and each rule's status. It prints no label.

Every decision is shown as stage 2 advisory, the mode read 2 reports (D-064). A gated logged
decision (the adversarial run's) is made advisory from its own criterion results, as read 2
makes it (`eval.holdout.advisory`); none of that run's decisions approved, so no outcome moves.

`--live` runs the frozen pipeline on the case again, advisory, as the service's `--live` does
(`api.app.pipeline_decider`; GPU and weights, so the Track C machine). The LLM cache answers
the calls it holds, so a logged case comes out as logged unless a call is new, and the script
says whether it does. A case no logged run decided (a train case, or a dropped copy) needs
`--live`.

Dev cases only: it reads `data/cases/dev/` and the logged runs, never a holdout file (D-008).
"""

import argparse
import json
import sys
import webbrowser
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from policylens.api import app as api
from policylens.api import report
from policylens.config import CASES_DEV_DIR, CRITERIA_DIR, REPO_ROOT
from policylens.eval import holdout
from policylens.eval.runner import refuse_holdout
from policylens.schemas import CriteriaTree, Decision, PARequest

RESULTS = REPO_ROOT / "evals" / "results"
LOGGED = (  # the frozen system (F3/policylens) on the dev pool
    "2026-11-25-stage2-ablation-validation-silver-advisory",
    "2026-11-25-stage2-ablation-validation-gold-advisory",
    "2026-11-25-stage2-ablation-dev-test-advisory",
    "2026-12-03-pipeline-adversarial",
)
CASE_FILES = ("validation.jsonl", "dev-test.jsonl", "adversarial.jsonl", "train.jsonl")
TREE = CRITERIA_DIR / "criteria_tree.v1.json"
RED_FLAGS = CRITERIA_DIR / "red_flags.v1.json"
OUT = REPO_ROOT / ".cache" / "demo"


@dataclass(frozen=True)
class Logged:
    run: str
    case: PARequest
    decision: Decision
    tree: CriteriaTree
    red_flags: tuple[str, ...]


def _find(path: Path, case_id: str, model):
    for line in refuse_holdout(path).read_text(encoding="utf-8").splitlines():
        if line.strip() and json.loads(line).get("case_id") == case_id:
            return model.model_validate_json(line)
    return None


def logged(case_id: str, runs=LOGGED, results: Path = RESULTS, root: Path = REPO_ROOT):
    """The case's decision in the first logged run that holds one, with the case and the tree
    from the files that run recorded (each checked against its SHA-256), or None."""
    for name in runs:
        folder = Path(results) / name
        decision = _find(folder / "decisions.jsonl", case_id, Decision)
        if decision is None:
            continue
        config = json.loads((folder / "config.json").read_text(encoding="utf-8"))
        inputs = config["inputs"]
        case = None
        for n, sha in sorted(inputs.items()):
            if case is None and PurePosixPath(n).parts[:2] == api.CASES_PREFIX:
                case = _find(api._recorded(root, n, sha), case_id, PARequest)
        trees = [n for n in inputs if api.TREE_FILE.fullmatch(n)]
        if case is None or len(trees) != 1:
            raise ValueError(f"{name} decided {case_id}, but its recorded files don't hold the "
                             "case and one tree")  # fmt: skip
        text = api._recorded(root, trees[0], inputs[trees[0]]).read_text(encoding="utf-8")
        return Logged(name, case, decision, CriteriaTree.model_validate_json(text),
                      tuple(config.get("red_flags") or ()))  # fmt: skip
    return None


def dev_case(case_id: str, cases_dir: Path = CASES_DEV_DIR) -> PARequest | None:
    """The case from the dev case files, for a live run of a case no logged run decided."""
    for name in CASE_FILES:
        if (case := _find(Path(cases_dir) / name, case_id, PARequest)) is not None:
            return case
    return None


def advisory(decision: Decision, tree: CriteriaTree, red_flags) -> Decision:
    """The decision as stage 2 advisory makes it (D-064). Rule 5's threshold can't matter:
    advisory escalates every would-be approval."""
    if report.stage2_mode(decision) == report.ADVISORY:
        return decision
    return holdout.advisory(decision, tree, red_flags=list(red_flags), threshold=None)


def summary(d: Decision, tree: CriteriaTree) -> list[str]:
    """What the page's banner says, as lines: the outcome, the records asked for, each rule."""
    lines = [f"Outcome: {report.OUTCOMES[d.outcome][0]} ({d.outcome}), stage 2 "
             f"{report.stage2_mode(d) or 'not recorded'}"]  # fmt: skip
    for m in d.missing_documentation:
        lines.append(f"  records requested: {m.criterion_id}: {m.description}")
    status = {r.criterion_id: r.status for r in d.criterion_results}
    lines += [f"  {leaf.id}: {report.STATUS[status[leaf.id]]}" for leaf in tree.leaves()]
    return lines


def differences(a: Decision, b: Decision) -> list[str]:
    """Where two decisions on the same case differ: the outcome, and each rule's status."""
    out = [f"outcome {a.outcome} / {b.outcome}"] if a.outcome != b.outcome else []
    theirs = {r.criterion_id: r.status for r in b.criterion_results}
    out += [f"{r.criterion_id} {r.status} / {theirs.get(r.criterion_id)}"
            for r in a.criterion_results if theirs.get(r.criterion_id) != r.status]  # fmt: skip
    return out


def main(argv=None, *, find=logged, find_dev=dev_case, decider=None, out_dir: Path = OUT,
         tree_file: Path = TREE, red_flags_file: Path = RED_FLAGS,
         open_page=webbrowser.open) -> int:  # fmt: skip
    """`find`, `find_dev`, `decider`, the two criteria files and `open_page` stand in for the
    logged runs, the case files, the live pipeline, the frozen tree and the browser (tests pass
    their own)."""
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("case_id", help="the dev case the originator names")
    p.add_argument("--live", action="store_true",
                   help="run the frozen pipeline on it again (the Track C machine)")  # fmt: skip
    p.add_argument("--no-open", action="store_true", help="write the page without opening it")
    a = p.parse_args(argv)

    found = find(a.case_id)
    if found is not None:
        case, tree, flags = found.case, found.tree, found.red_flags
        shown = advisory(found.decision, tree, flags)
        print(f"{a.case_id}: logged in {found.run}")
    elif a.live and (case := find_dev(a.case_id)) is not None:
        tree = CriteriaTree.model_validate_json(Path(tree_file).read_text(encoding="utf-8"))
        flags = tuple(json.loads(Path(red_flags_file).read_text(encoding="utf-8"))["red_flags"])
        shown = None
        print(f"{a.case_id}: no logged run decided it")
    else:
        why = "" if a.live else " (a train case, or a dropped copy, needs --live)"
        print(f"{a.case_id} isn't a dev case any logged run decided{why}.", file=sys.stderr)
        return 1

    if a.live:
        decider = decider or api.pipeline_decider(tree_file, flags, advisory=True)
        live = decider(case)
        if shown is not None:
            diff = differences(live, shown)
            print("Live: the same as logged." if not diff else f"Live: differs from the logged "
                  f"decision in {len(diff)}: {'; '.join(diff)}")  # fmt: skip
        shown = live

    page = report.render(shown, case, tree, list(flags))
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{a.case_id}.html"
    path.write_text(page, encoding="utf-8", newline="\n")
    print("\n".join(summary(shown, tree)))
    print(f"Page: {path}")
    if not a.no_open:
        open_page(path.resolve().as_uri())
    return 0


if __name__ == "__main__":
    sys.exit(main())
