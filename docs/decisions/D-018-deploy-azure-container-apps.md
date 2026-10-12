# D-018: Deploy on Azure Container Apps

- **Status:** Accepted
- **Date:** 2026-10-12
- **Decided by:** the team

## Context
The MVP (Week 11) needs a URL a stranger can open. Of the candidate hosts:
- Render's free tier sleeps after 15 minutes.
- Fly.io no longer has a free tier.
- All three of us have activated Azure for Students: $100 of credit, no card, expiring 2027-10-12.

## Decision
- Deploy the FastAPI service and the static review report as a container on **Azure Container Apps**, under an Azure for Students subscription.
- The service serves precomputed results produced on the Track C machine. It does not run the local models.

## Alternatives considered
- **Render free tier:** simpler, but it sleeps and has no persistent filesystem.
- **Fly.io:** paid only.

## Consequences
- Any of the three accounts can host, so deployment never depends on one person.
- Set a $20 budget alert, and create no Azure resources before Week 11.
- If the deploy slips, scope-cut step 3 replaces it with Docker Compose plus a recorded demo.
