# What I predict, written before the main run

Written 31 December 2026, after a pilot on separate seeds (5000 and up, in `results/pilot`) and before `experiments/sweep.py` has run on seed 0.

## Question

John von Neumann argued that machines which build machines have a critical size. Below it each one builds something simpler than itself.
Above it each one can build something better, and that "can become explosive". Is there such a point for an LLM agent that rewrites itself?

## Setup

- **Agent.** One Python file, `seed/agent.py`, written by a person. It has `solve()`, which answers tasks, and `improve()`, which rewrites the whole file.
- **Worker.** `solve()` may only call Qwen2.5 Coder 0.5B, frozen, at most 3 times per task.
- **Brain.** `improve()` calls the model under test. There are 13, from 0.5B to 763B parameters, listed in `brains.json`. All get the same settings, with low or no thinking.
- **Budget.** A line gets 8 brain calls. That is all it ever gets.
- **Ways of living.** `unjudged`: every child replaces its parent. A line dies when its file no longer loads or its `improve()` can no longer hand back a file.
  `judged`: a child must pass that same check and beat its parent on 65 hidden tasks (paired sign test, z of at least 1.28). `frozen`: judged, but the seed's `improve()` does all the rewriting.
- **Tasks.** Reasoning Gym, split by kind. The agent sees failures from the open kinds. The judge uses other kinds. The sealed kinds appear only in the final exam.
- **Size.** 13 brains x 3 ways x 3 replicates = 117 lines. More replicates only for all cells at once.

## Measures

- **Gain.** Score of the last version minus score of the seed, on the line's 65 judge-kind tasks. A version that does not load scores 0.
- **Exam gain.** The same difference on 132 sealed-kind tasks, run once at the end on every final version.
- **Skill of a brain.** Share of 38 fresh tasks, one per family, that the brain solves when it writes one program per task itself.

## Predictions

1. **There is a critical size.** Without a judge, gain rises with brain skill (Spearman, one-sided permutation p below 0.05). At least one brain has a mean gain above 10 points,
   and at least 4 brains have a mean gain of zero or less or lose most of their lines.
2. **A judge helps.** Judged gain minus unjudged gain is above zero on average over brains (95% bootstrap interval over brains).
3. **Recursion does not pay.** On the sealed exam, judged minus frozen has a 95% interval that includes zero and a mean below 5 points. I predict no direction for how this changes with skill.
4. **What is learned carries over, but shrinks.** Take the brains whose judged lines gain at least 10 points on judge kinds. Their exam gain is above zero and smaller than their gain.
5. **It still fizzles.** Among judged lines that gain at least 10 points, more than half of the total gain comes from the first 3 of the 8 brain calls.

Anything not listed here is exploratory and will be labelled so.

## Amendment, 31 December 2026, 01:57 UTC, before the final run

I stopped the first launch after 111 births, almost all in replicate 0, because of speed. The free API runs 4 requests at once, long thinking held the places, and it would not have finished
while the API is free. The stopped data are in `results/pilot/c_stopped*` and count as a pilot. In them every brain of 26B and up improved the agent and none of 12B or less did. What changed, and nothing else:

- Thinking is off for every brain that allows it. GLM 5.3 Flash only goes down to "low" and stays there.
- MiMo V2.6 Flash replaces MiniMax M3.1 Flash, which cannot go below "low" and took up to 285 seconds per call. MiniMax had improved the agent, so this swap does not favour my predictions.
- Lines run brain by brain, so that a model stays awake at the provider. All task seeds are new (`--seed 100`).

The predictions, measures and rules above stay as they were.

## Second amendment, 31 December 2026, 02:35 UTC, during the final run

The provider limits how often a free account may wake a sleeping model, and my allowance is used up. So brains now depend on what is awake or small enough to host. No result decided this.

