"""A10.1: the FastAPI service (PLAN.md §5, "Serving"). It serves one logged run, read-only: each
case's Decision, and the same Decision as a PAS-shaped ClaimResponse (A9.1, D-051). On the
Track C machine it can also decide one of the run's own cases live (`--live`). A11.1 adds the
review report's pages and the reviewer's overrides, appended to a review log outside the run
(`api/report.py`, `api/overrides.py`, D-061).

    uv run --extra serve python -m policylens.api.app --run evals/results/<run>
    uv run --extra serve --extra track-c python -m policylens.api.app --run <run> --live

`--run` defaults to $POLICYLENS_RUN, which A11.2's container sets (infra/Dockerfile,
docs/specs/deploy.md).

Pages: GET / (the cases and how to review them), GET /cases/{case_id} (the review report),
GET /log (the review log). JSON: GET /health, GET /cases, GET /cases/{case_id}/decision,
GET /cases/{case_id}/claim-response, GET /overrides, POST /cases/{case_id}/overrides (a form
or JSON), and POST /cases/{case_id}/decide (501 without --live).

Guards, all checked before anything is served (docs/specs/api.md, D-059):
- never a holdout read's folder or config, a holdout path or a holdout case (D-008);
- the cases are the files the run recorded, matched by SHA-256, so every quote's offsets index
  the text the run read (D-016);
- exactly one decision per case the run kept, under the run's tree.
There is no denial to serve (D-001): the schemas hold none, and the PAS mapping certifies (A1)
or pends (A4) only. A live decision runs only on a case of the run, all synthetic, so no other
text reaches an LLM (D-017). Live decisions take the run's stage-2 mode, so on an advisory run
(D-064) none can auto-approve. They run one at a time, and only while they come from the
run's own pipeline: the first that doesn't (another tree, model or prompt version than the
logged decision's) turns live decisions off for the session (409).
"""

import argparse
import hashlib
import json
import os
import re
import sys
import threading
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from urllib.parse import parse_qs, quote

from fastapi import FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

from policylens import decide
from policylens.api import overrides as ov
from policylens.api import pas, report
from policylens.config import REPO_ROOT
from policylens.criteria import tree as tree_mod
from policylens.eval.runner import refuse_holdout
from policylens.schemas import CriteriaTree, Decision, PARequest, Provenance

API_VERSION = "api-v1"
# eval/holdout.py writes each read to `evals/results/<date>-<read>/`. That folder is refused by
# its name, before any file in it is opened, and by its config's keys as well.
READ_FOLDER = re.compile(r"\d{4}-\d{2}-\d{2}-read-\d+")
READ_KEYS = ("read", "holdout_files")  # only a holdout read's config.json has them
CASES_PREFIX = ("data", "cases")  # the runner records inputs repo-relative (runner._portable)
TREE_FILE = re.compile(r"data/criteria/criteria_tree\.v\d+\.json")
NOT_LIVE = ("Live decisions run only on the Track C machine (--live). This service serves the "
            "logged run's decisions.")  # fmt: skip
OVERRIDE_BODY_MAX = 16_384  # bytes: a criterion ID, a status and a reason of at most 1,000 chars
LOG_REFUSED = ("evals", "data")  # the logged runs and the data are never written by the service
RUN_ENV = "POLICYLENS_RUN"  # the run to serve when --run isn't given (A11.2's container)
FORM, JSON_BODY = "application/x-www-form-urlencoded", "application/json"

Decider = Callable[[PARequest], Decision]


class RunRefused(ValueError):
    """The run can't be served. Nothing of it has been served."""


@dataclass(frozen=True)
class ServedRun:
    """One logged run, checked: its cases and their decisions, keyed by case ID."""

    name: str
    system: str
    git_sha: str
    created_at: str
    tree_sha256: str
    red_flags: tuple[str, ...]
    cases: Mapping[str, PARequest]
    decisions: Mapping[str, Decision]
    root: Path  # what the recorded input paths are relative to
    tree_input: tuple[str, str] | None  # the tree file the run recorded, and its SHA-256
    plugin: bool  # another row's model ran in it (runner._plugin)
    folder: Path  # the run's own folder, which the service never writes
    tree: CriteriaTree | None  # that tree file, read and checked against the decisions' tree


