"""Silver labels: generation records -> per-leaf InjectionManifests -> silver GoldLabels
(B7.1; docs/specs/silver-labels.md, docs/difficulty-taxonomy.md "Silver labels").

    uv run python -m policylens.labels.silver --tree <tree.json> --concept-map <map.json>

Only silver-pool cases get silver labels; gold-pool labels come from people (D-007, D-020).
"""

import argparse
import json
import os
import re
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from pydantic import ValidationError

from policylens import config
from policylens.data import cases as case_io
from policylens.data import splits
from policylens.data.notes import order as order_notes
from policylens.data.notes.templates import CATALOG
from policylens.schemas import (
    CriteriaTree,
    Criterion,
    CriterionType,
    GoldLabel,
    InjectionManifest,
    LabeledSpan,
    PARequest,
)
from policylens.schemas.manifest import ManifestCriterion, PlantedSpan
from policylens.schemas.spans import SourceSpan
from policylens.verify.span import check_label, check_manifest

CONCEPTS = ("RF", "CONS", "TX", "ORD", "EXAM", "IMG", "PURPOSE")  # IMG, PURPOSE: the order
# PlantedSpan.role -> silver (stance, support); DISTRACTOR never becomes evidence (taxonomy).
EVIDENCE = {
    "SUPPORTING": ("SUPPORTS", "ENTAILED"),
    "REFUTING": ("REFUTES", "ENTAILED"),
    "NEAR_MISS": ("SUPPORTS", "NOT_ENTAILED"),
}
ALWAYS_JUDGMENT = (CriterionType.JUDGMENT, CriterionType.UNRESOLVABLE)
DEV_PARTITIONS = tuple(p for p in splits.PARTITIONS if p != "holdout")
GEN_RECORDS = config.MANIFESTS_DIR / "concept"


class SilverError(ValueError):
    def __init__(self, problems: list[str]):
        self.problems = problems
        super().__init__("\n".join(problems))


# --- the concept map ------------------------------------------------------------------------

RULES = (None, "red_flag_group", "stated_deficit", "red_flag_purpose", "none",
         "red_flag_screen", "conservative_trial", "presumed_purpose", "clinical_question",
         "signed_order")  # fmt: skip
RED_FLAG_RULES = ("red_flag_group", "red_flag_screen")
# Tree v0 used Track A's proposed answers (Oct 30): red_flag_group, red_flag_purpose. Tree v1
# uses rubric v1 (D-035; labeling guide §6): red_flag_screen, conservative_trial and
# presumed_purpose. One rule each, so a changed rubric answer changes one function.
# v0's C4-C6: only a denial of the whole list refutes a group; a partial denial leaves it
# unsettled. v1's: a screen refutes every leaf whose items it names (Q4, Q18).
WHOLE_GROUP = re.compile(
    r"\bno (other |further )?red[- ]flags?\b|\bno red[- ]flag (symptoms|signs|features|"
    r"findings)\b|\b(denies|without|negative for|free of) (any |all )?(other )?red[- ]flags?|"
    r"red[- ]flags?[^.\n]*\b(absent|negative|none)\b",
    re.I,
)
GROUP_WORDS = {  # what puts a partial denial on a group's leaf
    "trauma": r"trauma|\bfall\b|\bfell\b|fractur|osteopor|injur|accident",
    "cancer_infection": r"cancer|malignan|neoplas|tumou?r|metasta|fever|febrile|chills|weight|"
    r"infect|bacter|drug|intravenous|\biv\b|immun|night|supine|lying",
    "neurologic": r"saddle|bladder|bowel|incontinen|retention|urin|neuro|weak|numb|sensat|"
    r"sensory|strength|reflex|sphincter|perine|perianal|tingl|paresth|foot drop|nerve root",
}
# v1: what a SUPPORTING quote must name to settle its group's leaf on its own (rubric v1, rule 1).
# Trauma needs the trauma itself, not a bone risk alone (Q7); a cauda equina condition settles C6.
SETTLE_WORDS = {
    "trauma": r"trauma|\bfall\b|\bfell\b|fractur|injur|accident|collision",
    "cancer_infection": GROUP_WORDS["cancer_infection"],
    "neurologic": GROUP_WORDS["neurologic"] + r"|cauda|equina",
}
NEURO_FLAGS = {"neuro_deficit", "cauda_equina"}  # C9: a deficit the record codes as a finding
# C4 (rubric v1 rule 1, Q7, Q17): minor trauma settles it only in a quote that also shows the
# bone risk; major trauma settles it alone. A trauma quote with neither is doubtful.
BONE_RISK = re.compile(
    r"osteopor|osteopen|(?<!non)(?<!non-)steroid(?!al)(?!s? injection)|prednis|glucocorticoid|"
    r"fragility|bone (density|loss)|\bdexa\b|\bdxa\b",
    re.I,
)
# Q7, Q17: a bone risk the same passage rules out ("no history of osteoporosis", "DEXA last
# year was normal") refutes C4, beside minor trauma.
RULED_OUT_RISK = re.compile(
    r"\b(no|denies|without|negative for)\s+(\w+\s+){0,3}(osteopor|osteopen|fragility|"
    r"steroid|prednis)|\bnot\s+osteopor|(dexa|dxa|bone density)[^.;\n]{0,30}\b(normal|"
    r"negative|unremarkable)|(osteopor|osteopen)[^.;\n]{0,20}(ruled out|excluded)",
    re.I,
)
MAJOR_TRAUMA = re.compile(
    r"collision|motor vehicle|car accident|from (a )?height|ladder|roof|balcony|"
    r"high[- ](energy|speed)",
    re.I,
)
# C6 (Q18): an exam naming normal strength, sensation or reflexes is a screen of the leaf.
NORMAL_EXAM = re.compile(
    r"(\bnormal|intact|5/5|symmetric)[^.\n]*(strength|sensation|reflex)|"
    r"(strength|sensation|reflexes?)[^.\n]*(\bnormal|intact|5/5|symmetric)",
    re.I,
)
# A deficit beside a normal item ("decreased sensation in the left L5 dermatome; reflexes
# symmetric") makes the line no screen: it doesn't name C6's items as absent.
EXAM_DEFICIT = re.compile(
    r"abnormal|decreas|diminish|reduc|absent|weak|\b[0-4](\+)?/5|\bloss\b|impair|numb|"
    r"asymmetr|hyporeflex|hyperreflex|deficit",
    re.I,
)
# A denied deficit ("no focal neurological deficits") is part of a normal exam, not a deficit.
NEGATED_DEFICIT = re.compile(
    r"\b(no|without|denies)\s+(\w+\s+){0,3}(deficits?|weakness|numbness|loss|"
    r"abnormalit(y|ies))\b",
    re.I,
)
# Teja's rulings of Nov 9 on the re-audit (B9.2; docs/specs/silver-labels.md, Nov 12 update).
# V1, C15: a record line under TX naming none of these is a referral, not the treatment itself.
AGGRESSIVE = re.compile(r"surg|inject|epidural|ablation|fusion|decompress|laminect|discect|"
                        r"facet|nerve block", re.I)  # fmt: skip
