# D-014: Primary policy source is Medicare LCD L34220, not a commercial guideline

- **Status:** Accepted
- **Date:** proposed 2026-10-08; accepted 2026-10-12
- **Decided by:** the team (proposed by Ishan Biswas in proposal v2)

## Context
PLAN.md §3 defaults to a UnitedHealthcare policy, and the first proposal draft used Carelon's *Imaging of the Spine* guideline. Their terms, checked on 2026-10-08, rule out our pipeline, which sends policy text to LLM APIs:

- **Carelon:** "Use of the Guidelines by any external AI entity without the express written permission of Carelon is prohibited."
- **UHC:** its imaging criteria are eviCore content marked proprietary, and the site terms forbid copying or harvesting.
- **eviCore, Aetna, Cigna, NICE:** reproduction or transmission without written consent is forbidden, or AI use needs a licence.

## Decision
Use Medicare's *Lumbar MRI* local coverage determination, LCD L34220 (Noridian, version 40, effective 2025-10-23), as the single policy source.

Pin it by SHA-256 with its retrieval date, and reference it by document ID and offsets rather than redistributing it.

## Alternatives considered
- **Carelon with written permission:** possible, but slow and uncertain before Week 2.
- **ACR Appropriateness Criteria:** these are clinical guidance rather than payer criteria, and also need permission.
- **UHC, eviCore, Aetna, Cigna:** same problem as Carelon.

## Consequences
- **Stronger framing.** Medicare Advantage plans must apply applicable LCDs in medical-necessity decisions (42 CFR §422.101(b), CMS-4201-F), so L34220 is the criteria a real MA reviewer uses in Noridian's JE/JF states.
- **The criteria change.**
  - Red flags allow imaging at once.
  - Otherwise a failed trial of conservative management lasting **at least four weeks** is required (PLAN.md's examples say six).
  - The policy never defines "conservative management", so that leaf likely types as `JUDGMENT`.
- **PLAN.md updated (2026-10-12):** §3 scope and §9.1 policy data now use L34220, the examples use its four-week rule, and policy documents are git-ignored and referenced by manifest.
- **Licensing caveat.** No copyright or reuse notice appears on the LCD text itself. A Medicare contractor wrote it, though, so public-domain status is likely but not certain. AMA-licensed CPT content on the coverage database stays out of the pipeline.
