# Other rows' operating points

Rule 5's recorded thresholds for the rows Track C doesn't own: card F2's and F3's classical rows (Track B). PolicyLens's own points stay in `decide/thresholds.py`, which is frozen with `F3/policylens`. Each row records its point here, in its own file, and freezes that file with its row (D-042). So one row's point changes no other row's files (Track B and Track C, Nov 18).

One JSON file per row, named after it (`F2-classical.json`, `F3-classical.json`), with exactly these keys:

```json
{
  "row": "F2/classical",
  "verifier": "classical-f2-v1@f8985e20270d",
  "threshold": 0.3161375661375661,
  "curve": "evals/results/2026-11-16-c10.2-risk-coverage-classical-f2-v1",
  "note": "what set the point, in a sentence"
}
```

- **`verifier`** is the model's name as the hooks give it: `classical…@<12 hex>` for a stage-2 scorer (`validate_stage2.py --scorer`, `run_eval.py pipeline --scorer`), and `baseline:classical…@<12 hex>` for card F3's system (`run_eval.py classical`). It must be config.json's `verifier` in `curve`.
- **`threshold`** is that curve's operating point, by D-055's rule (`scripts/risk_coverage.py --scorer` or `--classical`). A curve that approves nothing records no file, so its model approves nothing.
- **What `decide.thresholds.row_points` refuses:**
  - another key;
  - a name the hooks don't give;
  - a verifier that has a point in `thresholds.py`, so no file can move PolicyLens's own points;
  - a verifier recorded twice;
  - a threshold outside [0, 1].
- **What `tests/decide/test_thresholds.py` checks:** every file's threshold equals its curve's operating point, and its `row` is a row of the freeze record.