# V4, C10: a visit-note plan sentence whose decision waits on the MRI.
MRI_WAIT = re.compile(r"(pending|following|after|once|until|depend\w*|based on|results of)"
                      r"[^.]{0,60}\b(MRI|imaging)\b|\b(MRI|imaging)\b[^.]{0,40}\b(required|"
                      r"needed)\b[^.]{0,10}\bfirst\b", re.I)  # fmt: skip
# V7, C6: the patient's own report, beside a coded condition or an exam that settles the leaf.
REPORT = re.compile(r"\b(reports?|notes?|complains?|describes?|endorses?|states?)\b", re.I)
# V6a, C6: a near-miss template that names a flag's item without screening for it.
NOT_SCREENS = ("NM-RF-05",)
# V2, C15 (Teja, Nov 12): the order's clinical question by kind. A suspected tumor or an active
# treatment decision waiting on the MRI is ENTAILED; a rule-out documents no red flag, so it is
# NOT_ENTAILED (V3: the chart decides C4-C6, and so C15); disc and degenerative questions are
# Q15's presumption and aren't cited.
QUESTION_SUPPORT = {"cancer": "ENTAILED", "weight_loss_night": "ENTAILED",
                    "surgery": "ENTAILED", "injection": "ENTAILED",
                    "infection": "NOT_ENTAILED", "neuro_deficit": "NOT_ENTAILED",
                    "cauda_equina": "NOT_ENTAILED", "trauma_osteoporosis": "NOT_ENTAILED",
                    "disc": None, "degenerative": None}  # fmt: skip
# C5: a review-of-systems sentence naming at least one C5 item as absent is a screen of C5
# (rubric v1 Q4, Q18). A bare "ROS negative" names no item, so it isn't. Found in the notes by
# this rule, not planted: such a span is REFUTING with injection NEGATION in the manifest.
ROS_ITEMS = (
    r"fevers?|febrile|chills|rigors|night sweats|(unexplained |unintentional |"
    r"unintended )?weight loss|cancer|malignan\w*|tumou?rs?|neoplas\w*|"
    r"(intravenous|iv) drug|immunosuppress\w*|infections?|night pain|pain at night"
)
ROS_DENIAL = re.compile(rf"\b(no|denies|denied|negative for|without|free of|absence of)\b"
                        rf"[^.;\n]{{0,60}}?\b({ROS_ITEMS})\b|\b({ROS_ITEMS})\s*:\s*"
                        rf"(no|none|denies|denied|negative|absent)\b", re.I)  # fmt: skip
# A sentence that also reports something present is no screen.
ROS_PRESENT = re.compile(r"\b(reports?|endorses?|positive for|admits|complains? of|but|"
                         r"however|except)\b", re.I)  # fmt: skip
ROS_SENTENCE = re.compile(r"[^.!?\n]+[.!?]?")
# Ishan's guard: a denial naming the very item a settling quote reports present is a conflict,
# so C5 goes to the nurse (NEEDS_JUDGMENT). Items by name, synonyms together.
ROS_ITEM_NAMES = {
    "fever": r"fevers?|febrile", "chills": r"chills", "rigors": r"rigors",
    "night sweats": r"night sweats", "weight loss": r"weight loss",
    "cancer": r"cancer|malignan\w*|tumou?rs?|neoplas\w*", "iv drug": r"(intravenous|iv) drug",
    "immunosuppression": r"immunosuppress\w*", "infection": r"infections?",
    "night pain": r"night pain|pain at night",
}  # fmt: skip
ROS_SKIP_SOURCES = ("imaging_order",)  # the order's red-flag field is planted already (D-036)
# A near-miss template's gold treatment (taxonomy): R refutes its leaf, N is a near-miss.
TEMPLATE_GOLD = {t.id: t.gold for t in CATALOG}
# C8: a signature with no date is NOT_DOCUMENTED, "the order shows no signature or date and
# nothing says why" (rubric v1, C8; Oct 31); a pending signature (NM-ORD-01) is NOT_MET.
UNDATED_SIGNATURE = ("NM-ORD-02",)


@dataclass(frozen=True)
class Rule:
    concept: str
    rule: str | None = None
    red_flags: tuple[str, ...] = ()
    group: str | None = None  # a key of GROUP_WORDS
    # red_flag_screen: flags documented by a coded condition alone are doubtful (C6's weakness,
    # rubric v1 Q8): MET only with the exam result (record_extras), else NEEDS_JUDGMENT
    doubtful: tuple[str, ...] = ()


def _rule(cid: str, entry, problems: list[str]) -> Rule | None:
    if isinstance(entry, str):
        entry = {"concept": entry}
    if not isinstance(entry, Mapping):
        problems.append(f"{cid}: an entry is a concept name or an object")
        return None
    r = Rule(concept=entry.get("concept"), rule=entry.get("rule"),
             red_flags=tuple(entry.get("red_flags", ())), group=entry.get("group"),
             doubtful=tuple(entry.get("doubtful", ())))  # fmt: skip
    if r.concept not in CONCEPTS:
        problems.append(f"{cid}: unknown concept {r.concept!r}")
    if r.rule not in RULES:
        problems.append(f"{cid}: unknown rule {r.rule!r}")
    if r.rule in RED_FLAG_RULES and (not r.red_flags or r.group not in GROUP_WORDS):
        problems.append(f"{cid}: a {r.rule} names its red_flags and its group")
    if r.rule in RED_FLAG_RULES and not set(r.doubtful) <= set(r.red_flags):
        problems.append(f"{cid}: doubtful flags must be among its red_flags")
    return r


