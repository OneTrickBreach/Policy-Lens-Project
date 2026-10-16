# Interaction Walkthrough storyboards (Week 6)

Draft for team review. These are the storyboards for the Interaction Walkthrough on Oct 20. There are three AI features, each with an A row (PolicyLens is right) and a B row (PolicyLens is wrong). Every row has exactly five panels, and each panel has a stage and guideline tag (Amershi et al., 2019) and a one-sentence tagline. One person carries the thread through all three, with Stages 6 and 7 shown between them.

**Reader and golden thread:** Rosa, a utilization management (UM) nurse at a Medicare Advantage plan. Rosa and the patients (Mr. Diaz, Mr. Lee, Ms. Chen) are fictional.

## The three AI features

| # | AI feature | What the model produces | Yang et al. level |
|---|---|---|---|
| 1 | Evidence citation | The chart sentence that decides each criterion, with the date it was written | Level 2: fixed capability, open-ended quotes |
| 2 | Support check | A separate verifier's verdict on whether the cited sentence proves the criterion, with a support score | Level 1: fixed capability, three verdicts |
| 3 | Case routing | The aggregator's outcome: approve, escalate to Rosa, or request documents; red flags are approved for urgent imaging at once | Level 1: fixed capability, three outcomes |

Capability is fixed between releases. The bridges show what changes when a new version ships.

## Storyboard 1: evidence citation

![Storyboard 1](png/storyboard-1-evidence-citation.png)

| Panel | Tag | Story |
|---|---|---|
| A1 | S1 / G1 | A case arrives on Rosa's screen. One rule still needs her review. |
| A2 | S5 / G11 | For each rule, the system shows the sentence it used and the date it was written. |
| A3 | S2 / G4 | Rosa clicks the sentence to see it in the full doctor's note. *(calibration panel)* |
| A4 | S1 / G2 | Everything matches, so she approves the MRI. |
| A5 | S7 / G16 | The approval goes back to the doctor's office with each sentence and its date. |
| B1 | S2 / G4 | Mr. Diaz's records have an old note, copied and pasted from March, saying he hasn't started therapy. |
| B2 | S5 / G10 | The system reads the old note, but notices a newer note says something different, so it warns Rosa it's unsure. |
| B3 | S5 / G11 | It shows her both notes, side by side, with their dates. |
| B4 | S1 / G2 | Rosa sees the newer note says therapy is done. *(calibration panel)* |
| B5 | S4 / G9, S7 / G15 | She marks the rule as met and writes down why. |

**Datasheet entry behind B** (proposal Appendix B.3, collection): our copy-forward injection only buries the correct fact inside repeated text. It never carries an outdated sentence forward under an old date, so the pipeline never learned to prefer the newer note.

## Between storyboards 1 and 2: Stages 6 and 7

![Bridge 1 to 2](png/bridge-1-to-2.png)

**S6 / G14, S7 / G18.** Two weeks later, PolicyLens tells Rosa what changed, which corrections it learned from, and that it was tested before release.

## Storyboard 2: support check

![Storyboard 2](png/storyboard-2-support-check.png)

| Panel | Tag | Story |
|---|---|---|
| A1 | S1 / G1 | A case for Mr. Lee arrives on Rosa's screen. |
| A2 | S2 / G4 | The rule about four weeks of therapy shows the sentence "completed six weeks of physical therapy." |
| A3 | S5 / G11 | The screen shows the first check: the sentence was found in Mr. Lee's chart. |
| A4 | S1 / G2 | And the second: a separate verifier says the sentence proves the rule. *(calibration panel)* |
| A5 | S7 / G16 | Rosa approves the MRI. |
| B1 | S2 / G4 | A note says "started physical therapy last week." |
| B2 | S5 / G10 | The verifier leans toward saying this proves the rule, but its score is low, so the case goes to Rosa. |
| B3 | S5 / G11 | The screen shows the rule ("at least four weeks of therapy") next to the sentence, with the low score, so the gap is easy to see. *(calibration panel)* |
| B4 | S4 / G9, S7 / G15 | Rosa sees one week isn't four. She marks the rule as not met and writes down why. |
| B5 | S7 / G16 | She passes the case to the physician reviewer. |

