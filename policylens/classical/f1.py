"""Card F1's classical row (F1/classical, Track B): a logistic regression that labels each
policy sentence "not a criterion" or one of the four types; the claims and structure come from
the baseline (card F1, field 3).

    uv run python -m policylens.classical.f1            # the 12 trials, then the chosen model
    uv run python -m policylens.classical.f1 --full     # once, after the freeze: the draft

**The sentences** are F1/rules' parse of the pinned LCD (`criteria/rules_draft.py`: its lines
and its sentence split), so every F1 row reads the same parsed text and offsets (card F1,
field 5).

**The sentence labels are derived from frozen tree v1** (Track A, Nov 17). This is a deviation
from card F1, which asks for the steward's sentence labels and an independent second labeling:
there is none, so no κ for sentence labels is reported. The rule, fixed before any trial: a
sentence takes the type of the tree v1 leaf whose clause it overlaps by card F1's measure,
shared characters at least 50% of the two spans' union (`rules_draft.overlap`); any other
sentence is not_a_criterion.

**Groups** (card F1, field 4). Test is groups 1–2 (red flags, conservative management), the
Coverage Indications section, as for F1/rules and F1/llm_draft; C15's degenerative-disease
clause is there too. Validation is groups 3–5, the Associated Information section, by Track A's
rule (Nov 18), so every sentence of it has a group (`assign_groups`):
3, the MRI's clinical rationale: from "Lumbar MRI abnormalities alone" through the contractor
requesting the referring physician's records (C9, C10); 4, the Utilization Guidelines, from
their heading to the section's end (C12, C13 and the multiple-scans payment line); 5, every
other sentence: the rest of the documentation requirements (the record available and legible,
the ICD-10 codes, the signed order C8, IDTF enrollment). Only groups 3–5 train or tune. The
test groups' labels are used once, for scoring the full draft (`--full`).

**Features** (card F1, field 3): TF-IDF word n-grams of the sentence (vocabulary from the
training sentences only, `classical/tfidf.py`), and cue features: judgment words (card F1's
field 3 and the criterion taxonomy's definitions), modal words, durations (`durations.py`) and
time words, list position, and the section.

**The 12 trials** (C {0.1, 1, 10} × class weight {none, balanced} × n-grams {1, 1–2}), fixed
before any trial: each point is scored by grouped cross-validation over groups 3–5 (train on
two, predict the third). The pooled out-of-fold labels make a draft of the validation text,
scored as F1/rules' trials are (`rules_draft.evaluate`, against tree v1's validation leaves).
The best point has, in order: the fewest dangerous typing errors, the most reference leaves
matched with clause and type, the fewest spurious leaves, the highest sentence macro-F1; then
the simpler point (unigrams, no weighting, the smaller C). The chosen point is then fitted on
all of groups 3–5. Deterministic: no seeds (card F1, field 5).

Never dev-test (D-042) or the holdout (D-008); it reads only the public policy.
"""

import argparse
import json
import re
import statistics
from collections.abc import Sequence
from dataclasses import asdict, dataclass, replace
from pathlib import Path

import numpy as np

from policylens.classical import durations, logreg
from policylens.classical.tfidf import TfIdf
from policylens.schemas import CriterionType

F1_VERSION = "classical-f1-v1"
MODEL_DIR = Path(__file__).parent / "models"
MODEL_FILE = MODEL_DIR / "f1_classical.v1.json"
TRIALS_FILE = MODEL_DIR / "f1_trials.v1.json"
DRAFT_FILE = MODEL_DIR / "f1_draft.v1.json"
CS = (0.1, 1.0, 10.0)
CLASS_WEIGHTS = (None, "balanced")
NGRAMS = (1, 2)
NONE = "not_a_criterion"
CLASSES = (NONE, *(t.value for t in CriterionType))  # the tree's own type values
OVERLAP = 0.5  # card F1, field 6
TEST_SECTION = "lblCoverageIndication"
VALIDATION_SECTION = "lblAssociatedInformation"
# Validation's topic groups (card F1, field 4; Track A's rule, Nov 18), by the sentences that
# open and close them in the Associated Information section. Group 5 is every other sentence.
GROUP_RULE = {
    3: ("Lumbar MRI abnormalities alone", "The contractor may request medical records"),
    4: ("Utilization Guidelines", None),  # through the section's last sentence
}
GROUPS = (3, 4, 5)
POLICY_TEXT_ID = "policy:L34220-v40:f1e697369cd1"
# Card F1, field 3 ("reasonable", "considered", "will affect"), and the criterion taxonomy's
# definitions and examples (docs/criterion-taxonomy.md: clinical judgment, "were needed", "a
# major ... problem" as too vague to check).
JUDGMENT = (r"\breasonabl\w*", r"\bconsidered\b", r"\bwill affect\b", r"\bjudge?ment\b",
            r"\bneeded\b", r"\bmajor\b")  # fmt: skip