def load_map(obj: Mapping, tree: CriteriaTree) -> dict[str, Rule]:
    """{leaf id: Rule}, checked against the tree: every leaf mapped, nothing else. A
    top-level "templates" object maps each red-flag near-miss template to its leaf."""
    problems = []
    if obj.get("tree_version") != tree.tree_version:
        problems.append(f"map is for tree {obj.get('tree_version')}, not {tree.tree_version}")
    leaves = obj.get("leaves") or {}
    ids = {n.id: n for n in tree.nodes()}
    out = {}
    for cid, entry in sorted(leaves.items()):
        if cid not in ids:
            problems.append(f"{cid}: not in the tree")
        elif ids[cid].operator != "LEAF":
            problems.append(f"{cid}: not a leaf")
        if (r := _rule(cid, entry, problems)) is not None:
            out[cid] = r
    unmapped = sorted(n.id for n in tree.leaves() if n.id not in leaves)
    if unmapped:
        problems.append(f"leaves no concept settles (ask Track A): {unmapped}")
    for t, leaf in sorted((obj.get("templates") or {}).items()):
        if leaf not in out or out[leaf].rule not in RED_FLAG_RULES:
            problems.append(f"template {t}: {leaf} is not a red-flag group leaf")
    if problems:
        raise SilverError(problems)
    return out


def load_templates(obj: Mapping) -> dict[str, str]:
    return dict(obj.get("templates") or {})


# --- per-leaf plans -------------------------------------------------------------------------


@dataclass
class LeafPlan:
    status: str  # the leaf's intended status
    planted: list[dict]  # generation-record spans, with the role they have for this leaf
    # Quotes kept out of the manifest, with their "stance" (REFUTES unless given) and "support"
    # (NOT_ENTAILED unless given): v0's partial denials, v1's quotes that name a flag without
    # settling it, and v1's screens beside a present flag (REFUTES/ENTAILED).
    unsettled: list[dict] = field(default_factory=list)
    doubtful: bool = False  # a doubtful red flag: NEEDS_JUDGMENT, its quotes NOT_ENTAILED


def _with(p: Mapping, role: str) -> dict:
    return dict(p, role=role)


def _of(record: Mapping, concept: str) -> list[dict]:
    return [p for p in record["planted"] if p["concept"] == concept]


def _clash(spans: Sequence[Mapping]) -> bool:
    return any(p["injection"] == "CONTRADICTION" for p in spans)


def _ros_screen(record: Mapping, case: PARequest) -> list[dict]:
    """C5's review-of-systems screens: each note sentence naming a C5 item as absent, outside
    every planted span, as a REFUTING span found by rule (ROS_DENIAL)."""
    taken = [(p["document_id"], p["start_char"], p["end_char"]) for p in record["planted"]]
    out = []
    for d in case.documents:
        if d.kind != "note" or d.source in ROS_SKIP_SOURCES:
            continue
        for m in ROS_SENTENCE.finditer(d.text):
            lead = len(m.group()) - len(m.group().lstrip())
            start, end = m.start() + lead, m.end()
            quote = d.text[start:end].rstrip()
            end = start + len(quote)
            if (not quote or not ROS_DENIAL.search(quote) or ROS_PRESENT.search(quote)
                    or any(doc == d.document_id and s < end and start < e
                           for doc, s, e in taken)):  # fmt: skip
                continue
            out.append({"concept": "RF", "item": "ROS-rule", "role": "REFUTING",
                        "injection": "NEGATION", "template_id": None,
                        "document_id": d.document_id, "start_char": start, "end_char": end,
                        "quote": quote})  # fmt: skip
    return out


def _ros_items(quote: str) -> set[str]:
    return {n for n, w in ROS_ITEM_NAMES.items() if re.search(rf"\b({w})\b", quote, re.I)}


