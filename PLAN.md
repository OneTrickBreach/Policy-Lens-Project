# PolicyLens: Project Plan

**Reading payer policy against the patient chart, and showing its work.**

CS6170 AI Capstone · Northeastern University · Fall 2026
Team: Sri Sai Teja Mettu Srinivas (Track A) · Devadarshini Pazhanivel Thenmozhi (Track B) · Ishan Biswas (Track C)
Timeline: course Week 5 (Oct 7) to Week 14 (Dec 15, 2026)

> **This file is the single source of truth** for scope, contracts, architecture, the week-by-week plan, and who does what. It is written for the team *and* for Claude Code sessions. If something here is wrong, fix this file first (by PR, reviewed by all three), then the code.

> **The Development Contract fixes what we deliver.** Its specification (Appendix A, in [`docs/contract/`](docs/contract/)) is what the originator agreed to on Oct 16 and checks at the showcase. This file stays the source of truth for *how* we build it, and must agree with the specification. A change to the specification needs a signed amendment first (Contract Clause 6); then this file changes to match.

**Status (Nov 9, 2026):** Week 9, Phase 4.
- **Done:**
  - the proposal (Oct 13), the NDA and Development Contract (Oct 19, [`docs/contract/`](docs/contract/)), the Interaction Walkthrough (Oct 20, [`docs/storyboards/`](docs/storyboards/)) and the Architecture Seminar (Oct 29);
  - criteria tree v1 frozen with its rubric (A7.1), the routing and the review wireframe (A8.1, A8.2);
  - the synthetic dev cases, silver labels, the template catalog and its disjointness check (B6.x, B7.1, B8.2);
  - gold dev to 60 cases, 1,200 labels (B7.3);
  - agreement on rounds 1 and 2a, with the guide rewritten for D-040 and D-044 (B7.2). Round 2b's κ follows the row freeze;
  - the silver audit, begun Nov 1 (B8.1);
  - B0 and B1, hybrid retrieval, span extraction, stages 1 and 2, and the pipeline (C6.x to C8.x);
  - the metric suite, reviewed by Track B (C9.1);
  - the CI eval gate (C9.2, D-046);
  - C9.3's stage-2 check (stage 2 advisory, D-047);
  - the holdout read's loader;
  - read 1's pre-registration, merged Nov 7 with all three approving (PR #11);
  - the holdout freeze (B9.3, Nov 7), and the 40 gold holdout cases, labeled by the steward as read 1's first step (B9.1, D-048);
  - holdout read 1 (C9.4, Nov 7–8; its results stay with the team until read 2);
  - the gold settle: dev gold has no disagreements left (B7.2, Nov 9);
  - the PAS mapping (A9.1, D-051);
  - one command that rebuilds the logged baselines, silver and gold, from a fresh clone (E9.3).
- **Now:**
  - the silver audit's settle and re-audit (B9.2);
  - the Modeling and Code Walkthrough, Nov 11 (E9.3, [`docs/walkthrough-readiness.md`](docs/walkthrough-readiness.md)).
- **Next:**
  - Phase 5, and the row freeze (Nov 17);
  - the ethics and impact deliverable (E9.1), once the course hands it out. It hasn't yet, so it moves to a later week;
  - after the row freeze, round 2b (dev-test gold). With round 2b and the holdout labels comes B8.1's gold to 90. B9.1's last 20 dev-test cases, its 25 adjudicated cases and its 120 total follow; the 120 is part of Track A's pending amendment.

---

## 0. How to use this plan

- **Find your work:** §12 lists every task by week and by person with a task ID (e.g. `B6.3`). §13 lists each person's responsibilities at a glance.
- **Start a task:**
  1. Open a branch named for the task (§14).
  2. Tell Claude Code: *"Read PLAN.md §7 and the task `<ID>` in §12, plus CLAUDE.md. Propose a plan for `<ID>` and wait for my OK."*
- **Contracts between tracks live in §7.** Tracks only talk to each other through those schemas and files. Changing a contract needs a separate PR reviewed by every affected owner.
- **Frozen decisions live in §8.** Don't relitigate them; propose a new decision record instead.
- **Course deliverables** (proposal, final report, impact assessment) are written in LaTeX on Overleaf, not in this repo. The repo holds the system, data tooling, evaluation, and docs. Two course documents live in the repo because the build depends on them:
  - the NDA and Development Contract (`docs/contract/`);
  - the walkthrough storyboards and deck (`docs/storyboards/`).

  Signed copies go to Canvas only, never into git.

---

## 1. What we are building

A decision-support system for prior authorization of **lumbar spine MRI for low back pain**. It takes a request (a patient record plus the requested MRI) and returns a decision a human can audit line by line.

1. **Policy ingestion** (offline, once per policy version): turn Medicare's public *Lumbar MRI* coverage policy (LCD L34220) into a human-verified tree of 8–10 typed criteria, each with a one-sentence claim about the patient.
2. **Evidence retrieval:** for each criterion, search the patient's own chart and find the sentences that support or refute it.
3. **Two-stage citation verification:**
   - **Stage 1** proves the quoted span exists verbatim at its offsets, in this patient's chart.
   - **Stage 2** checks that the span actually supports the claim about the criterion.
   - A real quote that doesn't support the criterion is still a bad citation.