MODAL = (r"\bmust\b", r"\bshould\b", r"\bmay\b", r"\bshall\b", r"\bwill\b", r"\bcan\b",
         r"\bcould\b", r"\bwould\b", r"\brequired\b", r"\bexpected\b", r"\ballowed\b")  # fmt: skip
TIME = (r"\blasting\b", r"\bduration\b", r"\bat least\b", r"\bwithin\b", r"\bprior\b",
        r"\bsince\b", r"\bafter\b", r"\bbefore\b")  # fmt: skip
DENSE = ("judgment", "modal", "time", "dur_any", "dur_vague", "dur_ago", "list_item",
         "lead_in", "heading", "first_in_line", "sentence_index", "words",
         "section:coverage", "section:associated")  # fmt: skip


@dataclass(frozen=True)
class Unit:
    """One policy sentence, with where it sits."""

    start: int
    end: int
    text: str
    section: str
    line_start: int
    index: int  # its place in its line, from 0
    list_item: bool  # a line under a lead-in that ends in a colon, until a blank line
    lead_in: bool  # its line ends in a colon
    heading: bool  # a short line with no closing punctuation
    group: int | str | None = None  # 3-5 in validation, "test" in the coverage section


def assign_groups(us: Sequence[Unit]) -> list[Unit]:
    """Each unit with its group: "test" in the coverage section, 3-5 by GROUP_RULE in the
    validation section, None elsewhere. Every validation sentence gets one; an opening or
    closing sentence that isn't found exactly once raises."""
    val = [i for i, u in enumerate(us) if u.section == VALIDATION_SECTION]

    def at(prefix):
        hits = [i for i in val if us[i].text.startswith(prefix)]
        if len(hits) != 1:
            raise ValueError(f"group rule: {prefix!r} opens {len(hits)} sentences, not 1")
        return hits[0]

    span = {}
    for g, (first, last) in GROUP_RULE.items() if val else ():  # no validation section here
        lo = at(first)
        hi = at(last) if last is not None else val[-1]
        if hi < lo:
            raise ValueError(f"group rule: group {g} closes before it opens")
        span[g] = (lo, hi)
    if span:
        (a, b), (c, d) = span[3], span[4]
        if not (b < c or d < a):
            raise ValueError("group rule: groups 3 and 4 overlap")
    out = []
    for i, u in enumerate(us):
        if u.section == TEST_SECTION:
            g = "test"
        elif u.section == VALIDATION_SECTION:
            g = next((k for k, (lo, hi) in span.items() if lo <= i <= hi), 5)
        else:
            g = None
        out.append(replace(u, group=g))
    return out


def units(text: str, lines: Sequence, rules: dict) -> list[Unit]:
    """Every sentence of the policy's lines, by F1/rules' split. `lines` have .start, .end and
    .source["section"], as `ingest.parse` gives them."""
    from policylens.criteria.rules_draft import sentences

    out, under = [], False
    for i, ln in enumerate(lines):
        line = text[ln.start : ln.end]
        blank = i > 0 and "\n\n" in text[lines[i - 1].end : ln.start]
        lead = bool(rules["_list_lead"].search(line))
        if blank or lead or ln.source["section"] != lines[i - 1].source["section"]:
            under = False
        heading = len(line.split()) <= 5 and not re.search(r"[.:;?!]\s*$", line)
        for j, (s, e) in enumerate(sentences(text, ln.start, ln.end, rules["_sentence_split"])):
            out.append(Unit(s, e, text[s:e], ln.source["section"], ln.start, j, under, lead,
                            heading))  # fmt: skip
        if lead:
            under = True
    out = assign_groups(out)
    return out


