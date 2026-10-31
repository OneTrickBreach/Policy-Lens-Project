# Criteria tree (A6.2; A7.1 and A8.1 build on it)

`policylens/criteria/` turns the policy `Document` (`docs/specs/ingest.md`) into a `CriteriaTree` (PLAN.md §7.2), and keeps every node's `policy_source` verbatim at its offsets (D-016). There are two ways to make a tree. Tree v0 comes from the steward's list; the LLM drafts one alongside it, for the steward to check against (D-030).

## Files (`data/criteria/`)

| File | What it is |
|---|---|
| `draft.md` | The steward's criteria list (A5.2), with the reasons for each type and claim. |
| `tree_source.v0.json` | The same list, machine-readable: nested nodes with `id`, `operator`, `clause`, and for leaves `type`, `claim` and `red_flag`. A clause is a quote, or `{"from": …, "through": …}` for a run of consecutive lines such as a group of list items. |
| `criteria_tree.v0.json` | The `CriteriaTree`, built from the source against the pinned policy. Committed. |
| `red_flags.v0.json` | `{"tree_version": "v0", "red_flags": [leaf IDs]}`. The tree schema can't mark red flags yet (D-021), so every run takes this file. |
| `drafts/` | The LLM's drafts and their comparison with v0, for the A7.1 sign-off. Not used by any run. |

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
- **Not card F1's experiment.** These drafts (samples 0–2) are input for the steward's sign-off. Card F1 (Week 9) runs `--samples 3 --sample-offset 3`: new samples 3–5 with new seeds and new cache keys, judged shuffled and anonymized. Its judges have now seen these drafts, a limitation D-030 records.
- **Validation runs** place clauses in the validation text the model saw, so "exactly once" means once there.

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
