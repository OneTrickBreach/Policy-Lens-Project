# Interaction Walkthrough storyboards (Week 6)

These are the storyboards and slide deck for the Interaction Walkthrough on Oct 20. The handout says the walkthrough presents the AI features named in Section 2 of our signed specification (Development Contract, Appendix A), so there is one storyboard per feature:

- F1, criteria-tree drafting;
- F2, evidence citation with two-stage verification;
- F3, case decision and documentation request.

Each storyboard has an A row (PolicyLens is right) and a B row (PolicyLens is wrong). Each row has five panels, and every panel carries a stage and guideline tag (Amershi et al., 2019) and a one-sentence tagline. One person carries the thread through all three, and Stages 6 and 7 appear between the storyboards.

**Reader and golden thread:** Rosa, a utilization management (UM) nurse at a Medicare Advantage plan. Rosa, the policy analyst and the patients (Mr. Diaz, Mr. Lee, Mr. Park, Mr. Ruiz, Ms. Chen) are fictional, and every case is synthetic.

**Slide deck:** [`PolicyLens_Interaction_Walkthrough.pptx`](PolicyLens_Interaction_Walkthrough.pptx) has 11 slides for the 15-minute slot:

1. Title
2. What PolicyLens does: the high-level workflow, with F1 to F3 marked
3. to 10. One slide per storyboard row (A, then B), with a bridge slide after storyboards 1 and 2
11. Where each feature fails, and who catches it

On the storyboard slides the panels are images and the taglines are editable text. Speaker notes carry each row's full story.

## The three AI features

| # | AI feature (spec §2) | What the model produces | Who acts on it | Yang et al. level |
|---|---|---|---|---|
| F1 | Criteria-tree drafting | A checklist of 8 to 10 rules, each with its verbatim policy clause, a type and a claim | The policy analyst signs off every rule; Rosa decides the rules typed for judgment | Level 2: fixed capability, open-ended drafts |
| F2 | Evidence citation with two-stage verification | The chart sentence for each rule, checked twice: found word for word, then judged by a separate verifier, with a support score | Rosa, on an escalated case, reads each quote in context and can override any rule | Level 2: open-ended quotes; the verifier itself is Level 1 (three verdicts) |
| F3 | Case decision and documentation request | Approve, send to a nurse, or request a named missing record. There is no denial outcome | Rosa works her queue; the PA coordinator answers records requests | Level 1: three outcomes |

Capability is fixed between releases. The bridges show what changes when a new version ships.

## Storyboard 1: criteria-tree drafting (F1)

![Storyboard 1](png/storyboard-1-criteria-drafting.png)

| Panel | Tag | Story |
|---|---|---|
| A1 | S1 / G1 | Before launch, the AI drafts Medicare's MRI policy into a checklist of rules, each quoting the policy word for word. |
| A2 | S1 / G2 | Where the policy is vague, like “a reasonable trial,” it marks the rule for a nurse's judgment. |
| A3 | S5 / G11 | The policy analyst checks every rule against its highlighted policy text and signs it off. *(calibration panel)* |
| A4 | S2 / G4 | When Rosa opens a case, each rule shows the policy's own words beside it. |
| A5 | S7 / G16 | The judgment rule comes to Rosa, and the record shows she decided it. |
| B1 | S2 / G4 | Mr. Diaz did six weeks of medication and home exercise, but no formal physical therapy. |
| B2 | S5 / G10 | The AI drafted the rule as therapy only, so it reads “not met”; the system can't deny, so the case goes to Rosa. |
| B3 | S5 / G11 | Rosa's screen shows the policy's words beside the rule: the policy asks for conservative management, not just therapy. *(calibration panel)* |
| B4 | S4 / G9 | Rosa marks the rule met for Mr. Diaz and writes why. |
| B5 | S7 / G15 | Her note reaches the policy analyst, who opens a fix to the rule itself. |

**Datasheet entry behind B** (proposal Appendix B.3, collection): our custom Synthea module records conservative care mostly as physical-therapy referrals, so a therapy-only rule passed every development case before sign-off.

## Between storyboards 1 and 2: Stages 6 and 7

![Bridge 1 to 2](png/bridge-1-to-2.png)

**S6 / G14, S7 / G18.** A week later, the fix ships as checklist version 2: every case is re-run first, and Rosa is told what changed and why.

## Storyboard 2: evidence citation with two-stage verification (F2)

![Storyboard 2](png/storyboard-2-evidence-citation.png)

| Panel | Tag | Story |
|---|---|---|
| A1 | S1 / G1 | Mr. Lee's case comes to Rosa because one rule needs her judgment; the others arrive with evidence. |
| A2 | S2 / G4 | Under the four-week rule, the system highlights the sentence it found: “completed six weeks of physical therapy.” |
| A3 | S5 / G11 | Two separate checks: the quote is word for word in Mr. Lee's chart, and a second model agrees it proves the rule. |
| A4 | S1 / G2 | Rosa clicks the sentence and reads it in the full note before relying on it. *(calibration panel)* |
| A5 | S7 / G16 | She decides the judgment rule and approves; the approval carries every sentence it relied on. |
| B1 | S2 / G4 | Mr. Park's newest note says “started physical therapy last week.” |
| B2 | S5 / G10 | The second check wrongly leans toward “proves the rule,” but its score is low, so the case goes to Rosa. |
| B3 | S5 / G11 | Her screen shows the rule beside the sentence, with “found” and “proves” as separate checks and the low score. *(calibration panel)* |
| B4 | S4 / G9, S7 / G15 | Rosa sees one week isn't four, marks the rule not met, and writes why. |
| B5 | S7 / G16 | She passes the case to the physician reviewer, the only one who can deny. |

