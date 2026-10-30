"""The injection plan for each case (B6.3).

See docs/difficulty-taxonomy.md and docs/specs/note-generator.md.

`plan_partition` decides, seeded and stratified per partition, which cases get which hard
injections; `plan_case` turns a case's record and its hard injections into the concepts'
intended statuses and the items the notes must carry. Everything here is our own wording:
no criterion claim text and no policy text (experiment card F1, field 12).
"""

import hashlib
import random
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
MIN_GOLD_NEAR_MISS_SPANS = {"dev-test": 40}
MIN_COMPOUND_CASES = {"dev-test": 30}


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


def _rng(seed: int, *parts: str) -> random.Random:
    h = hashlib.sha256(":".join([str(seed), *parts]).encode()).hexdigest()
    return random.Random(int(h[:16], 16))


def _near_miss_options(a: Assignment, rec: tpl.Record) -> list[str]:
    return [t for t in tpl.available(a.partition, rec, ("NM",))]


def _eligible(kind: str, a: Assignment, rec: tpl.Record) -> bool:
    f = rec.facts
    if kind == "CONTRADICTION":
        return f.care_bucket == "under_4" and not f.order_during_care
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


def plan_partition(cases: Sequence[tuple[Assignment, tpl.Record]], seed: int) -> dict[str, dict]:
    """Hard injections per case: {case_id: {"hard": [...], "near_miss": [template IDs]}}.

    For each injection, exactly round(rate x cases) eligible cases get it, at most MAX_HARD
    per case and one per concept. Then the dev-test slice minimums are topped up.
    """
    if not cases:
        return {}
    partition = cases[0][0].partition
    assert all(a.partition == partition for a, _ in cases)
    out = {a.case_id: {"hard": [], "near_miss": [], "concepts": set()} for a, _ in cases}
    n = len(cases)
    for kind in HARD:
        if kind == "COMPOUND" and partition not in SLICE_PARTITIONS:
            continue
        target = round(RATES[kind] * n)
        pool = [(a, r) for a, r in cases if _eligible(kind, a, r)]
        _rng(seed, partition, kind).shuffle(pool)
        given = 0
        for a, rec in pool:
            if given == target:
                break
            slot = out[a.case_id]
            if len(slot["hard"]) >= MAX_HARD:
                continue
            if kind == "NEAR_MISS":
                opts = [t for t in _near_miss_options(a, rec)
                        if tpl.BY_ID[t].concept not in slot["concepts"]]  # fmt: skip
                if not opts:
                    continue
                rng = _rng(seed, a.case_id, "near_miss")
                k = 2 if len(opts) > 1 and rng.random() < 0.5 else 1
                chosen = sorted(rng.sample(opts, k))
                slot["near_miss"] = chosen
                slot["concepts"] |= {tpl.BY_ID[t].concept for t in chosen}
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
    # Slice minimums (dev-test): give 1-span near-miss gold cases a second span until met.
    need = MIN_GOLD_NEAR_MISS_SPANS.get(partition)
    if need:
        gold = [(a, r) for a, r in cases if a.pool == "gold"]

        def spans():
            return sum(len(out[a.case_id]["near_miss"]) for a, _ in gold)

        for a, rec in sorted(gold, key=lambda x: x[0].order):
            if spans() >= need:
                break
            slot = out[a.case_id]
            if len(slot["near_miss"]) == 1:
                extra = [t for t in _near_miss_options(a, rec) if t not in slot["near_miss"]
                         and tpl.BY_ID[t].concept not in slot["concepts"]]  # fmt: skip
                if extra:
                    slot["near_miss"].append(sorted(extra)[0])
                    slot["concepts"].add(tpl.BY_ID[extra[0]].concept)
    return {cid: {k: (sorted(v) if isinstance(v, set) else v) for k, v in slot.items()}
            for cid, slot in out.items()}  # fmt: skip


def _red_flag_words(rec: tpl.Record) -> str:
    return ", ".join(rec.facts.red_flags).replace("_", " ")


