"""A11.2: the image is built from a bundle that holds the code, the run and the inputs the
service opens, and nothing else of the working tree (D-008, D-062); the review log's share is
mounted with one replica at most (D-061)."""

import hashlib
import json
import re
import shutil
import subprocess

import pytest

from policylens.api import app as api
from policylens.api import deploy
from policylens.config import REPO_ROOT
from tests.api.test_app import CASES, TREE, _run

CODE = ["pyproject.toml", "policylens/__init__.py", "web/static/review.css"]


def _repo(tmp_path, **kw):
    """A fixture run (tests/api/test_app.py) with code beside it, a gold-label input the service
    never opens, and run files it never opens. Returns (run folder, root)."""
    run, root = _run(tmp_path, **kw)
    for name in CODE:
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(f"# {name}\n", encoding="utf-8")
    config = json.loads((run / "config.json").read_text(encoding="utf-8"))
    config["inputs"]["data/gold/silver_dev.jsonl"] = "0" * 64  # never created, never opened
    (run / "config.json").write_text(json.dumps(config), encoding="utf-8")
    (run / "metrics.json").write_text("{}", encoding="utf-8")
    (run / "trace.jsonl").write_text("", encoding="utf-8")
    return run, root


def test_the_bundle_holds_the_code_the_run_and_its_inputs_only(tmp_path):
    run, root = _repo(tmp_path)
    out = tmp_path / "bundle"
    made = deploy.bundle(run, out, root, code=CODE)
    folder = "evals/results/2026-11-19-pipeline-test"
    expected = {*CODE, CASES, TREE, f"{folder}/config.json", f"{folder}/decisions.jsonl"}
    held = {p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file()}
    assert set(made["files"]) == expected and held == expected | {deploy.MARKER}
    for name, sha in made["files"].items():
        assert sha == hashlib.sha256((root / name).read_bytes()).hexdigest()
    assert made["run"] == folder and made["name"] == "pipeline-test"
    assert json.loads((out / deploy.MARKER).read_text(encoding="utf-8")) == made
    assert len(api.load_run(out / folder, out).decisions) == 3  # it serves on its own


def test_the_bundle_refuses_what_the_service_refuses_and_writes_nothing(tmp_path):
    run, root = _repo(tmp_path)
    with (root / CASES).open("a", encoding="utf-8") as cases:
        cases.write("\n")  # the case file changed since the run
    with pytest.raises(api.RunRefused, match="changed since the run"):
        deploy.bundle(run, tmp_path / "bundle", root, code=CODE)
    read = root / "evals" / "results" / "2026-11-20-read-2"
    read.mkdir()
    with pytest.raises(api.RunRefused, match="holdout read"):
        deploy.bundle(read, tmp_path / "bundle", root, code=CODE)
    assert not (tmp_path / "bundle").exists()


@pytest.mark.parametrize("name", ["data/gold/dev.jsonl", "evals/results/x/config.json", ".env",
                                  ".cache/llm/x.json"])  # fmt: skip
def test_code_is_never_data_a_run_or_a_secret(tmp_path, name):
    run, root = _repo(tmp_path)
    with pytest.raises(deploy.BundleRefused, match="isn't code"):
        deploy.bundle(run, tmp_path / "bundle", root, code=[*CODE, name])


def test_the_bundle_replaces_only_an_earlier_bundle(tmp_path):
    run, root = _repo(tmp_path)
    other = tmp_path / "notes"
    other.mkdir()
    (other / "keep.txt").write_text("mine", encoding="utf-8")
    with pytest.raises(deploy.BundleRefused, match="isn't a bundle"):
        deploy.bundle(run, other, root, code=CODE)
    assert (other / "keep.txt").read_text(encoding="utf-8") == "mine"
    with pytest.raises(deploy.BundleRefused, match="holds the repository"):
        deploy.bundle(run, root, root, code=CODE)
    out = tmp_path / "bundle"
    deploy.bundle(run, out, root, code=CODE)
    (out / "stale.txt").write_text("from an earlier bundle", encoding="utf-8")
    deploy.bundle(run, out, root, code=CODE[:1])
    assert not (out / "stale.txt").exists() and not (out / CODE[1]).exists()


def _git(root, *args):
    subprocess.run(["git", "-c", "user.name=test", "-c", "user.email=test@example.invalid",
                    *args], cwd=root, check=True, capture_output=True)  # fmt: skip


@pytest.mark.skipif(shutil.which("git") is None, reason="needs git")
def test_the_code_is_the_tracked_files_as_last_committed(tmp_path):
    root = tmp_path / "repo"
    (root / "policylens").mkdir(parents=True)
    (root / "pyproject.toml").write_text("[project]\n", encoding="utf-8")
    (root / "policylens" / "a.py").write_text("A = 1\n", encoding="utf-8")
    (root / "notes.md").write_text("not under CODE\n", encoding="utf-8")
    _git(root, "init", "-q")
    _git(root, "add", ".")
    _git(root, "commit", "-q", "-m", "fixture")
    (root / "policylens" / "b.py").write_text("B = 1\n", encoding="utf-8")  # untracked
    assert deploy.code_files(root) == ["policylens/a.py", "pyproject.toml"]
    (root / "policylens" / "a.py").write_text("A = 2\n", encoding="utf-8")
    with pytest.raises(deploy.BundleRefused, match="policylens/a.py has changes"):
        deploy.code_files(root)
    assert deploy.code_files(root, allow_dirty=True) == ["policylens/a.py", "pyproject.toml"]


