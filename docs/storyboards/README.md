# Interaction Walkthrough storyboards (Week 6)

These are the storyboards and slide deck for the Interaction Walkthrough. The handout is "Team Assignment: Storyboards for the Interaction Walkthrough":
- **Presentation:** Tue Oct 20, 12 to 15 minutes.
- **Materials due:** Wed Oct 21, 11:30 pm.

The handout says the AI features to storyboard are the ones in Section 2 of our signed specification (Development Contract, Appendix A).

**Team Policy Lens · Project: PolicyLens**

- **Path 1:** three AI features, each storyboarded as an A and B pair, six storyboards in all.
- **AI features and their Yang et al. level:**
  - **F1, criteria-tree drafting.** Level 2: a fixed, pinned language model whose output, a drafted checklist, is open-ended.
  - **F2, evidence citation with two-stage verification.** Level 2: open-ended quotes from a fixed model; the separate verifier on top returns one of three verdicts.
  - **F3, case decision and documentation request.** Level 1: a fixed capability with three possible outcomes.
  - No feature keeps learning after deployment. Capability changes only when a tested release ships, which the bridges between storyboards show.
- **Stakeholders who appear:**
  - **Reader of every storyboard:** Rosa, the UM nurse from our stakeholder map.
  - **Also appearing:** the policy analyst (F1), the physician reviewer (F2), the PA coordinator at the doctor's office (F3), and the patients (Mr. Diaz, Mr. Lee, Mr. Park, Mr. Ruiz, Ms. Chen).
  - All of them are fictional, and every case is synthetic.

## The slide deck

[`PolicyLens_Interaction_Walkthrough.pptx`](PolicyLens_Interaction_Walkthrough.pptx) has 13 slides:

1. **First page:** team, project, path, features with Yang levels, stakeholders
2. **What PolicyLens does:** the high-level workflow, with F1 to F3 marked
3. **to 10. One slide per storyboard, A then B, with a bridge slide after storyboards 1 and 2.** Each storyboard slide carries:
   - its title (feature, and A or B) and its reader;
   - its five-sentence story;
   - the panels, with tags and short taglines;
   - the panels where a person acts on the output.

   Each B slide also names its Stage 4 and Stage 5 panels and its datasheet entry.
11. **Guideline trade-offs we made**
12. **What we changed after the Week 5 stranger test**
13. **Where each feature fails, and who catches it**

The panels are images, and the taglines are editable text. Speaker notes carry each story; the F1 slides also carry the speaking script for them.

## The three AI features

| # | AI feature (spec §2) | What the model produces | Who acts on it | Yang et al. level |
|---|---|---|---|---|
| F1 | Criteria-tree drafting | A checklist of 8 to 10 rules, each with its verbatim policy clause, a type and a claim | The policy analyst signs off every rule; Rosa decides the rules typed for judgment | Level 2 |
| F2 | Evidence citation with two-stage verification | The chart sentence for each rule, checked twice: found word for word, then judged by a separate verifier, with a support score | Rosa, on an escalated case, reads each quote in context and can override any rule | Level 2 (the verifier itself is Level 1) |
| F3 | Case decision and documentation request | Approve, send to a nurse, or request a named missing record. There is no denial outcome | Rosa works her queue; the PA coordinator answers records requests | Level 1 |

## Storyboard 1: criteria-tree drafting (F1)

![Storyboard 1](png/storyboard-1-criteria-drafting.png)

**F1 A story:** Before launch, the AI drafts Medicare's MRI policy into a checklist of rules, each quoting the policy word for word. Where the policy is vague, like “a reasonable trial,” it marks the rule for a nurse's judgment. The policy analyst checks every rule against its highlighted policy text and signs it off. When Rosa opens a case, each rule shows the policy's own words beside it. The judgment rule comes to Rosa, and the record shows she decided it.

| Panel | Tag | Tagline |
|---|---|---|
| A1 | S1 / G1 | The AI drafts the policy into quoted rules. |
| A2 | S1 / G2 | A vague rule is marked for a nurse to judge. |
| A3 | S5 / G11 | The analyst checks every rule and signs off. *(calibration panel)* |
| A4 | S2 / G4 | Rosa sees the policy's words beside each rule. |
| A5 | S7 / G16 | Rosa decides the judgment rule, on record. |