def _refuse_holdout(path: Path) -> Path:
    try:
        return refuse_holdout(path)
    except PermissionError as e:
        raise RunRefused(str(e)) from None


def _recorded(root: Path, name: str, sha256: str) -> Path:
    """An input file the run recorded, once it is known to be safe to open and unchanged."""
    path = _refuse_holdout(root / PurePosixPath(name))  # before the file is opened
    if not path.is_file():
        raise RunRefused(f"{name}: the run recorded it, but it isn't here")
    if hashlib.sha256(path.read_bytes()).hexdigest() != sha256:
        raise RunRefused(f"{name} changed since the run (its SHA-256 differs), so the decisions' "
                         "offsets may not index its text")  # fmt: skip
    return path


def _jsonl(path: Path, model) -> list:
    lines = path.read_text(encoding="utf-8").splitlines()
    return [model.model_validate_json(x) for x in lines if x.strip()]


def load_run(run_dir: Path, root: Path = REPO_ROOT) -> ServedRun:
    """A logged run's folder (`evals/results/<run>/`, eval/runner.py), checked as the module
    says. Raises RunRefused on the first guard that fails."""
    run_dir = Path(run_dir)
    if READ_FOLDER.fullmatch(run_dir.resolve().name):
        raise RunRefused(f"{run_dir.name} is a holdout read, which is never served (D-008)")
    run_dir = _refuse_holdout(run_dir)
    if not (run_dir / "config.json").is_file():
        raise RunRefused(f"{run_dir}: no config.json, so it isn't a logged run")
    if not (run_dir / "decisions.jsonl").is_file():
        raise RunRefused(f"{run_dir.name} has no decisions.jsonl: it decided no case")
    config = json.loads((run_dir / "config.json").read_text(encoding="utf-8"))
    if held := [k for k in READ_KEYS if k in config]:
        raise RunRefused(f"{run_dir.name}: its config is a holdout read's ({held[0]!r}), which "
                         "is never served (D-008)")  # fmt: skip
    inputs: dict[str, str] = config.get("inputs") or {}
    case_files = sorted(n for n in inputs if PurePosixPath(n).parts[:2] == CASES_PREFIX)
    if not case_files:
        raise RunRefused(f"{run_dir.name} records no case file under data/cases/")
    cases: dict[str, PARequest] = {}
    for name in case_files:
        for case in _jsonl(_recorded(root, name, inputs[name]), PARequest):
            if case.split != "dev":
                raise RunRefused(f"{name}: {case.case_id} is a {case.split} case (D-008)")
            if case.case_id in cases:
                raise RunRefused(f"case {case.case_id} appears twice in the run's cases")
            cases[case.case_id] = case
    if pools := config.get("pools"):  # the runner kept only these pools' cases
        cases = {k: c for k, c in cases.items() if c.pool in pools}
    decisions: dict[str, Decision] = {}
    for d in _jsonl(run_dir / "decisions.jsonl", Decision):
        if d.case_id not in cases:
            raise RunRefused(f"a decision for {d.case_id}, which isn't among the run's cases")
        if d.case_id in decisions:
            raise RunRefused(f"two decisions for {d.case_id}")
        if d.provenance.tree_sha256 != config.get("tree_sha256"):
            raise RunRefused(f"{d.case_id}'s decision was made under another tree")
        decisions[d.case_id] = d
    if undecided := sorted(set(cases) - set(decisions)):
        raise RunRefused(f"{len(undecided)} of the run's cases have no decision, e.g. "
                         f"{undecided[0]}")  # fmt: skip
    if len(decisions) != config.get("cases"):
        raise RunRefused(f"{len(decisions)} decisions, but the run records {config.get('cases')}")
    tree = next(((n, inputs[n]) for n in sorted(inputs) if TREE_FILE.fullmatch(n)), None)
    criteria = None
    if tree is not None:  # the review pages show it, so it must be the decisions' own tree
        criteria = tree_mod.load_tree(_recorded(root, *tree))
        if decide.tree_sha256(criteria) != config.get("tree_sha256"):
            raise RunRefused(f"{tree[0]} isn't the tree the run's decisions were made under")
    return ServedRun(name=config["name"], system=config["system"], git_sha=config["git_sha"],
                     created_at=config["created_at"], tree_sha256=config["tree_sha256"],
                     red_flags=tuple(config.get("red_flags") or ()), cases=cases,
                     decisions=decisions, root=root, tree_input=tree,
                     plugin=bool(config.get("plugin")), folder=run_dir.resolve(),
                     tree=criteria)  # fmt: skip


