# PolicyLens

**Reading payer policy against the patient chart, and showing its work.**

CS6170 AI Capstone · Northeastern University · Fall 2026
**Team of 3** (Devadarshini, Ishan, Teja) · **8 weeks** · Week 1 begins 7 Oct 2026

> This file is the single source of truth for scope, schemas, and milestones. It is written to be read by the team *and* loaded as Claude Code context. If something here is wrong, fix this file first, then the code.

---

## 1. What we are building

A system that takes a prior authorization request (a patient record plus a requested procedure) and returns a decision a human can audit line by line.

Five stages:

1. **Policy ingestion.** Parse a payer medical policy PDF into a structured, machine-checkable criteria tree. Done once per policy version, not per case.
2. **Evidence retrieval.** For each criterion, search the patient record and return the exact spans that support or refute it.
3. **Two-stage citation verification.** Stage 1 proves each quoted span exists verbatim in the source. Stage 2 checks that the span actually *supports* the claim made about the criterion. A real quote that doesn't support the criterion is still a bad citation.
4. **Decision with abstention.** Emit one of three outcomes: `AUTO_APPROVE`, `ESCALATE`, or `INSUFFICIENT_DOCUMENTATION`.
5. **Traceability.** Every conclusion carries a verbatim, support-checked citation to both the policy clause and the chart sentence.

**The system never issues a denial.** This is a hard architectural constraint, not a configuration flag. See §8, D-001.

---

## 2. The problem

A utilization management nurse receives an authorization request, opens a 40-page payer medical policy, then digs through the patient's chart for the specific facts that satisfy each criterion. Published estimates put this at 30–50 minutes per case `[VERIFY: source]`. Two nurses reviewing the same case often reach different conclusions, and the reasoning is rarely recorded anywhere a provider or patient can see.

Why now:

- **CMS-0057-F.** Impacted payers must decide standard requests in 7 days and urgent ones in 72 hours, with a specific reason on every denial, and must expose FHIR APIs, including Prior Authorization, by 1 Jan 2027. `[VERIFY: dates and requirements against the CMS final rule]`
- Most plans are behind. `[VERIFY or remove: "~12% of clinicians consistently getting decisions inside those windows"]`
- The market is real: Cohere Health, Anterior, basys.ai, Availity AuthAI, Myndshft, CoverMyMeds. `[VERIFY: any volume or lives-covered figures before citing them]`

> **Rule:** no number in this section goes into a slide or report until it has a cited source. This section was LLM-drafted.

Our wedge is not decision accuracy. It is **auditability**: citations that are verified both as real and as supporting, plus a published, reproducible evaluation methodology that the commercial players have no incentive to release.

---

## 3. Scope

Eight weeks with three people is roughly the same total effort as eleven weeks with two, but with far less calendar time to recover from a bad week. Scope is cut accordingly.

### In scope

| Dimension | Decision |
|---|---|
| Payer | **One.** Default UnitedHealthcare. Confirm week 1, then never change. |
| Service line | Advanced imaging: **lumbar spine MRI for low back pain** |
| Criteria count | **8–10**, frozen at end of week 1 |
| Patient data | **Synthetic only** (Synthea + generated notes). No PHI, no IRB. |
| Policy data | **Real and public** (payer PDFs, CMS MCD, ACR) |
| Labels | **~120 hand-labeled gold cases** + a **generator-labeled silver set** (§5–6) |
| Holdout | **40 gold + ~200 silver cases**, frozen |
| Interface | FHIR R4 in, Da Vinci PAS-shaped out, **static HTML review report** (console is stretch) |
| Deployment | Docker Compose + one managed container host |

### Explicitly out of scope

Write these on the wall. Every one will feel tempting around week 5.