B mirrors A panel for panel: the same activity and the same sign-off screen, with the opposite outcome. No patient appears in F1; Mr. Diaz, the case a bad rule would hurt, is in the bridge that follows.

**F1 B story:** The AI drafts the rules from the policy, just as in A. One rule says “physical therapy,” but the policy beside it says “conservative management.” The analyst reads the rule against the policy and rejects it, with a reason. The AI redrafts the rule, and nothing ships until the analyst approves the correction. The checklist ships right, and no patient ever saw the bad rule.

| Panel | Tag | Tagline |
|---|---|---|
| B1 | S1 / G1 | The AI drafts the rules from the policy. |
| B2 | S5 / G11 | One rule says “physical therapy”; the policy says “conservative management.” |
| B3 | S4 / G9 | The analyst reads it against the policy and rejects it. *(calibration panel)* |
| B4 | S5 / G10 | The AI redrafts; the analyst approves the corrected rule. |
| B5 | S7 / G16 | The checklist ships right. No patient saw the bad rule. |

- **A person acts:** A3 (the policy analyst signs off) and A5 (Rosa decides the judgment rule); B3 (the analyst rejects the rule) and B4 (the analyst approves the fix).
- **Stage 4 and Stage 5 in B:** G9, the analyst rejects the rule in one click, with a reason (B3); G11, the policy's words beside the rule make the gap visible (B2); G10, nothing ships until a person approves it (B4).
- **Datasheet entry behind B** (proposal Appendix B.3, collection): our custom Synthea module records conservative care mostly as physical-therapy referrals, so “physical therapy” is exactly the narrowing the AI would make, and a therapy-only rule would have passed every development case.

## Between storyboards 1 and 2: Stages 6 and 7

![Bridge 1 to 2](png/bridge-1-to-2.png)

**S6 / G14, S7 / G18.** If a rule ever slips past sign-off, Rosa catches it, and the fix ships as checklist version 2, with every case re-run and Rosa told what changed.

This is the second catch. Mr. Diaz did six weeks of medication and home exercise but no physical therapy, so a narrow rule says not met. His chart was fine; the rule was wrong. The system can't deny, so the case goes to Rosa, who marks the rule met and writes why, and her note becomes the fix.

## Storyboard 2: evidence citation with two-stage verification (F2)

![Storyboard 2](png/storyboard-2-evidence-citation.png)

**F2 A story:** Mr. Lee's case comes to Rosa because one rule needs her judgment; the others arrive with evidence. Under the four-week rule, the system highlights the sentence it found: “completed six weeks of physical therapy.” Two separate checks: the quote is word for word in Mr. Lee's chart, and a second model agrees it proves the rule. Rosa clicks the sentence and reads it in the full note before relying on it. She decides the judgment rule and approves; the approval carries every sentence it relied on.

| Panel | Tag | Tagline |
|---|---|---|
| A1 | S1 / G1 | Mr. Lee's case needs one judgment call. |
| A2 | S2 / G4 | The four-week rule's sentence, highlighted. |
| A3 | S5 / G11 | Two checks: in his chart, and proves the rule. |
| A4 | S1 / G2 | Rosa reads the sentence in the full note. *(calibration panel)* |
| A5 | S7 / G16 | She approves; the cited sentences go along. |

**F2 B story:** Mr. Park's newest note says “started physical therapy last week.” The second check wrongly leans toward “proves the rule,” but its score is low, so the case goes to Rosa. Her screen shows the rule beside the sentence, with “found” and “proves” as separate checks and the low score. Rosa sees one week isn't four, marks the rule not met, and writes why. She passes the case to the physician reviewer, the only one who can deny.

| Panel | Tag | Tagline |
|---|---|---|
| B1 | S2 / G4 | Mr. Park: “started PT last week.” |
| B2 | S5 / G10 | The verifier leans “proves,” but scores low. |
| B3 | S5 / G11 | Rule, sentence and both checks, side by side. *(calibration panel)* |
| B4 | S4 / G9, S7 / G15 | One week isn't four: Rosa marks it not met. |
| B5 | S7 / G16 | Only a physician can deny; it goes there. |

