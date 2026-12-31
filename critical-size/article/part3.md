## What happened

Across the main run and its follow-up I watched @@births@@ births. Nobody touched any of them.

### There is a line

{{fig:arms|Same seed, same budget, different brains|Points gained on hidden kinds of tasks after eight rewrites, average of three lines. Brains are sorted by how many tasks they solve themselves. The follow-up brains had no frozen runs.}}

Look at the solid blue dots first. Those are agents that rewrote themselves with a judge watching. For the weaker brains they sit on zero, and I mean exactly zero. @@bj_lines@@ lines used up their thoughts and not one improved. For the stronger brains every single line improved, @@aj_lines@@ out of @@aj_lines@@, by @@aj_min@@ to @@aj_max@@ points.

There is nothing in between. No brain lifted its agent a little.

And above the line, more brain bought nothing extra. Gemma 4 with 26 billion parameters did as well as GLM with 321 billion. DeepSeek, the largest, had the lowest average of the group.

Now the grey dots, where nobody judges. Below the line this is von Neumann's degenerative case, live. The agents got worse, and @@bu_dead@@ of @@bu_lines@@ lines died because a version could no longer produce a child.

### One idea makes the difference

I expected the line to be about coding skill in general. It is more specific than that. A script went through the code of every child, I read a good number of them, and almost everything comes down to one idea.

> Ask the worker to write a program, then run the program.

The worker can't do arithmetic or count letters. It can write a short script that does. An agent that knows this goes from about 8% to over 40% with the same worker.

{{fig:swarm|One idea separates the winners|Each child of each brain, by its score on the judge's tasks. I sorted them by reading the code automatically. The best child without the idea solves @@best_without@@.}}

Out of @@without@@ children that lack the idea, none got past @@best_without@@. The idea was never hidden. My tool description says that the worker is "decent at writing short Python programs". Every brain read that sentence every time. The strong ones acted on it almost at once. The weak ones patched the examples in front of them.

{{fig:code|Two first rewrites of the same seed|Mistral Nemo 12B. Still at 11%=3a49863af8@def solve(task@def improve;Gemma 4 26B. Up to 48%=6b5f8a338a@def solve(task@    # Attempt 2|Both brains saw the seed, the tool description and four mistakes. Left, a rule for each mistake. Right, a method for any task. The right one goes on with two fallbacks that I left out here.}}

{{fig:share|How often each brain has the idea|Births straight from the seed, where the idea is still missing.}}

Two brains spoil the simple story that size decides.

**Nemotron 3 Nano** has 33 billion parameters and had the idea once in @@nemo_of@@ births straight from the seed. It stayed below the line. **MiniCPM5** has two and a half billion and also had it once, in @@mini_of@@ such births. That one child jumped to 43%. Qwen3.5 with 9 billion may sit right on the line. It had the idea in @@q9_had@@ of @@q9_of@@ such births, but most of those children carried it out badly, and the provider switched the model off before I could finish its lines.

### It is a cliff

I also tested the brains themselves. Each one got 38 fresh tasks and wrote one program per task, with no agent around it. That gives every brain a skill score, and it lets me place the line.

{{fig:crit|A few points of skill, and everything changes|Each large dot is one brain. Across, the share of tasks it solves alone. Up, what its judged agents gained on average. The skill scores rest on 38 tasks, so the 95% margin is about 13 points either way.}}

Every brain that improved its agent solves at least @@skill_above_min@@ of the tasks alone. Every brain that didn't solves at most @@skill_below_max@@. Von Neumann's critical size, for this agent and these tasks, lies somewhere in that gap.

One dot looks odd. Llama 3.1 8B solves nothing alone. It can write the programs, but it makes them print "The final answer is 42" where the task asks for 42, and my grader takes only the bare answer. So I graded every recorded program again and forgave the extra words. Llama 3.1 8B goes from 0% to @@l8_soft@@ and Llama 3.2 3B from @@l3@@ to @@l3_soft@@. No other brain changes, and the line stays where it was.

What surprises me is the shape. Qwen3 8B solves @@q8@@ of the tasks alone. It can write exactly the kind of program its agent needs. In @@q8_of@@ births straight from the seed it never told its agent to do that, and its agent gained nothing. Skill rises gradually from brain to brain. The ability to improve does not. It is absent, and then it is there.

Skill also places the line better than size does. Nemotron has more parameters than Gemma 4 26B and sits below it on both counts.

### What the judge is worth

The judge looks harmless in the first chart. It isn't. Take two brains above the line, Gemma 4 26B and MiMo. With a judge the agents of both gained @@gemma_j@@ points on average. Without one they ended @@gemma_u@@ and @@mimo_u@@ points down, and @@fragile_dead@@ of those 6 lines died.

{{fig:fates|What the births looked like|Every birth of every brain, judged on 65 hidden tasks against its parent. "No usable file" means that the file did not load or that its improve() could not hand back a file.}}

These brains find the big idea at once. They also break things about as often as they fix them. Without a judge the first bad child undoes everything, and it only takes one. With a judge the good idea stays and the bad children disappear.

So there are really three zones. Weak brains can't improve the agent, with or without a judge. The strongest can afford to live without one, most of the time. In the middle sit capable brains that either succeed or go extinct depending on whether someone checks their work. I suspect that is where most AI systems live today.

### Does the improvement carry over?

{{fig:finals|The final exam, on kinds of tasks nobody trained on|132 tasks on grids and arithmetic. Averages of three judged agents per brain, 95% intervals over tasks. Brains whose agents never changed are left out, since they score the same as the seed.}}

Yes, and it shrinks. On the judge's kinds of tasks the improved agents solve @@ex_judge@@. On the sealed kinds they solve @@ex_sealed@@, up from @@ex_seed@@ for the seed. My own quick attempt at a program-writing agent, which I wrote by hand for comparison, gets @@ex_hand@@ there.

The average hides a split. Arithmetic works and grids don't. Agents solve @@fam_arith@@ of the simple sums and almost none of the matrix tasks. I thought I knew why. Many agents keep only the first line of the program's output, which is fine for a number and fatal for a grid. So I tested it, and @@one_bad@@ of @@one_n@@ improved agents do ruin a correct answer with two lines. But the agents that keep both lines score zero on grids as well. The real reason is simpler. The half-billion worker can't write those programs, and no scaffold can lend it a skill it doesn't have.

That is the ceiling of this whole exercise. The agent can only organise what its worker is able to do.