- ❌ Real EHR integration (Epic, Cerner) and any real PHI
- ❌ LLM fine-tuning or distillation (e.g. an 8B model), cut entirely for the 8-week version. *Exception: fine-tuning the small local support-verifier model is in scope; see §7 Track C and D-013.*
- ❌ Multi-payer or multi-service-line generalization
- ❌ Authentication, multi-tenancy, appeals workflow
- ❌ Kubernetes, Kafka, streaming, feature stores
- ❌ Mobile or patient-facing UI
- ❌ Any code path that produces a denial

### Stretch (only if the week-6 exit criteria are met)

- Interactive reviewer console (Next.js) replacing the static report
- Comparing support-verifier approaches (NLI model vs LLM judge) as a published ablation

### Scope cut ladder

If the week-3 gate slips, cut in this order. Decide it now so nobody debates it at the time.

1. Criteria 10 → 6
2. Gold set 120 → 80 (gold holdout stays at 40; lean harder on silver)
3. Managed deploy → Docker Compose plus a recorded demo
4. Subgroup audit → descriptive table, no statistical testing
5. Support verifier fine-tune → off-the-shelf NLI model, no fine-tuning
6. Support verifier: LLM judge only, no NLI comparison

**Never cut:** the holdout set, both stages of citation verification, or the CI eval gate. Those are the project.

---

## 4. Architecture

```
                    ┌─────────────────────┐
  Payer policy ───▶ │  Policy ingestion   │ ──▶ criteria_tree.json
  (PDF, public)     │  (offline, 1×/ver)  │     (human-verified)
                    └─────────────────────┘
                                                      │
  Patient bundle ──▶ ┌─────────────────────┐          │
  (FHIR + notes)     │ Evidence retrieval  │ ◀────────┘
                     │ hybrid + rerank     │
                     └──────────┬──────────┘
                                ▼
                     ┌─────────────────────┐
                     │ Verifier stage 1    │  span exists verbatim? (deterministic)
                     │ Span verification   │  fail → reject
                     └──────────┬──────────┘
                                ▼
                     ┌─────────────────────┐
                     │ Verifier stage 2    │  does span support the claim?
                     │ Support verification│  (NLI / LLM judge, different model family)
                     └──────────┬──────────┘
                                ▼
                     ┌─────────────────────┐
                     │ Decision aggregator │  structural confidence
                     └──────────┬──────────┘
                                ▼
              AUTO_APPROVE · ESCALATE · INSUFFICIENT_DOCUMENTATION
```

### Repository layout

```
policylens/
├── CLAUDE.md                  # Claude Code project context, keep short
├── PLAN.md                    # this file
├── .claude/
│   ├── settings.json          # permissions + hooks
│   ├── skills/                # §9
│   └── agents/                # §9
├── docs/
│   ├── decisions/             # ADRs, one file per decision
│   ├── failure-taxonomy.md    # LIVING DOC, append weekly
│   ├── criterion-taxonomy.md  # the four criterion types
│   └── specs/                 # per-module specs written before coding
├── policylens/
│   ├── ingest/  criteria/  retrieval/  verify/  decide/  eval/  api/
│   ├── verify/
│   │   ├── span.py            # stage 1, deterministic
│   │   └── support.py         # stage 2, support check
│   ├── data/
│   │   ├── synthea/           # generation scripts, not outputs
│   │   └── notes/             # note generator + difficulty injection + manifest
│   └── schemas/               # Pydantic models, the contract layer
├── data/
│   ├── policies/              # pinned PDFs + retrieval dates
│   ├── criteria/              # extracted + verified criteria trees
│   ├── manifests/             # generator injection manifests (silver label source)
│   └── gold/
│       ├── dev.jsonl          # ~80 gold cases, iterate freely
│       ├── silver_dev.jsonl   # generator-labeled, iterate freely
│       ├── holdout.jsonl      # 40 gold, FROZEN, see D-008
│       └── silver_holdout.jsonl  # ~200 silver, FROZEN, see D-008
├── web/                       # static report (console is stretch)
├── infra/                     # Docker Compose, deploy config
├── tests/
└── evals/
    ├── suites/
    └── results/               # committed run artifacts, for regression
```

### Core schemas