**Datasheet entry behind B** (Appendix B.2, errors and noise): silver labels record what the generator meant, not what it wrote. Where a planted near-miss was labeled as support, the verifier learned to lean toward "proves."

## Between storyboards 2 and 3: Stages 6 and 7

![Bridge 2 to 3](png/bridge-2-to-3.png)

**S6 / G13, S7 / G17.** Rosa's notes shape the next release, and a new setting lets her always see the support score beside each sentence.

## Storyboard 3: case routing

![Storyboard 3](png/storyboard-3-case-routing.png)

| Panel | Tag | Story |
|---|---|---|
| A1 | S2 / G4 | Ms. Chen tells her doctor the weakness in her foot is getting worse, a red flag. |
| A2 | S5 / G11 | The system finds that sentence. |
| A3 | S2 / G3 | It approves an urgent MRI immediately. |
| A4 | S1 / G2 | Later, in the plan's audit sample of automatic approvals, Rosa sees this approval with its cited sentence. *(calibration panel)* |
| A5 | S7 / G15 | She confirms the system was right. |
| B1 | S2 / G4 | Ms. Chen's note says "no numbness; worsening weakness in her foot." |
| B2 | S5 / G10 | The system wrongly lets the "no" cover both findings, but its two ways of reading the chart disagree. |
| B3 | S2 / G3 | So instead of deciding, it sends the case to Rosa as unsure. |
| B4 | S5 / G11 | The screen shows Rosa the sentence and flags that the system's two readings disagree. *(calibration panel)* |
| B5 | S4 / G9, S7 / G15 | Rosa sees the worsening weakness is real, approves the urgent MRI, and writes down why. |

**Datasheet entry behind B** (Appendix B.3, collection): negation is planted as one short clause, such as "denies radiculopathy," so a "no" followed by a separate finding in the same sentence never appears.

## Checks against the Week 5 rubric

- **Every B shows Stage 4 and Stage 5.** The person recovers with G9 every time. The system shows doubt (G10) and explains itself (G11).
- **No oracle, no missing human:** a person acts on the output in every row, and every storyboard has a calibration panel.
- **Guidelines covered:** G1 to G4, G9 to G11, and G13 to G18. G5 to G8 and G12 are not used.
- **Time cues only where timing matters:** the clock in storyboard 3 (urgent imaging within minutes), and the dates in storyboards 1 and 2, where a date is what goes wrong.

## Open points for the team

1. **Citations need the note's date.** The `Document` schema (PLAN.md §7.2) has no date field. Storyboard 1 needs one, such as an `authored_on` date on each document, so this is a schema change for C5.4.
2. **"Two ways of reading the chart" means structural confidence:** agreement across the three extraction samples, or between sparse and dense retrieval (D-005). It never means asking a model how sure it is. A possible red flag with disagreeing readings must escalate urgently and never become a records request (decision rules, C10.1).
3. **The support score is the local verifier's probability,** not an LLM's self-reported confidence (D-005). That's why the captions say "score."
4. **The audit sample of automatic approvals is a deployment safeguard** that the proposal recommends. Our MVP has no live approvals to sample, so the walkthrough presents it as the plan's safeguard, not as something we build.
5. **The review report needs met / not-met controls with a logged reason** (A11.1). The release notes and the setting in the bridges are envisioned deployment behavior; in this project the verifier is retrained offline and validated on gold dev.
6. **Contract alignment.** The draft specification (Appendix A, Section 2) lists criteria drafting, evidence citation, and case decision with a documentation request. It should list these three features instead, since the walkthrough storyboards the specification's features.

## Rebuild

From the repository root:

```
uv run --no-project --python 3.12 docs/storyboards/make_storyboards.py
```

This rewrites the SVGs next to this file. The PNGs in `png/` are 2x renders of those SVGs from headless Chrome, at window size 1600×800 for storyboards and 1600×360 for bridges.
