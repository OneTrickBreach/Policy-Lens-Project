"""A C10.3 checkpoint is named by its run and its weights' hash, never by its folder alone."""

import hashlib
import json

import pytest

from policylens.verify.nli import checkpoint_name, weights_sha256


def test_the_name_is_the_run_and_the_weights_hash(tmp_path):
    (tmp_path / "model.safetensors").write_bytes(b"weights")
    (tmp_path / "verifier.json").write_text(json.dumps({"name": "policylens-verifier-v1/run"}))
    digest = hashlib.sha256(b"weights").hexdigest()
    assert weights_sha256(tmp_path) == digest
    assert checkpoint_name(tmp_path) == f"policylens-verifier-v1/run@{digest[:12]}"


def test_a_folder_without_verifier_json_is_refused(tmp_path):
    (tmp_path / "model.safetensors").write_bytes(b"weights")
    with pytest.raises(FileNotFoundError, match="not a C10.3 checkpoint"):
        checkpoint_name(tmp_path)
