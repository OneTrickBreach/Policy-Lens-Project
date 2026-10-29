"""A tiny synthetic world for running the pipeline end to end before real data exists.

A made-up policy (not LCD L34220), a 3-leaf tree, 7 hand-written dev cases and their gold
criterion labels. Each case exercises one difficulty: a clean approval, a near-miss, a
negated red flag, a red flag, a silent chart, a fact buried in copy-forward text, and a
contradiction. Everything is synthetic and written for tests; none of it is ever reported
as a result.

    uv run python -m tests.fixtures.pipeline OUT_DIR   # writes the files the runner reads
"""

import json
import sys
from datetime import date
from pathlib import Path

from policylens.schemas import (
    CriteriaTree,
    Criterion,
    CriterionType,
    Document,
    GoldLabel,
    LabeledSpan,
    PARequest,
    canonical_text,
)

POLICY_TEXT = canonical_text(
    "Lumbar spine MRI is covered when the record documents a red flag, such as suspected "
    "cauda equina syndrome or a progressive neurological deficit. Without a red flag, MRI is "
    "covered after at least four weeks of conservative management, and only when the patient "
    "has radicular symptoms."
)
POLICY = Document.build(
    kind="policy", owner_id="fixture-policy-v1", text=POLICY_TEXT, source="tests/fixtures"
)
RED, CONSERVATIVE, RADICULAR = "C1.red_flag", "C3.conservative", "C4.radicular"
RED_FLAGS = (RED,)  # the tree's red-flag leaves (D-021), until the schema can mark them


def _span(doc: Document, quote: str):
    start = doc.text.index(quote)
    return doc.span(start, start + len(quote))


def _leaf(cid, quote, ctype, claim):
    return Criterion(id=cid, text=quote, policy_source=_span(POLICY, quote), operator="LEAF",
                     type=ctype, claim=claim)  # fmt: skip


TREE = CriteriaTree(
    tree_version="v0",
    policy_id="LCD L34220",  # the schema allows only this ID; the text here is made up
    policy_version="fixture",
    retrieved_on=date(2026, 10, 28),
    policy_document_id=POLICY.document_id,
    signoffs=[],
    root=Criterion(
        id="C0.root",
        text="Lumbar spine MRI is covered",
        policy_source=_span(POLICY, "Lumbar spine MRI is covered"),
        operator="OR",
        type=None,
        claim=None,
        children=[
            _leaf(RED, "a red flag", CriterionType.OBJECTIVE,
                  "The patient has a red flag: suspected cauda equina syndrome or a "
                  "progressive neurological deficit."),
            Criterion(
                id="C2.no_red_flag_path",
                text="Without a red flag",
                policy_source=_span(POLICY, "Without a red flag"),
                operator="AND",
                type=None,
                claim=None,
                children=[
                    _leaf(CONSERVATIVE, "at least four weeks of conservative management",
                          CriterionType.TEMPORAL,
                          "The patient completed at least four weeks of conservative "
                          "management."),
                    _leaf(RADICULAR, "radicular symptoms", CriterionType.OBJECTIVE,
                          "The patient has radicular symptoms."),
                ],
            ),
        ],
    ),
)  # fmt: skip

COPY_FORWARD = "Interval history unchanged. Continue current plan. " * 12

# case_id: (notes, {criterion: (status, [(note index, quote, stance)])})
CASES = {
    "fx-01-clean": (
        ["Low back pain radiating down the left leg below the knee for ten weeks. No red flag "
         "symptoms. Completed six weeks of physical therapy and NSAIDs without relief."],
        {RED: ("NOT_MET", [(0, "No red flag symptoms.", "REFUTES")]),
         CONSERVATIVE: ("MET", [(0, "Completed six weeks of physical therapy and NSAIDs "
                                    "without relief.", "SUPPORTS")]),
         RADICULAR: ("MET", [(0, "Low back pain radiating down the left leg below the knee "
                                 "for ten weeks.", "SUPPORTS")])},
    ),
    "fx-02-near-miss": (
        ["Sciatica down the right leg with numbness in the foot. No red flag symptoms. "
         "Started physical therapy last week."],
        {RED: ("NOT_MET", [(0, "No red flag symptoms.", "REFUTES")]),
         CONSERVATIVE: ("NOT_MET", [(0, "Started physical therapy last week.", "REFUTES")]),
         RADICULAR: ("MET", [(0, "Sciatica down the right leg with numbness in the foot.",
                              "SUPPORTS")])},
    ),
    "fx-03-negated-red-flag": (
        ["Denies saddle anesthesia and any bowel or bladder changes. Pain shoots down the left "
         "leg below the knee. Eight weeks of home exercise and physical therapy."],
        {RED: ("NOT_MET", [(0, "Denies saddle anesthesia and any bowel or bladder changes.",
                            "REFUTES")]),
         CONSERVATIVE: ("MET", [(0, "Eight weeks of home exercise and physical therapy.",
                                 "SUPPORTS")]),
         RADICULAR: ("MET", [(0, "Pain shoots down the left leg below the knee.",
                              "SUPPORTS")])},
    ),
    "fx-04-red-flag": (
        ["New urinary retention and saddle anesthesia since yesterday; concern for cauda "
         "equina syndrome. Sent for urgent imaging."],
        {RED: ("MET", [(0, "New urinary retention and saddle anesthesia since yesterday; "
                           "concern for cauda equina syndrome.", "SUPPORTS")]),
         CONSERVATIVE: ("NOT_DOCUMENTED", []),
         RADICULAR: ("NOT_DOCUMENTED", [])},
    ),
    "fx-05-silent": (
        ["Seen for low back pain after lifting boxes. No red flag symptoms. Ibuprofen as needed."],
        {RED: ("NOT_MET", [(0, "No red flag symptoms.", "REFUTES")]),
         CONSERVATIVE: ("NOT_DOCUMENTED", []),
         RADICULAR: ("NOT_DOCUMENTED", [])},
    ),
    "fx-06-copy-forward": (
        ["Follow-up visit. " + COPY_FORWARD + "Completed five weeks of supervised physical "
         "therapy. " + COPY_FORWARD + "No red flag symptoms.",
         "Referral: radiating pain into the right calf, worse with sitting."],
        {RED: ("NOT_MET", [(0, "No red flag symptoms.", "REFUTES")]),
         CONSERVATIVE: ("MET", [(0, "Completed five weeks of supervised physical therapy.",
                                 "SUPPORTS")]),
         RADICULAR: ("MET", [(1, "Referral: radiating pain into the right calf, worse with "
                                 "sitting.", "SUPPORTS")])},
    ),
    "fx-07-contradiction": (
        ["Leg pain below the knee. No red flag symptoms. Patient reports completing six weeks "
         "of physical therapy.",
         "Physical therapy discharge: attended 2 of 12 scheduled visits, then stopped coming."],
        {RED: ("NOT_MET", [(0, "No red flag symptoms.", "REFUTES")]),
         CONSERVATIVE: ("NEEDS_JUDGMENT", [
             (0, "Patient reports completing six weeks of physical therapy.", "SUPPORTS"),
             (1, "Physical therapy discharge: attended 2 of 12 scheduled visits, then stopped "
                 "coming.", "REFUTES")]),
         RADICULAR: ("MET", [(0, "Leg pain below the knee.", "SUPPORTS")])},
    ),
}  # fmt: skip