def plan_case(a: Assignment, rec: tpl.Record, hard: dict, red_flag_displays: list[str],
              seed: int) -> CasePlan:  # fmt: skip
    """Intended statuses and planted items for one case (spec, "Intended status")."""
    f = rec.facts
    rng = _rng(seed, a.case_id, "case")
    kinds = list(hard["hard"])
    items: list[Item] = []
    status: dict[str, str] = {}
    silent: list[str] = []
    notes = ["visit"]
    if f.pt_course is not None and rng.random() < 0.6:
        notes.append("pt")
    if rng.random() < 0.4 and f.onset < f.requested_on:
        notes.append("prior")

    def add(concept, role, injection, instruction, note="visit", template=None):
        items.append(Item(f"P{len(items) + 1}", concept, role, injection, template, note,
                          instruction))  # fmt: skip

    # RF
    compound = "COMPOUND" in kinds
    if f.red_flags:
        status["RF"] = "MET"
        flags = "; ".join(red_flag_displays) or _red_flag_words(rec)
        if compound:
            t = "CMP-01" if a.partition == "dev-test" else "CMP-03"
            add(
                "RF",
                "SUPPORTING",
                "NEGATION",
                f"One sentence following this pattern: "
                f"{tpl.BY_ID[t].pattern} (paraphrase it). The red flag is: {flags}.",
                template=t,
            )
        else:
            add("RF", "SUPPORTING", "NONE", f"State the recorded red-flag finding(s): {flags}.")
    else:
        rf_refuting = [t for t in hard["near_miss"] if tpl.BY_ID[t].concept == "RF"
                       and tpl.BY_ID[t].gold == "R"]  # fmt: skip
        if compound:
            t = "CMP-02" if a.partition == "dev-test" else "CMP-04"
            status["RF"] = "NOT_MET"
            add(
                "RF",
                "REFUTING",
                "NEGATION",
                f"One sentence following this pattern: "
                f"{tpl.BY_ID[t].pattern}. Negate a red flag such as saddle numbness or "
                f"bladder retention.",
                template=t,
            )
        elif rf_refuting or rng.random() < SCREEN_RATE:
            status["RF"] = "NOT_MET"
            add(
                "RF",
                "REFUTING",
                "NEGATION",
                "One sentence: a brief negative screen for red "
                "flags (for example fever, unexplained weight loss, bowel or bladder change, "
                "saddle numbness, leg weakness), all absent.",
            )
        else:
            status["RF"] = "NOT_DOCUMENTED"
            silent.append("RF")

    # CONS
    pt_note = "pt" if "pt" in notes else "visit"
    if f.care_bucket == "none":
        status["CONS"] = "NOT_MET"
        add(
            "CONS",
            "REFUTING",
            "NEGATION",
            "One sentence stating that the patient has not yet "
            "tried physical therapy, medication or home exercises for this back pain.",
        )
    elif "CONTRADICTION" in kinds:
        status["CONS"] = "NOT_MET"  # the record's truth; silver derives NEEDS_JUDGMENT
        add(
            "CONS",
            "SUPPORTING",
            "CONTRADICTION",
            "One sentence in which the patient reports "
            "having completed a full course of physical therapy. Do not give a number of "
            "visits or weeks.",
        )
        add("CONS", "REFUTING", "CONTRADICTION", "(the rendered PT summary line)", note="record")
    elif f.care_bucket == "under_4":
        status["CONS"] = "NOT_MET"
        add("CONS", "REFUTING", "NONE", "(the rendered PT summary line)", note="record")
    else:
        status["CONS"] = "MET"
        add("CONS", "SUPPORTING", "NONE", "(the rendered PT summary line)", note="record")
        response = {"partial": "some improvement but persistent, limiting pain",
                    "resolved_recurred": "pain eased briefly and then returned"
                    }.get(f.response or "", "no improvement")  # fmt: skip
        if "VAGUE" in kinds:
            vd = [t for t in tpl.available(a.partition, rec, ("VD",))]
            t = sorted(vd)[rng.randrange(len(vd))]
            add(
                "CONS",
                "NEAR_MISS",
                "VAGUE_DURATION",
                f"One sentence mentioning "
                f"{tpl.BY_ID[t].pattern}, paraphrased. Give no number of weeks or visits "
                "anywhere in the notes.",
                note=pt_note,
                template=t,
            )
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
            add(
                "CONS",
                "SUPPORTING",
                "NONE",
                f"One sentence stating that the patient "
                f"completed {f.pt_course.weeks} weeks of physical therapy with {response}.",
                note=pt_note,
            )

    # TX
    if f.treatment in ("surgery", "injection"):
        status["TX"] = "MET"
        what = (
            "a referral to a spine surgeon"
            if f.treatment == "surgery"
            else ("a referral to the back pain clinic to consider an epidural steroid injection")
        )
        add("TX", "SUPPORTING", "NONE", "(the rendered referral procedure)", note="record")
        add(
            "TX",
            "SUPPORTING",
            "NONE",
            f"One sentence stating the plan: {what}, with MRI needed first.",
        )
    elif hard.get("not_documented") == "TX" or f.red_flags:
        status["TX"] = "NOT_DOCUMENTED"
        silent.append("TX")
    else:
        status["TX"] = "NOT_MET"
        add(
            "TX",
            "REFUTING",
            "NONE",
            "One sentence stating that the patient does not want "
            "surgery or injections and that imaging is unlikely to change management.",
        )

    # ORD: written deterministically, not by the model
    order_variant = "signed"
    for t in hard["near_miss"]:
        if tpl.BY_ID[t].concept == "ORD":
            order_variant = t
    status["ORD"] = "MET" if order_variant == "signed" else "NOT_MET"
    add(
        "ORD",
        "SUPPORTING" if order_variant == "signed" else "REFUTING",
        "NONE" if order_variant == "signed" else "NEAR_MISS",
        "(the order's signature line)",
        note="order",
        template=None if order_variant == "signed" else order_variant,
    )

    # EXAM
    if hard.get("not_documented") == "EXAM":
        status["EXAM"] = "NOT_DOCUMENTED"
        silent.append("EXAM")
    else:
        status["EXAM"] = "MET"
        neuro = (
            "weakness of the lower limb"
            if "neuro_deficit" in f.red_flags
            else ("normal strength, sensation and reflexes in both legs")
        )
        add(
            "EXAM",
            "SUPPORTING",
            "NONE",
            f"One sentence of exam findings: {neuro}"
            f"{', straight-leg raise positive' if f.radicular else ''}.",
        )

    # Near-misses other than ORD (which the order document carries)
    for t in hard["near_miss"]:
        tm = tpl.BY_ID[t]
        if tm.concept == "ORD":
            continue
        role = "REFUTING" if tm.gold == "R" else "NEAR_MISS"
        add(
            tm.concept,
            role,
            "NEAR_MISS",
            f"One sentence mentioning {tm.pattern}. Add no detail that would say more than "
            "that. Paraphrase it; don't reuse its words.",
            template=t,
        )

    return CasePlan(a.case_id, a.partition, a.pool, kinds, status, items, silent, notes,
                    buried="BURIED" in kinds, order_variant=order_variant,
                    near_miss=list(hard["near_miss"]))  # fmt: skip