def label(unit: Unit, leaves: Sequence) -> str:
    """The derivation rule (Track A, Nov 17): the type of the tree v1 leaf the sentence
    overlaps by at least half the union of the two spans, else not_a_criterion."""
    best, share = None, 0.0
    for leaf in leaves:
        s, e = leaf.policy_source.start_char, leaf.policy_source.end_char
        shared = max(0, min(unit.end, e) - max(unit.start, s))
        union = (unit.end - unit.start) + (e - s) - shared
        o = shared / union if union else 0.0
        if o > share:
            best, share = leaf, o
    return best.type.value if best is not None and share >= OVERLAP else NONE


def _count(patterns: Sequence[str], text: str) -> float:
    return float(sum(len(re.findall(p, text, re.IGNORECASE)) for p in patterns))


def dense(u: Unit) -> list[float]:
    d = durations.features(u.text)
    row = {
        "judgment": _count(JUDGMENT, u.text),
        "modal": _count(MODAL, u.text),
        "time": _count(TIME, u.text),
        "dur_any": d["dur_any"],
        "dur_vague": d["dur_vague"],
        "dur_ago": d["dur_ago"],
        "list_item": float(u.list_item),
        "lead_in": float(u.lead_in),
        "heading": float(u.heading),
        "first_in_line": float(u.index == 0),
        "sentence_index": float(np.log1p(u.index)),
        "words": float(np.log1p(len(u.text.split()))),
        "section:coverage": float(u.section == TEST_SECTION),
        "section:associated": float(u.section == VALIDATION_SECTION),
    }
    return [row[k] for k in DENSE]


@dataclass(frozen=True)
class Model:
    tfidf: TfIdf
    model: logreg.Model

    def matrix(self, us: Sequence[Unit]) -> np.ndarray:
        t = self.tfidf.transform([u.text for u in us])
        return np.hstack([t, np.array([dense(u) for u in us])])

    def predict(self, us: Sequence[Unit]) -> list[str]:
        p = self.model.probs(self.matrix(us))
        return [self.model.classes[i] for i in p.argmax(axis=1)]


def design(train: Sequence[Unit], n: int) -> tuple[TfIdf, np.ndarray]:
    """The vocabulary from the training sentences only, and their feature rows."""
    tfidf = TfIdf.fit([u.text for u in train], n)
    return tfidf, Model(tfidf, None).matrix(train)  # type: ignore[arg-type]


def fit(train: Sequence[Unit], labels: Sequence[str], c: float, class_weight: str | None,
        n: int) -> Model:  # fmt: skip
    tfidf, x = design(train, n)
    return Model(tfidf, logreg.fit(x, list(labels), c=c, class_weight=class_weight,
                                   classes=CLASSES))  # fmt: skip


def leaves_of(us: Sequence[Unit], types: Sequence[str], rules: dict) -> list:
    """Draft leaves from the labeled sentences, with the baseline's claim template."""
    from policylens.criteria.rules_draft import Leaf

    out = []
    for u, t in zip(us, types, strict=True):
        if t != NONE:
            n = len(out) + 1
            out.append(Leaf(id=f"C{n}.classical_{n}", start=u.start, end=u.end, type=t,
                            claim=rules["claim_template"].format(clause=u.text)))  # fmt: skip
    return out


def macro_f1(gold: Sequence[str], pred: Sequence[str]) -> float:
    """Over the classes gold or the prediction uses."""
    used = [s for s in CLASSES if s in gold or s in pred]
    f1s = []
    for s in used:
        tp = sum(g == s and p == s for g, p in zip(gold, pred, strict=True))
        fp = sum(g != s and p == s for g, p in zip(gold, pred, strict=True))
        fn = sum(g == s and p != s for g, p in zip(gold, pred, strict=True))
        f1s.append(2 * tp / (2 * tp + fp + fn) if tp + fp + fn else 0.0)
    return statistics.fmean(f1s) if f1s else 0.0


def point_name(c: float, class_weight: str | None, n: int) -> str:
    return f"C{c:g}-{'bal' if class_weight else 'none'}-ng{n}"


def simpler(cfg: dict) -> tuple:
    """Simplest first (card F1, field 10 d): unigrams, no weighting, the smaller C."""
    return (cfg["ngrams"], cfg["class_weight"] is not None, cfg["C"])


def key(run: dict) -> tuple:
    """The trial order, best first (the rule in the module's docstring)."""
    v = run["validation"]
    return (len(v["dangerous_typing"]), -v["clause_and_type"], len(v["spurious"]),
            -round(run["sentence_macro_f1"], 4), simpler(run["config"]))  # fmt: skip


