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


def test_only_the_contract_extraction_model_is_paid():
    paid = sorted(role for role, mid in models.ROLES.items() if not models.is_free(mid))
    assert paid == ["extraction"]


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
