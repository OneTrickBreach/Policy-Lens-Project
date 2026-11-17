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


def test_the_gating_verifier_is_refused_unless_its_weights_are_the_archived_ones(tmp_path):
    # D-056, Track A's first condition: stage 2 gates only with the archived weights.
    from policylens.verify import nli

    with pytest.raises(FileNotFoundError, match="gh release download verifier-v1"):
        nli.gating_nli(tmp_path / "absent")
    (tmp_path / "model.safetensors").write_bytes(b"other weights")
    (tmp_path / "verifier.json").write_text(json.dumps({"name": "policylens-verifier-v1/x"}))
    with pytest.raises(ValueError, match="not the archived"):
        nli.gating_nli(tmp_path)


def test_the_gating_verifier_is_the_one_with_an_operating_point():
    from policylens.decide.thresholds import OPERATING_POINTS
    from policylens.pipeline import STAGE2_MODE
    from policylens.verify import nli

    name = f"policylens-verifier-v1/{nli.GATING_RUN}@{nli.GATING_WEIGHTS_SHA256[:12]}"
    assert name in OPERATING_POINTS and STAGE2_MODE == "gate"