def override_log(run: ServedRun, path: Path | None = None) -> ov.OverrideLog:
    """The review log for `run`: `path`, else $POLICYLENS_OVERRIDE_LOG, else
    `.cache/overrides/<run>.jsonl` (git-ignored). Never inside the run, the logged runs or the
    data, and never a holdout path (D-008, D-059)."""
    raw = path or os.environ.get(ov.ENV) or run.root / ".cache" / "overrides" / f"{run.name}.jsonl"
    log = _refuse_holdout(Path(raw)).resolve()
    guarded = [run.folder] + [(run.root / d).resolve() for d in LOG_REFUSED]
    if any(log == g or g in log.parents for g in guarded):
        raise RunRefused(f"{log}: the review log is never kept with the runs or the data")
    return ov.OverrideLog(log)


async def _body(request: Request, limit: int = OVERRIDE_BODY_MAX) -> bytes:
    """The request's body, refused (413) once it passes `limit` bytes: by its Content-Length
    before any of it is read, else while it is read, so no more than `limit` is ever held."""
    declared = request.headers.get("content-length")
    if declared is not None:
        if not declared.strip().isdigit():
            raise HTTPException(400, "Content-Length isn't a number")
        if int(declared) > limit:
            raise HTTPException(413, f"an override is at most {limit} bytes")
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > limit:
            raise HTTPException(413, f"an override is at most {limit} bytes")
    return bytes(body)


def live_decider(run: ServedRun) -> Decider:
    """PolicyLens on the local models (Track C machine: GPU and weights), deciding the run's own
    cases with the run's tree and red flags. Refused for a run of another system or another
    row's scorer, whose decisions it wouldn't reproduce.

    A live decision takes the served run's stage-2 mode: advisory on an advisory run (D-064),
    so a live case can't auto-approve either, and it compares with the logged decision mode for
    mode (`pipeline_decider`)."""
    if run.system != "pipeline" or run.plugin:
        what = "another row's model" if run.plugin else f"a {run.system} run"
        raise RunRefused(f"--live runs PolicyLens itself, but {run.name} is {what}")
    if run.tree_input is None:
        raise RunRefused(f"{run.name} records no criteria tree")
    advisory = report.run_mode(run.decisions.values()) == report.ADVISORY
    return pipeline_decider(_recorded(run.root, *run.tree_input), run.red_flags, advisory=advisory)


def pipeline_decider(tree_path: Path, red_flags: Sequence[str], *, advisory: bool) -> Decider:
    """The frozen PolicyLens on the local models (Track C machine), with this tree and these red
    flags, checked against the freeze record. The pipeline gates (D-056); with `advisory`, each
    decision is made advisory from its own criterion results, as read 2 makes it
    (`eval.holdout.advisory`), so none auto-approves."""
    from policylens.baselines import git_sha
    from policylens.eval import runner

    tree = CriteriaTree.model_validate_json(Path(tree_path).read_text(encoding="utf-8"))
    flags = list(red_flags)
    decide.check_red_flags(tree, flags)
    runner.check_frozen(tree, flags, runner.FROZEN)
    pipeline = runner.default_pipeline(runner.Inputs(tree=Path(tree_path), cases=[],
                                                     red_flags=flags))  # fmt: skip
    commit = git_sha()

    def decide_one(case: PARequest) -> Decision:
        d = pipeline.decide_case(case, tree, red_flags=flags, commit=commit).decision
        if advisory and report.stage2_mode(d) != report.ADVISORY:
            from policylens.eval import holdout

            d = holdout.advisory(d, tree, red_flags=flags, threshold=pipeline.threshold)
        return d

    return decide_one