- **A person acts:** A4 (Rosa reads the quote in its note) and A5 (she decides and approves); B4 (Rosa marks the rule not met) and B5 (she passes the case on).
- **Datasheet entry behind B** (proposal Appendix B.2, errors and noise): silver labels record what the generator meant, not what it wrote. Where a planted near-miss was labeled as support, the verifier learned to lean toward “proves.”

## Between storyboards 2 and 3: Stages 6 and 7

![Bridge 2 to 3](png/bridge-2-to-3.png)

**S6 / G13, S7 / G17.** Rosa's correction becomes a test case the next verifier must pass, and a new setting shows her the support score.

## Storyboard 3: case decision and documentation request (F3)

![Storyboard 3](png/storyboard-3-case-decision.png)

**F3 A story:** Overnight, the system sorts new MRI requests: approved, waiting for records, or waiting for a nurse. Ms. Chen's worsening foot weakness is a clear red flag, so her MRI is approved at once. Mr. Ruiz's chart shows no therapy, so instead of denying, the system asks his doctor's office for that record. Rosa's queue holds only the cases that need her, each with the open rule and why. When the office sends Mr. Ruiz's therapy record, the case re-runs and is approved.

| Panel | Tag | Tagline |
|---|---|---|
| A1 | S1 / G1 | Overnight, new requests are sorted three ways. |
| A2 | S2 / G3 | Ms. Chen's clear red flag: approved at once. |
| A3 | S5 / G11 | No therapy record: the office is asked for it. |
| A4 | S1 / G2 | Rosa's queue holds only cases needing her. *(calibration panel)* |
| A5 | S7 / G16 | The record arrives; the re-run approves. |

**F3 B story:** Ms. Chen's note says “No numbness; worsening weakness in her foot.” The system wrongly lets the “no” cover both findings, but its three readings of the chart disagree. A possible red flag never becomes a records request, so the case goes straight to Rosa, marked as one. Rosa's screen shows the sentence and says the readings disagree. Rosa sees the weakness is real, approves the urgent MRI, and writes why.

| Panel | Tag | Tagline |
|---|---|---|
| B1 | S2 / G4 | Ms. Chen: “No numbness; worsening weakness.” |
| B2 | S5 / G10 | The “no” is misread; the readings disagree. |
| B3 | S2 / G3 | Possible red flag: to Rosa, never a request. |
| B4 | S5 / G11 | Rosa sees the sentence and the disagreement. *(calibration panel)* |
| B5 | S4 / G9, S7 / G15 | Rosa approves the urgent MRI and writes why. |

- **A person acts:** A4 (Rosa works her queue) and A5 (the PA coordinator sends the record); B5 (Rosa approves the urgent MRI).
- **Datasheet entry behind B** (proposal Appendix B.3, collection): negation is planted as one short clause, such as “denies radiculopathy,” so a “no” followed by a separate finding in the same sentence never appears.

## What we changed after the Week 5 stranger test

The other team's feedback was: **“Label the diagrams properly.”** All six storyboards are new since Week 5, and each one answers that:

- Every panel has a short tagline and its guideline tag, and each storyboard opens with its reader and its written story.
- Every person is named under their figure, and every screen, note and request carries a title.
- Each row is marked A (right) or B (wrong), and the calibration panel says so.
- Our Week 5 pair, a PA coordinator facing a missed outside-clinic record, became Storyboard 3. The records request now names the exact rule, and Rosa carries the thread through all three features.

## Guideline trade-offs we made

| Trade-off | The tension | How the storyboards settle it |
|---|---|---|
| G3 vs. G10 | Act fast, or hold back when unsure? | A clear red flag is approved at once (G3); a doubtful one goes to Rosa instead (G10). |
| G2 vs. G11 | Show a score, or show the evidence? | The support score (G2) never appears without the sentence and the rule (G11), so a bare number can't invite overtrust. |
| G10 vs. G1 | Escalate more, or keep Rosa's queue short? | Every escalation costs Rosa time, so her queue says why each case is there and she works only the open rule. |
| G13 vs. G14 | Learn from Rosa, or change cautiously? | Her corrections become test cases (G13), and a new version ships only after passing them, with a notice of what changed (G14, G18). |

