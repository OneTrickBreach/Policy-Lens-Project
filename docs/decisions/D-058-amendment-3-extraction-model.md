# D-058: Amendment 3: the free Nemotron 3.5 Lightning extracts quotes (Appendix A §2, F2)

- **Status:** Accepted (Nov 18), signed by all three (Contract Clause 6): Track A, the originator, by opening this record's pull request (#55), and Tracks B and C by approving it. The change request is issue #54 (`change-request`). No scoping condition changes, so it doesn't need the instructor's approval. It is in force before read 2's pre-registration, as D-057 requires.
- **Date:** 2026-11-18
- **Decided by:** the team: Track A (originator), Track B, Track C

## Context
- **What the specification says.** Appendix A §2, F2's output: "BM25 and BGE-M3 retrieve, bge-reranker-v2-m3 reranks, NVIDIA Nemotron 3 Super extracts quotes, and a DeBERTa-v3 NLI model (off the shelf and fine-tuned) and the Thinking Machines Inkling Small judge verify them."
- **What runs.** D-017 put every model role on OpenRouter's free tier "for now". Nemotron 3 Super has no free endpoint, so B1 and the pipeline extract with the free fast-loop model, `nvidia/nemotron-3.5-lightning:free`. So does every logged run, every replay recording and holdout read 1.
- **Read 1's pre-registration** left the choice to D-017's follow-up, before read 2's pre-registration, "with a signed amendment if F2 changes".
- **D-057 (Nov 17) is that follow-up.** B1 and PolicyLens freeze on Lightning (rows F3/b1 and F3/policylens), so card F3 compares architectures on one extractor. Its status says decision 1 holds for the reported numbers only once this amendment is signed.

## Decision
Amendment 3. In Appendix A §2, F2's output, replace "NVIDIA Nemotron 3 Super extracts quotes" with "NVIDIA Nemotron 3.5 Lightning (`nvidia/nemotron-3.5-lightning:free`, on OpenRouter's free endpoint) extracts quotes".

## Alternatives considered
- **Pay for Nemotron 3 Super** (`nvidia/nemotron-3-super-120b-a12b`, about $4 per full dev run, D-017). It is the extractor the specification names, and its evidence recall might be higher.
  - The cost: re-recording every replay suite, re-logging every run with paid calls, and re-freezing F3/b1 and F3/policylens after the Nov 17 row freeze.
  - Round 2b opens only when every row is frozen (D-042), so the last dev-test gold would slip past Amendment 1's Nov 20 date.
- **The free Nemotron 3.5 Super** (D-017's earlier candidate). It brings the same re-recording and re-freezing, on a rate-limited endpoint.

## Consequences
- **Deliverables, timeline, targets and acceptance criteria don't change.**
  - F2's extractor is named as it runs.
  - The rows stay frozen as they are, and round 2b keeps its dates.
  - A missed target, such as evidence recall's 0.85, is reported as measured, as the contract requires.
- **Disclosed** in read 2's pre-registration and the final report: extraction uses a free fast model, not the one the specification first named, and extraction's readings limit coverage (F-010).
- **PLAN.md changes to match** in a follow-up pull request. It names Nemotron 3 Super for extraction in §4's diagram, the components table, §8's D-017 summary and §10's model table.
- **The free endpoint is part of the text.** Read 2 makes new extraction calls. If OpenRouter retires or caps `nvidia/nemotron-3.5-lightning:free` before then, moving extraction off it, even to the same model's paid endpoint, needs another amendment.
- **The signed files in `docs/contract/` aren't edited.** The amendment is attached in [`docs/contract/amendments.md`](../contract/amendments.md).
