"""A11.2: what the deployed service is built from, and the review log's Azure Files mount
(docs/specs/deploy.md, D-062).

The image is never built from the repository itself. `bundle` stages an allowlist in a folder of
its own, and the build gets that folder and nothing else, so no other file of the working tree
(the holdout, the gold labels, the manifests, `.env`, `.cache/`) can reach a build context,
a registry or Azure (D-008):
- the code: the tracked files under CODE (`git ls-files`), unchanged since the last commit;
- the run: its `config.json` and `decisions.jsonl`;
- the inputs the service opens: the case files and the tree file the run recorded, after every
  guard `api.app.load_run` has (the holdout, their SHA-256, one decision per case, the tree).

The bundle then loads as a run on its own, so the container serves what the repository would.

`mount` adds the Azure Files volume for the review log to a container app's spec (the JSON of
`az containerapp show`), for `az containerapp update --yaml`. infra/azure/deploy.ps1 runs both.

    uv run python -m policylens.api.deploy bundle [--run evals/results/<run>]
    uv run python -m policylens.api.deploy mount --app show.json --storage <name> --out app.json
"""

import argparse
import copy
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path, PurePosixPath

from policylens.api import app as api
from policylens.config import REPO_ROOT
from policylens.eval.runner import refuse_holdout

# The run the service serves: 40 silver validation cases, which nobody gold-labels
# (review-report.md). Since D-064 switched auto-approval off, it is C11.1's advisory arm on those
# cases: the frozen system with stage 2 advisory, so nothing approves (A13.1).
# infra/Dockerfile's RUN default names the same folder.
DEFAULT_RUN = "evals/results/2026-11-25-stage2-ablation-validation-silver-advisory"
BUNDLE_DIR = REPO_ROOT / ".cache" / "deploy" / "bundle"  # git-ignored
MARKER = "BUNDLE.json"  # what was bundled; also marks a folder `bundle` may replace
CODE = ("pyproject.toml", "uv.lock", "README.md", "policylens", "web/templates", "web/static",
        "infra/Dockerfile")  # fmt: skip
RUN_FILES = ("config.json", "decisions.jsonl")  # all the service opens in the run's folder
NEVER = ("data", "evals")  # under these, only the run's own files are bundled

# The review log's share (D-061). infra/Dockerfile points $POLICYLENS_OVERRIDE_LOG here and runs
# as uid 1000, which the mount options make the share's owner.
VOLUME = "overrides"
LOG_MOUNT = "/mnt/overrides"
MOUNT_OPTIONS = "uid=1000,gid=1000,dir_mode=0700,file_mode=0600"


class BundleRefused(ValueError):
    """Nothing was bundled."""


def _git(root: Path, *args: str) -> str:
    done = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, check=False)
    if done.returncode:
        raise BundleRefused(f"git {args[0]} failed in {root}: {done.stderr.strip()}")
    return done.stdout


def code_files(root: Path = REPO_ROOT, allow_dirty: bool = False) -> list[str]:
    """The tracked files under CODE. Refused if any of them differs from the last commit, so the
    image is that commit's code (unless `allow_dirty`, for a local try)."""
    if not allow_dirty and (changed := _git(root, "status", "--porcelain", "--untracked-files=no",
                                             "--", *CODE).splitlines()):  # fmt: skip
        raise BundleRefused(f"{changed[0][3:]} has changes that aren't committed: commit them, "
                            "or pass --allow-dirty for a local try")  # fmt: skip
    return sorted(n for n in _git(root, "ls-files", "-z", "--", *CODE).split("\0") if n)