def trial(val: Sequence[Unit], gold: Sequence[str], reference: Sequence, rules: dict,
          c: float, class_weight: str | None, n: int) -> dict:  # fmt: skip
    """One point by grouped cross-validation over groups 3–5: each group predicted by a
    model fitted on the other two."""
    from policylens.criteria.rules_draft import evaluate

    pred = [""] * len(val)
    for g in GROUPS:
        tr = [i for i, u in enumerate(val) if u.group != g]
        te = [i for i, u in enumerate(val) if u.group == g]
        m = fit([val[i] for i in tr], [gold[i] for i in tr], c, class_weight, n)
        for i, p in zip(te, m.predict([val[i] for i in te]), strict=True):
            pred[i] = p
    v = evaluate(leaves_of(val, pred, rules), list(reference))
    return {"point": point_name(c, class_weight, n),
            "config": {"C": c, "class_weight": class_weight, "ngrams": n},
            "out_of_fold": pred, "sentence_macro_f1": macro_f1(gold, pred),
            "validation": {k: v[k] for k in ("reference_leaves", "clause_matched",
                                             "clause_and_type", "dangerous_typing",
                                             "spurious", "rows")}}  # fmt: skip


def trials(val: Sequence[Unit], gold: Sequence[str], reference: Sequence,
           rules: dict) -> tuple[dict, dict]:  # fmt: skip
    """The 12 points, the chosen one, and it fitted on all of groups 3–5."""
    runs = [trial(val, gold, reference, rules, c, w, n)
            for c in CS for w in CLASS_WEIGHTS for n in NGRAMS]  # fmt: skip
    ranked = sorted(runs, key=key)
    best = ranked[0]
    cfg = best["config"]
    m = fit(val, gold, cfg["C"], cfg["class_weight"], cfg["ngrams"])
    obj = {"version": F1_VERSION, "point": best["point"], "settings": cfg,
           "policy_text": POLICY_TEXT_ID, "classes": list(CLASSES),
           "groups": {"rule": {str(g): list(r) for g, r in GROUP_RULE.items()}, "default": 5,
                      "starts": {str(g): [u.start for u in val if u.group == g] for g in GROUPS}},
           "features": {"dense": list(DENSE), "judgment": list(JUDGMENT), "modal": list(MODAL),
                        "time": list(TIME)},
           "logreg": {"version": logreg.LOGREG_VERSION, "iterations": logreg.ITERATIONS},
           "tfidf": m.tfidf.to_json(), "model": m.model.to_json()}  # fmt: skip
    record = {"version": F1_VERSION, "sentences": len(val),
              "labels": {k: list(gold).count(k) for k in CLASSES},
              "by_group": {str(g): sum(u.group == g for u in val) for g in GROUPS},
              "selection_rule": "fewest dangerous typing errors, most clause-and-type matches, "
                                "fewest spurious leaves, highest sentence macro-F1, then simpler "
                                "(unigrams, no weighting, smaller C); grouped CV over groups 3-5",
              "runs": runs, "ranking": [r["point"] for r in ranked],
              "chosen": best["point"]}  # fmt: skip
    return obj, record


def load(path: Path = MODEL_FILE) -> Model:
    obj = json.loads(Path(path).read_text(encoding="utf-8"))
    if obj.get("version") != F1_VERSION:
        raise ValueError(f"a {obj.get('version')} model, not {F1_VERSION}")
    return Model(TfIdf.from_json(obj["tfidf"]), logreg.Model.from_json(obj["model"]))


def policy():
    """The pinned policy's text, its sentences, and tree v1's leaves (`rules_draft`)."""
    from policylens.config import CRITERIA_DIR
    from policylens.criteria import rules_draft
    from policylens.criteria.tree import load_tree

    doc, lines = rules_draft.policy_document()
    if doc.document_id != POLICY_TEXT_ID:
        raise ValueError(f"the groups are offsets into {POLICY_TEXT_ID}, not {doc.document_id}")
    rules = rules_draft.load_rules()
    leaves = list(load_tree(CRITERIA_DIR / "criteria_tree.v1.json").leaves())
    return doc, units(doc.text, lines, rules), leaves, rules