def test_the_served_run_bundles_with_no_data_but_its_own(tmp_path):
    made = deploy.bundle(deploy.DEFAULT_RUN, tmp_path / "bundle", allow_dirty=True)
    data = sorted(n for n in made["files"] if n.startswith(("data/", "evals/")))
    assert data == [
        "data/cases/dev/validation.jsonl",
        "data/criteria/criteria_tree.v1.json",
        f"{deploy.DEFAULT_RUN}/config.json",
        f"{deploy.DEFAULT_RUN}/decisions.jsonl",
    ]
    assert "uv.lock" in made["files"] and "policylens/api/app.py" in made["files"]
    assert not [n for n in made["files"] if n.startswith(".env") or "/.cache/" in n]


SHOWN = {  # the shape of `az containerapp show`, cut down
    "name": "policylens",
    "properties": {
        "configuration": {"secrets": [{"name": "registry-password"}],
                          "registries": [{"server": "x.azurecr.io",
                                          "passwordSecretRef": "registry-password"}]},
        "template": {"containers": [{"name": "policylens", "image": "x.azurecr.io/p:1"}],
                     "scale": {"minReplicas": 0, "maxReplicas": 10}, "volumes": None},
    },
}  # fmt: skip


def test_the_share_is_mounted_with_one_replica_and_the_secrets_kept(tmp_path):
    spec = deploy.mount_log_share(SHOWN, "overrides")
    template = spec["properties"]["template"]
    assert template["volumes"] == [{"name": "overrides", "storageType": "AzureFile",
                                    "storageName": "overrides",
                                    "mountOptions": deploy.MOUNT_OPTIONS}]  # fmt: skip
    assert template["containers"][0]["volumeMounts"] == [
        {"volumeName": "overrides", "mountPath": deploy.LOG_MOUNT}]  # fmt: skip
    assert template["scale"] == {"minReplicas": 0, "maxReplicas": 1}
    assert "secrets" not in spec["properties"]["configuration"]  # unlisted secrets are kept
    assert spec["properties"]["configuration"]["registries"] == (
        SHOWN["properties"]["configuration"]["registries"])  # fmt: skip
    assert SHOWN["properties"]["template"]["volumes"] is None  # the input is left as it was
    two = json.loads(json.dumps(SHOWN))
    two["properties"]["template"]["containers"].append({"name": "sidecar"})
    with pytest.raises(deploy.BundleRefused, match="one container"):
        deploy.mount_log_share(two, "overrides")
    shown, out = tmp_path / "show.json", tmp_path / "app.yaml"
    shown.write_text("﻿" + json.dumps(SHOWN), encoding="utf-8")  # PowerShell's BOM
    assert deploy.main(["mount", "--app", str(shown), "--storage", "overrides",
                        "--out", str(out)]) == 0  # fmt: skip
    assert json.loads(out.read_text(encoding="utf-8")) == spec


def _code(path) -> str:
    """A Dockerfile's or a PowerShell script's lines that aren't comments."""
    text = re.sub(r"<#.*?#>", "", path.read_text(encoding="utf-8"), flags=re.S)
    return "\n".join(x for x in text.splitlines() if not x.strip().startswith("#"))


def test_the_image_the_compose_file_and_the_script_agree_with_the_bundle():
    dockerfile = _code(REPO_ROOT / "infra" / "Dockerfile")
    run = deploy.DEFAULT_RUN.rsplit("/", 1)[1]
    assert f"ARG RUN={run}\n" in dockerfile
    assert f"POLICYLENS_OVERRIDE_LOG={deploy.LOG_MOUNT}/" in dockerfile
    uid = re.search(r"uid=(\d+)", deploy.MOUNT_OPTIONS)[1]
    assert f"--uid {uid} " in dockerfile and "USER policylens" in dockerfile
    assert "--live" not in dockerfile and "--no-dev --extra serve" in dockerfile
    compose = (REPO_ROOT / "infra" / "compose.yaml").read_text(encoding="utf-8")
    assert "context: ../.cache/deploy/bundle" in compose and f":{deploy.LOG_MOUNT}" in compose
    script = _code(REPO_ROOT / "infra" / "azure" / "deploy.ps1")
    assert f'$Run = "{deploy.DEFAULT_RUN}"' in script
    assert "policylens.api.deploy bundle" in script and "policylens.api.deploy mount" in script
    assert script.count("--max-replicas 1") == 2  # on create and on update
    # Express-mode environments can't mount Azure Files. The CLI can neither ask for another mode
    # nor show it (Track C on #75), so the environment is made and checked through the REST API.
    assert '$EnvApi = "2026-03-02-preview"' in script
    assert 'environmentMode  = "WorkloadProfiles"' in script
    assert "rest --method put" in script and "properties.environmentMode -o tsv" in script
    assert '$Mode -ne "WorkloadProfiles"' in script
    assert '$Location = "northcentralus"' in script  # where Track C's resource group is
    for never in (r"--live\b", r"\bacr build\b", r"\bcontainerapp up\b", r"\.env\b",
                  r"\benv create\b", r"containerapp env show"):  # fmt: skip
        assert not re.search(never, script), never
