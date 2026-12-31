# Three follow-ups, written while the main run was going

Written 31 December 2026 at 01:35 UTC. I had seen the first 54 births of the main run, mostly from replicate 0. In them every brain of 26B and up except one had improved the agent
and none of 12B or less had. These follow-ups were not in the first plan.

**A. Is it size, or is it skill?** In the main set the small models are mostly old and the large ones new. So I add new small models and old large ones (`brains_more.json`),
with the unjudged and judged ways of living, 3 replicates, 8 brain calls. Any model that the API cannot serve is dropped before its results are seen.
*Prediction.* Over all brains, judged gain follows measured skill more closely than it follows the number of parameters (higher Spearman correlation).

**B. Does it become explosive above the critical size?** The brains `deepseek-flash`, `glm-flash` and `gemma-26b` get 24 brain calls instead of 8, judged and unjudged, 3 replicates, new task seeds.
*Prediction.* No. The average gain per call over calls 9 to 24 is less than half of that over calls 1 to 8.

**C. Did the rewriting make a better rewriter?** For the same three brains, take the `improve()` of each final judged version from the main run and the `improve()` of the seed.
Both rewrite the same parents, namely the seed and one middling version, with the same tasks shown. Every driver gets 4 tries per parent and at most 3 brain calls per try.
The middling parent is the version with the median score among all first accepted children in the judged lines of these brains.
*Prediction.* No clear difference. The 95% interval for evolved minus seed, in the mean score of the child, includes zero. A child that does not load scores 0. No child counts as the parent.

## Amendment, 31 December 2026, 02:35 UTC

The provider will not wake sleeping models for my account today. The list for A changed for that reason alone. Awake and added: Nemotron 3 Nano 30B, Qwen3.5 35B, Gemma 4 31B, Qwen3 VL 4B. Kept: Qwen3.5 9B.
Hosted by myself: MiniCPM5 2B in 8 bits, Qwen2.5 Coder 7B in 4 bits. Dropped: Granite 3B and 30B, Coder 14B, Gemma 3 27B, Qwen3 30B. Granite 3B had three finished lines without
a judge. They are set aside in `results/pilot/granite.jsonl`, and not analysed. No old large model is left, so A can show whether a new small brain does better than an old small one, but not whether an old large one keeps up.

## Second amendment, 31 December 2026, 08:25 UTC

Qwen3.5 9B (4 bits) and Qwen3 VL 4B (8 bits) now run on my own servers, because the provider keeps them asleep. The first 17 births of Qwen3.5 9B ran at the provider, so its lines are mixed.
Thinking is switched off on my servers too. MiniCPM5 2B lost 15 births to the waiting fault described in the third amendment of `PREREGISTRATION.md`.

## Third amendment, 31 December 2026, 13:40 UTC

- When my paid server hours run out, the 24-call lines go on with the one worker on this machine. It is slower, so I raised the time limit per task from 15 to 60 minutes and the wait for one worker reply from
  3 to 15 minutes. Otherwise slow hardware could count as a mistake of the agent. No scoring round of these lines had come near the old limit. The longest took six minutes, queue included.
- If the provider's free period ends before all 18 lines are done, B is reported with the number of finished, living and dead lines, separately for judged and unjudged. Dead lines finish first, so finished
  unjudged lines alone say nothing about how often lines die.
- I scored the 38 recursion-test births whose scoring had taken ten minutes or more a second time with the longer limit, from the recorded worker replies. None of the 38 changed, so the old limit had cost no agent a task there.

## Fourth amendment, 31 December 2026, 16:45 UTC

All 18 lines of B finished. The last few births were scored with the one worker on this machine. I scored the 22 births from 15:30 UTC on a second time from the recorded replies, and none changed.
Follow-up A stays incomplete. Qwen3 VL 4B never ran. Qwen3.5 9B, Qwen3.5 35B and MiniCPM5 2B have unfinished lines. The servers are off and no more runs are planned.
