# Experiment cards: Architecture and Tooling Seminar (Week 7)

This folder holds the team assignment "Experiment Cards for the Architecture and Tooling Seminar" (the handout is on Canvas). It contains one experiment card for each AI feature in Section 2 of our signed specification, the seminar deck, and our prep notes.

- **Seminar:** in class on **Tue Oct 27**. We present card F2 for 12 minutes, then take 3 minutes of questions.
- **Materials due:** **Thu Oct 29**, updated with the feedback from class.

**Status (Oct 28): final.** We presented card F2 in class on Oct 27, and no changes were requested there. No experiment has run yet. The decision rules were written on Oct 25, before any run, and the commit that adds this folder dates them.

**What to submit on Canvas by Thu Oct 29:** [PolicyLens_Experiment_Cards_Deck.pdf](PolicyLens_Experiment_Cards_Deck.pdf), with its [.pptx](PolicyLens_Experiment_Cards_Deck.pptx) if Canvas takes a deck. It is a 39-slide deck covering all three cards, like last week's slides submission. It holds the same content as the report-style [PolicyLens_Experiment_Cards.pdf](PolicyLens_Experiment_Cards.pdf), which can go alongside it as the detailed version.

The seminar slides ([PDF](PolicyLens_Architecture_Seminar.pdf)) are the F2 talk as presented on Oct 27. The cards were tightened after it, so those slides are not the submission.

## Files

| File | What it is |
|---|---|
| [PolicyLens_Experiment_Cards_Deck.pdf](PolicyLens_Experiment_Cards_Deck.pdf), [.pptx](PolicyLens_Experiment_Cards_Deck.pptx) | **The submission deck**, with no speaker notes. It has 9 shared slides, 8 slides per card (cover, feature and Storyboard B, candidates, split and controls, metric and slice, error analysis and rule, fallback and debt, comparison table), and 6 closing slides. Built by `make_submission_deck.py`. |
| [PolicyLens_Experiment_Cards.pdf](PolicyLens_Experiment_Cards.pdf) | The same cards as a report, in full detail. It holds three cards (F1, F2, F3), each with its 12 fields and an empty comparison table, plus the shared design, the labeling plan, the person-with-AI check, the row owners, and the changes from earlier documents. |
| [PolicyLens_Architecture_Seminar.pptx](PolicyLens_Architecture_Seminar.pptx) | The 11-slide deck for the F2 talk, with a script for each slide in the speaker notes. A [PDF copy](PolicyLens_Architecture_Seminar.pdf) is alongside. |
| [seminar-prep.md](seminar-prep.md) | Who presents which slides, the questions we're likely to get with answers, and a question bank for the peer questions we each have to ask. |
| `main.tex`, `card-f1.tex`, `card-f2.tex`, `card-f3.tex`, `closing.tex`, `references.bib` | The LaTeX sources of the cards. |
| `make_deck.py`, `make_submission_deck.py`, `img/` | The two deck generators. The submission deck reuses the seminar deck's style. `img/` holds the Storyboard B panels for F1, F2 and F3, taken from the submitted Week 6 deck. |

## The three cards at a glance

| Card | Candidates, simplest first | Storyboard B slice | Selected on |
|---|---|---|---|
| F1 Criteria-tree drafting | rule-based transcription · logistic regression · Nemotron 3 Super | broad-category clauses ("conservative management") | the fewest unfaithful slice leaves, with zero dangerous typing errors and a faithful-leaf rate ≥ 0.80 |
| **F2 Evidence citation (presented)** | zero-shot NLI · logistic regression · fine-tuned DeBERTa-v3-base · Inkling Small judge | planted near-misses ("started PT last week") | the near-miss catch rate, with support precision's Wilson lower bound ≥ 0.95 on the pipeline's spans |
| F3 Case decision | B0 rules · logistic regression · B1 · PolicyLens | compound-negation red flags ("No numbness; worsening weakness") | correct routing on the slice, with no dev-test false approval and acceptance criteria 5 and 6 |

Every rule has the same shape:
1. A **gate**: the spec's hard rules and the originator's targets.
2. A **ladder on the Storyboard B slice**: keep the simplest eligible candidate, and step up only when a more complex one beats every simpler one by McNemar's exact test.
3. A **foundation-model rule**: an LLM must also beat both the baseline and the smaller trained models on the slice.

## Follow-ups for the build (Weeks 8 and 9)