- Gemma 4 12B replaces Gemma 3 12B, which is asleep. Gemma 3 12B had no births in this run.
- Llama 3.2 3B, Qwen3 4B and Qwen2.5 7B run on my own servers from the same open weights, in 8 bits for Llama 3.2 3B and in 4 bits for the other two.
- Lines that were interrupted go on from their last finished birth.
- With thinking off, the provider returns the whole answer of MiMo V2.6 Flash in a separate "reasoning" field and leaves the text empty. Its first 5 births were lost to that.
  They are set aside in `results/pilot/mimo_glitch.trace.jsonl`, and the client now reads the answer from where it is.
- Between about 03:00 and 03:10 UTC part of my worker servers dropped out. No score was recorded from a failed call, but to be safe every birth after 02:58:30 was discarded
  (`results/pilot/outage.trace.jsonl`) and its line went on from the birth before.

## Third amendment, 31 December 2026, 08:25 UTC, before any birth it affects

- **A fault of mine.** `improve()` had a wall limit of 3000 seconds, and waiting for a brain counted against it. When the provider was full or a server of mine had expired, the clock killed
  `improve()` before the brain had answered, and I counted that as a rewrite that failed. 30 births were lost this way: 13 in the main run (Qwen3 4B and Qwen2.5 7B), 15 in the follow-up (MiniCPM5 2B)
  and 2 in the recursion test. The limit is now ten hours. The CPU limit of 60 seconds stays, and that is what stops a runaway `improve()`.
  `experiments/void.py` takes back each of these births and every later birth of the same line, 35 in all, by the clock alone. They are in `results/pilot/waited*`, and the lines go on from the birth before.
- **An outage that did no harm.** Around 08:00 UTC my sandbox account reached its spending limit, and for a while only the worker server on this machine was left. Worker calls got slower but none failed.
  I scored all 42 scored births since 07:50 again, and one earlier slow one (`experiments/rescore.py`). All 43 came out identical, so they stay. The outage at 03:00 was handled more strictly, without such a check.
- **More brains on my own servers**, because they are still asleep at the provider: Gemma 4 12B in Google's own 4 bit build (QAT q4_0) for all its lines, and Llama 3.1 8B in 4 bits for the skill test only.

## Fourth amendment, 31 December 2026, 11:05 UTC, before any birth it affects

- **A second fault of mine.** The way to my own model servers drops a connection that is silent for five minutes, and I waited for whole replies in silence. A long reply was lost and drawn again, so only
  short replies came back. No call to those servers ever lasted longer than 297 seconds. Lost requests also went on running and blocked the servers, so Gemma 4 12B did not finish one birth in two hours.
  Replies are now streamed, and one of 321 seconds came through.
- **What I take back.** `experiments/void_cut.py` looks only at the clock. A birth goes if its brain call needed more than one try and `improve()` ran at least 300 seconds longer than the try that worked,
  and so does every later birth of its line. This touches Llama 3.2 3B, Qwen3 4B, Qwen2.5 7B and one line of Qwen2.5 Coder 7B, all below the line I found. They are in `results/pilot/cut*`, and the
  lines go on from the birth before. The provider's brains were always streamed, so the recursion test is not affected.
- I had seen the results of the births I take back. None of the judged lines among them had gained anything. So the rerun can only leave the picture as it is or make it less clean.

## Fifth amendment, 31 December 2026, 11:35 UTC

- **Gemma 4 12B is dropped, for speed alone.** It is asleep at the provider and too slow on my servers. With streaming on, five servers did not finish one of its rewrites in 26 minutes. Its 72 births would have
  taken about 15 of the 17 server hours I can still pay for. It has no births and no score, so no result could have influenced this. The main list has 12 brains instead of 13.
- The remaining hours go to Qwen2.5 7B, Llama 3.2 3B and Qwen3 4B, then to the registered follow-ups. If money runs out, whatever is unfinished is named as unfinished.

## Sixth amendment, 31 December 2026, 12:50 UTC

- My cost guard stops all hosted brains at 56 server hours. It did so at 12:37 UTC, when Qwen3 4B had one of its 72 possible births and the skill test left. I moved that stage limit to 58 so both can finish.
  The total limit of 65 hours stays. At that point every judged and frozen line of Qwen3 4B stood where it had started, so this is about completeness and not about the outcome.