Define these in week 1, in `policylens/schemas/`, before anyone writes feature code. They are the contract between workstreams.

```python
class CriterionType(str, Enum):
    OBJECTIVE    = "objective"     # checkable from structured data or explicit text
    TEMPORAL     = "temporal"      # requires duration reasoning
    JUDGMENT     = "judgment"      # requires clinical judgment, always escalates
    UNRESOLVABLE = "unresolvable"  # policy text too vague, always escalates

class SourceSpan(BaseModel):
    document_id: str
    start_char: int
    end_char: int
    quote: str          # MUST equal document[start_char:end_char] exactly

class Criterion(BaseModel):
    id: str
    text: str                     # verbatim from policy
    policy_source: SourceSpan
    type: CriterionType
    operator: Literal["AND", "OR", "LEAF"]
    children: list["Criterion"]

class Evidence(BaseModel):
    span: SourceSpan
    stance: Literal["SUPPORTS", "REFUTES"]   # what the retriever claims
    span_verified: bool           # stage 1, set by verifier, never by the model
    support_verdict: Literal["ENTAILED", "NOT_ENTAILED", "CONTRADICTED", "UNCHECKED"]
    support_score: float | None   # stage 2 raw score, for thresholding and calibration

class CriterionResult(BaseModel):
    criterion_id: str
    status: Literal["MET", "NOT_MET", "NOT_DOCUMENTED", "NEEDS_JUDGMENT"]
    evidence: list[Evidence]      # empty iff NOT_DOCUMENTED

class Decision(BaseModel):
    outcome: Literal["AUTO_APPROVE", "ESCALATE", "INSUFFICIENT_DOCUMENTATION"]
    criterion_results: list[CriterionResult]
    confidence: float             # structural, see D-005
    missing_documentation: list[str]
    # NOTE: there is no DENY outcome. Do not add one.
```

**`NOT_MET` and `NOT_DOCUMENTED` are different and must never be collapsed.** See D-002.

**A criterion can only be `MET` for auto-approval if every evidence span is `span_verified=True` and `support_verdict="ENTAILED"`.** Anything else routes to `ESCALATE`.

---

## 5. Data

### Policy side: real, public, zero blockers

| Source | Use |
|---|---|
| Payer medical policy PDFs | Primary criteria source. Pin the version, record retrieval date. |
| CMS Medicare Coverage Database (NCD/LCD) | Cross-check. Free API. |
| ACR Appropriateness Criteria | Clinical grounding for what "appropriate" means |

### Patient side: synthetic, built by us

**Layer 1, structured.** Synthea generates FHIR R4 bundles: encounters, conditions, medications, procedures, with coherent timelines.

**Layer 2, free text.** Synthea's notes are too templated for our task, so we generate clinical notes conditioned on each patient's structured record.

**Difficulty injection is a first-class deliverable, not preprocessing.** If our notes are clean, we score well on data that does not resemble a real chart. Inject:

- negation (`"no red flag symptoms"`, `"denies radiculopathy"`)
- vague duration (`"referred to PT in March"`, six weeks or two?)
- note/structured contradictions
- criteria simply not documented at all
- relevant facts buried in long irrelevant notes
- **near-miss support**: spans that mention the right concept but don't satisfy the criterion (`"started PT"` against "≥6 weeks of PT"). These exist specifically to test verifier stage 2.

### Injection manifest (silver labels)

The generator knows what it wrote. For every case it emits a manifest: for each criterion, the intended status (`MET` / `NOT_MET` / `NOT_DOCUMENTED`), the character offsets of the evidence it planted, and which difficulty injections it applied. That manifest is a **silver label**, generated for free.

- Silver labels let the dev and holdout sets grow far beyond what we can hand-label.
- **Silver labels only test whether the system recovers what the generator wrote.** They cannot catch cases where the generator's own text accidentally says something different from what it intended. That's why the gold set stays essential.
- **Silver audit:** humans check a random 20% sample of silver cases against the actual note text. Report the silver label error rate. If it exceeds 5%, fix the generator before trusting silver numbers.

