# How smart must a machine be to improve itself?

This repository holds an article about recursive self-improvement (RSI) and two experiments behind it. The main one gives a small AI agent its own source code, lets a language model rewrite it, and measures what happens.

**Short answer, in this setup.** Agents improve themselves only when the model doing the rewriting is good enough. The change from "never" to "always" is sudden. Rewriting the rewriter brought no measurable benefit, and improvement did not take off.

## Start here

| I want to | Go to |
|---|---|
| Read the article with charts | Open `critical-size/article/page/index.html` in a browser |
| Read it as plain text | [`critical-size/article/article.md`](critical-size/article/article.md) |
| Understand the main experiment | [The experiment](#the-experiment) below |
| Check the results on my Mac | [Run it on a Mac](#run-it-on-a-mac) below |
| See the code of the agent | [`critical-size/seed/agent.py`](critical-size/seed/agent.py), 36 lines |

## What is where

| Folder | What it holds |
|---|---|
| `critical-size/` | **The main experiment**, with its data and the current article |
| `tabletop-rsi/` | The first experiment, a warm-up without a language model in the loop |
| `article/` | The first version of the article, about the warm-up |
| `replication/` | A check of the growth model in Anthropic Institute Working Paper 2026-04 |
| `research_notes/` | Notes with sources on history, labs, systems and evidence |

Inside `critical-size/`:

| Path | What it holds |
|---|---|
| `seed/agent.py` | Version 0 of the agent, written before the experiment |
| `lab/` | The machinery: tasks, the locked box for model-written code, the judge, model clients |
| `experiments/` | Scripts that run the experiment and score it |
| `results/` | All data: every run, prompt, reply and score |
| `results/versions/` | Every version of every agent, one file each |
| `results/pilot/` | Trial runs and data that were set aside, kept for checking |
| `PREREGISTRATION*.md` | Predictions with dates, and every change to the plan |
| `tests/` | 27 tests of the machinery |

Good files to open first are `results/verdict.json`, `results/verdict_recursion.json` and `results/verdict_more.json`.

## The experiment

### The question

In 1949 John von Neumann argued that machines which build machines have a "critical size". Below it, each one builds something worse than itself. Above it, the process can take off. Is there such a line for an AI agent that rewrites its own code?

### The parts

- **The agent** is one Python file. `solve()` answers puzzles. `improve()` rewrites the whole file, including `improve()` itself.
- **The worker** is a small frozen model, Qwen2.5 Coder with half a billion parameters. `solve()` may only use this model. It never changes, so a higher score has to come from better agent code.
- **The brain** is the model that does the rewriting. This is what the experiment varies, from 0.5 to 763 billion parameters.
- **The judge** scores a new version against its parent on 65 hidden puzzles.

### One round

1. The agent tries some puzzles and sees its mistakes.
2. `improve()` shows the brain the agent's code and those mistakes. The brain writes a new version.
3. The judge compares the new version with the old one.
4. The better one lives on, and the next round starts.

A run (called a "line" in the files) gets 8 calls to the brain. Each brain was run in three ways, three times each:

| Way | Rule | What it shows |
|---|---|---|
| Judged | A new version survives only if it beats its parent | Can the agent improve itself? |
| Unjudged | Every new version replaces its parent, even a broken one | What happens with nobody checking? |
| Frozen | Judged, but the original `improve()` always does the rewriting | What does recursion itself add? |

Puzzles are split by kind. The agent sees mistakes on some kinds, the judge uses others, and two kinds stay sealed until a final exam.

## Results

### 1. There is a sharp line

Skill is the share of 38 puzzles the brain solves by itself. The next two columns show points gained on the judge's puzzles, averaged over three runs.

| Brain | Billion parameters | Skill | With a judge | Without a judge | Broken without a judge |
|---|---|---|---|---|---|
| Llama 3.1 8B | 8 | 0% * | 0.0 | -5.6 | 1 of 3 |
| Llama 3.2 3B | 3.2 | 18% | 0.0 | -8.7 | 3 of 3 |
| Qwen2.5 Coder 0.5B | 0.5 | 24% | 0.0 | -3.6 | 3 of 3 |
| Qwen2.5 7B | 7.6 | 39% | 0.0 | -2.6 | 1 of 3 |
| Qwen3 4B | 4 | 58% | 0.0 | -8.7 | 3 of 3 |
| Mistral Nemo 12B | 12 | 58% | 0.0 | -4.1 | 2 of 3 |
| Qwen2.5 Coder 7B | 7.6 | 61% | 0.0 | -6.2 | 2 of 3 |
| Qwen3 8B | 8.2 | 71% | 0.0 | -1.0 | 0 of 3 |
| Nemotron 3 Nano | 33 | 71% | 0.0 | -6.2 | 1 of 3 |
| **The line falls here** | | | | | |
| Qwen3.8 27B | 27.8 | 79% | +35.4 | +23.1 | 0 of 3 |
| MiMo V2.6 Flash | not known | 79% | +35.4 | -4.6 | 3 of 3 |
| GLM 5.3 Flash | 321 | 82% | +35.4 | +20.5 | 1 of 3 |
| DeepSeek V4.1 Flash | 763 | 84% | +26.2 | +32.8 | 0 of 3 |
| Gemma 4 26B | 26 | 84% | +35.4 | -2.1 | 2 of 3 |
| Gemma 4 31B | 31 | 89% | +41.0 | +19.0 | 0 of 3 |

\* Llama 3.1 8B often adds words around a correct answer. With a more forgiving grader it reaches 66%, and the line stays in the same place.

Qwen2.5 Coder 7B, Nemotron 3 Nano and Gemma 4 31B belong to a follow-up. The other 12 are the main experiment.

### 2. One idea explains the jump

The winning agents all found the same trick. They ask the worker to write a small program, then run that program. Of 339 versions without this idea, none scored above 12.3%.

### 3. It carries over to new kinds of puzzles, but shrinks

On the sealed exam the judged agents above the line score 25% on average. Version 0 scores 5%.

### 4. Recursion brought no measurable benefit

- In 60 fresh runs, agents that could rewrite `improve()` scored 22.1% on a sealed exam. Agents that could not scored 22.3%. The gap is -0.2 points, with a 95% interval from -4.0 to +3.6.
- Rewriting code taken from nine improved agents did no better than the original in 144 tries. The gap is -0.3 points, with a 95% interval from -6.5 to +5.7.

The smaller main run had shown a lead of 3.2 points for recursion. The larger test was run to check it, and the lead did not hold up.

### 5. It did not take off

Nine judged runs got 24 calls instead of 8. They rose from 11% to 39% in the first 8 calls, then only to 43% in the next 16. Without a judge, 8 of 9 such agents broke themselves.

### The warm-up

`tabletop-rsi/` has an optimizer with 56 settings that tunes its own settings. All five versions improved and then flattened. Four of its seven predictions failed. Details are in [`tabletop-rsi/README.md`](tabletop-rsi/README.md).

## What to keep in mind

- **One setup.** One worker, one set of puzzles, one tool description. The line would move with any of them, so this does not give a number for AI in general.
- **There is a hint.** The tool description tells the brain that the worker is "decent at writing short Python programs", which points toward the winning idea.
- **A simple agent written by hand beats the evolved ones on the judge's kinds of puzzles.** `seed/coder.py` scores 49% there, and the evolved agents average 42%. On the sealed exam the order flips, 11% against 25%.
- **Small samples.** The main experiment has three runs per brain and way, and skill rests on 38 puzzles.
- **Some planned brains are missing.** Gemma 4 12B was dropped because it was too slow. Qwen3 VL 4B never ran. Qwen3.5 9B, Qwen3.5 35B and MiniCPM5 2B have unfinished runs and are left out of the table.
- **Faults were fixed during the run.** Two timing faults cost some results, which were taken back and run again. Everything is dated in the `PREREGISTRATION` files, and the old data is kept.
- **Not every prediction came first.** Five were written before the main run. Four came later, after some results were in.

## Run it on a Mac

Everything except the locked box should run directly on macOS. The box uses Linux features, so those parts need Docker. All commands below were run on Linux, including the Docker ones. They have not been run on a Mac.

| Level | What you do | Needs |
|---|---|---|
| 1 | Read the article | A browser |
| 2 | Recompute every result from the saved data | Python |
| 3 | Run the warm-up tests | Python, Apple silicon |
| 4 | Run all 27 tests of the main experiment | Docker |
| 5 | Watch an evolved agent beat the original, live | Docker and a 676 MB model |

### Get the code

```bash
git clone https://github.com/ishaangupta-YB/RSI-article.git
```
```bash
cd RSI-article
```

Run everything below from this folder.

### Level 1. Read the article

```bash
open critical-size/article/page/index.html
```

### Level 2. Recompute the results

This needs no keys, no models and no internet after the install. With [Homebrew](https://brew.sh):

```bash
brew install python@3.13
```
```bash
python3.13 -m venv .venv
```
```bash
source .venv/bin/activate
```
```bash
pip install numpy scipy markdown
```

Score the main experiment. The first command covers the five main predictions, the second the recursion test, the third the follow-ups.

```bash
python critical-size/experiments/analyze.py
```
```bash
python critical-size/experiments/analyze_recursion.py
```
```bash
python critical-size/experiments/analyze_more.py
```

Rebuild the article page from the data:

```bash
python critical-size/article/page/build.py
```

Check the replication. It should end with "24 of 24":

```bash
python replication/jones2026.py
```

These scripts write their result files again. On Linux the files came out identical, so this command printed nothing. On a Mac the last digits may differ.

```bash
git status --short
```

### Level 3. Test the warm-up

This takes about a minute and should end with "28 passed". Current numba releases have no ready-made package for Intel Macs, so use Apple silicon.

```bash
pip install numba scikit-learn cma optuna pytest
```
```bash
(cd tabletop-rsi && python -m pytest -q tests)
```

### Level 4. Test the main experiment

Install and start [Docker Desktop](https://docs.docker.com/desktop/setup/install/mac-install/), then build the image once:

```bash
docker build -t critical-size - <<'EOF'
FROM python:3.13
RUN pip install --no-cache-dir numpy pytest reasoning-gym==0.1.25
EOF
```

Run the tests. This takes a bit over a minute and should end with "27 passed". The box needs `--privileged` to build its own walls inside the container.

```bash
docker run --rm --privileged -v "$PWD":/home/user/RSI-article -w /home/user/RSI-article/critical-size critical-size python -W ignore -m pytest -q -p no:cacheprovider tests
```

Without Docker, 18 of the 27 tests fail on a Mac. That is expected.

### Level 5. Watch an evolved agent beat the original

This runs version 0 and one evolved agent on the 65 hidden puzzles of a saved run, with the real worker model. No key is needed. Install the model server and download the worker:

```bash
brew install llama.cpp
```
```bash
curl -L -o ~/Downloads/worker.gguf https://huggingface.co/Qwen/Qwen2.5-Coder-0.5B-Instruct-GGUF/resolve/main/qwen2.5-coder-0.5b-instruct-q8_0.gguf
```

Start the worker and leave it running:

```bash
llama-server -m ~/Downloads/worker.gguf -c 16384 -np 8 --port 8080
```

In a second terminal, from the `RSI-article` folder:

```bash
docker run --rm -i --privileged --add-host host.docker.internal:host-gateway -v "$PWD":/home/user/RSI-article -w /home/user/RSI-article/critical-size critical-size python -W ignore - <<'EOF'
import sys; sys.path.insert(0, ".")
from pathlib import Path
from lab import jail, loop, models, tasks
worker = models.Small(["http://host.docker.internal:8080"], slots=8, cache="/tmp/demo.sqlite")
hidden = tasks.make("judge", 10_101, 5)
for name, code in [("version 0", loop.V0), ("evolved", Path("results/versions/35d89e7f62.py").read_text())]:
    r = jail.solve(code, hidden, worker)
    print(name, sum(x["correct"] for x in r), "of", len(r))
EOF
```

In the test run this printed 8 of 65 for version 0 and 33 of 65 for the evolved agent. Expect a difference of a few puzzles, because the worker answers slightly differently on other processors. Stop the server with Ctrl+C.

### Running the whole experiment again

This is not a one-command job. It needs a provider that serves the brains, and the free access used here ends on 1 January 2027. It also needs a small code change, described in [`critical-size/README.md`](critical-size/README.md#run-it). New runs will not match the saved ones exactly, because the brains answer with some randomness.

## Credits

An AI system wrote most of the code, ran the experiments and drafted the texts, under the direction of the author. If something is wrong, please open an issue.