def _red_flag_screen(record: Mapping, cid: str, r: Rule, templates: Mapping[str, str],
                     case: PARequest | None = None) -> LeafPlan:  # fmt: skip
    """Rubric v1, Q4 and Q18: a screen refutes every leaf whose items it names, or every leaf
    when it denies red flags as a whole (the order's red-flag field among them). Q8: a flag
    the record only codes, with no side, grade or course, is doubtful. With `case`, C5 also
    reads the notes' review-of-systems denials (_ros_screen)."""
    flags = set(record["facts"]["red_flags"])
    words = re.compile(GROUP_WORDS[r.group], re.I)
    settles = re.compile(SETTLE_WORDS[r.group], re.I)
    mine = flags & set(r.red_flags)
    planted, unsettled, trauma = [], [], []
    spans = _of(record, "RF")
    if r.group == "neurologic":  # Q18: a normal exam screens C6, though EXAM planted it
        spans += [dict(p, role="REFUTING", item="EXAM-screen") for p in _of(record, "EXAM")
                  if NORMAL_EXAM.search(p["quote"])
                  and not EXAM_DEFICIT.search(NEGATED_DEFICIT.sub("", p["quote"]))]  # fmt: skip
    if r.group == "cancer_infection" and case is not None:
        spans += _ros_screen(record, case)
    for p in spans:
        t = p["template_id"]
        own = False
        if p["injection"] == "NEAR_MISS" and t and t.startswith("NM-RF-"):
            if t not in templates:
                raise SilverError([f"{record['case_id']}: template {t} has no leaf in the map"])
            if templates[t] != cid:
                continue
            if t in NOT_SCREENS:  # V6a: it names the item without screening for it
                unsettled.append(dict(p, stance="REFUTES", support="NOT_ENTAILED"))
                continue
            if TEMPLATE_GOLD.get(t) != "R":  # N: a near-miss, never settling its leaf
                planted.append(_with(p, "NEAR_MISS"))
                continue
            own = True  # R: the template refutes its leaf, as a screen of it (taxonomy)
        if p["role"] == "SUPPORTING" and mine:
            if r.group == "trauma" and p["injection"] != "CONTRADICTION":
                if settles.search(p["quote"]) and RULED_OUT_RISK.search(p["quote"]):
                    planted.append(dict(p, role="REFUTING"))  # minor trauma, risk ruled out
                elif settles.search(p["quote"]) and (BONE_RISK.search(p["quote"])
                                                   or MAJOR_TRAUMA.search(p["quote"])):  # fmt: skip
                    planted.append(p)
                elif settles.search(p["quote"]):
                    trauma.append(p)  # minor trauma alone: doubtful unless a quote settles it
                elif flags <= set(r.red_flags) or words.search(p["quote"]):
                    unsettled.append(dict(p, stance="SUPPORTS"))  # a bone risk alone
            elif (p["item"] == "RF-exam" or p["injection"] == "CONTRADICTION"
                    or settles.search(p["quote"])):  # fmt: skip
                planted.append(p)
            elif flags <= set(r.red_flags) or words.search(p["quote"]):
                # names the flag without settling it alone, e.g. a bone risk with no trauma
                unsettled.append(dict(p, stance="SUPPORTS"))
        elif p["role"] == "REFUTING":
            screen = (
                own
                or p["item"] == "RF-screen"
                or WHOLE_GROUP.search(p["quote"])
                or words.search(p["quote"])
            )
            if screen and mine:
                # A screen naming other items beside a present one: the present item settles
                # the leaf, and the screen stays REFUTES/ENTAILED (rubric v1, "A present item
                # and a screen"). It stays out of the manifest, whose MET has no REFUTING span.
                unsettled.append(dict(p, support="ENTAILED"))
            elif screen:
                planted.append(p)
    if mine and not any(p["role"] == "SUPPORTING" for p in planted) and any(
            p["role"] == "REFUTING" and r.group == "trauma" for p in planted):  # fmt: skip
        # Q7, Q17: the trauma's own passage rules the bone risk out
        return LeafPlan("NOT_MET", planted, unsettled + [dict(q, stance="SUPPORTS")
                                                         for q in trauma])  # fmt: skip
    if mine and trauma and not any(p["role"] == "SUPPORTING" for p in planted):
        # Q7: minor trauma with the bone risk in no settling quote goes to the nurse (D-021)
        return LeafPlan("MET", trauma, unsettled, doubtful=True)
    unsettled += [dict(p, stance="SUPPORTS") for p in trauma]
    if mine and not any(p["role"] == "SUPPORTING" for p in planted):
        raise SilverError([f"{record['case_id']} {cid}: a flag of the leaf, but no quote "
                           f"settles it"])  # fmt: skip
    if mine:
        present = set().union(*(_ros_items(p["quote"]) for p in planted
                                if p["role"] == "SUPPORTING"))  # fmt: skip
        if any(p["item"] == "ROS-rule" and _ros_items(p["quote"]) & present for p in unsettled):
            # Ishan's guard: the review of systems denies an item the case reports present
            return LeafPlan("MET", planted, [
                dict(p, support="NOT_ENTAILED") if p["item"] == "ROS-rule" else p
                for p in unsettled], doubtful=True)  # fmt: skip
        if r.doubtful and mine <= set(r.doubtful) and not _clash(planted):
            exam = [p for p in planted if p["item"] == "RF-exam"]
            others = [p for p in planted if p["item"] != "RF-exam"]
            if exam:  # the exam result settles it; the coded condition and reports don't
                rest = [dict(p, stance="SUPPORTS") for p in others if p["role"] == "SUPPORTING"]
                return LeafPlan("MET", exam, unsettled + rest)
            return LeafPlan("MET", planted, unsettled, doubtful=True)
        if r.group == "neurologic" and not _clash(planted):
            # V7: the patient's report beside a coded condition or an exam that settles C6 is
            # SUPPORTS/NOT_ENTAILED; "report" marks it for C15 (plans)
            settling = [p for p in planted if p["role"] == "SUPPORTING"
                        and (p["document_id"].startswith("fhir_resource")
                             or p["item"] == "RF-exam")]  # fmt: skip
            reports = [p for p in planted if p["role"] == "SUPPORTING" and p not in settling
                       and p["concept"] == "RF" and REPORT.search(p["quote"])]  # fmt: skip
            if settling and reports:
                return LeafPlan(
                    "MET",
                    [p for p in planted if p not in reports],
                    unsettled + [dict(p, stance="SUPPORTS", report=True) for p in reports],
                )
        return LeafPlan("MET", planted, unsettled)
    if any(p["role"] == "REFUTING" for p in planted):
        return LeafPlan("NOT_MET", planted, unsettled)
    return LeafPlan("NOT_DOCUMENTED", [p for p in planted if p["role"] == "NEAR_MISS"],
                    unsettled)  # fmt: skip


def _conservative_trial(record: Mapping) -> LeafPlan:
    """Rubric v1's C2: symptoms under four weeks are NOT_MET, citing the record's onset (Q9);
    care shorter than four weeks with longer symptoms leaves C2 NOT_DOCUMENTED, since care may
    exist elsewhere, and its quotes are REFUTES/NOT_ENTAILED."""
    spans, st = _of(record, "CONS"), record["status"]["CONS"]
    if _clash(spans):
        return LeafPlan(st, spans)
    if any(p["item"] == "CONS-onset" for p in spans):
        if st != "NOT_MET":
            return LeafPlan(st, spans)
        # V5: the dated onset under four weeks settles NOT_MET on its own; the short care's
        # quotes are REFUTES/NOT_ENTAILED
        short = [p for p in spans if p["role"] == "REFUTING" and p["item"] != "CONS-onset"]
        # A denial of all care settles it too and stays REFUTES/ENTAILED (Teja, Nov 13). With
        # a drug started, the generator's denial leaves the drug out and sits beside its quote.
        if record["facts"]["care_bucket"] == "none" and all(
                p["injection"] == "NEGATION" for p in short):  # fmt: skip
            return LeafPlan("NOT_MET", spans)
        return LeafPlan("NOT_MET", [p for p in spans if p not in short], short)
    if st == "NOT_MET" and record["facts"]["care_bucket"] == "under_4":
        return LeafPlan("NOT_DOCUMENTED", [p for p in spans if p["role"] != "REFUTING"],
                        [p for p in spans if p["role"] == "REFUTING"])  # fmt: skip
    if st == "MET":
        # D-040 (Q2, Q17): MET needs one quote with the care and the persisting symptoms. A
        # rendered record line (a care plan, a medication course) shows the care only.
        record_lines = [p for p in spans if p["role"] == "SUPPORTING"
                        and p["document_id"].startswith("fhir_resource")]  # fmt: skip
        rest = [p for p in spans if p not in record_lines]
        loose = [dict(p, stance="SUPPORTS") for p in record_lines]
        if not any(p["role"] == "SUPPORTING" for p in rest):
            return LeafPlan("NOT_DOCUMENTED", rest, loose)
        return LeafPlan("MET", rest, loose)
    return LeafPlan(st, spans)


