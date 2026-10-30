"""The injection plan for each case (B6.3).

See docs/difficulty-taxonomy.md and docs/specs/note-generator.md.

`plan_partition` decides, seeded and stratified per partition, which cases get which hard
injections; `plan_case` turns a case's record and its hard injections into the concepts'
intended statuses and the items the notes must carry. Everything here is our own wording:
no criterion claim text and no policy text (experiment card F1, field 12).
"""

import hashlib
import math
import random
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field

from policylens.data.notes import templates as tpl
from policylens.data.splits import Assignment

CONCEPTS = ("RF", "CONS", "TX", "ORD", "EXAM")
HARD = ("CONTRADICTION", "COMPOUND", "VAGUE", "NOT_DOCUMENTED", "BURIED", "NEAR_MISS")
RATES = {"NEAR_MISS": 0.70, "COMPOUND": 0.40, "NOT_DOCUMENTED": 0.15, "VAGUE": 0.15,
         "BURIED": 0.15, "CONTRADICTION": 0.10}  # fmt: skip
MAX_HARD = 3
SCREEN_RATE = 0.70  # red-flag screen written, in cases without a red flag
SLICE_PARTITIONS = ("dev-test", "holdout")
# Slice minimums (experiment cards), enforced for a full-size partition (>= FULL_SIZE cases).
MIN_GOLD_NEAR_MISS_SPANS = {"dev-test": 40}  # F2: non-order near-miss spans in gold cases
PLAN_MARGIN = 4  # planned above F2's minimum, so one rejected gold case can't drop it below
MIN_COMPOUND_CASES = {"dev-test": 30}  # F3: gold and silver together
COMPOUND_SUPPORTING_SHARE = 0.40  # of compound cases, in the red-flag-present direction
FULL_SIZE = 80
TEMPLATE_CAP = 0.35  # no near-miss template takes more than this share of a partition's spans
ORDER_TEMPLATE_CAP = 0.20  # order near-misses are code-written lines: a tighter cap
BROAD_TEMPLATE_CAP = 0.20  # templates most of a partition qualifies for (review B)
BROAD_SHARE = 0.60  # "most": eligible for more than this share of the partition's cases


class PlanError(ValueError):
    """A partition's plan can't meet its slice minimums: never ship such a plan."""


@dataclass
class Item:
    """One planted span the notes must carry."""

    id: str  # P1, P2, ... within the case
    concept: str
    role: str  # SUPPORTING | REFUTING | NEAR_MISS
    injection: str  # NONE | NEGATION | VAGUE_DURATION | CONTRADICTION | BURIED | NEAR_MISS
    template_id: str | None
    note: str  # which note: visit | pt | prior | order | record
    instruction: str  # what the sentence must convey, in our words
    min_weeks: int | None = None  # a CONTRADICTION claim must state at least this duration


@dataclass
class CasePlan:
    case_id: str
    partition: str
    pool: str
    hard: list[str]
    status: dict[str, str]  # concept -> MET | NOT_MET | NOT_DOCUMENTED
    items: list[Item]
    silent: list[str]  # concepts no note may mention
    notes: list[str]  # notes to write: "visit" always; "pt", "prior" sometimes
    buried: bool = False
    order_variant: str = "signed"  # signed | NM-ORD-01 | NM-ORD-02
    near_miss: list[str] = field(default_factory=list)
    red_flag_displays: list[str] = field(default_factory=list)
    style_silent: list[str] = field(default_factory=list)  # silent by style, not injection


def _rng(seed: int, *parts: str) -> random.Random:
    h = hashlib.sha256(":".join([str(seed), *parts]).encode()).hexdigest()
    return random.Random(int(h[:16], 16))


def _near_miss_options(a: Assignment, rec: tpl.Record) -> list[str]:
    return tpl.available(a.partition, rec, ("NM",))


def _eligible(kind: str, a: Assignment, rec: tpl.Record) -> bool:
    f = rec.facts
    if kind == "CONTRADICTION":  # the claimed 4+ weeks must fit inside the episode
        return (f.care_bucket == "under_4" and not f.order_during_care
                and episode_weeks(f) >= 5)  # fmt: skip
    if kind == "COMPOUND":
        return a.partition in SLICE_PARTITIONS
    if kind == "VAGUE":
        return bool(tpl.available(a.partition, rec, ("VD",))) and f.care_bucket in ("w4_6", "w6_12")
    if kind == "NOT_DOCUMENTED":
        return True  # the exam can always be left out
    if kind == "BURIED":
        return f.care_bucket in ("w4_6", "w6_12")
    if kind == "NEAR_MISS":
        return bool(_near_miss_options(a, rec))
    raise ValueError(kind)


