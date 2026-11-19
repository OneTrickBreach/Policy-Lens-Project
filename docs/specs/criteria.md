# Criteria tree (A6.2; A7.1 and A8.1 build on it)

**Status (Nov 17):** Built.
- Tree v0 (the steward's list, D-030) and the LLM draft (`criteria-draft-v3`, frozen) are done.
- Card F1's LLM row, `F1/llm_draft`, froze on Nov 17 (`evals/row_freeze.json`): `criteria/extract.py`, which holds the prompt and the sampling, and `llm/models.py`, which pins its model. The dev-test leak check found no exposed phrase in either.
- Tree v1 is signed off and frozen (Nov 1, D-035, `tree_sha256` `c1bdb2801804…`).
- The records requests and routing (A8.1) are built.
- The rubric is v1 with D-040 and D-044, plus the policy steward's re-audit rulings of Nov 9 as notes. After the row freeze (Nov 17) it is fixed (D-050).
- Planned: Track C's pipeline takes its records requests from `routing.missing_item` (C10.1).

`policylens/criteria/` turns the policy `Document` (`docs/specs/ingest.md`) into a `CriteriaTree` (PLAN.md §7.2), and keeps every node's `policy_source` verbatim at its offsets (D-016). There are two ways to make a tree. Tree v0 comes from the steward's list; the LLM drafts one alongside it, for the steward to check against (D-030).

## Files (`data/criteria/`)

| File | What it is |
|---|---|
| `draft.md` | The steward's criteria list (A5.2), with the reasons for each type and claim. |
| `tree_source.v0.json` | The same list, machine-readable: nested nodes with `id`, `operator`, `clause`, and for leaves `type`, `claim` and `red_flag`. A clause is a quote, or `{"from": …, "through": …}` for a run of consecutive lines such as a group of list items. |
| `criteria_tree.v0.json` | The `CriteriaTree`, built from the source against the pinned policy. Committed. |
| `red_flags.v0.json` | `{"tree_version": "v0", "red_flags": [leaf IDs]}`. The tree schema can't mark red flags yet (D-021), so every run takes this file. |
| `drafts/` | The LLM's drafts and their comparison with v0, for the A7.1 sign-off. Not used by any run. |
| `tree_source.v1.json` | The list for v1. It starts as v0's; changes from the sign-off go here and into `draft.md`, which a test keeps in step with it. |
| `signoffs.v1.json` | The steward's sign-offs and rejections, each with a fingerprint of the node it covers (D-032). |
| `criteria_tree.v1.json`, `red_flags.v1.json` | Written only by the freeze: v1 with one `NodeSignoff` per node. Never edited. |
| `frozen.json` | Per frozen version: `tree_sha256`, red flags, policy document ID and date. |
| `requests.v0.json`, `requests.v1.json` | The records request for each automatable leaf (A8.1), with its `tree_version`. v0 has the same leaves, so the same text, for runs still on v0. |
| `hypotheses.v1.json` | Card F2's baseline templates (`criteria/hypotheses.py`): the frame and the steward's negation of every leaf's claim, for the zero-shot NLI row's trials (`docs/specs/f2-baseline.md`). No run uses it until those trials. |
| `rubric.v1.md` | The labeling rubric for every leaf of v1 (D-020): drafted by Track A, agreed by Tracks B and C. It is merged into `docs/labeling-guide.md` §6. |

## Building the tree (`criteria/tree.py`)

```bash
uv run python -m policylens.criteria.tree           # write criteria_tree.v0.json and red_flags.v0.json
uv run python -m policylens.criteria.tree --check   # rebuild, and fail unless it matches the committed files
```

- **Placing a clause.** A quote must occur **exactly once** in the policy text, or the build fails; an ambiguous quote is never placed by guesswork. A `from`/`through` clause must start at the start of a line, end at the end of a line, and stay within one paragraph or list (no blank line inside).
- **Text and spans.** Each node's `text` is its `policy_source.quote`, so the two never disagree; the spans come from `Document.span`.
- **Header fields.** `policy_version`, `retrieved_on` and `policy_document_id` come from the manifest and the parsed policy. `signoffs` stays empty until A7.1.
- **Stage 1.** `check_tree` (`docs/specs/verify-span.md`) runs on the result, and the build fails on any rejected node.
- **Reproducible.** Building again from the same source and the same pinned page gives byte-identical files.

## The LLM draft (`criteria/extract.py`)

```bash
uv run python -m policylens.criteria.extract --validation   # prompt work: validation text only
uv run python -m policylens.criteria.extract --samples 3    # the frozen prompt, full policy
uv run python -m policylens.criteria.extract --samples 3 --sample-offset 3   # card F1, Week 9
```

- **Model.** The free Nemotron 3.5 Super, role `extraction_free_candidate` (D-030). Never Gemma (D-010). All calls go through `policylens.llm` and its cache.
- **Prompt version `criteria-draft-v3`, frozen.** v1 and v2 were revised on the validation text only; the reasons are in the code. No change was made after the full policy was drafted.
- **What the model sees.** The criterion taxonomy's rules, including "when in doubt between `TEMPORAL` and `JUDGMENT`, choose `JUDGMENT`", and the policy text.
  - It answers with one JSON tree: `id`, `operator`, a verbatim `clause`, and for leaves a `type` and a `claim`.
  - It is never asked how sure it is (D-005), and it is never shown the steward's list.
- **Validation first.** Card F1 lets prompt work see only the validation topics. `--validation` gives the model the *Associated Information* section alone: documentation and repeat imaging. The full policy is drafted once the prompt is frozen, with 3 samples: the model's default temperature, then 0.7 with two seeds.
- **Checking an answer.**
  - **Placement.** Each clause is placed by the tree's own rules (`tree.place`): it must occur exactly once, and a clause that spans lines must be whole lines within one paragraph or list. An ambiguous or partial-line clause is a problem, never a guess.
  - **No offsets.** Card F1 had the model return offsets, so that stage 1 could reject a mislocated clause. Here they aren't asked for, because models count characters badly. Unique exact placement does that job instead (D-030).
  - **Other problems.** A clause that isn't verbatim, a malformed node, or a second JSON object in the answer is reported as a problem.
  - **The tree.** If nothing is wrong, the answer becomes a `CriteriaTree` and goes through `check_tree`. A schema-valid tree with fewer than 8 or more than 10 leaves is reported as such, not as a usable draft.
- **Outputs.**
  - **The drafts.** `drafts/nemotron-3.5-super.v0.s<N>.json` holds the model, prompt version, sample, the raw answer as sent (so a failure can be read), the parsed answer, problems and the tree (or none). Whether a run hit the cache isn't saved, so a replay leaves no diff.
  - **The comparison.** `drafts/compare.v0.md` lists, for every v0 leaf:
    - the draft leaf that overlaps its clause most (at least 50% of their combined characters, card F1's rule);
    - whether the types match, flagging a dangerous typing error (a v0 `JUDGMENT` or `UNRESOLVABLE` leaf typed `OBJECTIVE` or `TEMPORAL`);
    - the two claims side by side.

    It also lists the draft's extra leaves, and any automatable draft leaf that overlaps a v0 `JUDGMENT` or `UNRESOLVABLE` leaf at all, so a dangerous typing error can't hide below the 50% match.
- **Not card F1's experiment.** These drafts (samples 0–2) are input for the steward's sign-off. Card F1 runs `--samples 3 --sample-offset 3` after the row freeze: new samples 3–5 with new seeds and new cache keys, judged shuffled and anonymized. Its judges have now seen these drafts, a limitation D-030 records.
- **Validation runs** place clauses in the validation text the model saw, so "exactly once" means once there.

## Sign-off and freeze (A7.1, `criteria/verify_cli.py`, D-032)

```bash
uv run python -m policylens.criteria.verify_cli sign       # the steward's session; resumable
uv run python -m policylens.criteria.verify_cli status     # signed, changed since, rejected
uv run python -m policylens.criteria.verify_cli coverage   # PLAN.md §9.1 and draft.md's table
uv run python -m policylens.criteria.verify_cli freeze     # write v1 and record its hash
uv run python -m policylens.criteria.verify_cli check      # v1 is still what was frozen
```

- **The session.**
  - **What each node shows.** Its clause marked `[[ ]]` in place in the policy, with the end of the line before and the start of the line after. Then its operator and children, or its type, claim and red-flag mark. For a leaf, it also shows Nemotron's closest leaf in each readable draft (at least 50% overlap, as in the comparison).
  - **The answers.** `y` signs it off, with an optional note. `n` rejects it, with a reason. `s` skips it, and `q` stops.
  - **Progress is never lost.** Each complete answer is saved at once. Stopping, by `q`, closed input or Ctrl-C, loses nothing, and a half-given answer leaves the previous one in place. A rerun shows only the nodes that aren't signed off as they stand. `--redo` shows every node.
- **What a sign-off covers.**
  - It is a fingerprint of the node as shown: ID, operator, span (document ID, offsets, quote), type, claim, red-flag mark and children's IDs.
  - Changing any of them voids the sign-off, and the node comes up again. New policy text voids every sign-off.
  - `verified_by` is a role, "policy steward", not a name.
- **Coverage.**
  - **PLAN.md §9.1's rule.** At least one approval path is made only of `OBJECTIVE` and `TEMPORAL` leaves. The check lists those paths.
  - **The coverage table.** Each row of `draft.md`'s table runs through Track C's `decide.status_outcome`. The rows live in the code (`SCENARIOS`). A test keeps each row's changed statuses (the table's "Leaves that differ" column), outcome and requested leaves equal to the table.
- **The freeze.**
  - **When it runs.** Last: after the rubric is written (D-020) and Tracks B and C have reviewed the v1 source and its sign-offs.
  - It is refused unless every node is signed off as it now stands, stage 1 passes and coverage passes.
  - It writes `criteria_tree.v1.json` with one `NodeSignoff` per node, and `red_flags.v1.json`.
  - It records the version in `frozen.json`. `tree_sha256` is `decide.tree_sha256`, the hash every run puts in its `Provenance`. The steward also writes it into the ADR that records the freeze.
  - **Refreezing.** Freezing the same content again keeps the record. Different content under the same version is refused, including changed red flags: a change is v2, with an ADR. `sign` refuses a frozen version.
- **Checks.**
  - `check` rebuilds v1 from its source and sign-offs, and compares the bytes. It needs the pinned page, and it reports a rebuild that is refused instead of crashing.
  - **CI tests.** They fail if:
    - a tree file past v0 has no entry in `frozen.json`;
    - a frozen tree no longer hashes to its entry;
    - its red flags or its sign-off record have changed;
    - a node lacks a sign-off;
    - a frozen hash isn't written in an ADR.

    Editing all of those files in one commit would still pass. It would show in review.

## Routing and records requests (A8.1, `criteria/routing.py`)

- **Type routing.** A `JUDGMENT` or `UNRESOLVABLE` leaf always needs judgment (PLAN.md §5). `needs_judgment` uses Track C's own `decide.ALWAYS_ESCALATE`, so the two can't drift.
- **Records requests.** `missing_item(tree, criterion_id)` returns the `MissingItem` the aggregator lists when a case is `INSUFFICIENT_DOCUMENTATION`.
  - The text comes from `requests.<tree version>.json`: one plain-language request per automatable leaf, saying what the provider should send.
  - Each request is written from the rubric's `NOT_DOCUMENTED` conditions.
  - Red-flag leaves ask for the screening history or exam (D-021).
- **It never returns `None`.** It raises a `ValueError` in each of these cases, and the aggregator should never ask for any of them:
  - there is no requests file for the tree's version;
  - the file is for another version;
  - the node is `JUDGMENT`, `UNRESOLVABLE`, internal or unknown.
- **Each caller gets its own copy** of the requests, so changing it changes nothing for others.
- **Not frozen with the tree.** A request's wording changes no status, so it can be improved without a new tree version. Each file names the version it is for.
- **Coverage.** `check_requests` lists the mismatches between a tree and its requests file. A test runs it on every frozen tree. Another test, which needs no policy text, checks `requests.v1.json` against `tree_source.v1.json`.
- **Who calls it.** Track C switches its three call sites (pipeline, B0 and B1) from "Records showing: \<claim\>" to `missing_item` in C10.1, and registers `requests.vN.json` in PLAN.md §7.4.

## Tests

- **`tree.py`:**
  - placing quotes: unique, ambiguous, missing, and line-bounded runs;
  - a tree built from a fixture policy;
  - the committed v0 is a valid `CriteriaTree`, and its red flags are leaves of it;
  - the source agrees with `draft.md` node by node, each in its own block: operator, parent and children, clause, type, claim and red-flag mark;
  - nested quotes sit at consistent offsets, for example C12 inside C11. This one runs in CI, which has no policy text.

  On a machine with the pinned page (not CI, D-014), two more checks run: `check_tree(v0, policy)` is empty, and a rebuild is byte-identical.
- **`extract.py`:** answers from a stubbed model, with no network:
  - a good one;
  - a paraphrased clause, an ambiguous clause, and a heading joined to part of the next line;
  - a malformed tree, two JSON objects, a missing type, and an answer cut off mid-way;
  - the raw answer kept;
  - the comparison's flags.
- **`verify_cli.py`,** on the fixture policy with scripted answers:
  - a full session, a resumed one, `--redo`, closed input, and a rejection that needs a reason;
  - a changed claim, type, clause, red-flag mark, operator, child order or policy text voids exactly the sign-offs it should, and blocks the freeze;
  - the coverage rule, the committed v0 passing every row of the table, and the table equal to `SCENARIOS` (a changed status in the table is caught);
  - the freeze: every sign-off attached in node order, the recorded hash, a refreeze, and a change refused, including a red-flag change alone;
  - `check_frozen` catching an edited claim, an edited span, changed red flags, an edited or missing sign-off record, a missing sign-off, or a tree with no `frozen.json` entry;
  - the command line end to end: `sign` refused once frozen, and `check` reporting a refused rebuild.
- **`routing.py`:**
  - a request for each automatable leaf;
  - an error, never `None`, for a `JUDGMENT`, internal or unknown node, a missing request, or another tree version;
  - every kind of mismatch `check_requests` reports;
  - the type rule is Track C's own;
  - a malformed requests file is refused;
  - v1's requests cover exactly its automatable leaves, and every frozen tree has a request per automatable leaf;
  - no request mentions a denial.