def _presumed_purpose(record: Mapping, r: Rule, settled: Sequence[Mapping] = (),
                      doubt: bool = True, reports: Sequence[Mapping] = ()) -> LeafPlan:  # fmt: skip
    """Rubric v1's C15 (Q15): without a red flag the MRI is presumed to evaluate disc disease,
    and nothing is cited for that half, so C15 turns on TX. A documented red-flag condition is
    another purpose: MET, citing it. A doubtful flag (`doubtful`, a coded weakness alone) isn't
    a documented condition: unless TX settles C15, it is doubtful too, so NEEDS_JUDGMENT and
    the case goes to the nurse (D-021). `settled` holds the spans that settle a red-flag leaf
    (plans), and only those are cited for the condition; `reports`, the patient's reports
    beside them (V7), are cited SUPPORTS/NOT_ENTAILED. The order's clinical question is cited
    by its kind (V2, _question)."""
    return _question(record, _purpose(record, settled, doubt, reports))


def _purpose(record: Mapping, settled: Sequence[Mapping], doubt: bool,
             reports: Sequence[Mapping]) -> LeafPlan:  # fmt: skip
    tx = _of(record, "TX")
    flags = set(record["facts"]["red_flags"])
    reported = [dict(p, stance="SUPPORTS", support="NOT_ENTAILED") for p in reports]  # V7
    if flags and not _clash(tx):
        near = [p for p in tx if p["role"] == "NEAR_MISS"]
        if settled:
            return LeafPlan("MET", [dict(p) for p in settled] + near, reported)
        if record["status"]["TX"] == "MET" or not doubt:
            return _treatment(record, tx, reported)  # no flag documented: TX decides
        rf = [p for p in _of(record, "RF") if p["role"] == "SUPPORTING"]
        return LeafPlan("MET", rf + near, reported, doubtful=True)
    return _treatment(record, tx, reported)


def _question_kind(quote: str) -> str | None:
    """The kind of the order's clinical question (order.WORDINGS' `question:<kind>`), or None for
    a wording not in the banks."""
    q = quote.lower()
    kinds = {slot.split(":", 1)[1] for slot, ws in order_notes.WORDINGS.items()
             if slot.startswith("question:") for w in ws if w.rstrip(".").lower() in q}  # fmt: skip
    return kinds.pop() if len(kinds) == 1 else None


def _question(record: Mapping, lp: LeafPlan) -> LeafPlan:
    """V2: C15 cites the order's clinical question by its kind (QUESTION_SUPPORT). ENTAILED, it
    settles C15; NOT_ENTAILED, it is context. A question is never cited on a doubtful C15, and
    never takes C15 from MET to NOT_DOCUMENTED."""
    q = [p for p in _of(record, "PURPOSE") if p["role"] == "SUPPORTING"]
    if not q or lp.doubtful or _clash(lp.planted):
        return lp
    support = QUESTION_SUPPORT.get(_question_kind(q[0]["quote"]))
    if support is None:  # disc or degenerative (Q15's presumption), or not a bank wording
        return lp
    if support == "ENTAILED" and lp.status in ("MET", "NOT_DOCUMENTED"):
        keep = lp.planted if lp.status == "MET" else [p for p in lp.planted
                                                      if p["role"] == "NEAR_MISS"]  # fmt: skip
        return LeafPlan("MET", keep + [_with(q[0], "SUPPORTING")], lp.unsettled)
    return LeafPlan(lp.status, lp.planted, lp.unsettled + [dict(q[0], stance="SUPPORTS")])


def _treatment(record: Mapping, tx: list[dict], loose: list[dict]) -> LeafPlan:
    """C15's TX half. V1: a record line naming no surgery or injection (a referral code) shows
    the referral, not the treatment: SUPPORTS/NOT_ENTAILED, and alone it settles nothing."""
    st = record["status"]["TX"]
    if st != "MET" or _clash(tx):
        return LeafPlan(st, tx, loose)
    weak = [p for p in tx if p["role"] == "SUPPORTING"
            and p["document_id"].startswith("fhir_resource")
            and not AGGRESSIVE.search(p["quote"])]  # fmt: skip
    rest = [p for p in tx if p not in weak]
    loose = loose + [dict(p, stance="SUPPORTS") for p in weak]
    if not any(p["role"] == "SUPPORTING" for p in rest):
        return LeafPlan("NOT_DOCUMENTED", [p for p in rest if p["role"] == "NEAR_MISS"], loose)
    return LeafPlan("MET", rest, loose)


def _clinical_question(record: Mapping) -> LeafPlan:
    """C10 (D-040, D-044): a clinical question naming a suspected diagnosis, a red-flag finding's
    cause, or a treatment decision is MET. One that only characterizes an established
    diagnosis is NOT_DOCUMENTED, and its quote SUPPORTS/NOT_ENTAILED."""
    spans, st = _of(record, "PURPOSE"), record["status"]["PURPOSE"]
    est = [
        p
        for p in spans
        if p["role"] == "SUPPORTING"
        and any(
            w.rstrip(".").lower() in p["quote"].lower() for w in order_notes.ESTABLISHED_QUESTIONS
        )
    ]
    # V4: the visit note's plan sentence whose decision waits on the MRI is a treatment decision
    # (D-044): cited SUPPORTS/ENTAILED, it settles C10 when the order has no question, and
    # beside a question that only characterizes an established diagnosis (Teja, Nov 12), which
    # stays SUPPORTS/NOT_ENTAILED.
    plan = [p for p in _of(record, "TX") if p["role"] == "SUPPORTING"
            and not p["document_id"].startswith("fhir_resource")
            and MRI_WAIT.search(p["quote"]) and not _clash([p])]  # fmt: skip
    if _clash(spans) or st == "NOT_MET":
        return LeafPlan(st, spans)
    if st == "MET" and est:
        rest = [p for p in spans if p not in est]
        loose = [dict(p, stance="SUPPORTS") for p in est]
        if plan:
            return LeafPlan("MET", rest + [_with(p, "SUPPORTING") for p in plan], loose)
        return LeafPlan("NOT_DOCUMENTED", rest, loose)
    if st == "NOT_DOCUMENTED" and not spans and plan:  # the order has no question
        return LeafPlan("MET", [_with(p, "SUPPORTING") for p in plan])
    if st == "NOT_DOCUMENTED":
        return LeafPlan(st, spans, [dict(p, stance="SUPPORTS") for p in plan])
    return LeafPlan(st, spans + [_with(p, "SUPPORTING") for p in plan])