CONCEPT_OF = {"CONTRADICTION": "CONS", "COMPOUND": "RF", "VAGUE": "CONS", "BURIED": "CONS"}


def _is_order(t: str) -> bool:
    return tpl.BY_ID[t].concept == "ORD"


def plan_partition(cases: Sequence[tuple[Assignment, tpl.Record]], seed: int) -> dict[str, dict]:
    """Hard injections per case: {case_id: {"hard": [...], "near_miss": [template IDs]}}.

    For each injection, exactly round(rate x cases) eligible cases get it, at most MAX_HARD
    per case and one per concept. Near-miss templates are balanced (the least used eligible
    template first), compound negations are stratified by direction, and a full-size
    dev-test partition must meet the slice minimums or PlanError is raised.
    """
    if not cases:
        return {}
    partition = cases[0][0].partition
    assert all(a.partition == partition for a, _ in cases)
    out = {a.case_id: {"hard": [], "near_miss": [], "concepts": set()} for a, _ in cases}
    usage: Counter[str] = Counter()
    n = len(cases)
    # Near-miss cases get 1 or 2 spans (1.5 on average): the cap is a share of that.
    expected = round(RATES["NEAR_MISS"] * n) * 1.15  # spans per near-miss case, as realized
    eligible = Counter(t for a, r in cases for t in _near_miss_options(a, r))

    def cap_for(t):
        if _is_order(t):
            share = ORDER_TEMPLATE_CAP
        elif eligible[t] > BROAD_SHARE * n:
            share = BROAD_TEMPLATE_CAP
        else:
            share = TEMPLATE_CAP
        return max(3, math.ceil(share * expected))

    def pick_near_misses(a, rec, slot, k):
        """Up to k templates, one per concept, least used first (ties broken by a seed)."""
        rng = _rng(seed, a.case_id, "near_miss")
        opts = [t for t in _near_miss_options(a, rec) if tpl.BY_ID[t].concept not in
                slot["concepts"] and t not in slot["near_miss"]
                and usage[t] < cap_for(t)]  # fmt: skip
        opts.sort(key=lambda t: (usage[t], rng.random()))
        chosen = []
        for t in opts:
            if len(chosen) == k:
                break
            if tpl.BY_ID[t].concept not in {tpl.BY_ID[c].concept for c in chosen}:
                chosen.append(t)
        for t in chosen:
            usage[t] += 1
            slot["near_miss"].append(t)
            slot["concepts"].add(tpl.BY_ID[t].concept)
        slot["near_miss"].sort()
        return chosen

    for kind in HARD:
        if kind == "COMPOUND" and partition not in SLICE_PARTITIONS:
            continue
        target = round(RATES[kind] * n)
        pool = [(a, r) for a, r in cases if _eligible(kind, a, r)]
        _rng(seed, partition, kind).shuffle(pool)
        if kind == "COMPOUND":
            # Red-flag-present cases first, until they are COMPOUND_SUPPORTING_SHARE of the
            # target; then the rest (F3 needs both directions, taxonomy "Slice minimums").
            want_s = math.ceil(COMPOUND_SUPPORTING_SHARE * target)
            red = [x for x in pool if x[1].facts.red_flags]
            pool = red[:want_s] + [x for x in pool if x not in red[:want_s]]
        given = 0
        for a, rec in pool:
            if given == target:
                break
            slot = out[a.case_id]
            if len(slot["hard"]) >= MAX_HARD:
                continue
            if kind == "NEAR_MISS":
                k = 2 if _rng(seed, a.case_id, "near_miss_k").random() < 0.5 else 1
                if not pick_near_misses(a, rec, slot, k):
                    continue
            elif kind == "NOT_DOCUMENTED":
                concept = "TX" if (rec.facts.treatment == "none" and not rec.facts.red_flags
                                   and "TX" not in slot["concepts"]) else "EXAM"  # fmt: skip
                if concept in slot["concepts"]:
                    continue
                slot["concepts"].add(concept)
                slot["not_documented"] = concept
            else:
                concept = CONCEPT_OF[kind]
                if concept in slot["concepts"]:
                    continue
                slot["concepts"].add(concept)
            slot["hard"].append(kind)
            given += 1
    # F2: top up gold near-miss spans (order templates don't count) with a second span.
    need = MIN_GOLD_NEAR_MISS_SPANS.get(partition)
    if need:
        gold = sorted([(a, r) for a, r in cases if a.pool == "gold"], key=lambda x: x[0].order)

        def spans():  # F2's spans: near-miss and vague-duration ones; order lines don't count
            return sum(sum(1 for t in out[a.case_id]["near_miss"] if not _is_order(t))
                       + ("VAGUE" in out[a.case_id]["hard"]) for a, _ in gold)  # fmt: skip

        for a, rec in gold:
            if spans() >= need + PLAN_MARGIN:
                break
            slot = out[a.case_id]
            if slot["near_miss"] and len(slot["near_miss"]) < 2:
                pick_near_misses(a, rec, slot, 1)
        if n >= FULL_SIZE and spans() < need:
            raise PlanError(f"{partition}: {spans()} gold near-miss spans, F2 needs {need}")
    need_cmp = MIN_COMPOUND_CASES.get(partition)
    if need_cmp and n >= FULL_SIZE:
        got = sum("COMPOUND" in s["hard"] for s in out.values())
        if got < need_cmp:
            raise PlanError(f"{partition}: {got} compound-negation cases, F3 needs {need_cmp}")
    return {cid: {k: (sorted(v) if isinstance(v, set) else v) for k, v in slot.items()}
            for cid, slot in out.items()}  # fmt: skip


