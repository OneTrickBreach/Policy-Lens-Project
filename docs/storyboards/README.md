# Interaction Walkthrough storyboards (Week 6)

Draft for team review. These are the storyboards for the Interaction Walkthrough on Oct 20. There are three AI features, each with an A row (PolicyLens is right) and a B row (PolicyLens is wrong). Every row has exactly five panels, and each panel has a stage and guideline tag (Amershi et al., 2019) and a one-sentence tagline. One person carries the thread through all three, with Stages 6 and 7 shown between them.

## Reader and golden thread

**Dana, a utilization management (UM) nurse at a Medicare Advantage plan.** Dana is fictional; the role is the first direct stakeholder on our team map.

Why the nurse:
- The thread needs a person who overrides in one B and then sees and controls the change before the next A. In our design, the nurse is the one who overrides.
- Every nurse panel is something we actually build: the review report shows each criterion, the cited span, both verdicts, and a logged override (A11.1).
- The three B rows are the nurse's errors from our stakeholder map: a red-flag patient delayed, a near-miss accepted, a negation misread.

## The three AI features

| # | AI feature | Model output Dana acts on | Yang et al. level |
|---|---|---|---|
| 1 | Escalation triage | Which cases need a nurse, and why: approve, ask for records, or escalate with the open criterion | Level 1: fixed capability, three outcomes |
| 2 | Supporting evidence, checked twice | The chart sentence that meets each criterion, a stage-1 check (word for word, this patient's chart) and a stage-2 support verdict | Level 2: fixed capability, open-ended quotes |
| 3 | Evidence against approval | Sentences that argue against a criterion, shown beside the supporting side, each with its own check | Level 2 |

Capability is fixed between releases. The bridges show what changes when a new version ships.

## Storyboard 1: escalation triage

![Storyboard 1](png/storyboard-1-escalation-triage.png)

| Panel | Tag | Story |
|---|---|---|
| A1 | S1 / G1 | Monday, 8 a.m.: 40 lumbar MRI requests came in over the weekend. |
| A2 | S1 / G2 | PolicyLens approves 26 clear cases, asks offices for missing records on 5, and sends Dana the other 9. |
| A3 | S5 / G11 | Each case in Dana's queue names the criterion that needs a nurse, and why. |
| A4 | S2 / G4 | For the first case, it shows the surgeon's sentence: an injection depends on the MRI. *(calibration panel)* |
| A5 | S2 / G3 | Working in deadline order, Dana approves it in minutes and clears the queue by noon. |
| B1 | S3 / G6 | A patient tells the doctor, "I'm numb down there when I wipe," and the doctor writes those exact words. |
| B2 | S5 / G10 | Unsure the words mean saddle numbness, a red flag, PolicyLens does not approve; it puts the case first in Dana's queue. |
| B3 | S5 / G11 | The case shows the patient's words and why PolicyLens is unsure. *(calibration panel)* |
| B4 | S4 / G9 | Dana recognizes the red flag, marks it confirmed with one click, and approves the scan. |
| B5 | S7 / G15 | The patient is scanned that afternoon, and Dana's correction is saved as a new example. |

**Datasheet entry behind B** (proposal Appendix B.3, "Unknown"): our notes are written by an LLM in medical terms, so a patient's own words never appear in the data.

## Between storyboards 1 and 2: Stages 6 and 7

![Bridge 1 to 2](png/bridge-1-to-2.png)

**S6 / G14, S7 / G18.** Two weeks later, PolicyLens tells Dana what changed, which corrections it learned from, and that it was tested before release.

## Storyboard 2: supporting evidence, checked twice

![Storyboard 2](png/storyboard-2-supporting-evidence.png)

| Panel | Tag | Story |
|---|---|---|
| A1 | S1 / G1 | Dana opens a case escalated for one judgment call; every other criterion already has evidence. |
| A2 | S5 / G11 | It shows the policy line beside the sentence it found in the physical therapy (PT) note. |
| A3 | S1 / G2 | Two separate checks: the quote is really in this chart, and a second model agrees it supports the criterion. |
| A4 | S2 / G4 | Dana clicks the quote, sees it in the PT note, and decides to rely on it. *(calibration panel)* |
| A5 | S7 / G16 | Dana approves without reading the 40-page chart, and the office sees which sentences were used. |
| B1 | S2 / G4 | Another chart says "Began PT on Oct 8. Plan: 6 weeks." The request was sent on Oct 16. |
| B2 | S5 / G10 | PolicyLens cites it for "at least four weeks," but the second check is unsure: "check the dates." |
| B3 | S5 / G11 | The highlight shows the words it weighed: therapy began only eight days before the request. *(calibration panel)* |
| B4 | S4 / G9 | Dana marks the criterion not met with one click and types why. |
| B5 | S7 / G15 | The case goes to the plan physician with Dana's note, not approved on a near-miss; the override is logged. |

**Datasheet entry behind B** (Appendix B.2, splits): planted near-misses come from a fixed template list, such as "started PT last week," so the verifier never practiced counting the days between two dates.

## Between storyboards 2 and 3: Stages 6 and 7

![Bridge 2 to 3](png/bridge-2-to-3.png)

**S6 / G13, S7 / G17.** Dana's overrides shape the next release, and a new setting lets Dana always see the dates PolicyLens weighed.

## Storyboard 3: evidence against approval

![Storyboard 3](png/storyboard-3-evidence-against.png)

| Panel | Tag | Story |
|---|---|---|
| A1 | S5 / G11 | Dana opens a case marked "conflicting evidence" for conservative care. |
| A2 | S2 / G4 | PolicyLens shows both sides: the doctor's note says six weeks of PT, but the PT record lists two visits. |
| A3 | S1 / G2 | Each side gets its own check, and the visit record outweighs the summary line. *(calibration panel)* |
| A4 | S4 / G7 | Dana asks the office for the PT discharge note with one click; the request names the conflict. |
| A5 | S7 / G16 | The note confirms two visits, and the plan physician gets the case with both sentences side by side. |
| B1 | S2 / G4 | Another note says: "No PT. Completed 6 weeks of a home exercise program, no relief." |
| B2 | S5 / G10 | PolicyLens quotes "No PT" as evidence against conservative care, but marks it unsure. |
| B3 | S5 / G11 | It shows the whole sentence and why it is unsure: the same sentence mentions six weeks of exercise. *(calibration panel)* |
| B4 | S4 / G8 | Dana dismisses that reading with one click: a home exercise program is conservative care. |
| B5 | S7 / G15 | Dana approves, so "No PT" never reaches a physician as a reason to deny; the dismissal is logged. |

**Datasheet entry behind B** (Appendix B.3, collection): negation is planted from a fixed taxonomy as one short clause, such as "denies radiculopathy," so a negation followed by another treatment never appears.

## Checks against the Week 5 rubric

- **Every B shows Stage 4 and Stage 5.** The person recovers with G9, G9 and G8 (correct, override, dismiss); the system shows doubt (G10) and explains itself (G11) in every B.
- **No oracle, no missing human:** every row has a panel where Dana acts on the output, and every storyboard has a calibration panel.
- **Guidelines covered:** G1 to G4, G6 to G11, and G13 to G18. G5 and G12 are not used.
- **Time cues only where timing changes the story:** the clock in storyboard 1 (queue deadlines, a red flag the same day) and the calendar in storyboard 2 (the near-miss is a date).
- **Terms spelled out on first use:** utilization management (UM), physical therapy (PT).

## What these storyboards commit us to

These behaviors aren't all in PLAN.md yet. Each needs an owner's OK before Oct 20.

1. **A possible red flag that fails stage 2 escalates urgently, ahead of everything else in the queue.** It never becomes a records request (decision rules, C10.1).
2. **A low stage-2 score is shown as "unsure," never as a check,** and the report highlights the words the verifier weighed (review report, A11.1).
3. **The review report has correct, override and dismiss controls, each with a logged reason** (A11.1; the override log is acceptance criterion 7 in the draft contract).
4. **Release notes and the date setting in the bridges are envisioned deployment behavior.** In this project the verifier is retrained offline and validated on gold dev; there are no live users whose overrides feed a release.

**Contract note:** the draft specification lists criteria drafting as an AI feature too. Its user is the policy steward, not the nurse, so it doesn't fit this thread. Appendix A, Section 2 should list these three features and describe criteria drafting as offline tooling verified by a person.

## Rebuild

From the repository root:

```
uv run --no-project --python 3.12 docs/storyboards/make_storyboards.py
```

This rewrites the SVGs next to this file. The PNGs in `png/` are 2x renders of those SVGs from headless Chrome, at window size 1600×780 for storyboards and 1600×360 for bridges.