def _signed_order(record: Mapping) -> LeafPlan:
    """C8: the signature line settles it. The ordering-provider line shows who ordered, not a
    signature or date: SUPPORTS/NOT_ENTAILED. A signature with no date is NOT_DOCUMENTED,
    REFUTES/NOT_ENTAILED (rubric v1, C8)."""
    spans, st = _of(record, "ORD"), record["status"]["ORD"]
    by = [p for p in spans if p["item"] == "ORD-by" and p["role"] == "SUPPORTING"]
    undated = [p for p in spans if p["template_id"] in UNDATED_SIGNATURE]
    rest = [p for p in spans if p not in by and p not in undated]
    loose = [dict(p, stance="SUPPORTS") for p in by] + [dict(p, stance="REFUTES")
                                                        for p in undated]  # fmt: skip
    if undated:  # nothing settles C8: any other ORD span is quoted, NOT_ENTAILED
        other = [dict(p, stance="SUPPORTS" if p["role"] == "SUPPORTING" else "REFUTES")
                 for p in rest if p["role"] in ("SUPPORTING", "REFUTING")]  # fmt: skip
        return LeafPlan("NOT_DOCUMENTED", [p for p in rest if p["role"] == "NEAR_MISS"],
                        loose + other)  # fmt: skip
    if st == "MET" and not any(p["role"] == "SUPPORTING" for p in rest):
        return LeafPlan("NOT_DOCUMENTED", rest, loose)
    return LeafPlan(st, rest, loose)


def leaf_plan(record: Mapping, cid: str, r: Rule, templates: Mapping[str, str],
              settled: Sequence[Mapping] = (), doubt: bool = True, case: PARequest | None = None,
              reports: Sequence[Mapping] = ()) -> LeafPlan:  # fmt: skip
    status = record["status"]
    flags = set(record["facts"]["red_flags"])
    if r.rule == "red_flag_screen":
        return _red_flag_screen(record, cid, r, templates, case)
    if r.rule == "conservative_trial":
        return _conservative_trial(record)
    if r.rule == "presumed_purpose":
        return _presumed_purpose(record, r, settled, doubt, reports)
    if r.rule == "clinical_question":
        return _clinical_question(record)
    if r.rule == "signed_order":
        return _signed_order(record)
    if r.rule is None:
        return LeafPlan(status[r.concept], _of(record, r.concept))
    if r.rule == "none":
        return LeafPlan("NOT_DOCUMENTED", [])
    if r.rule == "stated_deficit":
        if status["EXAM"] == "NOT_DOCUMENTED" and flags & NEURO_FLAGS:
            coded = [_with(p, "SUPPORTING") for p in _of(record, "RF")
                     if p["role"] == "SUPPORTING" and p["document_id"].startswith("fhir_resource")
                     and re.search(GROUP_WORDS["neurologic"], p["quote"], re.I)]  # fmt: skip
            if not coded:
                raise SilverError([f"{record['case_id']} {cid}: no coded deficit to cite"])
            return LeafPlan("MET", coded)
        return LeafPlan(status["EXAM"], _of(record, "EXAM"))
    if r.rule == "red_flag_purpose":
        purpose = _of(record, "PURPOSE")
        if flags and status.get("PURPOSE") == "MET":
            return LeafPlan("MET", [_with(p, "SUPPORTING") for p in purpose])
        tx = status["TX"]
        if tx == "NOT_MET" and not flags and status.get("PURPOSE") != "MET":
            # Criteria draft, decision 6: a refutation shows both halves. With the chart silent
            # on what the MRI is for, treatment ruled out refutes only the second: unsettled.
            spans = _of(record, "TX")
            return LeafPlan("NOT_DOCUMENTED", [p for p in spans if p["role"] != "REFUTING"],
                            [p for p in spans if p["role"] == "REFUTING"])  # fmt: skip
        extra = {"MET": "SUPPORTING", "NOT_MET": "REFUTING"}.get(tx)
        return LeafPlan(tx, _of(record, "TX") + ([_with(p, extra) for p in purpose]
                                                  if extra else []))  # fmt: skip
    # red_flag_group
    words = re.compile(GROUP_WORDS[r.group], re.I)
    mine = flags & set(r.red_flags)
    planted, unsettled = [], []
    for p in _of(record, "RF"):
        t = p["template_id"]
        if p["injection"] == "NEAR_MISS" and t and t.startswith("NM-RF-"):
            if t not in templates:
                raise SilverError([f"{record['case_id']}: template {t} has no leaf in the map"])
            if templates[t] == cid:  # its leaf only; never settles it (taxonomy, treatment R)
                planted.append(_with(p, "NEAR_MISS"))
            continue
        if p["role"] == "SUPPORTING":
            if mine and (flags <= set(r.red_flags) or words.search(p["quote"])):
                planted.append(p)
        elif p["role"] == "REFUTING":
            if WHOLE_GROUP.search(p["quote"]) and not mine:
                planted.append(p)
            elif words.search(p["quote"]):
                unsettled.append(p)
    if mine:
        return LeafPlan("MET", planted, unsettled)
    if any(p["role"] == "REFUTING" for p in planted):
        return LeafPlan("NOT_MET", planted, unsettled)
    return LeafPlan("NOT_DOCUMENTED", [p for p in planted if p["role"] == "NEAR_MISS"],
                    unsettled)  # fmt: skip


# --- manifests ------------------------------------------------------------------------------


def _span(p: Mapping) -> SourceSpan:
    return SourceSpan(document_id=p["document_id"], start_char=p["start_char"],
                      end_char=p["end_char"], quote=p["quote"])  # fmt: skip


def _uniq(spans: Sequence[Mapping]) -> list[Mapping]:
    seen, out = set(), []
    for p in spans:
        if (k := (p["document_id"], p["start_char"], p["end_char"])) not in seen:
            seen.add(k)
            out.append(p)
    return out


