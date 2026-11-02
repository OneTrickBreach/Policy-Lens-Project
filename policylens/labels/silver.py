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
         "red_flag_screen", "conservative_trial", "presumed_purpose")  # fmt: skip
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


def _red_flag_screen(record: Mapping, cid: str, r: Rule, templates: Mapping[str, str]) -> LeafPlan:
    """Rubric v1, Q4 and Q18: a screen refutes every leaf whose items it names, or every leaf
    when it denies red flags as a whole (the order's red-flag field among them). Q8: a flag
    the record only codes, with no side, grade or course, is doubtful."""
    flags = set(record["facts"]["red_flags"])
    words = re.compile(GROUP_WORDS[r.group], re.I)
    settles = re.compile(SETTLE_WORDS[r.group], re.I)
    mine = flags & set(r.red_flags)
    planted, unsettled = [], []
    for p in _of(record, "RF"):
        t = p["template_id"]
        if p["injection"] == "NEAR_MISS" and t and t.startswith("NM-RF-"):
            if t not in templates:
                raise SilverError([f"{record['case_id']}: template {t} has no leaf in the map"])
            if templates[t] == cid:
                planted.append(_with(p, "NEAR_MISS"))
            continue
        if p["role"] == "SUPPORTING" and mine:
            if (p["item"] == "RF-exam" or p["injection"] == "CONTRADICTION"
                    or settles.search(p["quote"])):  # fmt: skip
                planted.append(p)
            elif flags <= set(r.red_flags) or words.search(p["quote"]):
                # names the flag without settling it alone, e.g. a bone risk with no trauma
                unsettled.append(dict(p, stance="SUPPORTS"))
        elif p["role"] == "REFUTING":
            screen = (
                p["item"] == "RF-screen"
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
    if mine and not any(p["role"] == "SUPPORTING" for p in planted):
        raise SilverError([f"{record['case_id']} {cid}: a flag of the leaf, but no quote "
                           f"settles it"])  # fmt: skip
    if mine:
        if r.doubtful and mine <= set(r.doubtful) and not _clash(planted):
            exam = [p for p in planted if p["item"] == "RF-exam"]
            others = [p for p in planted if p["item"] != "RF-exam"]
            if exam:  # the exam result settles it; the coded condition and reports don't
                rest = [dict(p, stance="SUPPORTS") for p in others if p["role"] == "SUPPORTING"]
                return LeafPlan("MET", exam, unsettled + rest)
            return LeafPlan("MET", planted, unsettled, doubtful=True)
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
    if _clash(spans) or any(p["item"] == "CONS-onset" for p in spans):
        return LeafPlan(st, spans)
    if st == "NOT_MET" and record["facts"]["care_bucket"] == "under_4":
        return LeafPlan("NOT_DOCUMENTED", [p for p in spans if p["role"] != "REFUTING"],
                        [p for p in spans if p["role"] == "REFUTING"])  # fmt: skip
    return LeafPlan(st, spans)


def _presumed_purpose(record: Mapping, r: Rule) -> LeafPlan:
    """Rubric v1's C15 (Q15): without a red flag the MRI is presumed to evaluate disc disease,
    and nothing is cited for that half, so C15 turns on TX. A documented red-flag condition is
    another purpose: MET, citing it. A doubtful flag (`doubtful`, a coded weakness alone) isn't
    a documented condition: unless TX settles C15, it is doubtful too, so NEEDS_JUDGMENT and
    the case goes to the nurse (D-021)."""
    tx = _of(record, "TX")
    flags = set(record["facts"]["red_flags"])
    if flags and not _clash(tx):
        rf = [p for p in _of(record, "RF") if p["role"] == "SUPPORTING"]
        near = [p for p in tx if p["role"] == "NEAR_MISS"]
        if flags <= set(r.doubtful):
            exam = [p for p in rf if p["item"] == "RF-exam"]
            if exam:
                return LeafPlan("MET", exam + near)
            if record["status"]["TX"] == "MET":
                return LeafPlan("MET", tx)
            return LeafPlan("MET", rf + near, doubtful=True)
        return LeafPlan("MET", rf + near)
    return LeafPlan(record["status"]["TX"], tx)


def leaf_plan(record: Mapping, cid: str, r: Rule, templates: Mapping[str, str]) -> LeafPlan:
    status = record["status"]
    flags = set(record["facts"]["red_flags"])
    if r.rule == "red_flag_screen":
        return _red_flag_screen(record, cid, r, templates)
    if r.rule == "conservative_trial":
        return _conservative_trial(record)
    if r.rule == "presumed_purpose":
        return _presumed_purpose(record, r)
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


def plans(record: Mapping, leaf_map: Mapping[str, Rule],
          templates: Mapping[str, str] = {}) -> dict[str, LeafPlan]:  # noqa: B006  # fmt: skip
    return {cid: leaf_plan(record, cid, leaf_map[cid], templates) for cid in sorted(leaf_map)}


def manifest(record: Mapping, leaf_map: Mapping[str, Rule],
             templates: Mapping[str, str] = {}) -> InjectionManifest:  # noqa: B006  # fmt: skip
    """The per-leaf manifest of one generation record."""
    gen = record["generator"]
    criteria = [
        ManifestCriterion(criterion_id=cid, intended_status=lp.status, planted=[
            PlantedSpan(span=_span(p), role=p["role"], injection=p["injection"],
                        template_id=p["template_id"]) for p in lp.planted])
        for cid, lp in plans(record, leaf_map, templates).items()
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
            m = manifest(r, leaf_map, templates)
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
        lps = plans(rec[m.case_id], leaf_map, templates)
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