### Model family separation

**Notes are generated with one model family; the pipeline runs on a different one.** If the same model writes and reads the notes, shared phrasing inflates recall. See D-010.

---

## 6. Evaluation: the actual deliverable

### Gold set (hand-labeled)

~120 cases, labeled at the **criterion level**, not the case level. *"Does this chart document ≥6 weeks of PT?"* is far easier to agree on than *"should this be approved?"* Gold labels also include, for each evidence span, whether it supports the criterion. That is the ground truth for verifier stage 2.

Process:

1. All three label the same 30 cases independently. Compute pairwise Cohen's κ. **If κ < 0.7, the criterion definitions are ambiguous; fix them before labeling more.**
2. Split the remaining ~90 three ways.
3. A clinician adjudicates the 25 hardest. **Ask them in week 1, not week 5.**
4. Hold out 40 gold cases.

### Silver set (generator-labeled)

~200 dev + ~200 holdout cases from injection manifests (§5), audited at 20%.

### Holdout rule

Gold holdout (40) and silver holdout (~200) are frozen together and opened **twice only**:

- **Read #1, end of week 5:** retrieval and citation metrics only (evidence recall, span validity, support precision). The decision aggregator doesn't exist yet, so no decision numbers come from this read.
- **Read #2, end of week 8:** the full suite. This is the reported number.

### Statistical honesty

**Every rate is reported with a 95% confidence interval** (Wilson interval for proportions). With 40 gold cases, one error moves a rate by 2.5 points, so point estimates alone are misleading. Small-sample results are reported as what they are, not as targets met.

### Metrics

| Metric | Target | Why it matters |
|---|---|---|
| Decision accuracy, per class | report + CI | Baseline. Separately for each of the 3 outcomes. |
| **Criterion-level evidence recall** | ≥ 0.85 | Did it find the right sentence? The headline metric. Almost nobody publishes this. |
| **Span validity** (stage 1) | 1.00 by construction | Every surviving span exists verbatim. Anything less is a bug. |
| **Support precision** (stage 2) | ≥ 0.95 | Of citations the verifier passes as `ENTAILED`, the fraction gold says actually support the criterion. This is what "citation precision" really means. |
| **Support verifier recall** | report | Of non-supporting spans, the fraction stage 2 catches. Measured on near-miss injections + gold. |
| Stage-2 ablation | report | Evidence recall and false approvals with and without the support check. Shows what stage 2 buys. |
| Risk–coverage curve | report | The money chart: "X% auto-approved at Y% false-approval rate" |
| False approval rate | report + CI; upper bound of CI is the number we discuss | The error that actually matters. Measured on gold + silver holdout combined, reported separately too. |
| Escalation precision | ≥ 0.70 | Of escalated cases, the fraction where gold labels contain at least one criterion that is `NOT_MET`, `NEEDS_JUDGMENT`, or has conflicting evidence. Defined by labels, not opinion. |
| Subgroup consistency | report | Approval/escalation rate across age, sex, race in the synthetic cohort |
| Cost and latency per case | report | vs. the literature-reported 30–50 min manual baseline. We do not measure nurse time ourselves. |

### CI gate

A **fast eval subset** (small fixed dev slice, cached model outputs) runs in GitHub Actions on every PR. A PR that regresses support precision or evidence recall beyond threshold **fails the build**. The **full eval suite** is too heavy for CI runners and runs on Ishan's machine at least twice a week and before every milestone, with results committed to `evals/results/`. Non-negotiable; it is the discipline the whole project is about.

---

## 7. Eight-week plan

Three tracks, **one owner each**. Owners don't rotate; switching every two weeks costs too much context in an 8-week project. Instead, **every PR is reviewed by someone from a different track**, and each owner presents their track to the other two at the week-4 and week-7 syncs. That's how all three of us can explain the whole system in an interview.