## Checklist against the handout

| The handout asks for | Where it is |
|---|---|
| Path, AI features, Yang level for each, stakeholders, team and project name on the first page | Slide 1; the top of this README |
| Three to five panels, one per sentence of a written story | Five panels and five story sentences per storyboard |
| A named reader | "Reader:" on every storyboard slide, and in each PNG's subtitle |
| A short tagline under each panel | Under every panel, at most about 46 characters |
| A guideline tag on every panel | Every panel; the stage is added (for example S5 / G10) |
| A panel where a person acts on the output | Named on every storyboard slide ("A person acts on the output") |
| Each B: a Stage 5 panel, a Stage 4 panel, and the datasheet entry | The footer of every B slide and PNG |
| Stages 6 and 7 between storyboards (Path 1, one reader) | The two bridge slides |
| What changed after the Week 5 stranger test | Slide 12 |
| Each storyboard's title (feature, and A or B), reader, story, then panels | Each storyboard slide, in that order |

## How the storyboards match the specification

| Storyboard | Spec Appendix A, Section 2 |
|---|---|
| 1 A2, A5 | Doubt between `TEMPORAL` and `JUDGMENT` resolves to `JUDGMENT`, which always escalates; the proposal notes the LCD never defines “a reasonable trial of conservative management” |
| 1 A3 | The policy steward checks and signs off every node before the tree is frozen |
| 1 B | A wrong type or claim is fixed at sign-off, before the tree is frozen |
| Bridge 1 | A later fix is a new tree version with a decision record, and all results are re-run |
| 2 A3 | Stage 1 (word for word, in this patient's chart) and stage 2 shown separately; a quote from another chart is dropped and logged, never shown |
| 2 B2 | Approval needs confidence above a threshold set on dev data; a low support score sends the case to the nurse |
| 2 B5, 3 A3 | No denial outcome exists; only the plan physician may deny; a missing record yields a documentation request naming the criterion |
| 3 A2, 3 B | A clearly documented red flag approves at once; a possible red flag with conflicting evidence or low confidence escalates to the nurse, never to a documentation request |

## Open points for the team

1. **Conservative care in the Synthea module (B5.1, Track B).** Storyboard 1 B and bridge 1 depend on the module planting conservative care beyond physical therapy (medication, home exercise). If it doesn't, a therapy-only rule would pass every dev case, as the B shows.
2. **"The readings disagree" is structural confidence:** agreement across the three extraction samples (D-005). It never means asking a model how sure it is.
3. **The support score is the local verifier's probability,** not an LLM's self-reported confidence (D-005).
4. **The review report (A11.1)** needs:
   - the policy clause beside each rule (acceptance criterion 3);
   - met and not-met controls with a logged reason (criterion 7).

   Rosa's note on Mr. Diaz's rule (bridge 1) is that logged reason. It is not a new feature.
5. **What is envisioned rather than built:**
   - The release notes in both bridges.
   - The support-score setting.
   - Corrections becoming verifier test cases.
   - Checklist version 2 itself is real: tree versions with decision records and full re-runs are in the spec.
6. **Counts and case numbers** in 3 A1 and 3 A4 are illustrative.

## Rebuild

From the repository root:

```
uv run --no-project --python 3.12 docs/storyboards/make_storyboards.py --png
uv run --no-project --python 3.12 --with python-pptx==1.0.2 docs/storyboards/make_deck.py
```

`make_storyboards.py` holds all the content: stories, taglines, tags, readers, datasheet entries, the stranger-test changes and the trade-offs. The first command does two things:
- It rewrites the SVGs next to this file, plus caption-free rows in `rows/` for the deck.
- With `--png`, it renders all of them to `png/` at 2x with headless Chrome or Edge. Set `CHROME` to the browser's path if it isn't found.

The second command builds the deck from `png/rows/` and the same content. Edit the stories in `make_storyboards.py`, never in the SVGs.

The submitted deck was edited by hand after the build: the team redrew most panels and rewrote Storyboard 3 A in the deck itself. Running `make_deck.py` overwrites those edits, so change the submitted deck directly.