4. **Decision with abstention:** `AUTO_APPROVE`, `ESCALATE` (to a UM nurse, then a plan physician), or `INSUFFICIENT_DOCUMENTATION` (with a list of what's missing).
5. **Traceability:** every conclusion cites a verbatim policy clause and a verbatim chart sentence.

**The system never issues a denial.** This is an architectural constraint, not a flag (D-001).

Our contribution is **auditability**:
- citations verified both as real and as supporting;
- a criterion-level benchmark (PolicyLens-LBP) with span-level support labels;
- an evaluation where every rate carries a confidence interval.

---

## 2. The problem and why now

A utilization-management (UM) nurse reviewing a lumbar MRI request reads the coverage policy, then searches the chart by hand for each criterion. Reviewers can disagree on the same case, and the reasoning is rarely recorded where a provider or patient can see it.

All figures below are verified; full references are in the proposal.

- **Provider burden:** practices complete about 40 PAs per physician per week, costing about 13 staff hours (AMA 2025 Prior Authorization Physician Survey, published 2026).
- **Regulation:** CMS-0057-F (89 FR 8758, Feb 8, 2024) has required Medicare Advantage, Medicaid and CHIP payers to:
  - decide standard requests within 7 calendar days and expedited ones within 72 hours (since Jan 1, 2026);
  - give a specific reason for every denial;
  - offer FHIR Prior Authorization APIs, generally from Jan 1, 2027.
- **Why the review matters:** routine imaging for low back pain without red flags doesn't improve outcomes (Chou et al., 2009, *Lancet*). Audits keep finding inappropriate lumbar MRI requests:
  - Emery et al., 2013: 28.5% of 1,000 requests inappropriate. This figure is from secondary reports; we couldn't access the paper itself.
  - Kara et al., 2026: 58–72% guideline-inappropriate.
- **Closest prior work:** Clackett et al. (2026) had LLMs vet 120 synthetic lumbar MRI referrals.
  - Radiologists agreed with each other at κ = 0.76; the best LLM reached 0.86 accuracy.
  - The study never checks whether a model's reasons are grounded in the referral.

> **Rule:** no number goes into slides or the report without a cited source. Do not reuse the old unsourced "30–50 minutes per case" figure.

---

## 3. Scope

### In scope

| Dimension | Decision |
|---|---|
| Policy | **One:** Medicare LCD L34220 *Lumbar MRI* (Noridian, version 40, effective Oct 23, 2025). Pinned; never changes mid-project (D-014). |
| Service line | Lumbar spine MRI for low back pain |
| Criteria | **8–10 leaves**, locked in Week 5–6 (task A5.2), frozen by Oct 27 with a labeling rubric per criterion (D-020) |
| Patient data | **Synthetic only:** Synthea plus generated notes. No PHI, no IRB. |
| Labels | ~120 hand-labeled **gold** cases plus ~400 generator-labeled **silver** cases |
| Holdout | 40 gold + 200 silver, assigned at generation, frozen in Week 9 |
| Interface | FHIR R4 in; Da Vinci PAS-shaped JSON out; **static HTML review report** (console is stretch) |
| Deployment | Docker; **Azure Container Apps** on Azure for Students (D-018) |
| LLMs | OpenRouter free tier for now; paid models later if needed (D-017) |

### Out of scope

Every one of these will feel tempting around Week 9.

- ❌ Real EHR integration and any real PHI
- ❌ LLM fine-tuning or distillation. *Exception: fine-tuning the small local stage-2 verifier (D-013).*
- ❌ Multi-payer or multi-service-line generalization
- ❌ Authentication, multi-tenancy, appeals workflow
- ❌ Kubernetes, Kafka, streaming, feature stores, vector databases (retrieval is per patient, in memory)
- ❌ Mobile or patient-facing UI
- ❌ Any code path that produces a denial
- ❌ Running commercial guideline text (Carelon, UHC/eviCore, Aetna, Cigna, NICE) through any model (D-014)

### Stretch (only if the Week 11 MVP is done)

- Interactive reviewer console replacing the static report
- Paid-model comparison for extraction or judging

### Scope-cut ladder

If the Week 7 gate (Oct 27) is missed, cut in this order without debate:

1. Criteria 10 → 6
2. Gold set 120 → 80 (gold holdout stays at 40)
3. Azure deployment → Docker Compose plus a recorded demo
4. Subgroup audit → descriptive table only
5. Fine-tuned verifier → off-the-shelf NLI model
6. Stage 2 → LLM judge only, no NLI comparison

**Never cut:** the frozen holdouts, both verification stages, or the CI evaluation gate.

**Data fallback** (agreed at the originator meeting, Oct 16): if the custom Synthea module isn't producing usable cohorts by Oct 27, a smaller cohort of hand-authored FHIR bundles replaces it. It is Track B's biggest single unknown.

Cuts and the fallback need no contract amendment, but the originator is told in writing within one working day (Contract Clause 4).

---

## 4. Team and ownership

Owners don't rotate. Every PR is reviewed by someone from **another** track, and nobody merges their own metric.

| Track | Owner | Owns | Steward role (governance) |
|---|---|---|---|
| **A: Policy, criteria & serving** | Sri Sai Teja Mettu Srinivas | LCD ingestion and offsets, criteria tree, criterion typing and routing rules, PAS mapping, FastAPI, static review report, Docker, Azure deploy | **Policy steward:** version pinning, license compliance, tree correctness |
| **B: Data & ground truth** | Devadarshini Pazhanivel Thenmozhi | Synthea module and cohort, FHIR canonical rendering, note generator, difficulty injection, manifests, case files, splits, labeling tools, gold labels, κ, silver audit, clinician outreach, datasheet | **Data steward:** generation parameters, injection taxonomy, gold composition, holdout membership |
| **C: Models, verification & evaluation** | Ishan Biswas | Repo, tooling and CI, schemas, LLM client and cache, retrieval, span extraction, both verifier stages, verifier fine-tuning, aggregation, confidence, baselines, the eval harness, all heavy runs, both holdout reads | **Evaluation steward:** metric definitions, holdout access, what counts as a reportable result |

**Course roles (NDA and Development Contract).** As the instructor directed on Oct 13, Teja is the project's *originator*.
- Teja signs both documents as originator only, and still owns Track A.
- Devadarshini and Ishan sign as the team.
- Because the originator also builds, acceptance rests only on the specification's testable criteria (Appendix A, §7), and the instructor settles any disagreement.

**Heavy compute** runs on the Track C machine (D-013): embeddings, reranking, fine-tuning, full evaluation runs, and holdout reads. Others work against cached artifacts and the CI fast subset.

**Default reviewer:** A's PRs go to B, B's to C, and C's to A. Schema, PLAN.md and CLAUDE.md changes need every affected owner. Metric PRs from C are reviewed by A or B.

**Fallbacks:** if Track C slips, decision aggregation (C10.1) can move to whichever of A or B is ahead. Training and heavy runs stay with C.

---

## 5. Architecture

```
 OFFLINE · once per policy version                 PER CASE · synthetic patient chart
 ┌──────────────────┐    ┌───────────────────┐     ┌───────────────────────────────────┐
 │ LCD L34220        │──▶│ Criteria tree     │     │ Synthea FHIR ─▶ canonical text     │
 │ text + offsets    │   │ typed leaves +    │     │ notes (Gemma 4 31B) + manifest     │
 └──────────────────┘    │ claims; verified  │     └─────────────────┬─────────────────┘
                         └─────────┬─────────┘                       │ documents
            queries · claims · tree│                                 │
                                   ▼                                 ▼
   ① Retrieval        BM25 + BGE-M3 dense → reciprocal rank fusion → bge-reranker-v2-m3
   ② Span extraction  Nemotron 3 Super → EvidenceCandidate (quote + stance), all criteria per call
   ③ Stage 1          quote == text[start:end] in a document of THIS case      fail → rejected, logged
   ④ Stage 2          claim vs span (+ minimal context) → ENTAILED / NOT_ENTAILED / CONTRADICTED
                      verifiers: DeBERTa-v3-large NLI · fine-tuned DeBERTa-v3-base · Inkling Small judge
   ⑤ Aggregation      AND/OR tree · criterion-type routing · structural confidence · dev-set threshold
                                   ▼
            AUTO_APPROVE · ESCALATE · INSUFFICIENT_DOCUMENTATION        (no DENY exists anywhere)
```

| Stage | Module | Owner | Model / method | Trained? |
|---|---|---|---|---|
| Policy parse | `policylens/ingest/` | A | Docling (Unstructured fallback), offset-preserving | no |
| Criteria extraction | `policylens/criteria/` | A | LLM draft → human verification of every node | no |
| FHIR rendering | `policylens/fhir/` | B | deterministic canonical text (D-015) | no |
| Note generation | `policylens/data/notes/` | B | Gemma 4 31B via OpenRouter | no |
| Retrieval | `policylens/retrieval/` | C | BM25 + BGE-M3 + RRF + bge-reranker-v2-m3 | no |
| Span extraction | `policylens/extract/` | C | Nemotron 3 Super via OpenRouter | no |
| Stage 1 | `policylens/verify/span.py` | C | deterministic exact match + same-case check | no |
| Stage 2 | `policylens/verify/support.py` | C | NLI / fine-tuned verifier / LLM judge | **yes** (DeBERTa-v3-base) |
| Aggregation | `policylens/decide/` | C (routing rules from A) | deterministic tree walk | no |
| Serving | `policylens/api/`, `web/` | A | FastAPI + static HTML, serving precomputed results | no |

### Decision rules

Track C finalizes these in C10.1 and records them as an ADR.

- **Leaf criterion results:**
  - `MET` requires ≥1 `SUPPORTS` span with `span_verified` and `ENTAILED`, and no verified, `ENTAILED` `REFUTES` span.
  - `NOT_MET` requires a verified, `ENTAILED` `REFUTES` span and no qualifying support.
  - Qualifying evidence on both sides makes the criterion `NEEDS_JUDGMENT`.
  - No surviving evidence makes it `NOT_DOCUMENTED`.
  - `JUDGMENT` and `UNRESOLVABLE` leaves are always `NEEDS_JUDGMENT` (they may carry evidence for the reviewer).
- **Tree:** `AND` needs all children satisfied; `OR` needs any.
- **Outcome precedence:**
  1. If the tree is satisfied using only `MET` leaves, the decision clears the threshold, and every span on the satisfying path passed both stages → `AUTO_APPROVE`.
  2. Otherwise, if any `NOT_MET` or `NEEDS_JUDGMENT` blocks every satisfying path → `ESCALATE`.
  3. Otherwise, if a red-flag leaf is uncertain → `ESCALATE`, never `INSUFFICIENT_DOCUMENTATION` (D-021). "Uncertain" means conflicting evidence, or the three extraction samples disagree.
  4. Otherwise, if the only blockers are `NOT_DOCUMENTED` → `INSUFFICIENT_DOCUMENTATION`, with the missing criteria listed.
  5. A below-threshold confidence turns a would-be approval into `ESCALATE`.
- **Red flags (D-021):** a clearly documented red flag approves at once on its own path, under rule 1's conditions. There is no four-week wait. A doubtful one goes to the nurse.
- **Structural confidence (D-005),** never self-reported, combines:
  - the share of `OBJECTIVE`/`TEMPORAL` leaves on the path;
  - BM25-only vs dense-only retrieval agreement;
  - self-consistency across 3 extraction samples;
  - all spans passing stage 1;
  - the minimum stage-2 support score.

---

## 6. Repository layout

The repo root is this folder (`github.com/OneTrickBreach/Policy-Lens-Project`, branch `main`). This is the **target** layout: create directories only when the task that owns them starts, never as empty scaffolding.

```
Policy-Lens-Project/
├── PLAN.md                     # this file (all; PR reviewed by all three)
├── README.md                   # public overview (all)
├── CLAUDE.md                   # hard rules for Claude Code (C; all review)
├── pyproject.toml, uv.lock     # Python 3.12, uv; extras: track-c (torch etc.)      C · C5.1
├── .python-version, .env.example                                                     C · C5.1
├── .gitattributes, .gitignore  # LF everywhere; secrets/caches/weights/coursework ignored
├── .github/
│   ├── workflows/ci.yml        # ruff + pytest + fast eval gate                       C · C5.3 / C9.2
│   └── pull_request_template.md                                                      C · C5.3
├── .claude/
│   ├── settings.json           # permissions + hooks (§15)                            C · C5.2
│   ├── hooks/                  # guard_holdout.py, guard_secrets.py, ruff_post.py, stop_tests.py
│   ├── skills/                 # criteria-extraction (A), synthetic-notes (B), evidence-citation (C), eval-protocol (C)
│   └── agents/                 # clinical-reviewer, citation-auditor, eval-skeptic, scope-guard
├── docs/
│   ├── decisions/              # ADRs D-NNN (index in README.md there)
│   ├── contract/               # NDA + Development Contract, spec as Appendix A (LaTeX)  all
│   ├── storyboards/            # walkthrough storyboards, generator, slide deck         all
│   ├── criterion-taxonomy.md   # four criterion types + L34220 examples              A
│   ├── difficulty-taxonomy.md  # injection types, rates, near-miss templates          B · B5.2
│   ├── labeling-guide.md       # how to label a (case, criterion)                     B · B5.3
│   ├── failure-taxonomy.md     # living log, appended weekly                           all
│   ├── specs/                  # one short spec per module, written before coding
│   ├── datasheet.md            # PolicyLens-LBP datasheet                              B · B12.1
│   └── model-card.md           # system + verifier model card                          C (+B data) · C14.1
├── policylens/
│   ├── config.py               # paths, HF_HOME=.cache/hf, env loading                 C · C5.1
│   ├── schemas/                # THE CONTRACT LAYER (§7)                               C · C5.4
│   │   ├── spans.py  documents.py  criteria.py  evidence.py
│   │   ├── results.py  case.py  manifest.py (+B)  labels.py (+B)  pas.py (+A)
│   ├── text/                   # offset-preserving normalization helpers              A · A6.1
│   ├── ingest/                 # lcd.py (fetch + pin), parse.py (text + offsets)      A · A5.1 / A6.1
│   ├── criteria/               # extract.py, verify_cli.py, routing.py, tree.py        A · A6.2 / A7.1 / A8.1
│   ├── fhir/                   # render.py (canonical text, versioned)                 B · B6.2
│   ├── data/
│   │   ├── synthea/            # custom LBP module JSON + run scripts (no outputs)     B · B6.1
│   │   ├── notes/              # generator.py, injections.py, templates.py            B · B6.3
│   │   ├── cases.py            # assemble PARequest records                            B · B6.4
│   │   └── splits.py           # seeded patient-level holdout assignment               B · B6.4
│   ├── labels/                 # sheets.py (export/import), agreement.py (κ), audit.py B · B6.5 / B7.2 / B8.1
│   ├── llm/                    # client.py (OpenRouter), cache.py, models.py (pinned IDs), prompts/   C · C5.6
│   ├── retrieval/              # chunk.py, bm25.py, dense.py, fuse.py, rerank.py       C · C6.1 / C8.1
│   ├── extract/                # spans.py → EvidenceCandidate                          C · C7.1 / C8.2
│   ├── verify/                 # span.py (stage 1), support.py, nli.py, judge.py       C · C6.3 / C8.3
│   ├── decide/                 # aggregate.py, confidence.py, thresholds.py            C · C10.1 / C10.2
│   ├── train/                  # verifier_data.py, finetune.py                         C · C10.3
│   ├── baselines/              # b0_keywords.py, b1_naive.py                           C · C6.2 / C7.1
│   ├── eval/                   # metrics.py, wilson.py, derive.py, runner.py, holdout.py, report.py   C · C5.7 / C9.1
│   └── api/                    # app.py (FastAPI), pas.py (PAS mapping)                A · A9.1 / A10.1
├── web/                        # static review report (templates, CSS, JS)             A · A8.2 / A11.1
├── infra/                      # Dockerfile, compose.yaml, azure/ (Container Apps)     A · A11.2
├── scripts/                    # thin CLI wrappers for repeatable runs                 all
├── data/
│   ├── policies/               # manifest.json committed; the LCD document itself git-ignored
│   ├── criteria/               # criteria_tree.vN.json (committed, versioned, hashed)
│   ├── synthea/                # raw Synthea output: git-ignored, regenerated from seed
│   ├── cases/
│   │   ├── dev/                # case JSONL (documents incl. text) — committed (D-019)
│   │   └── holdout/            # GUARDED: no automated reads or writes (D-008)
│   ├── manifests/              # generator injection manifests (silver label source)
│   └── gold/
│       ├── dev.jsonl           # gold labels, dev (~80 cases)
│       ├── silver_dev.jsonl    # silver labels derived from manifests, dev (~200)
│       ├── holdout.jsonl       # GUARDED, frozen Week 9
│       └── silver_holdout.jsonl  # GUARDED, frozen Week 9
├── evals/
│   ├── suites/                 # fast.yaml (CI subset IDs), full.yaml
│   ├── cache/fast/             # committed LLM outputs for the CI subset
│   ├── preregistration/        # claims written before each holdout read
│   └── results/                # YYYY-MM-DD-<run>/: config, metrics.json, git SHA — committed
├── notebooks/                  # exploration only; never imported by policylens/
└── tests/                      # mirrors policylens/; fixtures/ holds hand-computed metric cases
```

### What is committed and what is not

| Committed | Git-ignored |
|---|---|
| Code, tests, docs, ADRs | `.env`, any API key |
| `data/policies/manifest.json` (ID, URL, version, SHA-256, retrieval date) | The LCD document itself, and every commercial guideline |
| Criteria trees, case files (synthetic text), manifests, gold and silver labels | Raw Synthea output (`data/synthea/`), regenerated from seed |
| `evals/results/`, `evals/cache/fast/`, preregistrations | `.cache/` (HF models, full LLM cache, embeddings), checkpoints, weights |
| | Coursework files (handouts, IA files, proposal sources) and personal local notes |

---

## 7. Contracts: schemas and data formats

All schemas live in `policylens/schemas/` (Pydantic v2, `extra="forbid"`), versioned by `SCHEMA_VERSION`. Every invariant below is enforced by a validator and has a test that rejects violations (C5.4).

### 7.1 Offsets (D-016)

- An offset is a **Python string index (Unicode code point)** into a document's `text`.
- `text` is UTF-8 decoded, **NFC-normalized, with LF line endings**. Read files with `newline=""` and never re-normalize later.
- Every text transform must carry an offset map, and offsets always refer to the stored `text`.
- The JS report must convert code-point offsets to UTF-16 before highlighting.
- `document_id = "<kind>:<owner_id>:<sha256 of text, first 12 hex>"`, so any change to the text changes the ID.

### 7.2 Models

```python
SCHEMA_VERSION = "1.0.0"

class CriterionType(str, Enum):
    OBJECTIVE = "objective"        # checkable from structured data or explicit text
    TEMPORAL = "temporal"          # needs duration/date reasoning
    JUDGMENT = "judgment"          # needs clinical judgment → always escalates
    UNRESOLVABLE = "unresolvable"  # policy text too vague → always escalates

class SourceSpan(BaseModel):                  # frozen
    document_id: str
    start_char: int                           # >= 0
    end_char: int                             # > start_char
    quote: str                                # len == end_char - start_char; == document.text[start:end]

class Document(BaseModel):
    document_id: str
    kind: Literal["policy", "note", "fhir_resource"]
    case_id: str | None                       # None only for policy documents
    text: str                                 # what offsets index
    sha256: str                               # of text, UTF-8
    source: str                               # policy URL, note type, or FHIR ref "Procedure/<id>"
    renderer_version: str | None              # required for fhir_resource (D-015)

class Criterion(BaseModel):
    id: str                                   # e.g. "C4.conservative_mgmt"
    text: str                                 # verbatim policy text
    policy_source: SourceSpan
    operator: Literal["AND", "OR", "LEAF"]
    type: CriterionType | None                # leaves only; None on AND/OR
    claim: str | None                         # leaves only; human-verified hypothesis for stage 2
    children: list["Criterion"] = []          # LEAF ⇔ empty; AND/OR ⇒ ≥ 2 children

class NodeSignoff(BaseModel):
    criterion_id: str; verified_by: str; verified_on: date; note: str = ""

class CriteriaTree(BaseModel):
    tree_version: str                         # "v1", "v2", …
    policy_id: Literal["LCD L34220"]; policy_version: str; retrieved_on: date
    policy_document_id: str
    root: Criterion
    signoffs: list[NodeSignoff]               # one per node before the tree is frozen

class EvidenceCandidate(BaseModel):           # the ONLY shape an LLM may emit
    criterion_id: str
    document_id: str
    quote: str
    start_char: int | None = None             # model's claimed offsets, optional
    end_char: int | None = None
    stance: Literal["SUPPORTS", "REFUTES"]

class Evidence(BaseModel):                    # produced by the verifier, never by a model
    criterion_id: str
    span: SourceSpan
    stance: Literal["SUPPORTS", "REFUTES"]
    span_verified: bool                       # stage 1
    support_verdict: Literal["ENTAILED", "NOT_ENTAILED", "CONTRADICTED", "UNCHECKED"]
    support_score: float | None               # [0, 1]; None ⇔ UNCHECKED
    verifier: str | None                      # stage-2 model ID that produced the verdict

class RejectedCandidate(BaseModel):           # kept for audit and the failure taxonomy
    candidate: EvidenceCandidate
    reason: Literal["not_found", "offset_mismatch", "wrong_case", "duplicate"]

class CriterionResult(BaseModel):
    criterion_id: str
    status: Literal["MET", "NOT_MET", "NOT_DOCUMENTED", "NEEDS_JUDGMENT"]
    evidence: list[Evidence]
    rejected: list[RejectedCandidate] = []

class ConfidenceComponents(BaseModel):
    typed_fraction: float; retrieval_agreement: float; self_consistency: float
    all_spans_verified: bool; min_support_score: float | None

class MissingItem(BaseModel):
    criterion_id: str; description: str       # human-readable request for records

class Provenance(BaseModel):
    schema_version: str; tree_version: str; tree_sha256: str; git_sha: str
    models: dict[str, str]                    # role → pinned model ID
    prompt_versions: dict[str, str]; created_at: datetime

class Decision(BaseModel):
    case_id: str
    outcome: Literal["AUTO_APPROVE", "ESCALATE", "INSUFFICIENT_DOCUMENTATION"]
    criterion_results: list[CriterionResult]
    confidence: float                         # [0, 1], structural (D-005)
    confidence_components: ConfidenceComponents
    missing_documentation: list[MissingItem]
    provenance: Provenance
    # NOTE: there is no DENY outcome. Do not add one.

class PARequest(BaseModel):                   # one case
    case_id: str; patient_id: str
    pool: Literal["gold", "silver", "adversarial"]; split: Literal["dev", "holdout"]
    procedure: Literal["lumbar_spine_mri"]    # internal code; no CPT descriptors (AMA license)
    requested_on: date
    documents: list[Document]
    generator: dict[str, str]                 # model ID, prompt version, seed

class PlantedSpan(BaseModel):
    span: SourceSpan
    role: Literal["SUPPORTING", "REFUTING", "NEAR_MISS", "DISTRACTOR"]
    injection: Literal["NONE", "NEGATION", "VAGUE_DURATION", "CONTRADICTION", "BURIED", "NEAR_MISS"]
    template_id: str | None                   # near-miss template, for template-disjoint splits

class ManifestCriterion(BaseModel):
    criterion_id: str
    intended_status: Literal["MET", "NOT_MET", "NOT_DOCUMENTED"]
    planted: list[PlantedSpan]

class InjectionManifest(BaseModel):
    case_id: str; generator_model: str; prompt_version: str; seed: int
    criteria: list[ManifestCriterion]

class LabeledSpan(BaseModel):
    span: SourceSpan; stance: Literal["SUPPORTS", "REFUTES"]
    support: Literal["ENTAILED", "NOT_ENTAILED", "CONTRADICTED"]

class GoldLabel(BaseModel):                   # criterion-level ONLY; no case-level field (D-007)
    case_id: str; criterion_id: str
    status: Literal["MET", "NOT_MET", "NOT_DOCUMENTED", "NEEDS_JUDGMENT"]
    evidence: list[LabeledSpan]
    annotator: str; labeled_on: date
    adjudicated: bool = False; adjudicator: str | None = None; notes: str = ""
```

### 7.3 Invariants (each has a test)

- **`SourceSpan`:** `0 ≤ start < end`, and `len(quote) == end − start`.
- **`Criterion`:**
  - `LEAF` ⇔ no children; `AND`/`OR` have ≥ 2 children.
  - `type` and `claim` appear on leaves only.
  - IDs are unique across the tree.
- **`Evidence`:**
  - `UNCHECKED` ⇔ `support_score is None`.
  - `span_verified == False` ⇒ `UNCHECKED`.
  - Scores lie in [0, 1].
  - **Verdict semantics:** `support_verdict` is judged against the claim the stance implies. For `SUPPORTS` that is the claim; for `REFUTES` it is its negation. So `ENTAILED` means "the span really does what its stance says."
- **`CriterionResult`:**
  - `NOT_DOCUMENTED` ⇒ no verified evidence.
  - `MET` and `NOT_MET` ⇒ at least one verified, `ENTAILED` span of the matching stance.
  - `NEEDS_JUDGMENT` may have empty evidence.
- **`Decision`:**
  - `INSUFFICIENT_DOCUMENTATION` ⇒ `missing_documentation` is non-empty.
  - `AUTO_APPROVE` ⇒ every `MET` result's `SUPPORTS` spans are verified and `ENTAILED`.
  - Confidence lies in [0, 1].
- **D-001 guard test:** walks every `Literal` and `Enum` in `policylens.schemas` and fails on any DENY-like value (`DENY`, `DENIED`, `REJECT`, `NOT_CERTIFIED`).
- **JSON Schema snapshot:** schemas are exported to `docs/specs/schemas/`, and a test fails on unreviewed drift.

### 7.4 Files passed between tracks

| File | Schema | Producer → consumers | First version due |
|---|---|---|---|
| `data/policies/manifest.json` | id, url, version, sha256 (the page with its per-request values blanked, D-026), retrieved_on | A → all | Oct 16 (A5.1) |
| `data/criteria/criteria_tree.vN.json` | `CriteriaTree` | A → B, C | draft Oct 20 (A6.2); frozen v1 Oct 27 (A7.1) |
| `data/criteria/red_flags.vN.json` | `{"tree_version", "red_flags": [leaf IDs]}`: the red-flag leaves for §5 rule 3 (D-021), until the tree schema can mark them | A → B, C | with each tree version (A6.2) |
| `data/criteria/frozen.json` | per frozen version: `tree_sha256`, `red_flags`, `policy_document_id`, `frozen_on`. The eval runner refuses a tree past v0 that doesn't match it (D-032) | A → C | at the v1 freeze (A7.1) |
| `data/cases/dev/<partition>.jsonl` | `PARequest`, one file per partition: `validation`, `dev-test`, `train` (experiment cards) | B → C | first 20 cases Oct 20 (B6.4) |
| `data/cases/holdout/holdout.jsonl` | `PARequest`; generation records beside it. Person-run, uncommitted until the Week 9 freeze, read only by `eval/holdout.py` (D-031) | B → C (steward) | Week 9 freeze |
| `data/splits/assignment.vN.json` | patient → partition and pool, seeded; no red-flag branch (D-028) | B → all | with the first cases (B6.4) |
| `data/manifests/concept_map.vN.json`, `data/manifests/concept/<partition>.jsonl` | concept-level generation manifests and their map onto tree leaves; per-leaf `InjectionManifest`s are derived from them | B → C | with cases |
| `data/gold/dev.jsonl` | `GoldLabel` | B (all label) → C | 60 cases by Oct 27 (B7.3) |
| `data/gold/silver_dev.jsonl` | `GoldLabel` derived from manifests | B → C | Oct 27 (B7.1) |
| `data/gold/adversarial_dev.jsonl` | `GoldLabel` for the PT-missing copies (B10.1, acceptance criterion 5) | B → C | with B10.1 |
| `policylens/baselines/rules/b0_rules.vN.json` | B0's `RuleSet` for tree vN, tuned on validation only. Written by C, who is already unblinded on validation (D-033), so no other labeler has to read it against silver. Reviewed by A as card F3's baseline row | C → A (review), C | with each tree version |
| `evals/results/<run>/decisions.jsonl` | `Decision` | C → A (report, API) | Oct 27 (C7.2) |
| `policylens/llm` client + cache | Python API | C → B (generator) | Oct 16 (C5.6) |
| `policylens/verify/span.py` | Python API | C → A (policy spans), B (label import) | Oct 20 (C6.3) |

---

## 8. Decisions already made

Recorded so we don't relitigate them, and so Claude Code doesn't propose alternatives. Each one also has (or will have) a record in `docs/decisions/`.

**D-001 · The system never denies.** The only outcomes are `AUTO_APPROVE`, `ESCALATE` and `INSUFFICIENT_DOCUMENTATION`. Auto-approving a clearly qualifying case is pure upside; auto-denying is a patient-safety and regulatory failure. The PAS mapping emits only certified or pended review actions.

**D-002 · Absent documentation ≠ criterion not met.** If the chart is silent, return `INSUFFICIENT_DOCUMENTATION` naming what's missing. Conflating the two penalizes patients for their provider's note-taking habits.

**D-003 · Criteria come from policy text, not historical approvals.** We apply the written rule, so every output is explainable by construction.

**D-004 · Every quote is verified in two stages.**
- Stage 1: the quote must exist verbatim at its offsets, in this case's documents.
- Stage 2: it must support the claim.
- Offsets are tracked through every transform from day one (D-016).

**D-005 · Confidence is structural, not self-reported.** Never ask a model how confident it is, and don't use models that report their own certainty as the decision signal.

**D-006 · FHIR R4 in, Da Vinci PAS-shaped out.** This makes the project legible to anyone in health IT.

**D-007 · Criterion-level labels, not case-level.** Agreement is higher, and it gives us the evidence-recall metric. Gold case outcomes are *derived* from criterion labels by `eval/derive.py`.

**D-008 · Holdouts are opened twice.**
- Read #1 (Week 9) covers retrieval and citation metrics only; read #2 (Week 12) is the reported number.
- The holdout label files and `data/cases/holdout/` are never read or written by automated tools.

**D-009 · Support verification is independent of retrieval.** Stage 2 sees only the claim and the span (plus minimal context), never the retriever's reasoning. It must be validated against gold support labels before it gates approval.

**D-010 · Different model families for generation and the pipeline.** Notes come from Google's Gemma; extraction uses NVIDIA's Nemotron; the stage-2 judge uses Thinking Machines' Inkling. This keeps shared phrasing from inflating results.

**D-011 · Silver labels supplement gold, never replace it.** Silver is audited at 20%, and results are always reported separately.

**D-012 · All rates carry Wilson 95% intervals.** A target counts as met only if the whole interval clears it.

**D-013 · Heavy compute and training run on the Track C machine.** The only fine-tuning in scope is the small stage-2 verifier.

**D-014 · The policy source is Medicare LCD L34220 (accepted Oct 12, 2026).** Commercial guidelines forbid AI use without written permission. We read them for comparison only and never feed them to a model. AMA-licensed CPT content stays out of the pipeline. The same rule covers the ACR Appropriateness Criteria that the labeling rubric cites (D-020): people read them, no model does.

**D-015 · Structured FHIR evidence is cited through a canonical text rendering** (accepted). One citation shape everywhere; the renderer is deterministic and versioned.

**D-016 · Offset semantics** (accepted): code points into NFC, LF-normalized UTF-8 text; IDs carry a content hash (§7.1).

**D-017 · All three LLM roles run on OpenRouter's free tier for now** (accepted Oct 12): Gemma 4 31B for notes, Nemotron 3 Super for extraction, Inkling Small for the judge. Exact model IDs are pinned at first use. If rate caps or quality hold us back, we add credits and move that role to a paid model.

**D-018 · Deploy on Azure Container Apps** via Azure for Students (accepted Oct 12). All three members hold subscriptions, so hosting never depends on one account. The cloud service serves precomputed results and runs no local models.

**D-019 · Generated case text is committed to git** (accepted Oct 16, at the originator meeting). API models can't reproduce text bit for bit, and gold offsets index that exact text. Case text and injection manifests are committed; raw Synthea output is still regenerated from seed. *The proposal's governance appendix says generated data is "regenerated from seeds rather than committed"; the contract's specification and the final report state D-019 instead.*

**D-020 · A labeling rubric per criterion, instead of a clinical reviewer** (accepted Oct 16).
- **The answer on the clinical reviewer is no.** It went to the instructor in Teja's Oct 16 email.
- **Interpretation is settled once per criterion, not case by case.** At tree freeze (Oct 27) each criterion gets a rubric:
  - what counts as `MET` and as `NOT_DOCUMENTED`;
  - two or three worked examples, including the likeliest near-miss;
  - its authority: the LCD clause where it is explicit, the ACR Appropriateness Criteria where the LCD is silent.
- **A labeling disagreement means the rubric is underspecified:** fix the rubric, then relabel.
- **A criterion whose rubric needs clinical judgment** is typed `JUDGMENT` or `UNRESOLVABLE`, so it always escalates and no auto-approval depends on it.
- **κ is reported per criterion.** The model card states plainly that no clinician reviewed the labels.
- We keep asking for a smaller, later review: about 20 minutes in November on the written rubric. A yes amends the contract.

**D-021 · Red-flag routing** (accepted Oct 16).
- A clearly documented red flag auto-approves at once, as L34220 allows, because delaying a red-flag patient is the costliest error on the stakeholder map.
- A possible red flag with conflicting evidence or low confidence escalates to the nurse and never becomes a documentation request.
- The originator proposed that red flags never auto-approve; the team kept auto-approval, because a doubtful red flag already reaches a nurse quickly.

**D-022 · How we read "decision support only, never determinations"** (proposed; awaiting the instructor).
- The scoping condition is read as barring automated *adverse* determinations.
- No output denies or restricts care, and auto-approval of clearly qualifying cases stays.
- Teja asked the instructor to confirm this reading on Oct 16. If he reads it as also ruling out auto-approval, the specification is amended (Appendix A, Sections 2, 4 and 7; Contract Clause 6) and this plan changes with it.

---

## 9. Data

### 9.1 Policy: LCD L34220 (Track A)

The source is the CMS Medicare Coverage Database: `https://www.cms.gov/medicare-coverage-database/view/lcd.aspx?lcdid=34220&ver=40`.
- Noridian jurisdictions JE and JF.
- Original effective date Oct 1, 2015; revision effective Oct 23, 2025.
- Pin it by SHA-256 and retrieval date in `data/policies/manifest.json`. Keep the document itself local (git-ignored).

**Content to turn into criteria.** A5.2 must confirm all of this against the actual text before anything is locked.
- **Red flags allow imaging at once:**
  - suspected tumor or history of cancer
  - infection (fever, chills, recent bacterial infection, IV drug use, immune suppression)
  - major trauma, or minor trauma with possible osteoporosis
  - unexplained weight loss
  - pain worse supine or at night
  - saddle anesthesia or perianal/perineal sensory loss
  - recent bladder dysfunction or anal sphincter laxity
  - significant or progressive lower-extremity neurologic deficit or motor weakness
  - other nerve-root compromise
- **Without a red flag:** imaging is generally not needed in the first month of symptoms. It is covered only if the patient has not responded to "a reasonable trial of conservative management lasting at least four weeks." The LCD **never defines** conservative management.
- **Uncomplicated degenerative disc disease or disc herniation:** imaging is not medically necessary when surgery or another aggressive treatment (e.g., injection) is not under consideration. It is also not necessary when "the findings will not affect the treatment choices."
- **Repeat imaging:** normally one MRI suffices. A second is allowed if the documentation shows comparative results are needed for a treatment decision.
- **Documentation requirements:**
  - a signed, dated order;
  - clinical findings and relevant prior treatment documented;
  - the referring record supports a contemplated diagnosis or treatment change.

**Coverage check (A5.2, mandatory).** At least one approval path must consist only of `OBJECTIVE`/`TEMPORAL` leaves, for example "red flag documented AND signed order AND findings documented". Leaves like "will affect treatment" or "reasonable trial" are likely `JUDGMENT`. If such a leaf sits on every path, auto-approval is impossible by construction, and that must be known before Week 7.

### 9.2 Patients: Synthea (Track B)

- Synthea is Apache-2.0 licensed and produces no PHI.
- **What it already has:** chronic low back pain (SNOMED 278860009) only inside its opioid-prescribing module, and PT as a CarePlan activity (91251008). It generates **no lumbar imaging**.
- **We add a small custom module (B5.1 design, B6.1 build)** covering:
  - LBP episodes;
  - conservative care (PT, NSAIDs, home exercise) with dates;
  - red-flag presentations at controlled rates;
  - the MRI order that becomes the PA request.
- **Cohort:** at least 600 patients to supply ~520 cases, skewed toward Medicare ages (≥65) since the policy is Medicare's. Record the seed and config; raw output is git-ignored.

### 9.3 Notes and difficulty injection (Track B)

- Gemma 4 31B writes 1–3 notes per case (PCP or physiatry visit, PT note, referral), conditioned on the structured record. This uses `policylens.llm` with caching.
- **Difficulty injection is a deliverable, not preprocessing** (`docs/difficulty-taxonomy.md`):

| Injection | Example | Tests |
|---|---|---|
| Negation | "denies radiculopathy", "no saddle anesthesia" | stage 2, retrieval |
| Vague duration | "referred to PT in March" | temporal criteria |
| Note–record contradiction | note says 6 weeks of PT, record shows 2 visits | conflict handling → `NEEDS_JUDGMENT` |
| Undocumented criterion | care happened but isn't written | `NOT_DOCUMENTED` routing |
| Buried in copy-forward text | the fact sits inside long repeated notes | retrieval recall |
| Near-miss | "started PT last week" against ≥4 weeks | **stage 2 specifically**; every near-miss has a `template_id` |

- Every planted span goes into the case's `InjectionManifest` with exact offsets, which the generator verifies with stage 1 before writing.
- The silver label for a criterion comes from the manifest's `intended_status` plus its planted spans.

### 9.4 Volumes and splits

| Pool | Cases | Dev | Holdout | Labels |
|---|---|---|---|---|
| Gold | ~120 | ~80 | 40 | hand-labeled, blind to manifests |
| Silver | ~400 | ~200 | ~200 | from manifests; 20% audited |
| Adversarial (fragmented care) | ~40 | ~40 | 0 | derived from dev cases with documentation removed |

- **Holdout membership is assigned at random at generation** (`data/splits.py`), seeded and patient-level, before anyone reads a case.
- **Near-miss templates are disjoint** between silver dev and silver holdout.
- **Holdout case text** goes to `data/cases/holdout/` and holdout labels to `data/gold/*holdout*.jsonl`. All of it is guarded.

### 9.5 Labeling (Track B coordinates; all three label)

1. Use the guide in `docs/labeling-guide.md`. Labeling is per (case, criterion): a status, plus each evidence span with its stance and support label. From tree freeze (Oct 27) the guide holds the **labeling rubric** for each criterion (D-020):
   - what counts as `MET` and as `NOT_DOCUMENTED`;
   - worked examples, including the likeliest near-miss;
   - the authority: the LCD clause, or the ACR Appropriateness Criteria where the LCD is silent.
2. Export labeling sheets with `labels/sheets.py`. Import validates every quote with stage 1.
3. All three label the **same 30 gold-dev cases** independently and compute pairwise Cohen's κ per criterion. Below 0.70, rewrite that criterion's rubric and relabel before continuing (round 2a). After the row freeze, the rubric is fixed: a leaf still below 0.70 on the fresh dev-test cases (round 2b) is reported as a limitation, not rewritten, because a rubric change then would change silver, which is training data (D-042). κ is reported per criterion in the results, not just overall.
4. Split the remaining gold dev cases three ways. **The 40 gold holdout cases are labeled by the evaluation steward alone,** by hand, as read 1's first step, through the read-1 loader, and sealed and hashed before any read 1 metric runs (NDA §3, D-048). Never debug the system on what you saw there.
   - **Dev-test gold is labeled only after every row is frozen** (experiment cards, "By people"). Round 1 labeled 20 dev-test singles before the freeze. That is disclosed, and each row's frozen files are leak-checked against those charts before dev-test is scored (D-042). Round 2b labels the rest after the freeze.
5. **Adjudication (D-020):** no clinician reviews the labels. The 25 hardest cases are settled by the three of us together, against the rubric, and flagged `adjudicated` with a note.
   - A disagreement means the rubric is underspecified: fix it and relabel.
   - A criterion that can't be written down without clinical judgment is retyped `JUDGMENT` or `UNRESOLVABLE` in a new tree version.
6. **Silver audit:** take a random 20% of silver cases and check manifest against text, with two people per case. If the error rate exceeds 5% (Wilson upper bound), fix the generator and regenerate **before** the Week 9 freeze.
   - **80 dev silver cases, all from silver train** (team decision, Nov 1). That is 20% of all ~400 silver, as Appendix A asks, with no holdout case: auditing holdout silver would mean people reading holdout text outside the scheduled reads (D-008). Holdout silver comes from the same generator, so the train rate estimates it. Train, because dev-test stays unread until every configuration is frozen (experiment cards), and validation's templates are the gold validation cases' too.
   - **Two rates, two claims** (`docs/specs/silver-audit.md`).
     - **The headline is the outcome-change rate:** each audited case's outcome, derived from silver and again from silver with its `WRONG_STATUS` corrections. It passes when the Wilson upper bound is 5% or lower (0 of 80 gives 4.6%).
     - **The generator-fix line above is per label,** over 800 labels: up to 27 errors pass.
     - The any-error case rate is reported beside them.
   - **When.** Each checker audits only after sealing all their gold labels. A silver-rule fix changes silver only; regenerating notes would change gold cases' text and void their labels.

---

## 10. Models, compute, and environment

### 10.1 Local models (Track C machine)

| Role | Model | Notes |
|---|---|---|
| Dense embeddings | `BAAI/bge-m3` | `bge-small-en-v1.5` for cheap CI runs |
| Reranker | `BAAI/bge-reranker-v2-m3` | Apache-2.0 |
| Stage 2, off the shelf | `MoritzLaurer/DeBERTa-v3-large-mnli-fever-anli-ling-wanli` | MIT; 3-way NLI maps 1:1 onto our verdicts |
| Stage 2, fine-tune base | `MoritzLaurer/DeBERTa-v3-base-mnli-fever-anli` | start from the MNLI checkpoint, not raw `deberta-v3-base` |

**Hardware:**
- RTX 5070 Ti Laptop GPU (12 GB, Blackwell sm_120) with 32 GB RAM.
- Torch must come from the **CUDA 12.8+ wheel index**, because older wheels fail on sm_120. Use bf16.
- For long runs: AC power, performance mode, sleep off.
- Others' machines and CI run CPU-only work.

### 10.2 LLMs via OpenRouter (D-017)

| Role | Model | Family | Used by |
|---|---|---|---|
| Note generator | Google Gemma 4 31B | Google | B (generation) |
| Span extraction | NVIDIA Nemotron 3 Super (3.5 Lightning for fast dev loops) | NVIDIA | C |
| Stage-2 LLM judge (comparison only) | Thinking Machines Inkling Small | Thinking Machines | C |

- **Pin exact OpenRouter model IDs** (the `:free` variants) in `policylens/llm/models.py` on first use (C5.6), and record them in D-017. Free models get retired, which is why every response is cached.
- **Paid generator (D-023, proposed).** On Oct 28 the free Gemma endpoint answered HTTP 429 to every request, so note generation uses the paid Gemma 4 31B. It is the same model, so the contract is unchanged, at about $1 per full pass. Paid calls need `allow_paid=True` and `max_tokens`, run under a price ceiling, and stop at a per-process spending cap (`docs/specs/llm.md`). The extraction model is still open (D-017).
- **Paid judge (D-041, Nov 2).** The free Inkling endpoint refuses API calls, so the judge uses the paid one: the same model, on one provider (DeepInfra, fp8). It runs only in card F2's comparison (C11.1), never in the pipeline. Measured at about $0.0004 a call, F2's 2,000 calls come to about $1–2, under the same guards.
- **Free tier limits:** 20 requests/min and 50 requests/day. A one-time $10 credit purchase on an account permanently raises the daily cap to 1,000. Verify the current limits in C5.6.
  - **Decision needed now (E5.2):** generating ~520 cases takes ~11 days at 50/day.
  - **Recommendation:** put $10 on the two bulk accounts, B for generation and C for evaluation.
- **Call budget:**
  - generation: ~1 call per case;
  - extraction: **all criteria of a case in one call** × 3 samples, so ~840 calls per full dev run;
  - stage 2 runs on the local verifier, and the LLM judge only in card F2's comparison runs (at most 2,000 calls).
- **Cache:** key = SHA-256 of (model ID, prompt version, criterion set, document hashes, sample index). Store it in `.cache/llm/`. The CI subset's entries are exported to `evals/cache/fast/`.
- **Retries:** exponential backoff. A single provider endpoint per free model means outages happen.
- **Privacy:** free endpoints may log or train on prompts, so send only synthetic or public text (never commercial guideline text).

### 10.3 Environment (C5.1 sets this up)

- Python **3.12**, managed with **uv**.
- **Setup:** `uv sync` (plus `--extra track-c` on the Track C machine), `cp .env.example .env` and add `OPENROUTER_API_KEY`, then `uv run pytest`.
- `HF_HOME=.cache/hf`, set in `policylens/config.py`, never as a system-wide variable.
- **LF line endings**, enforced by `.gitattributes`. The repo path contains spaces, so quote every path in scripts and hooks.
- **Tooling:** ruff (format and lint), pytest (+ hypothesis for span properties), type hints on public functions.
- **Budget:** $0 so far.
  - Optional: a $10 OpenRouter unlock per bulk account.
  - Azure for Students gives $100 of credit per person, expiring Oct 12, 2027. Set a $20 budget alert. Create no Azure resources before Week 11.

---

## 11. Evaluation

### 11.1 Metrics

Gold and silver results are always reported separately, and every proportion carries a Wilson 95% CI. The targets are the ones the originator accepted (Contract Appendix A, §4).

| Metric | Definition | Target |
|---|---|---|
| **False-approval rate** | auto-approved cases whose gold-derived outcome is not `AUTO_APPROVE`-eligible | Wilson upper bound ≤ 5% **on the silver holdout**; gold reported as a point estimate with its CI |
| **Coverage** (headline) | share of cases auto-approved at the dev-chosen threshold | report, with CI |
| Evidence recall | gold evidence spans recovered, per criterion | ≥ 0.85 |
| Span validity (stage 1) | surviving spans matching the source verbatim | 1.00 by construction |
| Support precision (stage 2) | `ENTAILED` verdicts that gold confirms | ≥ 0.95 |
| Near-miss catch rate | planted near-misses that stage 2 rejects | report |
| Refuting-citation precision | `REFUTES` spans shown to reviewers that gold confirms | report |
| Escalation precision | escalations where gold has an unmet, judgment, or conflicting criterion | ≥ 0.70 |
| Decision accuracy | per outcome class, vs. B0 and B1 | report, with CI |
| Red-flag false holds | red-flag cases not auto-approved | report separately |
| Inter-annotator agreement | pairwise Cohen's κ on the 30 shared gold cases, per criterion | report per criterion |
| Cost and latency | per case | report |

- **Why the false-approval target uses the silver holdout:**
  - With no false approvals among *n* auto-approved cases, the Wilson upper bound is 3.84/(*n* + 3.84). So the 40-case gold holdout can never certify a 5% ceiling: its bound stays at 8.8% or more.
  - The silver holdout needs at least 73 auto-approved cases with no false approval, or 110 with one.

- **Gold outcomes are derived** from criterion labels and the tree by `eval/derive.py`, written by C and reviewed by A or B.
- **Baselines:**
  - B0: keyword and rule matcher, no AI.
  - B1: BM25 + LLM extraction, no rerank or verification.
  - Published context: Clackett et al. 2026 (κ 0.76, best LLM 0.86); TrialGPT (Jin et al. 2024, 87.3% criterion-level).
- **Ablations:**
  - naive vs. hybrid vs. hybrid+rerank retrieval;
  - stage 2 on/off;
  - three stage-2 variants (off-the-shelf NLI, fine-tuned DeBERTa, Inkling judge);
  - stratified by difficulty type and by Synthea's simulated age, sex and race (internal consistency only, not real-world disparity).
- **Operating point:** chosen on dev from the risk–coverage curve, recorded in an ADR before holdout read #2.

### 11.2 Gates and cadence

- **CI fast subset** (`evals/suites/fast.yaml`): 20 fixed gold-dev case IDs, run with committed cached LLM outputs. It needs no API keys or GPU.
  - **Fails the build** if span validity < 1.00, if evidence recall or support precision drops more than 0.03 absolute vs. the last `main` result, or on any schema or invariant test failure.
  - A **cache miss fails** with a message to refresh the cache on the Track C machine.
- **Full suite:** runs on the Track C machine every **Monday and Thursday** from Week 8, and before every milestone. Results are committed to `evals/results/YYYY-MM-DD-<run>/` with config, metrics, and git SHA.

### 11.3 Holdout protocol (D-008)

1. **Pre-register** the claims in `evals/preregistration/read-N.md`, merged by PR with all three approving.
2. The evaluation steward (Ishan) runs the read **manually, outside Claude Code.** The guarded loader (`eval/holdout.py`) requires `POLICYLENS_HOLDOUT_READ=read-N` and appends to `evals/holdout_reads.log`.
3. **Read #1** (by Nov 10) covers retrieval and citation metrics only. **Read #2** (by Dec 1) is the full suite and the reported numbers.
4. Any change to the system after read #1 that was influenced by its results is noted in the report.
5. Holdout cases, labels and results are confidential under the NDA (item C2) until the read #2 results are reported. They are never shown in class, and only the evaluation steward opens them.

---

## 12. Phase-by-phase plan (Week 5 → Week 14)

Weeks run Wednesday to Tuesday; each week ends at that Tuesday's class. **Done when** is the acceptance test, and a task isn't done until its PR is merged.

| Wk | Dates | Phase | Course milestone (Tue) | Exit criteria |
|---|---|---|---|---|
| 5 | Oct 7–13 | 0 · Setup | Proposal due Oct 13 | Decisions made; setup tasks carried to Oct 16 |
| 6 | Oct 14–20 | 1 · Pipelines | Interaction Walkthrough Oct 20 | Tooling, schemas, policy text, first 20 cases, retrieval |
| 7 | Oct 21–27 | 2 · Baseline | Architecture Seminar + Midpoint Design Review Oct 27 | ⚠️ **GATE: baseline numbers in `evals/results/`** |
| 8 | Oct 28–Nov 3 | 3 · Verification | Pipeline skeleton due Nov 3 | Hybrid retrieval, stage 1 + stage 2 v0 on dev |
| 9 | Nov 4–10 | 4 · Metrics | Ethics and impact milestone Nov 10; Modeling and Code Walkthrough Nov 11 | CI gate live; holdouts frozen; **read 1** |
| 10 | Nov 11–17 | 5 · Decisions | — | Aggregation, confidence, operating point, verifier v1 |
| 11 | Nov 18–24 | 6 · Serving | **MVP complete** Nov 24 | A stranger can open the URL and review a case |
| 12 | Nov 25–Dec 1 | 7 · Final numbers | Thanksgiving week (light) | **Read 2**: the reported numbers |
| 13 | Dec 2–8 | 8 · Showcase | Final Showcase Dec 8 | Demo, slides, video |
| 14 | Dec 9–15 | 9 · Report | Final report + impact assessment Dec 15 | Repo public; report submitted |

Check the course handout for what each milestone requires. Prep leads are named in each week below.

**Catch-up (team decision, Oct 28).**
- **Full scope kept.** The Oct 27 gate was missed, and the team, originator included, kept full scope: no scope cut, so C7.3 is a written status.
- **New deadline.** Everything in Weeks 5–8 is now due Tue Nov 3 (Pipeline skeleton). The phase targets are Phase 0 by Thu Oct 29, 1 by Fri Oct 30, 2 by Sun Nov 1 and 3 by Mon Nov 2; Nov 3 is buffer.
- **Branches.** Each person works on one branch through Phases 0–3 (D-024, proposed).

Effort budget: 3 people × 15 hours/week × 8 build weeks (Weeks 5–12) ≈ 360 hours. Weeks 13–14 are the showcase and the report.

### Week 5 · Oct 7–13 · Phase 0: Setup

**Done:**
- repo created and pushed (private) with README, CLAUDE.md, PLAN.md and ADRs;
- policy (D-014), owners, LLMs (D-017) and deploy target (D-018) decided;
- proposal finalized.

The tasks below slipped. They are **due Fri Oct 16** and are the first priority of Week 6.

**Track C (Ishan)**
- **C5.1 Scaffold and environment.**
  - `pyproject.toml` (Python 3.12, uv, ruff, pytest, hypothesis, pydantic v2; `track-c` extra with torch from the cu128+ index);
  - `uv.lock`, `.python-version`, `.env.example`;
  - `policylens/config.py` (`HF_HOME=.cache/hf`).
  - *Done when* `uv sync && uv run pytest` passes on all three machines.
- **C5.2 Claude Code hooks (§15)**, holdout guard first, with tests that replay recorded tool payloads (backslash, uppercase, relative paths, `cat`/`cp`/`python -c`, globs). *Done when* a Read or a Bash `cat` of a guarded path is blocked in a live session.
- **C5.3 CI skeleton:** GitHub Actions (ruff + pytest on every PR), PR template, branch protection on `main` (PR + 1 cross-track approval + green CI). *Done when* a test PR shows green checks.
- **C5.4 All schemas in §7** with validators and tests:
  - the D-001 guard test;
  - JSON Schema export plus snapshot test;
  - a hypothesis property test for `SourceSpan`.
  - *Done when* reviewed by A (pas, criteria) and B (manifest, labels).
- **C5.5 Local model smoke test:** load the 4 models, run 8 hand pairs (including a near-miss and a negation), record VRAM, pairs/sec and latency to `evals/results/env/`. *Done when* the results file is committed.
- **C5.6 LLM client:**
  - `policylens/llm/` with an OpenRouter client, disk cache, retries and pinned model IDs;
  - smoke-test all three models and verify the real rate limits;
  - update D-017 with the IDs.
  - *Done when* B can call `generate()` through the cache. **B is blocked on this.**
- **C5.7 Eval skeleton:** `eval/wilson.py` with tests against hand-computed values, and metric function stubs with signatures.

**Track A (Teja)**
- **A5.1 Pin the policy:** fetch LCD L34220 v40 (HTML, plus PDF export if available), compute its SHA-256, and commit `data/policies/manifest.json`. *Done when* the hash is reproducible from the URL.
- **A5.2 Lock the criteria:**
  - draft 8–10 leaves from the actual LCD text, each with type, verbatim text, claim and AND/OR structure;
  - run the **coverage check** (§9.1).
  - *Done when* B and C agree on the list. It is written to `docs/criterion-taxonomy.md` with L34220 examples, and saved as `data/criteria/draft.md`.
- **A5.3 Ingestion spec:** `docs/specs/ingest.md` covering how offsets survive parsing (Docling first).

**Track B (Devadarshini)**
- **B5.1 Synthea module design:** `docs/specs/synthea-lbp-module.md` covering states, codes, rates (red-flag share, conservative-care durations), the MRI order, and the Medicare-age skew.
- **B5.2 Difficulty taxonomy:** `docs/difficulty-taxonomy.md` with injection types, target rates per type, and the near-miss template list with IDs. Manifest fields are agreed with C (schema in C5.4).
- **B5.3 Labeling guide v0:** hand-label 10 paper cases against the A5.2 criteria, then write `docs/labeling-guide.md`.
- **B5.4 Clinical reviewer outreach:** *superseded by D-020.* The answer to the instructor is no (sent Oct 16). From Oct 27, ask for a smaller review instead: about 20 minutes in November on the written rubric. Log the status in §19.

**Everyone**
- **E5.1** Accept the repo invite, install uv and Python 3.12, create an OpenRouter account and key in `.env`, and confirm `uv run pytest` passes (once C5.1 lands).
- **E5.2** Decide on the $10 OpenRouter unlock for B's and C's accounts (§10.2), and record it in §19.

### Week 6 · Oct 14–20 · Phase 1: Pipelines

*Interaction Walkthrough (Oct 20); prep lead: A.*

**Track A (Teja)**
- **A6.1 LCD → text with offsets:** `ingest/parse.py` plus `text/` helpers. *Done when* a property test shows every extracted span satisfies `text[start:end] == quote`, and the parsed policy is saved as a `Document`.
- **A6.2 Criteria tree v0:** `criteria/extract.py` has an LLM draft the tree from the parsed text. Every `policy_source` is checked with stage 1 (C6.3). *Done when* `data/criteria/criteria_tree.v0.json` validates against `CriteriaTree`.
- **A6.3 Interaction Walkthrough prep:** a review-flow sketch showing what the nurse sees per criterion (clause, highlighted span, two verdicts, override).

**Track B (Devadarshini)**
- **B6.1 Synthea module and cohort:** implement the module and generate ≥600 patients (seeded). Commit the module JSON and run script, not the output.
- **B6.2 FHIR canonical renderer:** `fhir/render.py`, deterministic and versioned (D-015). *Done when* the same input gives a byte-identical rendering, with tests.
- **B6.3 Note generator v1:** `data/notes/`, using Gemma 4 31B through `policylens.llm`. It applies the taxonomy injections and writes manifests whose planted spans pass stage 1. *Done when* 20 cases are generated with valid manifests.
- **B6.4 Case assembly and splits:** `data/cases.py` and `data/splits.py` (seeded, patient-level, assigned at generation), writing to `data/cases/dev/` and `data/cases/holdout/`. *Done when* the first 20 dev cases are committed.
- **B6.5 Labeling tooling:** `labels/sheets.py` (export sheets; import → `GoldLabel` validated with stage 1).

**Track C (Ishan)**
- **C6.1 Retrieval:** `retrieval/chunk.py`, `bm25.py`, `dense.py` (BGE-M3, embedding cache keyed by document hash), per-case only.
- **C6.2 B0 baseline:** a keyword and rule matcher over the draft criteria.
- **C6.3 Stage 1 verifier:** `verify/span.py` (exact match at offsets plus the same-case check, returning `RejectedCandidate` reasons). Delivered early because A6.2 and B6.5 use it. *Done when* the hypothesis tests pass.

**Everyone**
- **E6.1** First failure-taxonomy entries from manual inspection of the first 20 cases.
- **E6.2** Weekly sync: is the Week 7 gate still reachable?
- **E6.3 NDA and Development Contract** (`docs/contract/`).
  - Originator meeting held Oct 16.
  - Teja emailed the instructor on Oct 16: the D-022 reading and the clinical reviewer answer.
  - All three sign; one PDF goes to Canvas by Oct 19.
- **E6.4 Interaction Walkthrough** (Oct 20): storyboards A and B for the three AI features in the specification's Section 2, with Rosa the UM nurse as the thread, plus the deck (`docs/storyboards/`).

### Week 7 · Oct 21–27 · Phase 2: Baseline ⚠️ GATE

*Architecture Seminar and Midpoint Design Review (Oct 27); prep lead: C, with all three presenting their tracks.*

**Track A (Teja)**
- **A7.1 Verify and freeze tree v1:**
  - human sign-off on every node and claim, as a `NodeSignoff` per node;
  - coverage check re-confirmed;
  - **freeze `criteria_tree.v1.json`** (hash recorded);
  - the **labeling rubric** for every criterion, written by all three (D-020).
  - *Done when* B and C have reviewed it. Any later change is a new version with an ADR.

**Track B (Devadarshini)**
- **B7.1 Generate all pools:** ~120 gold-pool, ~400 silver, assigned dev/holdout at generation. Write `silver_dev.jsonl` from the manifests. If the Synthea module isn't producing usable cohorts, switch to the hand-authored FHIR fallback (§3) and tell the originator in writing.
- **B7.2 Agreement:** coordinate triple labeling of 30 gold-dev cases, compute pairwise κ per criterion (`labels/agreement.py`), and rewrite the guide for criteria below 0.70, until the row freeze. After it, a criterion below 0.70 on round 2b's fresh cases is reported as a limitation (D-042).
- **B7.3 Gold to 60:** the 30 triple-labeled cases plus 30 split three ways, in `data/gold/dev.jsonl`.

**Track C (Ishan)**
- **C7.1 B1 naive pipeline:** BM25 + Nemotron extraction (all criteria per call) + direct decision, schema-valid `Decision` output.
- **C7.2 Eval harness v0:**
  - evidence recall, span validity and decision accuracy, with Wilson CIs, on gold dev and silver dev;
  - B0 and B1 results committed to `evals/results/`.
- **C7.3 GATE check (Oct 27):** baseline numbers exist. *The gate was missed, and on Oct 28 the team kept full scope instead of cutting. C7.3 is now a written status: which numbers exist, on which data, with CIs (`docs/status/C7.3-baseline-gate.md`).*

**Everyone**
- **E7.1** Each person labels the 30 shared cases, independently.
- **E7.2** Midpoint review: each owner presents their own track.

### Week 8 · Oct 28–Nov 3 · Phase 3: Retrieval and verification

*Pipeline skeleton due (Nov 3); prep lead: C.*

**Track A (Teja)**
- **A8.1 Criterion-type routing:** `criteria/routing.py` (`JUDGMENT`/`UNRESOLVABLE` → `NEEDS_JUDGMENT`, plus missing-item descriptions per criterion) for C's aggregator.
- **A8.2 Review report wireframe:** a static HTML mock rendered from a real `Decision` JSON from C7.2.

**Track B (Devadarshini)**
- **B8.1 Gold to 90;** the silver audit begins (`labels/audit.py`, a random 20% sample, two checkers per case).
- **B8.2 Near-miss template catalog** finalized with IDs; template disjointness between silver dev and silver holdout verified by a test.

**Track C (Ishan)**
- **C8.1 Hybrid retrieval:** reciprocal rank fusion plus the bge-reranker-v2-m3 rerank.
- **C8.2 Span extraction v1:** `extract/spans.py`, 3 samples per case, `EvidenceCandidate` only.
- **C8.3 Stage 2 v0:** `verify/support.py` with the DeBERTa-v3-large NLI and the Inkling Small judge (sampled).
- **C8.4 Retrieval ablation:** naive vs. hybrid vs. hybrid+rerank on dev, results committed. Full runs start (Mon/Thu).

### Week 9 · Nov 4–10 · Phase 4: Metrics, CI gate, holdout read #1

*Ethics and impact milestone (Nov 10); prep lead: B.*

**Track A (Teja)**
- **A9.1 PAS mapping:** `api/pas.py`, `Decision` → PAS-shaped response. The review actions are certified (A1) and pended (A4) only. A test proves "not certified" (A3) can never be emitted.

**Track B (Devadarshini)**
- **B9.1 Gold to 120** (≈80 dev / 40 holdout); the 25 hardest adjudicated by the team against the rubric (D-020).
- **B9.2 Silver audit done:** error rate with CI. If above 5%, fix the generator and regenerate **before** B9.3.
  - **The holdouts were frozen ahead of B9.2** (Nov 7, the team; Track A as originator), so read 1 could run by Nov 10 with the re-audit still open. If the re-audit finds a silver rule error:
    - the fix is made and tested on dev cases only;
    - the holdout silver is regenerated by the fixed rules, by a person running the command, with nobody opening the holdout;
    - it is a recorded re-freeze: a decision record naming the rule and the old and new hashes, merged before read 2's pre-registration. `hash-holdout` refuses any change to a frozen file, so the re-freeze needs its own recorded step, built then.
- **B9.3 Freeze the holdouts:** hash `holdout.jsonl`, `silver_holdout.jsonl` and `data/cases/holdout/`, and commit a freeze record.

**Track C (Ishan)**
- **C9.1 Full metric suite:** every §11.1 metric, unit-tested against hand-computed fixtures in `tests/fixtures/` and **reviewed by A or B**.
- **C9.2 CI eval gate live** (§11.2).
- **C9.3 Validate stage 2 against gold support labels:** if disagreement exceeds 10%, stage 2 becomes advisory (it can force escalation, never approve). This is measured on gold dev **before** holdout read #1 and recorded in an ADR, as the originator asked.
- **C9.4 Holdout read #1** (retrieval and citation only), pre-registered and run per §11.3.

**Everyone**
- **E9.1** Ethics and impact milestone deliverable.
- **E9.2** Failure taxonomy has at least 8 entries.
- **E9.3 Modeling and Code Walkthrough** (Nov 11, with the instructor; all three attend).
  - From a fresh clone, the README's one command (`scripts/reproduce.py`) rebuilds the logged baselines on the smoke subset. It runs with no GPU and no key, and checks the environment, the data version and the split while it runs.
  - Each member leads one part of the path from raw data to the logged number, and answers questions on code they didn't write.
  - Readiness is tracked in `docs/walkthrough-readiness.md`.
  - *Done when* the agreed fixes are committed with a `WALKTHROUGH.md` (each fix with its commit) and tagged `walkthrough-v1`, within 24 hours of the meeting.

### Week 10 · Nov 11–17 · Phase 5: Decisions and verifier training

**Track A (Teja)**
- **A10.1 FastAPI service:** `api/app.py` serves precomputed decisions in PAS shape, and can run the pipeline locally on the Track C machine.

**Track B (Devadarshini)**
- **B10.1 Adversarial fragmented-care subset:** ~40 dev cases with documentation removed.
- **B10.2 Silver–gold gap** measured on cases that have both labels.

**Track C (Ishan)**
- **C10.1 Aggregation:** `decide/aggregate.py` implements the §5 rules plus missing-item lists, including red-flag routing (D-021). The rules are recorded in an ADR.
- **C10.2 Confidence and threshold:** structural confidence, the risk–coverage curve, and an operating point chosen on dev (ADR).
- **C10.3 Verifier fine-tune v1:** DeBERTa-v3-base on silver-dev pairs (template-disjoint), using the §10 grid and 3 seeds. Validated on gold dev.

### Week 11 · Nov 18–24 · Phase 6: Serving and MVP ✅

**Track A (Teja)**
- **A11.1 Static HTML review report:**
  - the criteria tree, with evidence highlighted in its source document;
  - each criterion's verbatim policy clause and type beside its evidence (acceptance criterion 3);
  - the two verdicts shown separately, plus a per-criterion override control with its reason (logged; acceptance criterion 7).
- **A11.2 Deploy:** Dockerfile, `compose.yaml`, and **Azure Container Apps** (`infra/azure/`) serving precomputed results. *Done when* a stranger can open the URL and review a case.

**Track B (Devadarshini)**
- **B11.1 Stratified tables** (dev) by difficulty type and synthetic subgroup.

**Track C (Ishan)**
- **C11.1 Comparisons:** the three-way verifier comparison, the stage-2 ablation, and cost and latency instrumentation.

**Everyone**
- **E11.1 MVP complete:** end to end on dev, viewable at the URL.

### Week 12 · Nov 25–Dec 1 · Phase 7: Final numbers (Thanksgiving week)

**Track A (Teja)**
- **A12.1** Robustness probes (reformatted notes, typos, reordered sections), and README reproduction steps tested on a clean machine.

**Track B (Devadarshini)**
- **B12.1** `docs/datasheet.md` and the data sections of the model card.

**Track C (Ishan)**
- **C12.1** Final ablation table, operating point locked (ADR), claims pre-registered, then **holdout read #2**. These are the reported numbers.

### Week 13 · Dec 2–8 · Phase 8: Showcase

*Final Showcase (Dec 8).*

- **A13.1** Demo script and a live URL check (open it a minute early: the container may be cold).
- **B13.1** Data and ethics slides.
- **C13.1** Results slides (the headline sentence, §20).
- **E13.1** Rehearsal and demo video. This week is also buffer for anything that slipped.
- **E13.2 Acceptance** (Contract Clause 7):
  - demonstrate the ten acceptance criteria in the specification's §7, on dev cases and citations the originator picks on the day;
  - anything not met is stated in writing beforehand;
  - the originator confirms acceptance in writing within three days.

### Week 14 · Dec 9–15 · Phase 9: Final report

*Final report and impact assessment due (Dec 15).*

- **A14.1** Choose a license, scrub-check the repo, and make it **public**.
- **B14.1** Failure taxonomy finalized.
- **C14.1** Impact assessment sections, model card finalized, results archived.
- **E14.1** Final report written in LaTeX on Overleaf, with each owner writing their track's sections.
- **E14.2 End of project under the NDA** (§5 there):
  - team members delete their copies of the originator's brief (C1) after Dec 15;
  - dev and holdout data (C2, C3) are released with the public repo, after the policy steward's scrub check;
  - each member revokes their own API keys, and whoever hosts the deployment deletes the Azure resources (C4), by Dec 22;
  - the policy steward deletes the local licensed material (C5) by Dec 22;
  - everyone confirms their deletions in the team chat by Dec 22.

---

## 13. Person by person

### Sri Sai Teja Mettu Srinivas · Track A: Policy, criteria & serving
- **Owns:** `policylens/ingest/`, `text/`, `criteria/`, `api/`, `web/`, `infra/`, `data/policies/`, `data/criteria/`, `docs/criterion-taxonomy.md`, and the `criteria-extraction` skill.
- **Steward:** the policy (version pin, license compliance, tree correctness, re-verification on any revision). The only member who keeps licensed third-party material (NDA C5), on their own machine.
- **Course role:** originator on the NDA and Development Contract (signs as originator only); confirms meeting notes and amendments in writing within two working days, and gives written feedback within three days of each milestone.
- **Hands to others:** `criteria_tree` (draft Oct 20, frozen Oct 27), routing rules (Nov 3), the PAS mapping (Nov 10), the review report, and the deploy URL (Nov 24).
- **Reviews:** Track B PRs by default.
- **Milestone lead:** Interaction Walkthrough (Oct 20); demo at the Final Showcase.
- **Tasks:** A5.1–A5.3 · A6.1–A6.3 · A7.1 · A8.1–A8.2 · A9.1 · A10.1 · A11.1–A11.2 · A12.1 · A13.1 · A14.1.

### Devadarshini Pazhanivel Thenmozhi · Track B: Data & ground truth
- **Owns:** `policylens/fhir/`, `data/` (the Python package), `labels/`, the `data/cases`, `data/manifests` and `data/gold` files, `docs/difficulty-taxonomy.md`, `docs/labeling-guide.md`, `docs/datasheet.md`, and the `synthetic-notes` skill.
- **Steward:** the data (generation parameters, injection taxonomy, gold composition, holdout membership and freeze).
- **Hands to others:** the first cases (Oct 20), all pools and 60 gold (Oct 27), 120 gold plus the frozen holdouts (Nov 10), and the adversarial subset (Nov 17).
- **Reviews:** Track C PRs by default, including metric PRs.
- **Standing duties:** coordinating labeling sessions and the rubric (D-020); from Oct 27, the smaller clinical-review ask (20 minutes in November).
- **Milestone lead:** Ethics and impact milestone (Nov 10).
- **Tasks:** B5.1–B5.4 · B6.1–B6.5 · B7.1–B7.3 · B8.1–B8.2 · B9.1–B9.3 · B10.1–B10.2 · B11.1 · B12.1 · B13.1 · B14.1.

### Ishan Biswas · Track C: Models, verification & evaluation
- **Owns:** repo tooling (`pyproject`, CI, `.claude/`), `policylens/schemas/`, `config.py`, `llm/`, `retrieval/`, `extract/`, `verify/`, `decide/`, `train/`, `baselines/`, `eval/`, `evals/`, `docs/model-card.md`, and the `evidence-citation` and `eval-protocol` skills.
- **Steward:** evaluation (metric definitions, holdout access, what is reportable). Runs both holdout reads by hand, and is the only member who opens the holdout (NDA C2).
- **Hands to others:** the LLM client (Oct 16), the stage-1 verifier (Oct 20), and decisions JSON for the report (from Oct 27).
- **Reviews:** Track A PRs by default.
- **Standing duties:** full eval runs every Mon and Thu from Week 8; keeping the CI cache fresh.
- **Milestone lead:** Architecture Seminar and Midpoint Review (Oct 27); Pipeline skeleton (Nov 3).
- **Tasks:** C5.1–C5.7 · C6.1–C6.3 · C7.1–C7.3 · C8.1–C8.4 · C9.1–C9.4 · C10.1–C10.3 · C11.1 · C12.1 · C13.1 · C14.1.

### Everyone
- Label gold cases.
- Add failure-taxonomy entries weekly.
- Review PRs within 24 hours.
- Attend the weekly 15–20 minute sync (Wednesdays): what shipped, what's blocked, is the next gate reachable?
- Present your own track at the midpoint review and the showcase.

---

## 14. Git and branch workflow

> **Since Oct 28 (D-024, proposed until Tracks A and B confirm):** the team works on one branch per person through Phases 0–3 (`track-a`, `track-b`, `track-c`) and merges with merge commits. `main` can't be protected, because GitHub Free doesn't protect private repos. CI runs on every push. Where D-024 and this section differ, D-024 describes what the team actually does.

- **`main` is protected:**
  - changes go through PRs only;
  - each PR needs a green CI and 1 approval from another track;
  - squash merge.
  - Schema, PLAN.md and CLAUDE.md changes need every affected owner's approval.
- **Branches:** one task per branch, named `<track>/<TaskID>-<slug>`:
  - `a/A6.1-lcd-offsets`, `b/B6.3-note-generator`, `c/C5.4-schemas`;
  - `schema/<slug>` for contract changes;
  - `docs/<slug>` for docs-only changes.
- **Issues:** one GitHub issue per task ID, labeled `track-a`/`track-b`/`track-c` and `week-N`. The PR says `Closes #N`. Track status there, not by editing PLAN.md.
- **PR description:**
  - task ID and what changed;
  - **metric impact** (or "no eval change");
  - how it was tested;
  - any contract touched.
- **Keep PRs small** (under ~400 changed lines where possible), and rebase on `main` daily.
- **Commit messages:** imperative mood ("Add stage-1 span verifier"); reference the task ID.
- **Working with Claude Code on your branch:**
  1. Start with: *"Read CLAUDE.md, PLAN.md §7, and task `<ID>` in §12. Propose a plan and wait for my OK."*
  2. Claude works only inside your task's paths. If it needs another track's file or a contract change, it stops and flags it.
  3. Claude never edits PLAN.md unless asked, and never touches guarded holdout paths.

---

## 15. Claude Code setup

### Hooks (`.claude/settings.json`, task C5.2)

Hooks are Python scripts in `.claude/hooks/`, so they work on every OS. Commands use quoted `"$CLAUDE_PROJECT_DIR"` paths.

| Hook | Purpose |
|---|---|
| `PreToolUse` **guard_holdout** (Read, Write, Edit, MultiEdit, NotebookEdit, Grep, Glob, Bash) | Blocks any reference to `data/gold/holdout.jsonl`, `data/gold/silver_holdout.jsonl` or `data/cases/holdout/`, including in Bash strings and globs. It normalizes case, slashes and relative paths. **The most important hook in the repo.** Backed by `permissions.deny`. |
| `PreToolUse` **guard_secrets** | Blocks API-key patterns (`sk-`, `sk-ant-`, `AKIA`, `hf_`, `ghp_`, `api_key=`) from being written or committed |
| `PostToolUse` **ruff_post** | Runs `ruff format` + `ruff check --fix` on edited `.py` files |
| `Stop` **stop_tests** | Runs `uv run pytest -q -m "not slow"`. Respects `stop_hook_active` and skips when no `.py` changed. |

A Python script can still glob its way into the holdout, so `eval/holdout.py` is the second wall (§11.3).

### Skills (`.claude/skills/`)

Each owner writes theirs when their first related task starts.
- `criteria-extraction` (A): the four-type taxonomy, tree schema, verification rules, L34220 worked examples.
- `synthetic-notes` (B): generation from FHIR, the injection taxonomy, manifest format, example notes.
- `evidence-citation` (C): the verbatim contract, offset rules, both verifier stages, known near-miss patterns.
- `eval-protocol` (C): metric definitions, CIs, adding a suite, the CI gate, gold vs. silver, the holdout rule.

### Subagents (`.claude/agents/`)

- `clinical-reviewer`: checks a criterion interpretation for clinical plausibility and for absent-documentation routing.
- `citation-auditor`: independently re-checks quoted spans and support verdicts.
- `eval-skeptic`: reviews eval code for leakage, holdout contamination, model-family overlap, missing CIs, and too-good metrics.
- `scope-guard`: checks a diff against §3 and flags anything out of scope.

---

## 16. Risks and mitigations

| Risk | Signal | Response |
|---|---|---|
| **Auto-approval impossible by construction**: a `JUDGMENT` leaf on every approval path | A5.2 coverage check fails | Find a path of `OBJECTIVE`/`TEMPORAL` leaves (e.g. red flags); if none exists, that is a reported finding and the headline becomes escalation quality |
| Policy prose won't decompose (undefined "reasonable trial") | >30% of leaves `UNRESOLVABLE` | A finding, not a failure; route to escalate and document it |
| **Free-tier rate caps** stall generation or eval | ~50 req/day per account | Batch all criteria per call; $10 unlock (E5.2); spread work across accounts; cache everything |
| A free model is retired or changes | OpenRouter "going away" tag; output drift | IDs pinned; cache keeps results reproducible; switch that role to a paid model (D-017) |
| Synthetic notes too clean | Evidence recall >0.95 on first try | The data is wrong, not the system; harden the injections |
| **Verifier learns the generator's phrasing** | Silver ≫ gold support precision | Template-disjoint splits; gold is the real number; report both |
| Silver labels wrong | Audit error >5% | Fix the generator **before** the Week 9 freeze |
| Annotator disagreement | κ < 0.70 | The criterion is underspecified; rewrite the guide, then relabel. After the row freeze: report it as a limitation, since a rubric change would change silver (D-042) |
| No clinical reviewer | Confirmed: none (answer sent to the instructor, Oct 16) | Labeling rubric per criterion with cited authority (D-020); κ per criterion reported; the model card says no clinician reviewed labels; keep asking for a 20-minute review in November |
| The instructor reads "never determinations" as ruling out auto-approval | Reply to Teja's Oct 16 email (D-022) | Amend the contract (Clause 6): escalation quality and citation metrics become the headline instead of coverage |
| Custom Synthea module not usable | No usable cohort by Oct 27 | Hand-authored FHIR bundles for a smaller cohort (§3) |
| Real-but-non-supporting citations | Near-misses pass stage 1 | This is what stage 2 is for; track the near-miss catch rate |
| Stage 2 unreliable | >10% disagreement with gold support | Advisory mode: it can force escalation, never approve |
| **Offset drift** (CRLF, normalization, PDF ligatures) | Span validity < 1.00 | LF via `.gitattributes`, `newline=""`, offset maps, property tests (D-016) |
| Holdout contamination by tools | Guard hook fires; unexpected log entries | Hooks + guarded loader + read log; reads by hand only |
| Small-sample metrics mislead | CIs wider than the differences | Wilson CIs; silver holdout for volume; don't overclaim |
| Policy revision mid-project | New LCD version on the CMS site | Pinned v40 by hash; a revision is a monitored event, not a silent change |
| Track C laptop failure late in the term | — | Everything reproducible from scripts + seeds + `uv.lock`; results committed to git; fine-tuning is hours, not days |
| The UI eats the project | — | Static report only; console is stretch; hard cap Week 11 |

---

## 17. Working agreements

- **`docs/decisions/` is an ADR log.** Every non-obvious choice gets a short record: context, decision, alternatives, consequences.
- **`docs/failure-taxonomy.md` is updated weekly**, not at the end.
- **Contact schedule** (Contract Clause 4):
  - a 15–20 minute sync every Wednesday;
  - questions in the team WhatsApp group, answered within one working day;
  - task status on GitHub issues;
  - a short written status note before each milestone.
- **Scope changes go through the contract** (Clause 6):
  - Ask in writing, by email or a GitHub issue labeled `change-request`, saying what changes, why, and its effect on deliverables, dates and acceptance criteria.
  - Discuss it at the next sync.
  - It takes effect only as a numbered amendment signed by all three and recorded as an ADR.
  - Changing a scoping condition also needs the instructor's written approval.
- **The NDA decides what is shown publicly** (class sessions, the showcase, the report, the public repo). Never show:
  - holdout cases, labels or results before read #2 is reported;
  - any credential;
  - any commercial guideline text;
  - a clinical reviewer's identity without their consent.
- **Every PR states its metric impact**, even if that's "no eval change."
- **Every PR is reviewed by another track; nobody merges their own metric.**
- **Specs before code** for every new module (`docs/specs/<module>.md`, half a page is fine).
- **No personal information** in the repo, commits, or shared docs.
- **Share near-miss patterns** with the ClaimCheck project team, as the instructor suggested. Exchange patterns only; never data or labels.

---

## 18. Glossary

| Term | Meaning |
|---|---|
| Prior authorization (PA) | Insurer approval required before a service is delivered and paid for |
| Utilization management (UM) | The department that runs PA review; UM nurses can approve but not deny |
| Adverse determination | A denial; regulations require a physician to sign it |
| LCD / NCD | Local / National Coverage Determination: Medicare's coverage criteria (L34220 is an LCD) |
| MAC | Medicare Administrative Contractor (Noridian writes L34220 for jurisdictions JE/JF) |
| Medicare Advantage (MA) | Private Medicare plans; they must follow applicable NCDs and LCDs (42 CFR §422.101(b)) |
| FHIR R4 | HL7 standard for health data; our patient bundle format |
| Da Vinci PAS | FHIR implementation guide for prior auth; our response shape (review actions A1 certified, A4 pended) |
| CMS-0057-F | The 2024 rule setting PA decision windows and the 2027 API mandate |
| Synthea | Open-source synthetic patient generator |
| Conservative management | Non-surgical treatment (PT, medication, home exercise); L34220 requires ≥4 weeks but never defines it |
| Red flag | A finding that bypasses the conservative-care requirement (suspected tumor, infection, cauda equina signs, progressive deficit, …) |
| Criteria tree | Our structured, typed, human-verified representation of the policy |
| Labeling rubric | Per criterion: what counts as met or not documented, worked examples, and the authority it rests on (D-020) |
| Originator | For the course NDA and contract, the person who submitted the project brief: Teja |
| Claim | One declarative sentence per leaf that stage 2 tests evidence against |
| Evidence span | A verbatim chart quote with offsets that supports or refutes a criterion |
| Stage 1 / Stage 2 | Span verification (exists verbatim) / support verification (actually supports) |
| Near-miss | A span that mentions the right concept but doesn't satisfy the criterion |
| Gold / silver labels | Hand labels / labels derived from the generator's injection manifest |
| Injection manifest | Per-case record of what the generator planted, where, and how |
| NLI | Natural language inference: entailment / neutral / contradiction classification |
| RRF | Reciprocal rank fusion: merging BM25 and dense rankings |
| Coverage | Share of cases auto-approved at the chosen threshold |
| Wilson interval | Confidence interval for a proportion that behaves well at small n |

---

## 19. Status log and open items

| Date | Event |
|---|---|
| Oct 7 | Week 5 begins; plan drafted |
| Oct 8 | Proposal v2 drafted; commercial guideline license problem found |
| Oct 12 | Team meeting: LCD L34220, owners, OpenRouter models, Azure decided. Repo pushed (private). Proposal final. |
| Oct 13 | Proposal due. Instructor, after class: Teja is the originator; a definite clinical-reviewer answer is due Oct 19 |
| Oct 14 | Draft NDA and Development Contract shared with the team |
| Oct 15 | Repo moved to `OneTrickBreach/Policy-Lens-Project` |
| Oct 16 | Originator meeting. Decided: D-019, D-020, D-021 and the D-022 reading; a Wednesday sync; the Synthea data fallback; no clinical reviewer. Teja emailed the instructor the D-022 reading and the clinical-reviewer answer |
| Oct 19 | NDA and Development Contract signed by all three and submitted on Canvas |
| Oct 20 | Interaction Walkthrough presented. Instructor feedback: larger diagrams, fewer words, and storyboard 1 B should show the same activity as 1 A |
| Oct 21 | Walkthrough materials submitted, with storyboard 1 B redrawn to mirror 1 A. The contract, storyboard and plan branches merged to `main` |
| Oct 28 | Coding started. The team kept full scope after the missed Oct 27 gate, moved everything in Weeks 5–8 to Nov 3, and took one branch per person (D-024, proposed). Free Gemma unusable, so note generation moves to paid Gemma (D-023, proposed). Track C Phases 0 and 1 merged to `main` |
| Oct 29 | Track C Phase 2 (B1, eval harness, gold derivation) built and run on test fixtures; no real dev data on `main` yet, so no baseline numbers (C7.3 status) |

**Open items**
- [x] **E5.2:** $10 OpenRouter unlock. Done by Oct 28: one shared account, $10 credit, and the key's limit is $10.
- [ ] **D-023 and D-024:** Tracks A and B to confirm (paid Gemma; one branch per person).
- [x] **Clinical reviewer** (B5.4): the answer is no (D-020). Next: ask for a 20-minute review in November, from Oct 27 (Devadarshini).
- [x] **D-019** (committing generated case text): accepted Oct 16.
- [ ] **D-022:** the instructor's reading of "never determinations" (Teja emailed Oct 16; awaiting his reply).
- [x] **NDA and Development Contract** signed by all three and submitted on Canvas (Oct 19).
- [x] **Interaction Walkthrough** storyboards and deck presented (Oct 20) and submitted (Oct 21).
- [x] **Invites:** Teja and Devadarshini are repo collaborators.
- [ ] **License** for the public release (A14.1).
- [ ] **Publish the gold set** on Hugging Face Datasets after read #2? Recommended; decide by Week 12.

---

## 20. Definition of done

Not a demo. A sentence with real numbers and intervals in it, measured on the holdout:

> *X% (95% CI: a–b) of lumbar MRI prior authorization cases can be auto-approved at a Y% false-approval rate (95% CI upper bound: c), with criterion-level evidence recall of Z% and support precision of W%. Two-stage citation verification caught V% of real-but-non-supporting citations that string matching alone would have passed. Every decision is traceable to a specific policy clause and chart sentence.*

The false-approval bound is certified on the silver holdout; gold is reported with its interval (§11.1).

Plus:
- every acceptance criterion in the contract's specification (Appendix A, §7) demonstrated at the showcase, or reported in writing beforehand as not met;
- a public repo;
- a reproducible eval anyone can run (CPU path on cached outputs);
- a stage-2 ablation;
- a datasheet and model card;
- a written failure taxonomy.
