# Failure taxonomy

A living log of how PolicyLens fails, **appended weekly** rather than written at the end (PLAN.md §11). Target: at least 8 entries by Week 9.

Each entry needs a real example (a case ID and span), the stage where the failure starts, and what we did about it. A failure we found and could not fix is still an entry.

## Entry format

```
### F-NNN: Short name
- Found: YYYY-MM-DD, by whom, on which split (dev only; never holdout outside the scheduled reads)
- Stage: retrieval | span extraction | stage 1 | stage 2 | aggregation | data/generator
- Example: case <id>, criterion <id>, span "<quote>"
- Effect: false approval | false hold | misread citation | wrong-patient citation | other
- Frequency: n / N on <split>
- Response: fix, mitigation, or "open"
```

## Expected failure families

These come from the plan and literature. Each one becomes an entry once we observe it.

- Negation misread ("denies radiculopathy" read as radiculopathy present)
- Vague or partial duration counted as complete ("started PT", "referred to PT in March")
- Near-miss support that passes stage 2
- Note contradicts the structured record
- Evidence buried in copied-forward text
- Criterion not documented, but care happened (fragmented care, terse notes)
- Offset drift after a text transform
- Generator text disagrees with its own manifest (silver label error)

## Entries

*None yet. The first entries are expected with the Week 7 baseline.*
