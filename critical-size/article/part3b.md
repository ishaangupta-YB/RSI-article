### Is recursion itself worth anything?

This is the question the whole field argues about, and the reason for the frozen runs. In them the agent improves, but my original `improve()` does all the rewriting for ever. In the recursive runs each new version writes the next. The gap between the two is what recursion adds.

I predicted that it adds nothing. [The strictest study I know](https://arxiv.org/abs/2612.04773) had found that, and so had my own warm-up project.

On the judge's kinds of tasks I looked right. The gap was @@rec_judge@@ points. Then I opened the sealed exam, and there the recursive agents were ahead for all five brains above the line, by @@rec_min@@ to @@rec_max@@ points. By the rule I had written down beforehand, my prediction failed.

I did not trust it. The rule counts brains, and each brain had only three lines of each kind. A stricter test counts lines. If recursion did nothing, a gap this large in either direction would still turn up about once in 15 tries. So I wrote down a new prediction and started 60 fresh lines, with new tasks and a larger exam.

@@FRESH@@

One detail may explain it. Most of the improved agents did change their own `improve()`, and they mostly changed its wording. They were also given a real tool for the job, a practice test for their children before release. In @@births@@ births it was used @@trials@@ times, all by GLM. In the 240 births of the new recursive lines it was used 7 times. Recursion may have paid nothing here because the agents hardly tried.

There was a more direct way to ask. I took the rewriting code out of nine improved agents, three each from DeepSeek, GLM and Gemma 4 26B, and set it against the rewriting code I wrote on day one. Both got the same parents, the same brain and the same tasks, 144 tries in all. Children of the evolved rewriters solved @@c_evo@@ of the judge's tasks and children of mine solved @@c_seed@@. The difference is @@c_gap@@ points, with a 95% interval from @@c_lo@@ to @@c_hi@@. The agents had become much better solvers and not measurably better rewriters. I had predicted that, and it is the most direct reason I have for why recursion did not pay.

{{fig:improver|Did rewriting make a better rewriter?|Average score of the children on the judge's tasks, 12 tries per dot, 95% intervals. The evolved code looks better with DeepSeek and GLM and worse with Gemma. All six pairs of intervals overlap, and it evens out overall.}}

### Does it take off?

No. @@first1@@ of everything the improved agents gained came from the very first rewrite, and @@first3@@ from the first three. After that they mostly shuffled things around.

Von Neumann's sentence has two halves. Below the critical size the process is degenerative, and I saw that clearly. Above it the process "can become explosive", and I did not see that at all. It jumped once and stopped.

I think the reason is visible in the code. The agents had one great idea to find. Once they had it, the next improvement would have needed a better worker, and the worker was the one thing they were not allowed to touch.

@@LONG@@

{{fig:long|Twenty-four rewrites instead of eight|Average share of the judge's tasks solved, three lines per curve. A line that died counts as zero from then on.}}

### The scorecard

I wrote these five down [before the main run](https://github.com/ishaangupta-YB/RSI-article/blob/claude/quirky-franklin-er12ss/critical-size/PREREGISTRATION.md).

| Prediction | Result |
|---|---|
| Without a judge, stronger brains gain more, and weak ones lose or die out | Right. Rank correlation @@p1_r@@ |
| A judge helps on average | Right. It is worth @@p2@@ points, 95% interval @@p2_lo@@ to @@p2_hi@@ |
| Recursion adds nothing on the sealed exam | Wrong by my own rule in the main run, @@p3@@ points, 95% interval @@p3_lo@@ to @@p3_hi@@ |
| Gains carry over to sealed kinds, but shrink | Right. @@p4_gain@@ points on the judge's kinds, @@p4_exam@@ on the sealed ones |
| Most of the gain comes early | Right. @@p5@@ in the first three of eight calls |

The other four came later, so they deserve less credit. I wrote the first three [while the main run was going](https://github.com/ishaangupta-YB/RSI-article/blob/claude/quirky-franklin-er12ss/critical-size/PREREGISTRATION_2.md), after I had seen its first 54 births. I wrote the last one [when most of the main results were in](https://github.com/ishaangupta-YB/RSI-article/blob/claude/quirky-franklin-er12ss/critical-size/PREREGISTRATION_3.md). In each case I committed the prediction before the new runs began. The skill row also counts the main brains, which were already running.

| Later prediction | Result |
|---|---|
| Skill predicts the gain better than size does | Right, but not by much. Rank correlation @@pA_s@@ for skill and @@pA_z@@ for size, over @@pA_n@@ brains |
| Evolved rewriters do no better than the one I wrote | Right. @@c_gap@@ points, 95% interval @@c_lo@@ to @@c_hi@@ |
| With 24 rewrites it does not take off. Calls 9 to 24 bring less than half as much per call as calls 1 to 8 | Right. @@b_late@@ points per call after the eighth, @@b_early@@ before, with and without a judge together |
| On 60 fresh lines, the gap from recursion shrinks but stays above zero | Wrong. -0.2 points, 95% interval -4.0 to +3.6 |

Some things did not go to plan, and the full list is in the repository. I ran on a free service in its last two days, so I had to stop and restart once for speed, change some models because they were asleep, and host seven small ones myself in compressed form. @@incomplete@@ Everything I changed is dated, and I kept the discarded data.
