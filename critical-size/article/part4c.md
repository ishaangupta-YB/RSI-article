## What this says about real RSI

A 40-line agent that solves puzzles is not a frontier lab. The exact position of the line means nothing outside my setup. Give the agent an easier job or a better tool description and it will move. What I'd carry over is the shape of what happened.

1. **Expect a cliff.** If a system needs one key idea to improve itself, progress looks like nothing at all until the model is good enough to have that idea. Then most of the gain arrives at once. A flat curve is weak evidence that the next model will be flat too.
2. **Ask what the improvement consists of.** Every successful agent here found the same idea. They discovered how to use a tool they already had. That is real progress, and it is also a one-time gain.
3. **The judge matters most in the middle.** The weakest brains can't use one and the strongest can sometimes do without. For everything between, checking each step was the difference between a gain of 35 points and extinction.
4. **Something always sets the ceiling.** Here it was the worker. A brain with 763 billion parameters hit the same wall as one with 26 billion, because the wall wasn't in the brain. In a real lab the wall might be compute, or data, or experiments that take a month.
5. **Offered tools go unused.** Every version could try out its children on practice tasks before releasing them. In @@births@@ births, @@trials@@ did, all by one brain. An ability to improve the process was sitting there and nearly everyone ignored it.

### What's next

The agent is version one of something larger, and I built it so that the next parts can be unfrozen one at a time.

- **Unfreeze the worker.** This is the step I want most, because the worker set the ceiling. I already collected the programs that the worker wrote for the best agent on 540 tasks, each with a verdict, right or wrong. That is training data. First plain fine-tuning (SFT) on the programs that worked. Then reinforcement learning (GRPO), where the reward is whether the answer checks out. The agent would then improve its own code and its own model, and the question becomes whether the two together get past the wall that stopped one alone.
- **Judge the rewriter.** My judge only asks whether a child solves more tasks. The next one should also ask whether it has better children.
- **Hand over the idea.** If a weak brain starts from an agent that already has the big idea, can it improve that? If so, the line is about discovery. If not, it is about everything.
- **Move the line on purpose.** Better tool descriptions, more examples, a longer memory of past failures. Each should shift it, and it would be good to know by how much.
- **Let someone else break it.** The code, every version of every agent, all prompts and replies, and the predictions with their dates are in [the repository](https://github.com/ishaangupta-YB/RSI-article/tree/claude/quirky-franklin-er12ss/critical-size).
