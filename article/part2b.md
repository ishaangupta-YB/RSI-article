## What happened

{{fig:curves|Every loop improves fast, then flattens|Average of 64 histories per line, with 95% bands. Capability is digits of error removed. Every world starts at 1.33.}}

**It improves itself, and it does not take off.** Starting from 1.33, the five loops reach between 1.87 and 2.26 after 30 generations. In the first five generations each step adds between 0.07 and 0.17. In the last fifteen it adds between 0.001 and 0.005. Fully closed, no human involved, and it fizzles. I had predicted that, and so would anyone who has read Chollet.

The swap says why.

{{fig:swap|The age of the improver matters less than the age of the problem|Gain from 80 tries, 16 histories per world. Blue shows work on the original optimizer, orange on one that had already improved for ten generations.}}

Look at the gap between the two lines and then at the slope of each one. A target that has already been improved for ten generations is far harder to improve, whoever does it. Changing the improver does much less. In numbers, φ/β lands between −0.08 and 0.05. An explosion needs more than 1.

### The scorecard

Here is every prediction I committed, and what the 960 new histories said.

| Prediction | Result |
|---|---|
| No explosion in any world | Right, five of five |
| Recursion helps at G = 0.03, hurts at 0.007 and 0.15 | Right on two of three. Nothing measurable at 0.007 |
| The headroom law predicts the size of the effect best | Wrong. The plain economists' law did, with an average miss of 0.013, against 0.017 for mine and 0.021 for "no effect" |
| One of my laws predicts generation 30 best | Wrong. Extending the learning curve missed by 0.044. My best law missed by 0.059 |
| Evolved improvers help foreign programs at 0.03, hurt at 0.15 | Wrong both times. No effect at 0.03 and a large gain at 0.15 |
| Real settings beat shuffled ones at 0.03 | Wrong. Shuffled did as well |
| Without a gate, the loop overstates itself more | Right by the rule I set, four of five, and the differences are tiny |

{{fig:adv|What recursion was worth, against the forecast|Recursive minus frozen, same seeds. Hollow markers were committed before the runs. Above zero, updating the improver paid off.}}

The forecast got the pattern of the main effect. Making the improver recursive helped in one world, hurt in another, and the frozen forecast named both. I think that is worth something. A closed loop can be worse than one that leaves the improver alone, and you can find that out from ten generations.

The misses taught me more.

### The gain that wasn't learned

At G = 0.03, recursion beat the frozen improver. That looks like a small, clean case of self-improvement. Then I shuffled the improver's settings, so that everything it had learned was scrambled, and it did just as well.

I added one more control to find out why, a single shuffle kept for the whole history. Same result. So neither learning nor fresh variety explains that gain. My reading is that the original improver was too timid, and almost any change made it bolder. I haven't tested that part.

If I had run only recursive against frozen, I would now be telling you I had shown recursive self-improvement at work.

### The skill that was

The foreign programs went the other way. Language models wrote 13 other optimizers, and I asked the evolved improvers to tune them. None had been seen before by any improver. At G = 0.15 I had predicted harm, because there the evolved improver is worse at improving its own family.

{{fig:foreign|Evolved improvers help programs they never saw|Extra gain from the generation 10 improver over the original one, 13 programs, 16 histories. Bars are 95% intervals over programs and histories.}}

It helped all 13. The average gain went from 0.09 to 0.23. When I shuffled the evolved settings, about 60% of that extra gain disappeared, 0.085 with an interval of 0.03 to 0.15. That part comes from what the improver learned. At G = 0.06 there is also a gain, but shuffled settings give nearly the same, so I don't count it.

So the same program became worse at improving itself and better at improving others. "How good is the improver" does not have one answer. It depends on what is being improved. The economists' equation gives the improver a single quality number, and in my small world that is where it breaks.

I have a guess about the reason. The loop picked improvers for being good at problems with 2 to 10 inputs. Most foreign programs have 10 to 20 settings, so tuning them looks like that kind of problem. Tuning itself means searching over 56. The data lean that way, and with 13 programs they don't settle it. I ran both follow-up controls after seeing the surprise, so treat them as leads.

### The plain baseline wins

One more run, for honesty. I took the original improver and let it spend the entire 30-generation budget in one uninterrupted search. No recursion, no gate, no restarts. It matched or beat the recursive loop in all five worlds.

{{fig:claims|What the search claims and what is true|Averages over 32 histories at generation 30. The search always overstates itself, because it reports the luckiest score it saw.}}

The gate has a price as well. Every loop thinks it is 0.2 to 0.3 better than it is. In the two slowest worlds, removing the gate raised the *true* score by 0.13, since the gate kept throwing away real improvements that were too small to prove. In the fastest world removing it cost 0.17. A strict judge is worth its price when changes are big and risky.

## The second loop, where the code changes

Tuning 56 numbers has a ceiling, because the program can only become what its settings allow. One [September paper](https://arxiv.org/abs/2609.34924) argues that a loop escapes diminishing returns only if the set of changes it can reach keeps growing. The authors say they propose the experiment and do not run it. My second loop is a small version of that idea.

{{fig:gate}}

Free language models read the champion's source code and rewrite it. The current champion tunes every rewrite. The best one must beat the champion on 1,000 fresh problems, then beat it again by a clear margin on 1,000 others, and only then replaces it. I approve nothing inside the loop. I started it for four rounds, saw that it worked, and let it continue until the day's free model quota ran out after round six.

{{fig:champ|Rewriting the code broke through the ceiling|Capability of the reigning program on 1,000 problems outside the loop. Tuning alone stalls near 2.2. The big later jumps are rewrites that passed the gate.}}

Self-tuning took the original from 1.33 to 2.22 and stalled. None of the first 13 rewrites beat that. Then four rewrites passed the gate in five rounds, and the score reached 2.97. The last two jumps were 0.13 and 0.30, so this loop was not slowing down when it stopped. Four promotions are far too few to call it acceleration.

I read the winning code, because a jump that big is how cheating usually looks. It isn't cheating. The best rewrite found a real bug in its own ancestor. The earlier version changed its step size and then used the new value to interpret samples drawn with the old one. It also learned to make its samples point in different directions, and to learn from the bad half of each pair of samples. All of these are known ideas in the field. The models recombined textbook parts and fixed each other's mistakes. They did not invent a new kind of optimizer.

You should also know what I gave them. The prompt described the test, mentioned the score of a textbook method called CMA-ES, and suggested directions, including the family of methods that won. A person set the frame. Inside it, nobody helped.