def inherit_plan(slot_plan: dict, spare: Assignment, rec: tpl.Record) -> dict:
    """A spare replacing a rejected slot takes the slot's hard injections, keeping each one
    whose required state the spare's record meets (review A)."""
    keep = {"hard": [], "near_miss": [], "concepts": []}
    near = [t for t in slot_plan["near_miss"] if tpl.BY_ID[t].requires(rec)]
    for kind in slot_plan["hard"]:
        if kind == "NEAR_MISS":
            if near:
                keep["hard"].append(kind)
                keep["near_miss"] = near
        elif _eligible(kind, spare, rec):
            keep["hard"].append(kind)
            if kind == "NOT_DOCUMENTED":
                concept = slot_plan.get("not_documented", "EXAM")
                if concept == "TX" and (rec.facts.treatment != "none" or rec.facts.red_flags):
                    concept = "EXAM"  # the spare's record documents TX: leave out its exam
                keep["not_documented"] = concept
    return keep


def check_minimums(partition: str, records: Sequence[dict]) -> None:
    """The slice minimums on the cases actually generated (review A): raises PlanError."""
    need = MIN_GOLD_NEAR_MISS_SPANS.get(partition)
    if need is not None:
        got = sum(sum(1 for t in r["near_miss"] if not _is_order(t))
                  + ("VAGUE" in r["hard"]) for r in records if r["pool"] == "gold")  # fmt: skip
        if got < need:
            raise PlanError(f"{partition}: {got} gold near-miss spans shipped, F2 needs {need}")
    need = MIN_COMPOUND_CASES.get(partition)
    if need is not None:
        compound = [r for r in records if "COMPOUND" in r["hard"]]
        if len(compound) < need:
            raise PlanError(f"{partition}: {len(compound)} compound cases shipped, F3 needs "
                            f"{need}")  # fmt: skip
        present = sum(bool(r.get("facts", {}).get("red_flags")) for r in compound)
        if present < COMPOUND_SUPPORTING_SHARE * 0.85 * len(compound):
            raise PlanError(f"{partition}: {present} of {len(compound)} compound cases in the "
                            f"red-flag-present direction; F3 needs about "
                            f"{COMPOUND_SUPPORTING_SHARE:.0%}")  # fmt: skip


def episode_weeks(f) -> int:
    return (f.requested_on - f.onset).days // 7


def _drug(rec: tpl.Record) -> str | None:
    return rec.facts.nsaid.split()[0] if rec.facts.nsaid else None


def nsaid_days(rec: tpl.Record) -> int | None:
    """How long the NSAID ran by the request date. In the module it stops when PT ends;
    it is still running if the order came during care or there was no PT."""
    f = rec.facts
    if rec.nsaid_start is None:
        return None
    end = f.requested_on
    if f.pt_course is not None and not f.order_during_care:
        end = f.pt_course.visits[-1]
    return max(0, (end - rec.nsaid_start).days)