**Track A: Policy, criteria & serving.** Owner: `___`. Policy corpus, PDF parsing with offset tracking, criteria extraction, criterion typing, human verification of the tree. In week 7: FastAPI, PAS-shaped API, static review report, Docker Compose and deploy.

**Track B: Data & ground truth.** Owner: `___`. Synthea cohort, note synthesis with difficulty injection, injection manifests and silver labels, gold set, inter-annotator agreement, clinician adjudication.

**Track C: Models, training, verification & evaluation.** Owner: **Ishan** (compute and verification lead). Ishan has the strongest hardware on the team, so all compute-heavy work runs on his machine:

- **Embedding and indexing:** dense embeddings over every patient record, the vector index, and BM25.
- **Reranking:** running the local cross-encoder (bge-reranker-v2) across the dev and holdout sets.
- **Support verifier training:** fine-tuning the local stage-2 support model (a small NLI-style classifier, e.g. a DeBERTa-class model) on silver support labels plus near-miss injections, then validating against gold support labels. This is the project's one training task.
- **Heavy evaluation:** full eval runs, all ablations (retrieval variants, with vs without stage 2, LLM judge vs fine-tuned verifier), self-consistency sampling, and both holdout reads.
- **Pipeline logic:** span extraction, both verifier stages, decision aggregation, structural confidence, and the risk–coverage curve.

> Track C is the largest track by compute, so serving work (API, report, deploy) moved to Track A. Assign A and B in week 1 based on preference. If Track C falls behind, the decision aggregator in week 6 can move to whichever of A or B is ahead, but training and heavy eval runs stay with Ishan.

**Shared by all three:** the eval harness. Whoever builds a component writes its metric, and someone else reviews it.

