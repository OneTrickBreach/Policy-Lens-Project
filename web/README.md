# Review report (A8.2 wireframe, A11.1 later)

**Status (Nov 9):** The A8.2 wireframes (Nov 1, tree v0) are the only pages so far. Planned:
- **A11.1:** the static review report, rendered from the pipeline's decisions on tree v1, with the reviewer's override and its reason logged (acceptance criterion 7);
- **A11.2:** its deploy on Azure Container Apps, so that a stranger can open the URL and review a case (Nov 24);
- **A10.1:** the FastAPI service (Nov 17), serving these pages and the PAS-shaped JSON for the same decisions (`policylens/api/pas.py`, A9.1, D-051).

- `templates/review.html` and `static/review.css` are the page shell and its styles. `policylens/api/report.py` inlines both, so each page is one self-contained file.
- `wireframe/` holds static mocks rendered from real `Decision`s (A8.2). They are synthetic data only, from silver train cases, which nobody gold-labels.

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