**Datasheet entry behind B** (proposal Appendix B.2, errors and noise): silver labels record what the generator meant, not what it wrote. Where a planted near-miss was labeled as support, the verifier learned to lean toward “proves.”

## Between storyboards 2 and 3: Stages 6 and 7

![Bridge 2 to 3](png/bridge-2-to-3.png)

**S6 / G13, S7 / G17.** Rosa's correction becomes a test case the next verifier must pass, and a new setting shows her the support score.

## Storyboard 3: case decision and documentation request (F3)

![Storyboard 3](png/storyboard-3-case-decision.png)

| Panel | Tag | Story |
|---|---|---|
| A1 | S1 / G1 | Overnight, the system sorts new MRI requests: approved, waiting for records, or waiting for a nurse. |
| A2 | S2 / G3 | Ms. Chen's worsening foot weakness is a clear red flag, so her MRI is approved at once. |
| A3 | S5 / G11 | Mr. Ruiz's chart shows no therapy, so instead of denying, the system asks his doctor's office for that record. |
| A4 | S1 / G2 | Rosa's queue holds only the cases that need her, each with the open rule and why. *(calibration panel)* |
| A5 | S7 / G16 | When the office sends Mr. Ruiz's therapy record, the case re-runs and is approved. |
| B1 | S2 / G4 | Ms. Chen's note says “No numbness; worsening weakness in her foot.” |
| B2 | S5 / G10 | The system wrongly lets the “no” cover both findings, but its three readings of the chart disagree. |
| B3 | S2 / G3 | A possible red flag never becomes a records request, so the case goes straight to Rosa, marked as one. |
| B4 | S5 / G11 | Rosa's screen shows the sentence and says the readings disagree. *(calibration panel)* |
| B5 | S4 / G9, S7 / G15 | Rosa sees the weakness is real, approves the urgent MRI, and writes why. |

**Datasheet entry behind B** (proposal Appendix B.3, collection): negation is planted as one short clause, such as “denies radiculopathy,” so a “no” followed by a separate finding in the same sentence never appears.

The A row's records request follows the team's in-class sketches from Week 5: instead of denying, PolicyLens asks for the missing record, and the case is approved once it arrives.

## Checks against the Week 5 rubric

- **Every B shows Stage 4 and Stage 5.**
  - Stage 4 is G9 each time: Rosa corrects the output.
  - Stage 5 is G10 (the system holds back) and G11 (it shows why).
- **No oracle, no missing human.** A person acts in every row, and every row has a calibration panel.
- **Guidelines covered:** G1 to G4, G9 to G11, and G13 to G18. G5 to G8 and G12 are not used.
- **Time cues appear only where timing matters:** the calendar in storyboard 2 B (one week of therapy, not four) and the clock in storyboard 3 A (an urgent MRI within minutes).

## How the storyboards match the specification

| Storyboard | Spec Appendix A, Section 2 |
|---|---|
| 1 A2, A5 | Doubt between `TEMPORAL` and `JUDGMENT` resolves to `JUDGMENT`, which always escalates; the proposal notes the LCD never defines “a reasonable trial of conservative management” |
| 1 A3 | The policy steward checks and signs off every node before the tree is frozen |
| 1 B, bridge 1 | A later fix is a new tree version with a decision record, and all results are re-run |
| 2 A3 | Stage 1 (word for word, in this patient's chart) and stage 2 shown separately; a quote from another chart is dropped and logged, never shown |
| 2 B2 | Approval needs confidence above a threshold set on dev data; a low support score sends the case to the nurse |
| 2 B5, 3 A3 | No denial outcome exists; only the plan physician may deny; a missing record yields a documentation request naming the criterion |
| 3 A2, 3 B | A clearly documented red flag approves at once; a possible red flag with conflicting evidence or low confidence escalates to the nurse, never to a documentation request |

## Open points for the team

1. **Conservative care in the Synthea module (B5.1, Track B).** Storyboard 1 B depends on the module planting conservative care beyond physical therapy (medication, home exercise). If it doesn't, a therapy-only rule would pass every dev case, as the B shows.
2. **"The readings disagree" is structural confidence:** agreement across the three extraction samples (D-005). It never means asking a model how sure it is. The red-flag routing rule in storyboard 3 B is now in the spec (F3) and still has to be added to PLAN.md §5 (C10.1).
3. **The support score is the local verifier's probability,** not an LLM's self-reported confidence (D-005). That is why the captions say "score."
4. **The review report (A11.1)** needs:
   - the policy clause beside each rule (acceptance criterion 3);
   - met and not-met controls with a logged reason (criterion 7).

   Rosa's note reaching the policy analyst (1 B5) is that logged reason. It is not a new feature.
5. **What is envisioned rather than built:**
   - The release notes in both bridges.
   - The support-score setting.
   - Corrections becoming verifier test cases. In this project the verifier is retrained offline and validated on gold dev.
   - Checklist version 2 itself is real: tree versions with decision records and full re-runs are in the spec.
6. **Counts and case numbers** in 3 A1 and 3 A4 are illustrative.

## Rebuild

From the repository root:

```
uv run --no-project --python 3.12 docs/storyboards/make_storyboards.py --png
uv run --no-project --python 3.12 --with python-pptx==1.0.2 docs/storyboards/make_deck.py
```

The first command does two things:
- It rewrites the SVGs next to this file, plus caption-free rows in `rows/` for the deck.
- With `--png`, it renders all of them to `png/` at 2x with headless Chrome or Edge. Set `CHROME` to the browser's path if it isn't found.

The second command builds the deck from `png/rows/`, and takes the taglines and footers from `make_storyboards.py`, so the two never drift apart. Edit the stories there, not in the SVGs or the deck.