def pipeline_differences(logged: Provenance, live: Provenance) -> list[str]:
    """Where the live pipeline differs from the one that made the logged decision: its tree, a
    model or a prompt version (the runner records them in config.json from the same provenance).
    Empty when it is the run's own pipeline. Today's code on an older run (the -c10 runs, before
    D-056's gating, say) differs, and its decisions would differ for reasons other than the case."""
    out = ["tree_sha256"] if logged.tree_sha256 != live.tree_sha256 else []
    for field in ("models", "prompt_versions"):
        was, now = getattr(logged, field), getattr(live, field)
        out += [f"{field}.{k}" for k in sorted(was.keys() | now.keys()) if was.get(k) != now.get(k)]
    return out


def create_app(run: ServedRun, decider: Decider | None = None,
               log: ov.OverrideLog | None = None) -> FastAPI:  # fmt: skip
    """The service for one checked run. `decider` decides a case live; without it, POST
    /cases/{case_id}/decide answers 501. `log` is the review log (`override_log(run)` if not
    given)."""
    log = log or override_log(run)
    app = FastAPI(
        title="PolicyLens",
        version=API_VERSION,
        description=f"{pas.NOTICE} Serving the logged run {run.name}.",
    )
    # The endpoints are sync, so FastAPI runs them in its threadpool. The lock keeps live
    # decisions to one at a time: the GPU models and the LLM cache aren't shared between calls.
    live_lock = threading.Lock()
    live_off: list[str] = []  # why live decisions are off, once a live pipeline isn't the run's
    stage2 = report.run_mode(run.decisions.values())  # advisory: nothing approves (D-064)

    def case_of(case_id: str) -> PARequest:
        if case_id not in run.decisions:
            raise HTTPException(404, f"no case {case_id!r} in the run {run.name}")
        return run.cases[case_id]

    def tree_of() -> CriteriaTree:
        if run.tree is None:
            raise HTTPException(501, f"the run {run.name} records no criteria tree to show")
        return run.tree

    def logged(case_id: str | None = None) -> list[ov.Override]:
        return [o for o in log.read(run.name) if case_id is None or o.case_id == case_id]

    @app.get("/", response_class=HTMLResponse)
    def index() -> str:
        about = {"run": run.name, "system": run.system, "commit": run.git_sha[:10],
                 "logged": run.created_at, "tree": f"{tree_of().tree_version} "
                 f"({run.tree_sha256[:12]})", "stage 2": stage2}  # fmt: skip
        return report.index_page(run.name, run.decisions, logged(), about)

    @app.get("/cases/{case_id}", response_class=HTMLResponse)
    def review(case_id: str) -> str:
        case = case_of(case_id)
        return report.render(run.decisions[case_id], case, tree_of(), run.red_flags,
                             overrides=logged(case_id), served=True)  # fmt: skip

    @app.get("/log", response_class=HTMLResponse)
    def review_log() -> str:
        scan = log.scan()
        ours = [o for o in scan.overrides if o.run == run.name]
        return report.log_page(run.name, ours, unreadable=scan.unreadable)

    @app.get("/overrides")
    def overrides() -> list[dict]:
        return [o.model_dump(mode="json") for o in logged()]

    @app.post("/cases/{case_id}/overrides")
    async def override(case_id: str, request: Request):
        """A reviewer's override of one criterion: an HTML form (redirects back to the rule) or
        JSON (answers 201 with the logged override). Appended to the review log, nothing else.
        The body is refused past OVERRIDE_BODY_MAX before more of it is read, and the append runs
        in the threadpool, off the event loop (it waits on the lock and on fsync)."""
        case_of(case_id)
        kind = request.headers.get("content-type", "").split(";")[0].strip().lower()
        if kind not in (FORM, JSON_BODY):
            raise HTTPException(415, "send the override as a form or as JSON")
        raw = await _body(request)
        form = kind == FORM
        if form:
            fields = {k: v[0] for k, v in parse_qs(raw.decode("utf-8", "replace"),
                                                    keep_blank_values=True).items()}  # fmt: skip
        else:
            try:
                fields = json.loads(raw)
            except ValueError:
                raise HTTPException(422, "the body isn't JSON") from None
        if not isinstance(fields, dict):
            raise HTTPException(422, "send criterion_id, status and reason")
        values = [fields.get(k, "") for k in ("criterion_id", "status", "reason")]
        try:
            if not all(isinstance(v, str) for v in values):
                raise ov.OverrideRefused("criterion_id, status and reason must be text")
            o = ov.make(run.decisions[case_id], run.name, *values)
            await run_in_threadpool(log.append, o)
        except ov.OverrideRefused as e:
            code = 507 if isinstance(e, ov.LogFull) else 422
            if form:
                page = report.message_page(
                    "Override not logged", str(e), f"/cases/{quote(case_id)}"
                )
                return HTMLResponse(page, status_code=code)
            raise HTTPException(code, str(e)) from None
        if form:
            return RedirectResponse(f"/cases/{quote(case_id)}#{quote(o.criterion_id)}", 303)
        return JSONResponse(o.model_dump(mode="json"), status_code=201)

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok", "api": API_VERSION, "run": run.name, "system": run.system,
                "git_sha": run.git_sha, "created_at": run.created_at,
                "tree_sha256": run.tree_sha256, "cases": len(run.decisions),
                "stage2_mode": stage2,
                "live": decider is not None and not live_off, "notice": pas.NOTICE}  # fmt: skip

    @app.get("/cases")
    def cases() -> list[dict]:
        return [{"case_id": k, "outcome": d.outcome, "confidence": d.confidence}
                for k, d in sorted(run.decisions.items())]  # fmt: skip

    @app.get("/cases/{case_id}/decision")
    def decision(case_id: str) -> dict:
        case_of(case_id)
        return run.decisions[case_id].model_dump(mode="json")

    @app.get("/cases/{case_id}/claim-response")
    def claim_response(case_id: str) -> dict:
        case = case_of(case_id)
        return pas.as_json(pas.to_claim_response(run.decisions[case_id], case))

    @app.post("/cases/{case_id}/decide")
    def decide_live(case_id: str) -> dict:
        case = case_of(case_id)
        if decider is None:
            raise HTTPException(501, NOT_LIVE)
        with live_lock:
            if live_off:
                raise HTTPException(409, live_off[0])
            d = decider(case)
            if d.case_id != case_id:
                raise HTTPException(500, f"the live pipeline decided {d.case_id}, not {case_id}")
            if differs := pipeline_differences(run.decisions[case_id].provenance, d.provenance):
                live_off.append(f"Live decisions are off: today's pipeline isn't the one that "
                                f"made {run.name}'s decisions (it differs in "
                                f"{', '.join(differs)}), so they wouldn't be comparable. "
                                "Serve a run logged with it.")  # fmt: skip
                raise HTTPException(409, live_off[0])
        return {"decision": d.model_dump(mode="json"),
                "claim_response": pas.as_json(pas.to_claim_response(d, case))}  # fmt: skip

    return app


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    default_run = os.environ.get(RUN_ENV)
    p.add_argument("--run", type=Path, default=default_run, required=not default_run,
                   help=f"a logged run: evals/results/<run> (default: ${RUN_ENV})")  # fmt: skip
    p.add_argument("--live", action="store_true",
                   help="also decide the run's cases live (the Track C machine only)")  # fmt: skip
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8000)
    p.add_argument(
        "--override-log",
        type=Path,
        help=f"the review log (default: ${ov.ENV}, else .cache/overrides/<run>.jsonl)",
    )
    a = p.parse_args(argv)
    try:
        run = load_run(a.run)
        log = override_log(run, a.override_log)
        try:
            scan = log.check()  # before any server starts: a log it can't write is refused
        except OSError as e:
            raise RunRefused(f"the review log {log.path} can't be written: {e}") from None
        decider = live_decider(run) if a.live else None
    except RunRefused as e:
        print(f"REFUSED: {e}", file=sys.stderr)
        return 1
    import uvicorn  # the `serve` extra

    print(f"serving {run.name}: {len(run.decisions)} decisions, live={decider is not None}, "
          f"review log {log.path} ({len(scan.overrides)} overrides)")  # fmt: skip
    if scan.unreadable:
        shown = ", ".join(map(str, scan.unreadable[:10]))
        more = ", ..." if len(scan.unreadable) > 10 else ""
        print(f"WARNING: {len(scan.unreadable)} lines of the review log can't be read and are "
              f"skipped (lines {shown}{more})", file=sys.stderr)  # fmt: skip
    uvicorn.run(create_app(run, decider, log), host=a.host, port=a.port)
    return 0


if __name__ == "__main__":
    sys.exit(main())
