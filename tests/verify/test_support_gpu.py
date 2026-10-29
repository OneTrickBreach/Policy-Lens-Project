"""Stage 2 with the real DeBERTa-v3-large NLI on fixture spans: slow, GPU only."""

import pytest

from policylens.verify.support import verify_support
from tests.fixtures import pipeline as fx
from tests.verify.test_support import evidence

pytestmark = pytest.mark.slow


@pytest.fixture(scope="module")
def nli():
    pytest.importorskip("transformers")
    torch = pytest.importorskip("torch")
    if not torch.cuda.is_available():
        pytest.skip("needs the Track C GPU")
    from policylens.local_models import ModelMissing
    from policylens.verify.nli import DebertaNLI

    scorer = DebertaNLI()
    try:
        scorer.probs([("warm-up", "warm-up")])
    except ModelMissing as err:
        pytest.skip(str(err))
    return scorer


def test_a_real_support_is_entailed_and_the_near_miss_is_not(nli):
    clean = next(c for c in fx.cases() if c.case_id == "fx-01-clean")
    near = next(c for c in fx.cases() if c.case_id == "fx-02-near-miss")
    [good] = verify_support(
        [evidence(clean, "Completed six weeks of physical therapy", fx.CONSERVATIVE, "SUPPORTS")],
        fx.TREE, clean, nli,
    )  # fmt: skip
    [miss] = verify_support(
        [evidence(near, "Started physical therapy last week.", fx.CONSERVATIVE, "SUPPORTS")],
        fx.TREE, near, nli,
    )  # fmt: skip
    assert good.support_verdict == "ENTAILED" and good.support_score > 0.5
    assert miss.support_verdict != "ENTAILED" and not miss.qualifies
    assert good.verifier.startswith("MoritzLaurer/DeBERTa-v3-large")


def test_a_real_refutation_is_entailed_as_a_refutation(nli):
    # Review: the GPU test never exercised REFUTES. "No red flag symptoms." refutes the claim
    # "the patient has a red flag", so stage 2 must read NLI contradiction as ENTAILED.
    clean = next(c for c in fx.cases() if c.case_id == "fx-01-clean")
    [refute] = verify_support([evidence(clean, "No red flag symptoms.", fx.RED, "REFUTES")],
                              fx.TREE, clean, nli)  # fmt: skip
    assert refute.support_verdict == "ENTAILED" and refute.support_score > 0.5