def plans(record: Mapping, leaf_map: Mapping[str, Rule],
          templates: Mapping[str, str] = {},  # noqa: B006
          case: PARequest | None = None) -> dict[str, LeafPlan]:  # fmt: skip
    """Red-flag leaves first: C15's presumption cites the spans that settle them (rubric v1).
    `case` gives C5 the notes' review-of-systems denials (_ros_screen)."""
    flag_leaves = [cid for cid in sorted(leaf_map) if leaf_map[cid].rule in RED_FLAG_RULES]
    out = {cid: leaf_plan(record, cid, leaf_map[cid], templates, case=case)
           for cid in flag_leaves}  # fmt: skip
    met = [cid for cid in flag_leaves if out[cid].status == "MET" and not out[cid].doubtful]
    uniq = _uniq([p for cid in met for p in out[cid].planted if p["role"] == "SUPPORTING"])
    reports = _uniq([p for cid in met for p in out[cid].unsettled if p.get("report")])  # V7
    doubt = any(out[cid].doubtful for cid in flag_leaves)
    for cid in sorted(leaf_map):
        if cid not in out:
            out[cid] = leaf_plan(record, cid, leaf_map[cid], templates, uniq, doubt,
                                 reports=reports)  # fmt: skip
    return dict(sorted(out.items()))


def manifest(record: Mapping, leaf_map: Mapping[str, Rule],
             templates: Mapping[str, str] = {},  # noqa: B006
             case: PARequest | None = None) -> InjectionManifest:  # fmt: skip
    """The per-leaf manifest of one generation record."""
    gen = record["generator"]
    criteria = [
        ManifestCriterion(criterion_id=cid, intended_status=lp.status, planted=[
            PlantedSpan(span=_span(p), role=p["role"], injection=p["injection"],
                        template_id=p["template_id"]) for p in lp.planted])
        for cid, lp in plans(record, leaf_map, templates, case).items()
    ]  # fmt: skip
    return InjectionManifest(case_id=record["case_id"], generator_model=gen["model"],
                             prompt_version=gen["prompt_version"], seed=int(gen["seed"]),
                             criteria=criteria)  # fmt: skip


def status_problems(m: InjectionManifest) -> list[str]:
    """The taxonomy's status rules. A contradiction is the exception: its intended status is
    the record's truth, so it is checked for its own shape instead, one SUPPORTING and one
    REFUTING CONTRADICTION span in different documents."""
    out = []
    for c in m.criteria:
        clash = [p for p in c.planted if p.injection == "CONTRADICTION"]
        if clash:
            sides = {p.role: p.span.document_id for p in clash}
            if set(sides) != {"SUPPORTING", "REFUTING"} or len(set(sides.values())) < 2:
                out.append(f"{m.case_id} {c.criterion_id}: a contradiction needs a SUPPORTING "
                           f"and a REFUTING side in different documents")  # fmt: skip
            continue
        roles = {p.role for p in c.planted}
        s = c.intended_status
        if s == "MET" and ("SUPPORTING" not in roles or "REFUTING" in roles):
            out.append(f"{m.case_id} {c.criterion_id}: MET needs SUPPORTING and no REFUTING")
        if s == "NOT_MET" and ("REFUTING" not in roles or "SUPPORTING" in roles):
            out.append(f"{m.case_id} {c.criterion_id}: NOT_MET needs REFUTING, no SUPPORTING")
        if s == "NOT_DOCUMENTED" and roles & {"SUPPORTING", "REFUTING"}:
            out.append(f"{m.case_id} {c.criterion_id}: NOT_DOCUMENTED has a settling span")
    return out


def checked_manifests(records: Sequence[Mapping], leaf_map: Mapping[str, Rule],
                      cases: Mapping[str, PARequest],
                      templates: Mapping[str, str] = {}  # noqa: B006
                      ) -> list[InjectionManifest]:  # fmt: skip
    """Every record's manifest, after check_manifest and the status rules; else raises."""
    out, problems = [], []
    for r in records:
        case = cases.get(r["case_id"])
        if case is None:
            problems.append(f"{r['case_id']}: no case for this generation record")
            continue
        try:
            m = manifest(r, leaf_map, templates, case)
        except ValidationError as e:  # a span whose offsets don't fit its quote, say
            problems.append(f"{r['case_id']}: malformed record: {e.errors()[0]['msg']}")
            continue
        problems += [f"{m.case_id} {cid}: planted span {why}"
                     for cid, why in check_manifest(m, case)]  # fmt: skip
        problems += status_problems(m)
        out.append(m)
    if problems:
        raise SilverError(problems)
    return out


# --- silver labels --------------------------------------------------------------------------


def needs_judgment(c: ManifestCriterion, leaf: Criterion) -> bool:
    """The derivation rule Track C approved (taxonomy, "NEEDS_JUDGMENT in silver"): a planted
    contradiction, or a leaf that always needs judgment. A change to it changes only this
    function."""
    return leaf.type in ALWAYS_JUDGMENT or any(p.injection == "CONTRADICTION"
                                               for p in c.planted)  # fmt: skip


def silver_labels(m: InjectionManifest, tree: CriteriaTree, case: PARequest, labeled_on: date,
                  rule: Callable[[ManifestCriterion, Criterion], bool] = needs_judgment,
                  unsettled: Mapping[str, Sequence[Mapping]] = {},  # noqa: B006
                  doubtful: Collection[str] = ()) -> list[GoldLabel]:  # fmt: skip
    """`unsettled` holds, per leaf, the partial denials that name it without settling it: they
    become REFUTES/NOT_ENTAILED evidence (labeling guide §4). A leaf in `doubtful` is a
    doubtful red flag (rubric v1, Q8): NEEDS_JUDGMENT, and its quotes don't settle it."""
    if case.pool != "silver":
        raise SilverError([f"{case.case_id}: a {case.pool} case gets no silver labels"])
    out = []
    for c in m.criteria:
        evidence, seen = [], set()
        for p in c.planted:
            if p.role not in EVIDENCE:
                continue
            stance, support = EVIDENCE[p.role]
            if c.criterion_id in doubtful:
                support = "NOT_ENTAILED"
            key = (p.span.document_id, p.span.start_char, p.span.end_char, stance)
            if key in seen:
                continue
            seen.add(key)
            evidence.append(LabeledSpan(span=p.span, stance=stance, support=support))
        for p in unsettled.get(c.criterion_id, ()):
            stance, support = p.get("stance", "REFUTES"), p.get("support", "NOT_ENTAILED")
            key = (p["document_id"], p["start_char"], p["end_char"], stance)
            if key not in seen:
                seen.add(key)
                evidence.append(LabeledSpan(span=_span(p), stance=stance, support=support))
        judged = rule(c, tree.node(c.criterion_id)) or c.criterion_id in doubtful
        status = "NEEDS_JUDGMENT" if judged else c.intended_status
        label = GoldLabel(case_id=m.case_id, criterion_id=c.criterion_id, status=status,
                          evidence=evidence, annotator=f"silver:{m.prompt_version}",
                          labeled_on=labeled_on)  # fmt: skip
        if bad := check_label(label, case):
            raise SilverError([f"{m.case_id} {c.criterion_id}: silver span {bad}"])
        out.append(label)
    return out