| Wk | Dates | Focus | Exit criteria |
|---|---|---|---|
| 1 | Oct 7–13 | Lock payer + 8–10 criteria. Repo, CI skeleton, CLAUDE.md. All Pydantic schemas (incl. `Evidence` and manifest schema) written and tested. Criterion taxonomy. Hand-label 10 cases on paper. **Ask the clinician.** Assign track owners. Pick generator vs pipeline model families. | Schemas frozen; scope + owners in `docs/decisions/` |
| 2 | Oct 14–20 | PDF → text with char offsets. Synthea cohort (200+ patients). Note generator with difficulty injection **and manifest output**. Criteria tree extracted, every node human-verified. | `criteria_tree.json` signed off node by node; first manifests exist |
| 3 | Oct 21–27 | 60 gold cases, 30 triple-labeled, κ computed. Silver dev set generated. Naive end-to-end baseline (no rerank, no verification). Eval harness v0. | ⚠️ **GATE: a baseline number exists in `evals/results/`** |
| 4 | Oct 28–Nov 3 | Hybrid BM25 + dense retrieval. Cross-encoder rerank. Verbatim span extraction. **Verifier stage 1** (deterministic). **Verifier stage 2 v0** (LLM judge) plus an off-the-shelf local NLI baseline. Ablation: naive vs hybrid vs hybrid+rerank (run on Ishan's machine). | Span validity = 1.00; stage 2 running on dev |
| 5 | Nov 4–10 | Full metric suite with CIs, each unit-tested against hand-computed fixtures. CI gate live. Gold set to 120; gold + silver holdouts frozen. Silver audit (20%). Clinician adjudicates 25. Stage 2 validated against gold support labels. Failure taxonomy ≥ 8 entries. | Evals block merges · **holdout read #1 (retrieval + citation only)** |
| 6 | Nov 11–17 | Criterion aggregation over the AND/OR tree. Structural confidence. Abstention thresholds and risk–coverage curve. `INSUFFICIENT_DOCUMENTATION` producing specific missing-item lists. **Fine-tune the local support verifier** on silver support labels + near-misses; compare against the LLM judge and the off-the-shelf NLI model. Stage-2 ablation (with vs without support check). Cost/latency instrumentation. | Operating point chosen and justified; verifier comparison table exists |
| 7 | Nov 18–24 | FastAPI, PAS-shaped request/response. **Static HTML review report**: criteria tree with evidence highlighted in source and verifier verdicts shown. Docker Compose, deploy to one managed host. Structured logging. *Console only if everything else is done.* | A URL a stranger can open and use |
| 8 | Nov 25–Dec 1 | *(Thanksgiving week, plan light)* Subgroup consistency check. Robustness probes. Final ablation table. Model card, README with reproduction steps, demo video. | **Holdout read #2: this is the reported number** |

**Week 3 is the checkpoint that matters.** No measured baseline by Oct 27 → execute the scope cut ladder immediately. Do not negotiate with this.

---

## 8. Decisions already made

Recorded so we do not relitigate them, and so Claude Code does not propose alternatives.

**D-001 · The system never denies.** Only `AUTO_APPROVE`, `ESCALATE`, `INSUFFICIENT_DOCUMENTATION`. Auto-approving a clearly qualifying case is pure upside. Auto-denying is a patient-safety and regulatory failure. This shapes thresholds, metrics, and loss.

**D-002 · Absent documentation ≠ criterion not met.** If the chart is silent, emit `INSUFFICIENT_DOCUMENTATION` naming what is missing. Conflating the two penalizes patients for their provider's note-taking habits, which correlates with practice resources.

**D-003 · Criteria come from policy text, not historical approvals.** Most PA automation learns from past decisions and inherits their bias. We extract from published policy, so the system applies the written rule and every output is explainable by construction.

**D-004 · Every quote is verified in two stages.** Stage 1: the model must return verbatim text; we string-match against the source and reject anything that fails. Track character offsets through every text transform from day one; retrofitting this is painful. Stage 2: a passing span is then checked for whether it actually supports the claim (see D-009). Existence is not support.

**D-005 · Confidence is structural, not self-reported.** Never ask the model how confident it is. Derive it from: fraction of criteria that are `OBJECTIVE` vs `JUDGMENT`/`UNRESOLVABLE`, agreement between two independent retrieval passes, self-consistency across n=3 samples, whether every span passed stage 1, and stage-2 support scores.

**D-006 · FHIR R4 + HL7 Da Vinci PAS for the API shape.** Costs ~3 days, makes the project instantly legible to anyone in health IT.

**D-007 · Criterion-level labels, not case-level.** Higher inter-annotator agreement, and it gives us the evidence-recall metric.

**D-008 · Holdout opened twice.** Weeks of iteration against dev means we have fit it. The holdouts (gold + silver) are the only honest numbers. Read #1 covers retrieval and citation only.

**D-009 · Support verification is independent of retrieval.** Stage 2 runs as a separate call with its own prompt, sees only the criterion text and the span (plus minimal surrounding context), and never sees the retriever's reasoning. It must be validated against gold support labels before its verdicts gate auto-approval.

**D-010 · Different model families for generation and pipeline.** Notes are generated with one family; retrieval, extraction and verification run on another. This prevents shared phrasing from inflating results.

**D-011 · Silver labels supplement gold, never replace it.** Silver comes from injection manifests and is audited at 20%. Gold remains the reference for κ, clinician adjudication, and support labels. Results are reported separately on gold and silver.

**D-012 · All rates carry confidence intervals.** Wilson 95% intervals on every proportion. No hard target is claimed as "met" if the interval crosses it.

**D-013 · Heavy compute and training run on Ishan's machine.** Ishan has the strongest hardware on the team, so he owns all local model work: embeddings and indexing, reranking, fine-tuning the support verifier, full eval runs, ablations, and holdout reads. The only fine-tuning in scope is that small verifier model; LLM fine-tuning stays out (§3). Everyone else works against cached artifacts and the fast CI eval subset.

---

## 9. Claude Code setup for this repo

Full guidance in `CLAUDE_CODE_GUIDE.md`. Repo-specific pieces:

### Hooks (`.claude/settings.json`)

| Hook | Purpose |
|---|---|
| `PreToolUse` block writes to `data/gold/holdout.jsonl` and `data/gold/silver_holdout.jsonl` | **Most important hook in the repo.** A CLAUDE.md rule is advisory; a hook is a wall. |
| `PreToolUse` block secret patterns | Keys never reach git |
| `PostToolUse` ruff format + check | Formatting never reaches review |
| `Stop` run `make test` | A turn cannot end on a red suite |

### Project skills (`.claude/skills/`)

- `criteria-extraction`: the four-type taxonomy, tree schema, verification rules, worked examples from a real policy
- `evidence-citation`: verbatim contract, offset invariants, both verifier stages, known hallucination and near-miss patterns
- `synthetic-notes`: generation from FHIR bundles, the difficulty-injection taxonomy, manifest format, example notes per type
- `eval-protocol`: metric definitions, CI computation, how to add a suite, what CI gates, gold vs silver, and the holdout rule

### Subagents (`.claude/agents/`)

- `clinical-reviewer`: checks whether a criterion interpretation is clinically plausible and whether absent documentation was correctly routed
- `citation-auditor`: independently re-verifies quoted spans and support verdicts; deliberately duplicates both verifier stages
- `eval-skeptic`: reviews eval code for leakage, holdout contamination, generator/pipeline model overlap, missing CIs, and metrics that look better than they are
- `scope-guard`: given a diff, checks it against §3 and flags anything out of scope

---

## 10. Risks and mitigations

| Risk | Signal | Response |
|---|---|---|
| **Policy prose will not decompose into logic.** Nested conditionals, cross-references, undefined terms ("failure of conservative therapy": how long?). | >30% of criteria land in `UNRESOLVABLE` | That is a finding, not a failure. Document it, route those to escalate, keep going. |
| **Synthetic notes too clean.** | Evidence recall >0.95 on first attempt | Your data is wrong, not your system. Harden the generator. |
| **Gold labeling too slow; none of us is a clinician.** | <25 cases/week | Lean on silver labels for volume; keep gold for κ, support labels, and the hard cases. Drop to 6 criteria if needed. |
| **Silver labels are wrong.** Generator text doesn't match its own manifest. | Silver audit error >5% | Fix the generator before trusting silver metrics. Report gold and silver separately always. |
| **Annotator disagreement.** | κ < 0.7 | The criterion is underspecified. Rewrite the labeling instruction before labeling more. |
| **Real but non-supporting citations.** Span exists verbatim but doesn't satisfy the criterion. String matching can't catch this. | Near-miss injections pass stage 1 | This is what stage 2 exists for (D-009). Track stage-2 recall on near-misses specifically. |
| **Stage-2 verifier is itself unreliable.** | Disagreement with gold support labels >10% | Validate before letting it gate decisions; if weak, its verdicts force `ESCALATE` rather than enabling approval. |
| **Offsets drift on normalization.** | Span validity <1.00 | Verbatim-only + offsets tracked from day one (D-004). |
| **No principled auto-approve threshold.** | — | Risk–coverage curve, structural confidence, a human picks the operating point. |
| **Small-sample metrics mislead.** | CIs wider than the differences we report | Report CIs (D-012); use silver holdout for volume; don't overclaim. |
| **PDF parsing worse than expected.** Multi-column, table-heavy. | Offsets drift | Budget 3 days in week 2. Docling first, Unstructured as fallback, manual transcription for 1–2 policies if needed. |
| **Eval-set overfitting.** | Dev climbing, holdout flat | Expected. Report both. |
| **The UI eats the project.** Visible, fun, lowest learning-per-hour. | — | Static report is the plan; console is stretch only. Hard cap: week 7. |
| **Policy revision invalidates the criteria tree.** | — | Pin versions, record retrieval dates, treat as a monitored failure mode. |

**Budget:** ~$150–300 in LLM API spend `[confirm billing owner in week 1]`. Cache aggressively: hash the (criterion, chart) pair and never re-query. Use smaller models for bulk extraction and generation, and reserve the strongest model for hard reasoning and stage-2 verification.

---

## 11. Working agreements

- **`docs/decisions/` is an ADR log.** Every non-obvious choice gets 5 lines: context, decision, alternatives, consequence. You will be asked about these in the final presentation and in interviews.
- **`docs/failure-taxonomy.md` is updated weekly**, not at the end. It is the highest-value artifact you will produce.
- **Weekly 30-minute sync:** what shipped, what is blocked, is the week-3 gate still reachable.
- **Every PR states its metric impact**, even if that is "no eval change."
- **Every PR is reviewed by someone from a different track.**
- **Nobody merges their own eval metric.** A metric that silently computes the wrong thing is the worst bug class in this project.
- **Collaborate with the ClaimCheck team** on support verification: share near-miss patterns and compare verifier approaches. Dr Jon suggested this explicitly.

---

## 12. Glossary

Domain terms. Claude Code will not know these; neither will your classmates.

| Term | Meaning |
|---|---|
| **Prior authorization (PA)** | Insurer approval required before a service is delivered and paid for |
| **Utilization management (UM)** | The department that runs PA review |
| **UM nurse** | Primary reviewer. Can approve; cannot deny. |
| **Adverse determination** | A denial. Regulations require a physician to sign it. |
| **Medical policy** | The payer's published document stating coverage criteria for a service |
| **LCD / NCD** | Local / National Coverage Determination, CMS's equivalent |
| **FHIR R4** | HL7 standard for exchanging health data; our patient bundle format |
| **Da Vinci PAS** | FHIR implementation guide for prior auth; our API shape |
| **CMS-0057-F** | The rule driving all of this (decision windows + 2027 API mandate) |
| **Synthea** | Open-source synthetic patient generator |
| **Conservative therapy** | Non-surgical treatment (PT, meds, rest) usually required before imaging |
| **Red flag symptoms** | Findings that bypass conservative-therapy requirements (cauda equina, progressive deficit, suspected malignancy) |
| **Criterion tree** | Our structured representation of a policy's requirements |
| **Evidence span** | The verbatim chart sentence supporting or refuting one criterion |
| **Span verification** | Stage 1: proving a quoted span exists verbatim at its claimed offsets |
| **Support verification** | Stage 2: checking that a verified span actually supports the claim about the criterion |
| **Near-miss** | A span that mentions the right concept but doesn't satisfy the criterion |
| **Gold / silver labels** | Hand-labeled ground truth / labels derived automatically from the generator's injection manifest |
| **Injection manifest** | Per-case record of what the note generator planted, where, and which difficulty injections it applied |

---

## 13. Open questions: resolve in week 1

- [ ] Confirm payer and exact policy document; pin the version
- [ ] **Identify and ask the clinician adjudicator** (Bouvé faculty or a Fresenius contact). Week 1, not week 5.
- [ ] Assign Track A and Track B owners
- [ ] Confirm LLM providers (one family for generation, another for the pipeline), budget, and billing owner
- [ ] Stage-2 verifier approach for v0: LLM judge (default) vs NLI model
- [ ] Does the course require a research contribution or a working system? (Two-stage verification is our research contribution either way; this question shifts how much effort the report and API get.)
- [ ] Deploy target: Azure Container Apps, Fly.io, and Render are all fine. Pick one and stop thinking about it.
- [ ] Verify every figure in §2 against a source
- [ ] Publish the gold set on HuggingFace? Recommended yes; it is the most citable artifact we will produce.

---

## 14. Definition of done

Not a demo. A sentence with real numbers and intervals in it, measured on the holdout:

> *X% (95% CI: a–b) of lumbar MRI prior authorization cases can be auto-approved at a Y% false-approval rate (95% CI upper bound: c), with criterion-level evidence recall of Z% and support precision of W%. Two-stage citation verification caught V% of real-but-non-supporting citations that string matching alone would have passed. Every decision is traceable to a specific policy clause and chart sentence.*

Plus: a public repo, a reproducible eval anyone can run, a stage-2 ablation, and a written failure taxonomy.
