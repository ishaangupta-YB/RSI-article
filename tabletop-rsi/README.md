# Tabletop RSI

A self-improving loop small enough to rerun thousands of times, built to measure one thing: does a better improver
speed up improvement faster than improvement gets harder?

An optimizer with 56 settings tunes its own settings, and each accepted version tunes the next. Controls with equal
compute (frozen, scrambled, ungated) show what recursion adds. A swap of old and new improvers across old and new
targets separates "the tool got better" from "the problem got harder". A second loop lets free language models rewrite
the optimizer's code, with a statistical gate deciding what survives.

## What came out

- Every self-tuning loop improves and flattens. The feedback ratio is between -0.08 and 0.05. Takeoff needs more than 1.
- Of seven frozen predictions, one held fully, one held on two worlds of three, one held by its rule with tiny effects, and four failed.
- The recursion gain at G = 0.03 is matched by shuffled settings, so it does not show learned self-improvement.
- At G = 0.15 evolved improvers help 13 of 13 unseen programs, and part of that gain survives the shuffled control (exploratory).
- Rewriting the code moved capability from 2.22 to 2.97. The final champion is a better improver than the original (+0.083, 95% CI
  0.041 to 0.152) and no better than the original after self-tuning (-0.021, CI -0.050 to 0.006).
- On sealed synthetic problems the champion beats tuned CMA-ES and is level with Nelder-Mead, except on larger problems where it leads. On eight
  real tasks it is first on the four with 11 or more inputs and ordinary on the four small ones.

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
| Why shuffled settings did as well (exploratory) | `experiments/why_scrambled.py SANDBOXES` | `why_scrambled.json` |
| Shuffled improvers on foreign programs (exploratory) | `experiments/foreign_control.py SANDBOXES` | `foreign_control.json` |
| Improver effect by frontier (exploratory) | `experiments/interaction.py` | `interaction.json` |
| Did rewriting make a better improver (`PREREGISTRATION_2.md`) | `experiments/cross.py LOCAL_PROCS` | `cross.jsonl`, `cross_verdict.json` |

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
