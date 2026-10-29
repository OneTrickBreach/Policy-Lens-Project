"""Local model pins are exact, small and permissively licensed; a missing model is a clear error."""

import re

import pytest

from policylens import local_models


def test_every_pin_is_a_full_commit_with_one_weight_file_and_no_onnx():
    assert set(local_models.MODELS) == {"embedder", "reranker", "nli_large", "nli_base"}
    for role, m in local_models.MODELS.items():
        assert re.fullmatch(r"[0-9a-f]{40}", m.revision), role
        weights = [f for f in m.files if f.endswith((".safetensors", ".bin"))]
        assert len(weights) == 1, role
        assert not any("onnx" in f or f.endswith((".jpg", ".png", ".webp")) for f in m.files)
        assert m.license in {"MIT", "Apache-2.0"}, role


def test_the_models_are_the_ones_plan_10_1_names():
    repos = {m.repo for m in local_models.MODELS.values()}
    assert repos == {
        "BAAI/bge-m3",
        "BAAI/bge-reranker-v2-m3",
        "MoritzLaurer/DeBERTa-v3-large-mnli-fever-anli-ling-wanli",
        "MoritzLaurer/DeBERTa-v3-base-mnli-fever-anli",
    }


def test_a_model_that_isnt_downloaded_says_how_to_get_it(monkeypatch, tmp_path):
    pytest.importorskip("huggingface_hub")  # in the track-c extra only
    monkeypatch.setenv("HF_HUB_OFFLINE", "1")
    ghost = local_models.LocalModel("policylens-test/ghost", "0" * 40, ("config.json",), "MIT")
    monkeypatch.setitem(local_models.MODELS, "ghost", ghost)
    with pytest.raises(local_models.ModelMissing, match="fetch_models.py ghost"):
        local_models.path("ghost")
