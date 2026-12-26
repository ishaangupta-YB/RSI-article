# Tabletop RSI

A self-improving loop small enough to rerun thousands of times, built to measure one thing: does a better improver
speed up improvement faster than improvement gets harder?

An optimizer with 56 settings tunes its own settings, and each accepted version tunes the next. Controls with equal
compute (frozen, scrambled, ungated) show what recursion adds. A swap of old and new improvers across old and new
targets separates "the tool got better" from "the problem got harder". A second loop lets free language models rewrite
the optimizer's code, with a statistical gate deciding what survives.

## Run it

```bash
pip install numpy numba scipy scikit-learn cma optuna pytest
```
```bash
python -m pytest -q tests
```
```bash
python experiments/discover.py
```

| Step | Script | Output |
|---|---|---|
| Exploration, seeds 0 to 15 | `experiments/discover.py` | `discovery_lineages.jsonl`, `transplant.jsonl` |
| Can the estimator find a planted answer | `experiments/recovery.py` | `recovery.json` |
| Which law fits | `experiments/compare_laws.py` | `laws.json` |
| Freeze the forecast | `experiments/forecast.py` | `forecast.json`, then commit it with `PREREGISTRATION.md` |
| Confirmation, seeds 100 to 163 | `experiments/confirm.py SANDBOXES` | `confirm.jsonl`, `foreign.jsonl`, `oneshot.jsonl` |
| Score the seven predictions | `experiments/analyze.py` | `verdict.json` |
| Code-rewriting loop | `experiments/evolve.py ROUNDS AGENTS` | `evolve/trace.jsonl`, `inventions/` |
| Final exam against standard optimizers | `experiments/exam.py SANDBOXES` | `exam_synthetic.jsonl`, `exam_real.jsonl` |

`SANDBOXES` can be 0 to use local cores only. Sandboxes need `SANDBOX_KEY` (E2B). The rewriting loop needs
`OPENROUTER_API_KEY` and refuses any model whose name does not end in `:free`. Every prompt and call is in
`results/llm_ledger.jsonl`.

## What keeps it honest

- The gate uses fresh problems every time. The truth is measured on problems no part of the loop sees.
- Five problem families are sealed. Only the final exam touches them.
- `confirm.py` stops if the forecast is not in git history. `analyze.py` was committed before its data arrived.
- Model-written code passes an allowlist check and runs in a separate process with no imports and no file access.
- The same machine reproduces a history exactly. Between machines, results agree to about 1e-13 at first, and long
  histories can drift apart because the search is chaotic. Compare averages, not single histories.
