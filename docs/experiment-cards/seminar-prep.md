# Seminar prep: Tue Oct 27

We present **card F2** (evidence citation with two-stage verification) for 12 minutes, then take 3 minutes of questions. The speaker notes in [the deck](PolicyLens_Architecture_Seminar.pptx) hold a short script for each slide.

## Who presents what (suggested; swap freely)

| Slides | Topic | Presenter | Time |
|---|---|---|---|
| 1–2 | Title; the feature and its Storyboard B (Mr. Park) | Teja | 2:00 |
| 3 | The four candidates and why each one | Ishan | 2:00 |
| 4 | Split design and the leakage it prevents | Devadarshini | 1:30 |
| 5 | Metric, target, and the Storyboard B slice | Ishan | 1:30 |
| 6–7 | Decision rule; the empty comparison table | Ishan | 1:30 |
| 8 | Fallback | Teja | 0:45 |
| 9 | Technical debt (Sculley) | Devadarshini | 1:30 |
| 10 | Scoping, labeling plan, person-with-AI check | Devadarshini | 0:45 |
| 11 | Questions | all | 3:00 |

Rehearse once with a timer. The handout's six required parts map to the slides as follows:

| Required part | Slide |
|---|---|
| Feature and Storyboard B | 2 |
| Candidates | 3 |
| Split design | 4 |
| Metric, target and slice | 5 |
| Decision rule and fallback | 6 and 8 |
| Technical debt | 9 |

## Questions we are likely to get, with short answers

**"Your verifier trains on the generator's labels. Isn't it learning the generator?"**
That is exactly the Storyboard B datasheet gap. Three things guard against it:
- training uses silver labels only, and the test uses hand labels;
- near-miss templates are disjoint across partitions;
- no candidate shares Gemma's model family.

The silver–gold gap is reported, not hidden.

**"Why zero-shot NLI as the baseline, not keyword rules?"**
For "does this span support this claim", off-the-shelf NLI is what citation work deploys (ALCE). B0, the keyword rules, is the baseline for the *decision*, on card F3.

**"Entanglement: if you change one input, which cells change?"**
- Reword one claim in F1, and every F2 verdict on that criterion moves, so results carry the tree version.
- Swap the verifier, and F3's threshold must be chosen again.

**"Hidden feedback loop: do Rosa's overrides become training labels?"**
No. Only escalated cases reach a person. Training on overrides would teach the verifier only from cases it already doubted, and its confident mistakes (auto-approvals) would never be corrected. Overrides become regression tests instead.

**"Undeclared consumers?"**
F3's confidence and threshold, and the review report. Also anything that compares raw scores across verifiers, which is why the model card defines the score.

**"Data dependencies that can change without notice?"**
Nemotron and Inkling are free OpenRouter models that can be retired. Their IDs are pinned and every response is cached.

**"What would make your Week 9 results stop holding?"**
Real charts (outside-clinic records, faxes, shorthand), a new LCD version, or a retired model.

**"Why not choose on the holdout? It's bigger."**
Choosing on it would bias the numbers we report from it, and we can't inspect holdout errors (D-008). So we choose on dev-test, once, and the holdout confirms the winner.

**"Forty near-miss pairs is small."**
Yes. That is why the rule uses a paired McNemar test, and defaults to the simpler model when the difference isn't clear.

**"Why should the LLM judge be there at all?"**
It is a third model family, and it tests whether a general LLM reads durations better. By the handout's rule it must beat both the baseline and the fine-tuned model on the slice, or it isn't chosen.

**"Synthetic data only: how do you know it transfers?"**
We don't, and we say so: it's a scoping condition, and the model card states it.

## Our peer questions: each of us asks at least 2, to 2 different teams

These are scored 0–3, missing class scores zero, and they replace this week's reading reflection. A question counts as substantive when it applies Sculley et al. (2015) to the card being presented. Split the teams among the three of us in the room so we don't all ask the same team.

**Templates** (fill in the team's own feature):

| Risk factor | Question |
|---|---|
| Entanglement | "If you drop *[input signal]*, which cells in your table change, and would your decision rule still pick the same model?" |
| Hidden feedback loop | "When users correct *[output]*, does that correction ever become a training label? If so, how does your model's own output shape its next training set?" |
| Undeclared consumers | "Who else reads *[output]*? If you switch to the classical row, what breaks downstream?" |
| Data dependencies | "Which input comes from another model or an external API that can change without notice? How would you notice?" |
| Changes in the world | "What change after deployment would make your Week 9 numbers stop holding?" |

**Hooks for the projects the handout names** (adapt them to what each team actually presents):
- **LiveMinutes (AMI corpus):** "Do the same speakers appear in your train and test meetings? If they do, which leakage does your split prevent, and which does it not?"
- **ValorAI (expert-reviewed Q&A as the test set):** "If VA rules change, which answers become wrong without the model changing? And did the experts who wrote the test also shape any prompt you tuned?"
- **Fooling the Flight Recorder:** "If the target tool ships a new version, do your Week 9 results still hold? Which result depends on its current behavior?"
- **Sign Language Translation Assistant:** "Are signers split by person? And if users' corrections are collected, do they feed back into training?"
- **Demand and Inventory Planning:** "Do your forecasts drive orders that change the next weeks' sales data? That's a hidden feedback loop."
- **Debug Assistant:** "If accepted suggestions become labels, the model trains on its own outputs. How do you keep rejected-but-correct cases in the data?"
