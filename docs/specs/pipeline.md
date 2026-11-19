# PolicyLens v0 pipeline (Phase 3: the Nov 3 Pipeline skeleton)

`policylens/pipeline.py` runs the whole §5 chain on one case:

```
hybrid retrieval (BM25 + BGE-M3, RRF, bge-reranker; top 5 per criterion)
  → 3 extraction samples (Nemotron 3.5 Lightning, free; EvidenceCandidates only)
  → stage 1 (verbatim at offsets, this case only)
  → stage 2 (DeBERTa-v3-large NLI against the stance's implied claim)
  → the §5 tree walk (decide/aggregate.py) → Decision
```

```bash
uv run python scripts/run_eval.py pipeline --tree ... --cases ... --red-flags ... --gold ... --name v0-dev
```

It needs the Track C GPU and the pinned local models. The runner records a per-case trace: sample failures, problems, candidates per sample, stage-1 rejections, each sample's statuses, retrieval agreement, cache hits, and each case's seconds and cost.

**Code-cited onsets (`pipeline-v2`, D-043).** Code adds one kind of citation to every reading: on each temporal leaf (C2 in tree v1), a `REFUTES` citation of every record or sentence holding the episode's onset under four weeks before the request. A coded record is quoted whole, `Condition:` line with its `Onset:` line.
- **Why code:** the extractor never cited those lines, even with the request date in its prompt and the record among C2's passages (F-006).
- **What checks it:** stage 1 like any citation, and then stage 2's onset check (`onset-date-check@support-v1`). It is the only citation the pipeline makes by itself.

## The decision rules live in `decide/` (C10.1, D-054)

Every rule below is a function in `policylens/decide/`: `reading_status`, `combined_status`, `case_outcome`, `missing_items` and `confidence.components`. The pipeline calls them and decides nothing on its own. D-054 lists the rules in order. Moving them there changed no logged decision or number.

## How the samples combine (C8.2)

- **Samples.** Sample 0 uses B1's sampling settings: the model's default temperature, no seed. Its prompt still differs from B1's, because the retrieved passages differ, so it isn't served from B1's cache. Samples 1 and 2 run at temperature 0.7 with their own seeds.
- **Evidence is the union.** A span any sample found counts once, after stage 1 and stage 2. A refutation only one sample finds still blocks approval.
- **Self-consistency** is the share of criteria on the decision's path whose per-sample statuses agree. It needs at least two working samples; otherwise it is 0.
- **Rule 3 (D-021).** If the samples disagree about a red-flag leaf, and at least one reads it `MET` or `NEEDS_JUDGMENT`, that leaf is `NEEDS_JUDGMENT`. The case then escalates, never a records request. "Refuted" against "silent" isn't a doubtful red flag.
- **No approval on a single reading.** v0 has no confidence threshold yet, so a criterion is `MET` only when at least two samples read it `MET`. Otherwise it is `NEEDS_JUDGMENT`. A failed sample is left out. If every sample fails, every criterion is `NEEDS_JUDGMENT`. An answer that holds more than one JSON object is unreadable, so its sample fails; it is never read as silence.
- **Citations stage 1 rejected** (a paraphrase, a quote from nowhere) make the criterion `NEEDS_JUDGMENT` whenever their stance could have changed its status:
  - any lost citation of a criterion that reads `NOT_DOCUMENTED`;
  - a lost refutation of one that reads `MET`;
  - a lost support of one that reads `NOT_MET`.

  The model claimed to see something we can't check. A doubtful red flag sent for records is what D-021 forbids. A paraphrased refutation read as silence is the collapse D-002 forbids. A paraphrased refutation beside a real support must not approve. This is stricter than §5's letter, and B1 keeps §5's.
- **Unusable items.** Dropped or unattributable items follow B1's rule: the affected criterion, or every criterion, becomes `NEEDS_JUDGMENT`. One unattributable item in any of the three samples escalates the case. That costs coverage, and it is the safe side of the trade.

## Unconfirmed evidence (rule 1; the reading D-054 settles)

- **On a MET criterion.** Any span that passed stage 1 but that stage 2 didn't accept blocks approval, so the case escalates. That covers a near-miss beside a real support and a refutation stage 2 couldn't confirm. The one exception is a REFUTES span judged `CONTRADICTED`: stage 2 read it as supporting the claim (`decide.unconfirmed`). DeBERTa reads many negated near-misses as neutral, so without this an unconfirmed refutation next to a real support would approve.
- **On a criterion with nothing that qualifies.** It is `NEEDS_JUDGMENT` (`decide.leaf_status`, D-054). §5's "no surviving evidence" means nothing survived stage 1, as §7.3 and the schema say. The chart does say something, so a nurse looks, rather than the provider being asked for records (D-002).

## Confidence and rule 5 (pipeline-v4, C10.2, D-055)

The structural components (D-005, `decide/confidence.py`) are measured on the leaves of the path the decision rests on: the satisfying path when there is one, otherwise the whole tree. They are:
- the share of automatable leaves on it;
- their mean BM25-versus-dense agreement;
- their self-consistency;
- whether every citation for them passed stage 1;
- the lowest stage-2 score among their qualifying supports.

**`confidence-v1`** is the weakest of the four fractional components, and 0 when a citation on the path failed stage 1. **Rule 5:** a would-be approval whose confidence is below its verifier's recorded threshold escalates (`decide/thresholds.py`). A verifier with no recorded threshold approves nothing, so a new verifier can't approve before its curve is drawn. `scripts/risk_coverage.py` draws the curve on validation and applies the operating point rule (D-055). v0 (pipeline-v3) took the same minimum without the stage-1 zero, and had no threshold.

## Stage 2's mode: advisory (D-047, Nov 3), gating again (D-056, Nov 17)

C9.3 found the pinned NLI model disagrees with gold support labels on 43% of spans, past its 10% line. So from Nov 3, `Pipeline(stage2="advisory")` was the default: a case that would auto-approve escalates instead, with every status, citation and verdict unchanged, and the provenance records `stage2_mode`. Stage 2's rejections still escalate.

C10.3's fine-tuned verifier passes C9.3 (0.079). With Track A's acceptance of D-056 on Nov 17, `STAGE2_MODE = "gate"` and stage 2 is that verifier (`verify.nli.gating_nli`, refused unless its weights are the archived ones). Rule 5 applies at its recorded threshold (D-055).

## Not yet

- **The Inkling judge** (C8.3's second verifier, `verify/judge.py`, D-041): built, but for card F2's comparison only (C11.1), so the pipeline doesn't call it.
- **The final extraction model** (D-017): until then, B1 and the pipeline both run Lightning, so a comparison between them is architecture only.
- **Red-flag leaves** come from `--red-flags` until the tree schema can mark them.