def run_files(run_dir: Path, root: Path = REPO_ROOT) -> tuple[api.ServedRun, list[str]]:
    """The run, checked as the service checks it, and the repo-relative files it is served from:
    the case and tree files it recorded, then its own config.json and decisions.jsonl."""
    run = api.load_run(run_dir, root)
    try:
        folder = run.folder.relative_to(Path(root).resolve()).as_posix()
    except ValueError:
        raise BundleRefused(f"{run.folder} isn't inside {root}") from None
    inputs = json.loads((run.folder / "config.json").read_text(encoding="utf-8"))["inputs"]
    served = [
        n
        for n in sorted(inputs)
        if PurePosixPath(n).parts[:2] == api.CASES_PREFIX or api.TREE_FILE.fullmatch(n)
    ]
    return run, served + [f"{folder}/{f}" for f in RUN_FILES]  # fmt: skip


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def bundle(run_dir: Path | str = DEFAULT_RUN, out: Path = BUNDLE_DIR, root: Path = REPO_ROOT,
           code: list[str] | None = None, allow_dirty: bool = False) -> dict:  # fmt: skip
    """Stage the bundle for `run_dir` in `out`, replacing an earlier bundle there, and return what
    it holds (also written to `out/BUNDLE.json`). Every check but the last runs before anything
    is written, and raises BundleRefused or api.RunRefused. The last loads the bundle as a run;
    if it fails, the bundle is left in `out` to look at, and isn't built."""
    root = Path(root).resolve()
    run_dir = Path(run_dir) if Path(run_dir).is_absolute() else root / run_dir
    run, data = run_files(run_dir, root)
    code = code_files(root, allow_dirty) if code is None else code
    for name in code:
        parts = PurePosixPath(name).parts
        if parts[0] in NEVER or name.startswith(".env") or ".cache" in parts:
            raise BundleRefused(f"{name} isn't code: only the run's own files come from {NEVER}")
    for name in data:  # load_run has guarded these; again here, before each is copied
        try:
            refuse_holdout(root / name)  # never a holdout path (D-008)
        except PermissionError as e:
            raise BundleRefused(str(e)) from None
    files = sorted(set(code) | set(data))
    if missing := [n for n in files if not (root / n).is_file()]:
        raise BundleRefused(f"{missing[0]} isn't here")
    out = Path(out).resolve()
    if out == root or out in root.parents:
        raise BundleRefused(f"{out} holds the repository: the bundle goes in a folder of its own")
    if out.exists() and any(out.iterdir()) and not (out / MARKER).is_file():
        raise BundleRefused(f"{out} isn't empty and isn't a bundle, so it isn't replaced")
    if out.exists():
        shutil.rmtree(out)
    for name in files:
        (out / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(root / name, out / name)
    git = (root / ".git").exists()
    manifest = {
        "run": run.folder.relative_to(root).as_posix(),
        "name": run.name,
        "commit": _git(root, "rev-parse", "HEAD").strip() if git else None,
        "dirty": bool(allow_dirty and git and _git(root, "status", "--porcelain",
                                                    "--untracked-files=no", "--", *CODE)),
        "files": {name: _sha(out / name) for name in files},
    }  # fmt: skip
    (out / MARKER).write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    api.load_run(out / manifest["run"], out)  # the bundle serves on its own, as the repo does
    return manifest


def mount_log_share(app_spec: dict, storage: str) -> dict:
    """A copy of a container app's spec (`az containerapp show`) with the review log's Azure
    Files share mounted at LOG_MOUNT, one replica at most, and its `secrets` list left out:
    `az containerapp update --yaml` keeps secrets that aren't listed, but deletes any listed
    without their values, as `show` lists them."""
    spec = copy.deepcopy(app_spec)
    props = spec["properties"]
    (props.get("configuration") or {}).pop("secrets", None)
    template = props["template"]
    if len(template.get("containers") or []) != 1:
        raise BundleRefused("the app should run one container, PolicyLens's")
    template["volumes"] = [{"name": VOLUME, "storageType": "AzureFile", "storageName": storage,
                            "mountOptions": MOUNT_OPTIONS}]  # fmt: skip
    template["containers"][0]["volumeMounts"] = [{"volumeName": VOLUME, "mountPath": LOG_MOUNT}]
    # One replica: the log's lock is per process, so two replicas could interleave its lines.
    template["scale"] = {**(template.get("scale") or {}), "maxReplicas": 1}
    return spec


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="command", required=True)
    b = sub.add_parser("bundle", help="stage the files the image is built from")
    b.add_argument("--run", type=Path, default=Path(DEFAULT_RUN))
    b.add_argument("--out", type=Path, default=BUNDLE_DIR)
    b.add_argument("--allow-dirty", action="store_true",
                   help="bundle uncommitted code (a local try, never the deploy)")  # fmt: skip
    m = sub.add_parser("mount", help="add the review log's share to `az containerapp show` JSON")
    m.add_argument("--app", type=Path, required=True)
    m.add_argument("--storage", required=True, help="the environment's storage name")
    m.add_argument("--out", type=Path, required=True)
    a = p.parse_args(argv)
    try:
        if a.command == "bundle":
            made = bundle(a.run, a.out, allow_dirty=a.allow_dirty)
            commit = (made["commit"] or "no commit")[:12] + (" (dirty)" if made["dirty"] else "")
            print(f"bundled {made['run']} at {commit}: {len(made['files'])} files in {a.out}")
        else:
            spec = json.loads(a.app.read_text(encoding="utf-8-sig"))
            a.out.write_text(json.dumps(mount_log_share(spec, a.storage), indent=2) + "\n",
                             encoding="utf-8")  # fmt: skip
            print(f"wrote {a.out}: the review log's share at {LOG_MOUNT}, max replicas 1")
    except (BundleRefused, api.RunRefused) as e:
        print(f"REFUSED: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