def labeled_on(record: Mapping, fallback: date | None) -> date:
    if record.get("generated_on"):
        return date.fromisoformat(record["generated_on"])
    if fallback is None:
        raise SilverError([f"{record['case_id']}: no generated_on; pass --generated-on"])
    return fallback


def build(records: Sequence[Mapping], cases: Sequence[PARequest], tree: CriteriaTree,
          leaf_map: Mapping[str, Rule], fallback: date | None = None,
          templates: Mapping[str, str] = {}  # noqa: B006
          ) -> tuple[list[InjectionManifest], list[GoldLabel]]:  # fmt: skip
    """Manifests for every record, and silver labels for its silver-pool cases."""
    by_id = {c.case_id: c for c in cases}
    manifests = checked_manifests(records, leaf_map, by_id, templates)
    rec = {r["case_id"]: r for r in records}
    dates = {cid: labeled_on(r, fallback) for cid, r in rec.items()}
    labels = []
    for m in manifests:
        if by_id[m.case_id].pool != "silver":
            continue
        lps = plans(rec[m.case_id], leaf_map, templates, by_id[m.case_id])
        loose = {cid: lp.unsettled for cid, lp in lps.items()}
        doubt = {cid for cid, lp in lps.items() if lp.doubtful}
        labels += silver_labels(m, tree, by_id[m.case_id], dates[m.case_id], unsettled=loose,
                                doubtful=doubt)  # fmt: skip
    return manifests, labels


# --- files ----------------------------------------------------------------------------------


def write_jsonl(path: Path, objs: Sequence, key: Callable) -> Path:
    """Rewrite `path` with one model per line, sorted by `key`, LF only."""
    lines = sorted((key(o), o.model_dump_json()) for o in objs)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(x + "\n" for _, x in lines), encoding="utf-8", newline="\n")
    return path


def _records(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x]


def holdout_silver(tree: CriteriaTree, leaf_map: Mapping[str, Rule], templates: Mapping[str, str],
                   fallback: date | None, *, records: Path, cases: Path, manifests: Path,
                   out: Path, environ=os.environ, say=print) -> None:  # fmt: skip
    """The holdout's manifests and silver labels, by a person in their own terminal (D-031).
    It prints counts only: a refusal says how many problems there were, never a case ID, a
    leaf, a status or text, because the person running it later labels holdout cases blind."""
    if environ.get("CLAUDECODE"):
        raise SystemExit("holdout silver labels are written outside Claude Code (D-031)")
    try:
        ms, labels = build(_records(records), case_io.read_cases(cases), tree, leaf_map,
                           fallback, templates)  # fmt: skip
    except SilverError as e:
        raise SystemExit(
            f"holdout silver stopped, nothing written: {len(e.problems)} problems "
            f"(not shown, so the holdout stays blind; tell Track B)"
        ) from None
    except Exception as e:  # anything else is named by its type alone
        raise SystemExit(
            f"holdout silver stopped, nothing written ({type(e).__name__}); tell Track B"
        ) from None
    write_jsonl(manifests, ms, lambda m: m.case_id)
    write_jsonl(out, labels, lambda x: (x.case_id, x.criterion_id))
    say(f"holdout: {len(ms)} manifests, {len(labels)} silver labels")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--tree", type=Path, required=True)
    ap.add_argument("--concept-map", type=Path, required=True)
    ap.add_argument(
        "--generated-on",
        type=date.fromisoformat,
        help="labeled_on for records written before generated_on existed",
    )
    ap.add_argument("--partition", choices=("dev", "holdout"), default="dev",
                    help="dev: train, validation and dev-test (the default)")  # fmt: skip
    a = ap.parse_args()
    tree = CriteriaTree.model_validate_json(a.tree.read_text(encoding="utf-8"))
    from policylens.labels.sheets import require_frozen

    try:
        require_frozen(tree)  # D-032: a tree past v0 only once Track A has frozen it
    except ValueError as e:
        raise SystemExit(f"refused: {e}") from None
    map_obj = json.loads(a.concept_map.read_text(encoding="utf-8"))
    leaf_map, templates = load_map(map_obj, tree), load_templates(map_obj)
    try:
        if a.partition == "holdout":
            hold = config.CASES_HOLDOUT_DIR
            holdout_silver(tree, leaf_map, templates, a.generated_on,
                           records=hold / "generation.jsonl", cases=case_io.holdout_path(),
                           manifests=hold / "manifests.jsonl",
                           out=config.SILVER_HOLDOUT)  # fmt: skip
            return
        all_labels = []
        for p in DEV_PARTITIONS:
            rec_path, case_path = GEN_RECORDS / f"{p}.jsonl", case_io.dev_path(p)
            if not rec_path.exists():
                print(f"{p}: no generation records yet")
                continue
            ms, labels = build(_records(rec_path), case_io.read_cases(case_path), tree,
                               leaf_map, a.generated_on, templates)  # fmt: skip
            write_jsonl(config.MANIFESTS_DIR / f"{p}.jsonl", ms, lambda m: m.case_id)
            all_labels += labels
            print(f"{p}: {len(ms)} manifests, {len(labels)} silver labels")
        write_jsonl(config.SILVER_DEV, all_labels, lambda x: (x.case_id, x.criterion_id))
        print(
            f"{len(all_labels)} silver labels in {config.SILVER_DEV.relative_to(config.REPO_ROOT)}"
        )
    except SilverError as e:
        raise SystemExit("refused:\n" + str(e)) from e


if __name__ == "__main__":
    main()
