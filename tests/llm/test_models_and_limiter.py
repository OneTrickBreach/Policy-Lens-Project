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
    # generator by D-023, judge by D-041; extraction undecided
    assert paid == ["extraction", "generator", "judge"]
    assert models.family(models.GENERATOR_FREE) == models.family(models.GENERATOR)
    assert models.family(models.JUDGE_FREE) == models.family(models.JUDGE)


def test_only_approved_paid_models_have_a_price_ceiling():
    # Adding an entry here approves spending on that model: it needs a decision record.
    assert set(models.ROUTING) == {models.GENERATOR, models.JUDGE}
    for model_id, routing in models.ROUTING.items():
        assert not models.is_free(model_id)
        assert set(routing["max_price"]) == {"prompt", "completion"}
        assert all(0 < price <= 1.20 for price in routing["max_price"].values())
        low = {"fp4", "int4", "mxfp4", "nvfp4"} & set(routing["quantizations"])
        # D-057: the judge's one provider serves fp4 only; every other paid model keeps the floor
        assert low == ({"fp4"} if model_id == models.JUDGE else set()), model_id


def test_the_judges_ceiling_is_its_list_price():
    # D-041: one provider (DeepInfra) at $0.45/M in and $1.20/M out; fp8 then, fp4 now (D-057).
    routing = models.ROUTING[models.JUDGE]
    assert routing["max_price"] == {"prompt": 0.45, "completion": 1.20}
    assert {"fp8", "fp4"} <= set(routing["quantizations"])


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
