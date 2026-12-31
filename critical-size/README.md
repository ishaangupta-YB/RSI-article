# Critical size: how smart must a model be before its agent can improve itself?

A small LLM agent owns its source code. It can rewrite all of it, including the function that does the rewriting. A person wrote version 0 (`seed/agent.py`, 36 lines). After that nobody helps.

The agent answers puzzles with a frozen half-billion-parameter model, the **worker**. It rewrites itself with a second model, the **brain**, which is what this project varies, from 0.5 to 763 billion parameters.
The question goes back to John von Neumann, who argued in 1949 that machines which build machines have a "critical size". Below it each one builds something worse than itself. Above it things can take off.

The write-up is in `article/`. Open `article/page/index.html` for the version with figures.

## What came out

The current numbers are always in `results/facts.json`, `results/verdict.json` and `results/verdict_more.json`.

- **There is a line.** With a judge that only accepts better children, no agent of a weaker brain gained anything. Every agent of a stronger brain gained 12 points or more on the judge's tasks, which are of kinds the agent never sees.
- **It is a cliff.** All brains above the line solve at least 79% of the tasks alone, all below at most 71%. That stays true if the grader forgives extra words around the answer (`results/skill_lenient.json`). Above it, more parameters bought nothing extra.
- **One idea explains it.** "Let the worker write a program, then run it." No child without that idea ever solved more than 12% of the hidden tasks (`experiments/ideas.py`, exploratory).
- **Without a judge** agents of weak brains decay or die out, and so do some of the capable ones.
- **It does not take off.** Most of the gain comes from the first rewrite. With 24 calls instead of 8, nine judged lines gained 3.5 points per call up to the eighth and 0.3 after it. Eight of nine lines without a judge died (`results/lines_long.jsonl`).
- **Recursion** was not shown to pay. It beat a fixed rewriter by about 3 points on the sealed exam in the main run, and by -0.2 points (95% interval -4.0 to +3.6) in a fresh test with 60 new lines (`PREREGISTRATION_3.md`, `results/verdict_recursion.json`). All 60 of those lines did improve the agent. Rewriters taken from improved agents also did no better than the original one, -0.3 points over 144 tries (`experiments/improver.py`).

## How it works

| Part | File |
|---|---|
| The agent a person wrote | `seed/agent.py` |
| Tasks, split by kind into open, judge and sealed | `lab/tasks.py` |
| The jail for model-written code, tool limits, the tool description | `lab/jail.py`, `lab/inmate.py` |
| One family line, with or without a judge | `lab/loop.py` |
| Worker and brain clients, cache, ledger | `lab/models.py` |
| Worker servers on this machine or in E2B sandboxes | `lab/fleet.py` |

Three ways of living: `unjudged` (every child replaces its parent), `judged` (only better ones do), `frozen` (judged, but the seed's `improve()` does all the rewriting).

## Run it

**On a Mac**, follow the [main README](../README.md#run-it-on-a-mac). It covers the scoring scripts, the tests in Docker and a live demo.

**On Linux**, from this folder and as root, because the jail needs `unshare` and `setpriv`:

```bash
pip install numpy scipy markdown e2b reasoning-gym==0.1.25 pytest
```
```bash
python -m pytest -q tests
```

The scoring scripts (`analyze*.py`, `ideas.py`, `facts.py`) and `article/page/build.py` need no model, no key and no root rights.

**New runs** need two things.

- **The worker.** Serve Qwen2.5-Coder-0.5B-Instruct Q8_0 with llama.cpp and pass its address to `experiments/sweep.py` with `--urls`. The other scripts that call the worker have no such option. They read the servers that
  `python lab/fleet.py keep 8` starts in E2B sandboxes, which needs `SANDBOX_KEY`. While that process runs, it also picks up addresses listed in `/tmp/critical-size-pool.extra`.
- **The brains.** The Sybil API used here was free until 1 January 2027. For another OpenAI-compatible API, change the address in `Big.__call__` in `lab/models.py` and add an `Authorization` header in `_stream()`. The code sends no key,
  because the machine it ran on added it on the way out. Brains listed in `OWN` in `lab/fleet.py` go to self-hosted servers instead.

Use a new `--out` file, or `sweep.py` will skip the lines that are already finished.

| Step | Script | Result |
|---|---|---|
| Main run and follow-ups A and B | `experiments/sweep.py` | `lines*.jsonl`, `*.trace.jsonl`, `versions/` |
| Skill of each brain | `experiments/skill.py` | `skill.jsonl` |
| Sealed final exam | `experiments/exam.py` | `exam.jsonl` |
| Score the predictions | `experiments/analyze.py`, `analyze_more.py`, `analyze_recursion.py` | `verdict*.json` |
| Which children had the idea, what outputs they lose (exploratory) | `experiments/ideas.py`, `one_line.py` | `ideas.json`, `one_line.json` |
| Skill test graded with a more forgiving format rule (exploratory) | `experiments/skill_lenient.py` | `skill_lenient.json` |
| Numbers quoted in the article | `experiments/facts.py` | `facts.json` |
| Graded worker programs for SFT or GRPO | `experiments/harvest.py` | `worker_training_data.jsonl` |

## What to know before you trust it

- One worker, one task library, one tool description. Where the line sits will move with all three. The tool description even hints at the winning idea.
- A simple agent written by hand (`seed/coder.py`) beats the evolved ones on the judge's kinds of tasks, 49% against 42% on average. On the sealed kinds it is the other way round, 11% against 25%.
- Three lines per brain and way of living in the main run. The skill scores rest on 38 tasks each.
- "Above the line" is defined by the result, so comparisons inside that group are descriptive.
- The provider was free but unreliable. Runs were stopped and resumed, some brains were replaced because they were switched off, and seven small ones ran on my own servers, some only in part, in 4 or 8 bits. Qwen3 VL 4B was planned and never ran. All of it is dated in the amendments of
  `PREREGISTRATION.md`, `PREREGISTRATION_2.md` and `PREREGISTRATION_3.md`. Discarded data are in `results/pilot/`.
- The worker gives slightly different answers on different processors. Each question is asked once and cached, so comparisons inside a run are fair, but a rerun will differ by a task here and there.
- Every prompt and reply of every brain is in the `*.ledger.jsonl` files, and every version of every agent is in `results/versions/`.

An AI system wrote most of this code, ran the experiments and drafted the texts, under the direction of the author.