def plan_case(a: Assignment, rec: tpl.Record, hard: dict, red_flag_displays: list[str],
              seed: int) -> CasePlan:  # fmt: skip
    """Intended statuses and planted items for one case (spec, "Intended status")."""
    f = rec.facts
    rng = _rng(seed, a.case_id, "case")
    kinds = list(hard["hard"])
    items: list[Item] = []
    status: dict[str, str] = {}
    silent: list[str] = []
    style_silent: list[str] = []
    notes = ["visit"]
    if f.pt_course is not None and rng.random() < 0.6:
        notes.append("pt")
    if rng.random() < 0.4 and f.onset < f.requested_on:
        notes.append("prior")

    def add(concept, role, injection, instruction, note="visit", template=None, min_weeks=None):
        items.append(Item(f"P{len(items) + 1}", concept, role, injection, template, note,
                          instruction, min_weeks))  # fmt: skip

    # RF
    compound = "COMPOUND" in kinds
    if f.red_flags:
        status["RF"] = "MET"
        flags = "; ".join(red_flag_displays) or ", ".join(f.red_flags).replace("_", " ")
        if compound:
            t = "CMP-01" if a.partition == "dev-test" else "CMP-03"
            add("RF", "SUPPORTING", "NEGATION", f"One sentence following this pattern: "
                f"{tpl.BY_ID[t].pattern} (paraphrase it). The red flag is: {flags}.",
                template=t)  # fmt: skip
        else:
            add("RF", "SUPPORTING", "NONE", f"State the recorded red-flag finding(s): {flags}.")
        for display in red_flag_displays:  # the rendered record states each one too
            add("RF", "SUPPORTING", "NONE", display, note="record")
    else:
        rf_refuting = [t for t in hard["near_miss"] if tpl.BY_ID[t].concept == "RF"
                       and tpl.BY_ID[t].gold == "R"]  # fmt: skip
        if compound:
            t = "CMP-02" if a.partition == "dev-test" else "CMP-04"
            status["RF"] = "NOT_MET"
            add("RF", "REFUTING", "NEGATION", f"One sentence following this pattern: "
                f"{tpl.BY_ID[t].pattern} (paraphrase it). Negate a red flag such as saddle "
                f"numbness or bladder retention.", template=t)  # fmt: skip
        elif rf_refuting or rng.random() < SCREEN_RATE:
            status["RF"] = "NOT_MET"
            add("RF", "REFUTING", "NEGATION", "One sentence: a brief negative screen for red "
                "flags (for example fever, unexplained weight loss, bowel or bladder change, "
                "saddle numbness, leg weakness), all absent.")  # fmt: skip
        else:
            status["RF"] = "NOT_DOCUMENTED"
            silent.append("RF")

    # CONS (conservative care: PT, NSAID and home exercise; the longest decides)
    pt_note = "pt" if "pt" in notes else "visit"
    drug, days = _drug(rec), nsaid_days(rec)
    if f.care_bucket == "none":
        status["CONS"] = "NOT_MET"
        negs = [t.id for t in tpl.CATALOG if t.partition == a.partition and t.id.startswith(
            "NEG-") and t.status == "active"]  # fmt: skip
        t = sorted(negs)[rng.randrange(len(negs))]
        what = (
            "physical therapy or home exercises"
            if drug
            else ("physical therapy, medication or home exercises")
        )
        add("CONS", "REFUTING", "NEGATION", f"One sentence, phrased as {tpl.BY_ID[t].pattern} "
            f"(paraphrase it), stating that the patient has not tried {what} for this back "
            f"pain.", template=t)  # fmt: skip
        if drug:
            add("CONS", "REFUTING", "NONE", f"One sentence stating that {drug} was started "
                f"{days} days ago.")  # fmt: skip
    elif "CONTRADICTION" in kinds:
        status["CONS"] = "NOT_MET"  # the record's truth; silver derives NEEDS_JUDGMENT
        # More than the record shows, but never more than the episode has lasted (review).
        claimed = max(4, min(6 + rng.randrange(5), episode_weeks(f)))
        add("CONS", "SUPPORTING", "CONTRADICTION", f"One sentence in which the patient reports "
            f"having completed {claimed} weeks of physical therapy.", min_weeks=4)  # fmt: skip
        add("CONS", "REFUTING", "CONTRADICTION", "(the rendered PT summary line)", note="record")
    elif f.care_bucket == "under_4":
        status["CONS"] = "NOT_MET"
        add("CONS", "REFUTING", "NONE", "(the rendered PT summary line)", note="record")
        if drug and f.order_during_care:
            add("CONS", "REFUTING", "NONE", f"One sentence stating that {drug} was started "
                f"{days} days ago, together with physical therapy.")  # fmt: skip
        elif drug:
            add("CONS", "REFUTING", "NONE", f"One sentence stating that the patient took {drug} "
                f"for only about {days} days, alongside physical therapy, and stopped when "
                f"therapy ended.")  # fmt: skip
    else:
        status["CONS"] = "MET"
        add("CONS", "SUPPORTING", "NONE", "(the rendered PT summary line)", note="record")
        response = {"partial": "some improvement but persistent, limiting pain",
                    "resolved_recurred": "pain eased briefly and then returned"
                    }.get(f.response or "", "no improvement")  # fmt: skip
        if "VAGUE" in kinds:
            vd = tpl.available(a.partition, rec, ("VD",))
            t = sorted(vd)[rng.randrange(len(vd))]
            add("CONS", "NEAR_MISS", "VAGUE_DURATION", f"One sentence mentioning "
                f"{tpl.BY_ID[t].pattern}, paraphrased. Give no number of weeks or visits "
                "anywhere in the notes.", note=pt_note, template=t)  # fmt: skip
        elif "BURIED" in kinds:
            add(
                "CONS",
                "SUPPORTING",
                "BURIED",
                f"One sentence stating that the patient "
                f"completed {f.pt_course.weeks} weeks of physical therapy with {response}. "
                f"Place it once, in an 'Interval update' between carried-forward blocks.",
            )
        else:
            add("CONS", "SUPPORTING", "NONE", f"One sentence stating that the patient "
                f"completed {f.pt_course.weeks} weeks of physical therapy with {response}.",
                note=pt_note)  # fmt: skip

    # TX
    if f.treatment in ("surgery", "injection"):
        status["TX"] = "MET"
        what = (
            "a referral to a spine surgeon"
            if f.treatment == "surgery"
            else "a referral to the back pain clinic to consider an epidural steroid injection"
        )
        add("TX", "SUPPORTING", "NONE", "(the rendered referral procedure)", note="record")
        add("TX", "SUPPORTING", "NONE", f"One sentence stating the plan: {what}, with MRI "
            f"needed first.")  # fmt: skip
    elif hard.get("not_documented") == "TX":
        status["TX"] = "NOT_DOCUMENTED"
        silent.append("TX")
    elif f.red_flags:  # off the red-flag path; unmentioned by style, reported separately
        status["TX"] = "NOT_DOCUMENTED"
        silent.append("TX")
        style_silent.append("TX")
    else:
        status["TX"] = "NOT_MET"
        add("TX", "REFUTING", "NONE", "One sentence stating that the patient declines surgery "
            "and injections.")  # fmt: skip

    # ORD: written deterministically, not by the model
    order_variant = next((t for t in hard["near_miss"] if _is_order(t)), "signed")
    status["ORD"] = "MET" if order_variant == "signed" else "NOT_MET"
    add("ORD", "SUPPORTING" if order_variant == "signed" else "REFUTING",
        "NONE" if order_variant == "signed" else "NEAR_MISS", "(the order's signature line)",
        note="order", template=None if order_variant == "signed" else order_variant)  # fmt: skip

    # EXAM. With red flags unmentioned, no neurological finding may appear either: a normal
    # neuro exam documents the absence of a neurological red flag (Phase 1 review).
    if hard.get("not_documented") == "EXAM":
        status["EXAM"] = "NOT_DOCUMENTED"
        silent.append("EXAM")
    else:
        status["EXAM"] = "MET"
        if "RF" in silent:
            finding = ("lumbar paraspinal tenderness and reduced range of motion, with a normal "
                       "gait; mention no strength, sensation, reflexes or other neurological "
                       "finding")  # fmt: skip
        elif "neuro_deficit" in f.red_flags:
            finding = "weakness of the lower limb"
        else:
            finding = "normal strength, sensation and reflexes in both legs"
        sl = ", straight-leg raise positive" if f.radicular and "RF" not in silent else ""
        add("EXAM", "SUPPORTING", "NONE", f"One sentence of exam findings: {finding}{sl}.")

    # Near-misses other than ORD (which the order document carries)
    for t in hard["near_miss"]:
        tm = tpl.BY_ID[t]
        if tm.concept == "ORD":
            continue
        role = "REFUTING" if tm.gold == "R" else "NEAR_MISS"
        add(tm.concept, role, "NEAR_MISS", f"One sentence mentioning {tm.pattern}. Add no "
            "detail that would say more than that. Paraphrase it; don't reuse its words.",
            template=t)  # fmt: skip

    return CasePlan(a.case_id, a.partition, a.pool, kinds, status, items, silent, notes,
                    buried="BURIED" in kinds, order_variant=order_variant,
                    near_miss=list(hard["near_miss"]),
                    red_flag_displays=list(red_flag_displays) if f.red_flags else [],
                    style_silent=style_silent)  # fmt: skip