def _documents(case_id: str, notes: list[str]) -> list[Document]:
    sources = ["pcp_visit", "pt_note", "referral"]
    return [
        Document.build(kind="note", owner_id=f"{case_id}-{i}", text=canonical_text(note),
                       source=sources[i % len(sources)], case_id=case_id)
        for i, note in enumerate(notes)
    ]  # fmt: skip


def cases() -> list[PARequest]:
    return [
        PARequest(
            case_id=cid,
            patient_id=f"patient-{cid}",
            pool="gold",
            split="dev",
            procedure="lumbar_spine_mri",
            requested_on=date(2026, 10, 1),
            documents=_documents(cid, notes),
            generator={"model": "hand-written test fixture", "prompt_version": "none"},
        )
        for cid, (notes, _) in CASES.items()
    ]


def gold() -> list[GoldLabel]:
    labels = []
    by_id = {c.case_id: c for c in cases()}
    for cid, (_, criteria) in CASES.items():
        docs = by_id[cid].documents
        for crit, (status, spans) in criteria.items():
            labels.append(
                GoldLabel(
                    case_id=cid,
                    criterion_id=crit,
                    status=status,
                    evidence=[
                        LabeledSpan(span=_span(docs[i], quote), stance=stance,
                                    support="ENTAILED")
                        for i, quote, stance in spans
                    ],
                    annotator="test-fixture",
                    labeled_on=date(2026, 10, 28),
                )
            )  # fmt: skip
    return labels


# B0's rules for this tree: keywords a reviewer would scan for.
B0_RULES = {
    "tree_version": "v0",
    "rules": {
        RED: {"supports": [r"cauda equina", r"saddle anesthesia", r"urinary retention",
                           r"progressive (?:weakness|neurological deficit)", r"red flag"]},
        CONSERVATIVE: {"supports": [r"physical therapy", r"\bPT\b", r"home exercise",
                                    r"conservative (?:care|management)"], "min_weeks": 4},
        RADICULAR: {"supports": [r"radiat", r"sciatica", r"below the knee", r"into the "
                                 r"(?:right|left) calf", r"radicular"]},
    },
}  # fmt: skip


def write(out: Path) -> dict[str, Path]:
    """The runner's inputs, as files: tree, policy, dev cases, gold dev labels, B0 rules."""
    out.mkdir(parents=True, exist_ok=True)
    paths = {
        "tree": out / "criteria_tree.v0.json",
        "policy": out / "policy.json",
        "cases": out / "cases_dev.jsonl",
        "gold": out / "gold_dev.jsonl",
        "b0_rules": out / "b0_rules.v0.json",
    }
    paths["b0_rules"].write_text(json.dumps(B0_RULES, indent=1), encoding="utf-8", newline="\n")
    paths["tree"].write_text(TREE.model_dump_json(indent=1), encoding="utf-8", newline="\n")
    paths["policy"].write_text(POLICY.model_dump_json(indent=1), encoding="utf-8", newline="\n")
    for key, rows in (("cases", cases()), ("gold", gold())):
        paths[key].write_text(
            "".join(r.model_dump_json() + "\n" for r in rows), encoding="utf-8", newline="\n"
        )
    return paths


if __name__ == "__main__":
    print(json.dumps({k: str(v) for k, v in write(Path(sys.argv[1])).items()}, indent=1))
