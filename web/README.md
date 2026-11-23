# Review report (A11.1, from the A8.2 wireframe)

**Status (Nov 23):**
- **A11.1 is built:** the review report, rendered from a logged run's decisions on tree v1. The FastAPI service (`policylens/api/app.py`, A10.1) serves it, with a live override per rule, logged with its reason (acceptance criterion 7, D-061). See `docs/specs/review-report.md`.
- **A11.2 deploys it** on Azure Container Apps, so that a stranger can open the URL and review a case (Nov 24): `infra/`, `docs/specs/deploy.md`, D-062. The image holds `templates/` and `static/`, not `wireframe/`.

- `templates/review.html` and `static/review.css` are the page shell and its styles. `policylens/api/report.py` inlines both, so each page is one self-contained file.
- `wireframe/` holds the A8.2 mocks (Nov 1, tree v0), kept as they were. They are synthetic data only, from silver train cases, which nobody gold-labels.

## The wireframes

| File | Decision | Outcome |
|---|---|---|
| `lbp-0627d55c4a.pipeline.html` | `evals/results/2026-11-01-pipeline-v0-train5-a8.2/decisions.jsonl` on `main` | `ESCALATE` |
| `lbp-0627d55c4a.b0.html` | `evals/results/2026-11-01-b0-v0-train5-a8.2/decisions.jsonl` on `main` | `INSUFFICIENT_DOCUMENTATION` |

- **Inputs.** Both are case `lbp-0627d55c4a` from Track B's `data/cases/dev/train.jsonl` (`track-b` 185f9ff), on tree v0.
- **Command.** Rendered with:
  ```bash
  uv run python -m policylens.api.report --decisions <decisions.jsonl> --cases <train.jsonl> \
      --case-id lbp-0627d55c4a --tree data/criteria/criteria_tree.v0.json \
      --red-flags data/criteria/red_flags.v0.json --out web/wireframe/lbp-0627d55c4a.<run>.html
  ```
- **The records requests** still read "Records showing: \<claim\>". That's the v0 text, until Track C switches to `criteria/routing.py` (A8.1) in C10.1.