1. **Row owners**, as the cards state them:
   - baseline rows: Teja;
   - classical rows: Devadarshini;
   - deep or foundation rows: Ishan;
   - on F1 only: rules by Ishan, the LLM draft by Teja.

   This moves B0 (task C6.2) to Teja and gives Devadarshini three small logistic regressions, so PLAN §4 and §12 need a PR.
2. **The dev pools are split into train, validation and dev-test** (cards §2.2):
   - silver dev: 120 train / 40 validation / 40 dev-test;
   - gold dev: 40 validation / 40 dev-test;
   - the holdouts are unchanged.

   This affects `splits.py` (B6.4). Dev-test is opened once, for the Week 9 tables.
3. **What Track B's generator needs:**
   - compound-negation templates, in dev-test and holdout only;
   - conservative care without therapy, in every partition;
   - near-miss templates in four disjoint groups;
   - at least 40 near-miss pairs in gold dev-test, and at least 30 compound-negation cases in dev-test;
   - the generator never sees the claim text.
4. **F1 target:** accepted by Teja, as originator, on Oct 26: zero dangerous typing errors, and a faithful-leaf rate of at least 0.80.
5. **The spec's §6 says "only the stage-2 verifier is trained".** The cards read the classical models as experiment arms only. An amendment is needed only if one gets selected.
6. **Schedule.**
   - Week 8 (Nov 3) needs the baseline rows from an end-to-end pipeline, and Week 9 (Nov 10) needs every row. That pulls the aggregation, confidence and fine-tuning work (C10.1–C10.3) forward from Week 10.
   - The spec's own Oct 27 gate was missed: tree v1 frozen, all pools generated, 60 gold cases, and B0/B1 measured. The scope-cut ladder (spec §6) and the written notice to the originator (Contract Clause 4) apply. **Decided (Oct 28): keep full scope**, with no cut to 6 criteria or 80 gold cases. Put this in writing to the originator (Contract Clause 4): a short note in the team chat or an email is enough.
7. **API budget:** about 7,100 calls for the Week 9 comparisons (F1 60, F2 2,000, F3 5,000). That needs the $10 OpenRouter unlock on two accounts (E5.2).
8. **Labeling: a second, blind pass** (cards §2.6). Each gold validation and dev-test case also gets its planted spans, roles hidden, as bare claim–span pairs to label. This makes F2's near-miss slice measurable. Pipeline output is never labeled: an unmatched pipeline span counts as unconfirmed.
9. **Fragmented-care copies of the dev-test cases** (task B10.1, planned for Week 10) are needed by Week 9, for F3's acceptance-criterion-5 gate.
10. **Freeze before labeling.** Each row owner commits their rules, features and prompts before labeling any dev-test case.

## The handout's checklist

| Checklist item | Where |
|---|---|
| One card per spec §2 feature, all 12 fields | Cards §3–§5 |
| At least 3 architectures per card, each a specific model with a reason | Field 3 of each card |
| Split design, and the leakage it prevents | §2.2, and field 4 of each card |
| Decision rule written before any run, including the Storyboard B slice | §2.4, and field 10 of each card |
| Comparison table with rows, columns and units fixed, cells empty | Tables 3, 4 and 5 |
| A row owner for each architecture | Every table row; §7 |
| A scoping-condition line on every card | The blue box at the top of each card, including how the synthetic data is generated |
| Storyboard B slice, reported for every architecture | §2.5, and field 7 of each card |
| Labeling plan | §2.6, and the Labels row of each card |
| Incorporate the class feedback | §9 (none was requested; it lists what we tightened) |
| A person-with-AI check for one feature | §6 (F2) |
| One card marked as presented | F2, with the orange badge |

## Rebuild

From the repository root. Use MiKTeX's `pdflatex`, not TinyTeX, which lacks packages. Overleaf works too, with the pdfLaTeX compiler.

```
cd docs/experiment-cards
pdflatex main && biber main && pdflatex main && pdflatex main
```

Then copy `main.pdf` to `PolicyLens_Experiment_Cards.pdf`.

To rebuild the deck:

```
uv run --no-project --python 3.12 --with python-pptx==1.0.2 docs/experiment-cards/make_deck.py
```

A rebuild keeps the speaker notes already in the deck; pass `--fresh-notes` to reset them to the script's version. Any other edit made by hand in PowerPoint is overwritten, so make slide changes in `make_deck.py`.
