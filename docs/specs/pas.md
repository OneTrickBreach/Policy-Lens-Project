# PAS mapping (A9.1)

**Status (Nov 9):** Done (D-051). A10.1's FastAPI service serves it (`api/app.py`, Nov 19; `docs/specs/api.md`).

`policylens/api/pas.py` turns a `Decision` into a Da Vinci PAS-shaped `ClaimResponse` (D-006), typed by `PasClaimResponse` in `policylens/schemas/pas.py`. It is PAS-shaped, not a conformant PAS bundle: there's no Bundle, no X12 278 mapping and no reason codes (D-051).

## The mapping

| Outcome | Review action (X12 306) | `disposition` | Notes after the notice |
|---|---|---|---|
| `AUTO_APPROVE` | **A1**, certified in total | every rule on an approval path is met, by quotes that passed both checks | none |
| `ESCALATE` | **A4**, pended | a nurse reviews this case and decides | the criteria the reviewer must look at: each `NOT_MET` or `NEEDS_JUDGMENT` one, with its status. `NOT_DOCUMENTED` isn't listed as a finding (D-002). With none, it points to the review report |
| `INSUFFICIENT_DOCUMENTATION` | **A4**, pended | the office is asked for the records below; the case runs again when they arrive | one per missing record: its criterion and request |

- **There is no A3** (not certified), and no other adverse action. The review action is typed `Literal["A1", "A4"]`, so a response holding any other code can't be built or parsed (D-001).
- **Every response's first note** says it is decision support on a synthetic case, not a coverage determination (scoping condition 1).
- **The words** are the storyboards' (E6.4), as in the review report.

## The response

- **The PAS profile's fixed values:** `resourceType: ClaimResponse`, `status: active`, `use: preauthorization`, and the adjudication category `submitted`.
- **`outcome` is always `complete`.** A pended item is a complete response whose item says A4, since the profile doesn't allow `queued`.
- **The review action** sits on `item[0].adjudication[0]`, in the IG's `extension-reviewAction`, whose `reviewActionCode` holds the X12 306 code and its short label.
- **References:**
  - `patient` is `Patient/<patient_id>`, from the case;
  - `request` is `Claim/<case_id>`;
  - `identifier` is `urn:trnorg:policylens` plus the case ID;
  - `insurer` is a display only: "PolicyLens decision support (synthetic)".
- **`created`** is the Decision's `provenance.created_at`.
- **The JSON** (`as_json`) leaves unset fields out, as FHIR expects.
- **It refuses** a Decision for another case.

```bash
uv run python -m policylens.api.pas --decisions DECISIONS.jsonl --cases CASES.jsonl --out RESPONSES.jsonl
```

It refuses the whole run if a decision has no case.

## Tests

- **`tests/schemas/test_pas.py`:**
  - only A1 and A4 exist. A3, A2, A6, C, CT, NA and a lowercase code are refused;
  - the fixed values hold;
  - an item carries exactly one review action;
  - a JSON round trip gives back the same response.
- **`tests/api/test_pas.py`:**
  - every outcome maps, and the mapping covers exactly the three outcomes;
  - the JSON is PAS-shaped;
  - the notes for the reviewer and for the records requested;
  - the refusal, and the command;
  - **a Hypothesis property test** over generated decisions (every outcome, random results and records requested): the response holds only A1 or A4, never A3, and round-trips through the schema.
