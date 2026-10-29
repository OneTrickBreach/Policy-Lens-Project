"""Pinned models keep the families apart (D-010); the limiter holds 20 requests a minute."""

from policylens.llm import models
from policylens.llm.client import RateLimiter


def test_the_generator_family_never_appears_in_the_pipeline():
    generator = models.family(models.GENERATOR)
    assert generator == "google"
    assert all(models.family(models.ROLES[r]) != generator for r in models.PIPELINE_ROLES)


def test_extraction_and_judge_come_from_different_families():
    assert models.family(models.EXTRACTION) == "nvidia"
    assert models.family(models.JUDGE) == "thinkingmachines"


def test_the_paid_roles_are_the_decided_ones():
    paid = sorted(role for role, mid in models.ROLES.items() if not models.is_free(mid))
    assert paid == ["extraction", "generator"]  # generator by D-023; extraction undecided
    assert models.family(models.GENERATOR_FREE) == models.family(models.GENERATOR)


def test_only_approved_paid_models_have_a_price_ceiling():
    # Adding an entry here approves spending on that model: it needs a decision record.
    assert set(models.ROUTING) == {models.GENERATOR}
    for model_id, routing in models.ROUTING.items():
        assert not models.is_free(model_id)
        assert set(routing["max_price"]) == {"prompt", "completion"}
        assert all(0 < price <= 1.0 for price in routing["max_price"].values())
        assert not {"fp4", "int4", "mxfp4", "nvfp4"} & set(routing["quantizations"])


def test_the_limiter_waits_once_the_minute_is_full():
    now = [0.0]
    slept = []

    def sleep(seconds):
        slept.append(seconds)
        now[0] += seconds

    limiter = RateLimiter(per_minute=3, clock=lambda: now[0], sleep=sleep)
    for _ in range(3):
        limiter.wait()
    assert slept == []
    now[0] = 10.0
    limiter.wait()
    assert len(slept) == 1 and 50.0 <= slept[0] <= 50.1