def validation_set():
    """Groups 3–5's sentences and their derived labels, and validation's reference leaves."""
    doc, us, leaves, rules = policy()
    val = [u for u in us if u.section == VALIDATION_SECTION]
    lo, hi = min(u.start for u in val), max(u.end for u in val)
    ref = [lf for lf in leaves if lo <= lf.policy_source.start_char
           and lf.policy_source.end_char <= hi]  # fmt: skip
    return val, [label(u, leaves) for u in val], ref, rules


def full_draft() -> dict:
    """Once, after the freeze: the whole policy drafted by the frozen model, with the
    baseline's structure, and the test groups scored (their labels used here only)."""
    from policylens.criteria import rules_draft
    from policylens.ingest import lcd

    doc, us, leaves, rules = policy()
    m = load()
    types = m.predict(us)
    drafted = leaves_of(us, types, rules)
    # The baseline's structure: a drafted leaf joins the OR group of a baseline leaf it matches.
    base = rules_draft.transcribe(doc.text, 0, len(doc.text), rules)
    for leaf in drafted:
        for b in base:
            if b.group is not None and rules_draft.overlap(leaf, _as_criterion(doc, b)) >= OVERLAP:
                leaf.group = b.group
    sizes = {g: sum(x.group == g for x in drafted) for g in {x.group for x in drafted}}
    for leaf in drafted:
        if leaf.group is not None and sizes[leaf.group] < 2:
            leaf.group = None
    d = rules_draft.RulesDraft(F1_VERSION, (0, len(doc.text)), drafted)
    try:
        d.tree = rules_draft.build_tree(doc, drafted, 0, len(doc.text), lcd.load_manifest())
        if rejected := rules_draft.check_tree(d.tree, doc):
            d.problems.append(f"stage 1 rejected: {rejected}")
            d.tree = None
    except ValueError as e:
        d.problems.append(f"tree: {e}")
    test = [i for i, u in enumerate(us) if u.section == TEST_SECTION]
    tu = [us[i] for i in test]
    lo, hi = min(u.start for u in tu), max(u.end for u in tu)
    ref = [lf for lf in leaves if lo <= lf.policy_source.start_char
           and lf.policy_source.end_char <= hi]  # fmt: skip
    in_test = [x for x in drafted if lo <= x.start and x.end <= hi]
    gold = [label(u, leaves) for u in tu]
    pred = [types[i] for i in test]
    score = rules_draft.evaluate(in_test, ref)
    return {"version": F1_VERSION, "leaves": [asdict(x) for x in drafted],
            "problems": d.problems, "tree": d.tree.model_dump(mode="json") if d.tree else None,
            "test": {**score, "sentences": len(tu), "sentence_macro_f1": macro_f1(gold, pred),
                     "sentence_accuracy": sum(g == p for g, p in zip(gold, pred, strict=True))
                     / len(tu)}}  # fmt: skip


def _as_criterion(doc, leaf):
    """A baseline leaf in the shape `rules_draft.overlap` reads."""
    from types import SimpleNamespace

    return SimpleNamespace(policy_source=doc.span(leaf.start, leaf.end))


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--full", action="store_true", help="the full draft, once, after the freeze")
    a = ap.parse_args(argv)
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    if a.full:
        out = full_draft()
        DRAFT_FILE.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n",
                              encoding="utf-8", newline="\n")  # fmt: skip
        t = out["test"]
        print(f"{len(out['leaves'])} leaves, {'a valid tree' if out['tree'] else out['problems']}"
              f"; test groups: {t['clause_and_type']}/{t['reference_leaves']} clause and type, "
              f"dangerous {t['dangerous_typing']}, spurious {len(t['spurious'])}; "
              f"wrote {DRAFT_FILE.name}")  # fmt: skip
        return 0
    val, gold, ref, rules = validation_set()
    obj, record = trials(val, gold, ref, rules)
    for path, o in ((MODEL_FILE, obj), (TRIALS_FILE, record)):
        path.write_text(json.dumps(o, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    for r in sorted(record["runs"], key=key):
        v = r["validation"]
        print(f"  {r['point']}: dangerous {len(v['dangerous_typing'])}, clause and type "
              f"{v['clause_and_type']}/{v['reference_leaves']}, spurious {len(v['spurious'])}, "
              f"sentence macro-F1 {r['sentence_macro_f1']:.4f}")  # fmt: skip
    print(f"chosen {record['chosen']}; wrote {MODEL_FILE.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
