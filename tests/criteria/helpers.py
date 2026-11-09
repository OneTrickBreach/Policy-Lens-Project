"""A small made-up policy, laid out like the parsed LCD, for the criteria tests."""

from datetime import date

from policylens.ingest import lcd
from policylens.schemas import Document, PolicyManifest

TEXT = (
    "Coverage needs a documented reason.\n"
    '"Red flags" include:\n\n'
    "Major trauma\nFever\nChills\n\n"
    "Without a red flag, MRI is covered after four weeks of conservative care.\n\n"
    "Documentation Requirements\n"
    "An order is required. The order must be signed."
)
POLICY = Document.build(kind="policy", owner_id="L34220-v40", text=TEXT, source=lcd.URL)
MANIFEST = PolicyManifest(id="LCD L34220", url=lcd.URL, version="40", sha256="0" * 64,
                          policy_text_sha256=POLICY.sha256,
                          retrieved_on=date(2026, 10, 29))  # fmt: skip

SOURCE = {
    "tree_version": "v0",
    "root": {
        "id": "C0.root", "operator": "AND", "clause": "Coverage needs a documented reason.",
        "children": [
            {"id": "C1.indication", "operator": "OR", "clause": '"Red flags" include:',
             "children": [
                 {"id": "C2.rf", "operator": "LEAF", "clause": {"from": "Major trauma",
                  "through": "Chills"}, "type": "objective",
                  "claim": "The patient has major trauma, fever or chills.", "red_flag": True},
                 {"id": "C3.care", "operator": "LEAF",
                  "clause": "after four weeks of conservative care", "type": "temporal",
                  "claim": "The patient had four weeks of conservative care.",
                  "red_flag": False},
             ]},
            {"id": "C4.order", "operator": "LEAF", "clause": "The order must be signed.",
             "type": "objective", "claim": "The order is signed.", "red_flag": False},
        ],
    },
}  # fmt: skip
