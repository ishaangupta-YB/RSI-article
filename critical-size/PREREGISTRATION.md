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
