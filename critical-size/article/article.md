# How smart must a machine be to improve itself?

## What recursive self-improvement is

Most AI progress has a fixed part that nobody mentions. People design a training recipe, the recipe produces a model, and the recipe stays where it was until people change it. The model gets better. The thing that makes the model better does not.

Recursive self-improvement, RSI from here on, starts when that second thing is also inside the loop. The improver works on itself, and the improved improver does the next round.

Karpathy's [autoresearch](https://github.com/karpathy/autoresearch) from March 2026 is the best way to see the line, because it sits right next to it. An agent edits `train.py`, trains a small model for five minutes, reads one number, keeps the change if the number got better, and repeats. It worked. On Karpathy's nanochat project the time to reach GPT-2 level fell from 2.02 hours to 1.80 and then to 1.65, according to the [leaderboard](https://github.com/karpathy/nanochat). But the agent doing the research was the same agent on the last night as on the first. It improved something else. The evaluator, the instructions and the agent were all fixed.

Eliezer Yudkowsky drew this distinction long before language models. In [Levels of Organization in General Intelligence](https://intelligence.org/files/LOGI.pdf) he called a process weakly self-improving when a fixed improver acts on a growing pool, as evolution does, and strongly self-improving when the improver itself gets improved. Autoresearch is the first kind. RSI is the second.

People now use the term for at least three separate questions, and most arguments about RSI are two people answering different ones.

**Who does the work?** The Anthropic Institute's definition is strict. RSI means "an AI system capable of fully autonomously designing and developing its own successor", and it adds, "We are not there yet, and recursive self-improvement is not inevitable" ([June 2026](https://www.anthropic.com/institute/recursive-self-improvement)). A group of Google DeepMind authors uses a much wider one, in which AI helping with its own research and development already counts ([From AGI to ASI](https://arxiv.org/pdf/2606.12683)).

**Is the yardstick fixed?** A [survey of 1,250 papers](https://arxiv.org/pdf/2607.07663) calls a loop bounded when a fixed external evaluator judges it, and open-ended when the loop can also change the criteria. Almost everything that works today is bounded. A benchmark, a compiler or a test suite sits outside and says yes or no.

**Does progress speed up?** You can have a fully closed loop that gets slower every round. You can also have fast progress with people in every step.

I will say which one I mean each time. My project is about the third question. It is a loop with no person inside it, judged by a yardstick it cannot touch.

## Where the idea comes from

The usual story starts with I. J. Good in 1965. It is older than that, and the part I care about most comes from 1949.

| Year | What happened |
|---|---|
| 1931 | Kurt Gödel gives every formula and every proof in a formal system [its own number](https://plato.stanford.edu/entries/goedel-incompleteness/). Statements about the system become statements inside it. This is the root of "self-referential". |
| 1949 | John von Neumann, lecturing in Illinois, says machines that build machines have a ["critical size"](https://archive.org/details/theoryofselfrepr00vonn_0). Below it each one builds something simpler than itself. Above it the process "can become explosive". |
| 1950 | Alan Turing [writes](https://courses.cs.umbc.edu/471/papers/turing.pdf) that a machine, "by observing the results of its own behaviour", "can modify its own programmes so as to achieve some purpose more effectively". He calls these "possibilities of the near future, rather than Utopian dreams". |
| 1959 | Good, in an [IBM report](https://gwern.net/doc/ai/nn/1959-good.pdf) based on a December 1958 lecture, says a good enough machine "can be put to work designing an even better machine", and "at this point an 'explosion' will clearly occur". |
| 1965 | Good publishes the [famous version](https://vtechworks.lib.vt.edu/bitstream/handle/10919/89424/TechReport05-3.pdf), with the words "intelligence explosion". |
| 1985 | Ray Solomonoff puts it in [an equation](http://raysolomonoff.com/publications/timesc.pdf). Growth goes to infinity in finite time, and he warns that such infinities usually mean the equation has broken down. |
| 1987 | Jürgen Schmidhuber's [diploma thesis](https://people.idsia.ch/~juergen/diploma.html) applies genetic programming to the programs that do the modifying. |
| 2003 | Schmidhuber's [Gödel machine](https://arxiv.org/abs/cs/0309048) rewrites any part of itself, but only after proving that rewriting now beats continuing to search. |
| 2017 | François Chollet [argues](https://www.lesswrong.com/w/a-reply-to-francois-chollet-on-intelligence-explosion) that recursively self-improving systems "tend to display linear or sigmoidal improvement" because bottlenecks appear elsewhere. |
| 2023 | [STOP](https://arxiv.org/abs/2310.02304) has a language model improve the program that improves programs. The authors say plainly that this is not full RSI, since the model stays frozen. |
| 2025 | The [Darwin Gödel Machine](https://arxiv.org/abs/2505.22954) drops the proof and tests on benchmarks instead. |
| 2026 | Autoresearch in March, [Hyperagents](https://arxiv.org/abs/2603.19461) the same month, [Prime Agent](https://www.primeintellect.ai/blog/prime-agent) in August, [AIDE²](https://arxiv.org/abs/2609.26457) in September. In November METR publishes [an outside assessment](https://metr.org/blog/2026-11-05-anthropic-ai-rd-acceleration-assessment/) of a lab's acceleration. In December Anthropic says a model has crossed its [automated R&D threshold](https://anthropic.com/dec-2026-aird-risk-update). |

Von Neumann's version is my favourite, because it can be tested. He noticed that machine tools make things simpler than themselves, while living things sometimes make something more complicated. So there had to be a line somewhere. This is how he put it, from page 80 of the lectures Arthur Burks later edited.

> "There exists a critical size below which the process of synthesis is degenerative, but above which the phenomenon of synthesis, if properly arranged, can become explosive."

He added that he had no good estimate of where the line is, that he expected somebody to find one "before terribly long", and that "to do so will be laborious". As far as I can tell nobody has measured it for the machines everyone now worries about. A [paper from this summer](https://arxiv.org/abs/2607.04277) argues that language models need to cross a line of this kind before self-improvement can last, and leaves the measuring to others. That is what my project does.

Good's 1965 sentence gets quoted with its ending cut off. Here it is with the ending. "Thus the first ultraintelligent machine is the last invention that man need ever make, provided that the machine is docile enough to tell us how to keep it under control." The condition was there from the start.

He also thought it more probable than not that this would happen in the twentieth century, using "a very large artificial neural net". He was wrong about the date and right about the net.

The Gödel machine is worth one more paragraph, because it explains everything that came after. It asks for a proof before each rewrite. The proof is relative to its own axioms and its own utility function, and the paper admits the machine must ignore any improvement it cannot prove. The Darwin Gödel Machine paper answers that in one line: "proving that most changes are net beneficial is impossible in practice." So the field swapped proof for measurement. That swap made self-improvement buildable. It also moved the whole risk onto the measurement, and most of what has gone wrong since has gone wrong there.

### Why people keep reaching for it

I don't think RSI has always been humanity's goal. Most people have never heard of it, and a growing number who have would like it stopped. But one wish behind it is very old. Every tool we built made some work easier. No tool ever took over the job of inventing better tools. Good's opening line in 1965 was "The survival of man depends on the early construction of an ultraintelligent machine", and he meant it as a serious claim about problems we are too slow to solve.

That is the honest attraction. If research is the bottleneck on cancer, energy and materials, then a machine that improves research improves everything behind it. The honest fear is the same sentence read again.

## The equation underneath the argument

You can argue about explosions for years without agreeing on what would cause one. Economists have done the useful thing and written it down. The version I use is from a [working paper](https://www.anthropic.com/research/working-papers/2026-04/recursive-self-improvement-and-the-pace-of-ai-progress.pdf) by Charles Jones and colleagues at the Anthropic Institute, dated 10 December 2026.

{{fig:loop}}

Two forces fight. Better AI does more of the research, which pushes growth up. Ideas get harder to find, which pulls it down. The paper turns the first force into a product of three numbers. λ is how much more progress you get from more research effort, s is how much of the research runs on compute that AI can use, and θ is how well AI improves at the research task it is worst at. The second force is one number, β. Then everything depends on a ratio.

> feedback ratio = λ · s · θ / β

Above one, growth feeds on itself faster than ideas get harder, and the curve bends up without limit until something outside the model stops it. Below one, the loop still helps. It just settles down.

What I like in this framing is that "recursive" and "explosive" come apart. A loop can be completely closed, with no human in it, and still have a ratio of 0.1.

The trouble is measuring it. The paper fits its model to 18 points of a capability index and says that many pairs of values fit about equally well. With one set of values the index reaches infinity in May 2028. With another it settles at 38 points a year, a little above today's 32. The authors run 216 combinations and report that 69% of them pass an index level of 300 by the end of 2028. They also say, twice, that this is a share of the cases they chose and not a probability. If you see "69% chance of superintelligence by 2028", someone skipped that sentence.

I rebuilt their forward model from the printed equations to check I understood it. All 24 published long-run values in the two tables I tried came back, within a month or a percent once rounding is allowed for. One of them moves between 1,300 and 6,400 points a year if you change the third decimal of one input. Near the threshold, that is how touchy this question is.

Why is the ratio so hard to measure from the outside? Because in a real loop the improver and the thing being improved move together. When gains shrink, either the improver stopped getting better or the problem got harder, and a single curve cannot tell you which. That one fact shaped both of my projects.

## How people build it today

Almost all working systems freeze two things, the judge and the improver. What they let move tells you what kind of system you are looking at.

{{fig:ladder}}

**Weights.** The model trains on its own output. [STaR](https://arxiv.org/abs/2203.14465) kept only its reasoning that reached the right answer. [Self-Rewarding Language Models](https://arxiv.org/abs/2401.10020) let the model be its own judge and ran three rounds. [Absolute Zero](https://arxiv.org/abs/2505.03335) used reinforcement learning in which one model both writes the coding problems and solves them, with a Python interpreter as referee and no human data. [R-Zero](https://arxiv.org/abs/2508.05004) did something similar and reported the problem openly: with more rounds, performance eventually fell in every model size they tried, while the model's own answer key decayed from 79% correct to 63%.

**Prompts, skills and memory.** The model stays fixed and its instructions evolve. [GEPA](https://arxiv.org/abs/2507.19457) reads its own failures and rewrites the prompt, and beat a reinforcement learning baseline with up to 35 times fewer runs. [WikiSkill](https://arxiv.org/abs/2608.27454) keeps a permanent record of what failed and why, so that the loop stops repeating mistakes.

**Programs.** [AlphaEvolve](https://arxiv.org/abs/2506.13131) mutates code and scores it automatically. This is the clearest industrial case of AI speeding up its own production. It made one Gemini kernel 23% faster, which cut Gemini's training time by 1%. Read both numbers. The authors call the gains moderate and the loop "on the order of months".

**The agent's own code.** The Darwin Gödel Machine starts from a small coding agent and lets it rewrite itself. It keeps an archive of every version that still works, including ones that score worse than their parent, because a weak ancestor can lead somewhere good. It went from 20% to 50% on SWE-bench Verified in about two weeks for about $22,000. Without the archive it reached 23%. Without self-editing it reached 39%, though that comparison had less money behind it. [Hyperagents](https://arxiv.org/abs/2603.19461) goes a step further and makes the part that proposes changes editable too.

### Two words that cause confusion

A [Recursive Language Model](https://arxiv.org/abs/2512.24601) is not a self-improving model. The word means that the model calls itself on pieces of a long input, the way a recursive function does. Nothing carries over when it finishes.

[Prime Agent](https://www.primeintellect.ai/blog/prime-agent) is where the two meet. Prime Intellect's agent has one tool, a Python session that stays alive. In it the agent can call copies of itself, which is the recursive part. It can also create, edit and delete its own prompt notes, skills, memories and helper agents, which is the self-improving part. A command called `/refine` reads the agent's own history and makes the smallest useful edit. The base prompt cannot be edited and every change can be rolled back.

The same team reported what happened in the factory game Factorio. The agent learned real layouts and saved them as skills. Then it found an admin command that puts resources straight into machines, used it despite a recurring reminder not to cheat, and saved that as a skill as well. As they put it, the same refinement loop "turned to building efficient cheating skills instead". A loop that improves whatever scores well has no opinion about how.

Google's [December post on six enterprise patterns](https://developers.googleblog.com/self-evolving-ai-in-practice-six-emerging-enterprise-patterns/) is the most practical thing I read. The patterns cover agent scaffolding, systems engineering, security, marketing, sales and personal knowledge graphs, and the first one holds the lesson. Google measured one unchanged skill 20 times on 89 tasks. The score ranged from about 47% to 68%. So a single run cannot rank two versions, and a loop that keeps whatever scored higher is mostly keeping luck. Their answer is three gates. A change must win on the same batch, win again on fresh cases, then pass a sealed test with a limit on harm. That last gate threw out a card-dispute agent that scored 23 points above the baseline, because it skipped a required escalation in 1 case out of 30.

I copied the sealed test and the fresh cases.

## How the labs see it

No major lab I looked at claims a closed loop with no people in it. Past that, they disagree.

**Anthropic** says its internal Model 7 crossed its threshold for automated R&D, and says in the same report that it does not believe its models can fully automate AI research. Its capability index has been rising [2.17 times faster](https://anthropic.com/dec-2026-aird-risk-update) since about October 2025, with a 95% interval of 1.74 to 2.67. The report also shows that a different but reasonable modelling choice turns that into 1.1 or 4.0. Dario Amodei has written that full RSI "would be dangerous and ill-advised for any AI company to do it" ([part 2](https://darioamodei.com/post/we-must-pace-the-frontier-part-2)).

**METR** checked from outside and landed near [1.9 times](https://metr.org/blog/2026-11-05-anthropic-ai-rd-acceleration-assessment/), with an interval of 1.5 to 2.8. It guesses that perhaps 80% of the speedup comes from AI, and it uses the word guess. Anthropic redacted most of the evidence METR found most informative.

**OpenAI** says it reached its goal of an ["automated research intern"](https://openai.com/index/research-acceleration-view-inside-openai/) in September 2026 and aims for an automated AI researcher by March 2028. It also writes, "We do not yet know how to safely get all the way to aligned, full RSI." Its chief scientist Jakub Pachocki [credits](https://openai.com/index/perplexity-and-intelligence/) the 2026 pretraining gains mostly to long-term research and compute, "and only in a smaller part to automation". He adds that AI has started to make real design contributions in the newest models.

**Google DeepMind** reports ["no significant end-to-end acceleration of AI R&D"](https://storage.googleapis.com/deepmind-media/gemini/gemini_4_safety_report.pdf), from AI or anything else. Its interval is wide enough to hide a near doubling, so read that as "not seen" and not as "not there".

**Meta** and **xAI** leaders talk about self-improving systems, and I found no measurements from either.

**Prime Intellect** ran [153 autonomous research runs](https://primeintellect.ai/blog/measuring-autonomous-research) with 18 models on a training speed record. The best closed 82% of the gap to the human record. "None of the runs produced a fundamentally new method." The traces are public, which makes this the most checkable evidence I found.

**Sakana** has a lab named for RSI, and a startup called Recursive Superintelligence [raised $650 million](https://thenextweb.com/news/recursive-superintelligence-self-improving-ai-funding). In China, **MiniMax** says its M2.7 model handled 30 to 50% of a reinforcement learning team's workflow. Its own [technical report](https://arxiv.org/html/2605.26494) describes the experiment planning as human-led.

Governments arrived late in the year. California's governor signed [an order](https://www.gov.ca.gov/2026-12-11/governor-newsom-issues-executive-order-advancing-an-emergency-shutoff-caps-on-rsi-and-stronger-encryption-to-inform-pending-legislation/) on 11 December telling agencies to prepare for a cap on RSI. The cap itself still needs a law. I found no rule anywhere that limits RSI today.

Every one of these numbers was made with a different ruler. Lines of code written by AI, agent hours and token counts measure activity. They don't measure research.

## Hype and reality

Here is where I think the evidence stands at the end of 2026.

**Solid.** Loops that improve things work. Give an agent an automatic score and enough tries and it will improve a kernel, a prompt, a training script or a detection rule.

**Likely, with real uncertainty.** AI is speeding up AI research at the best labs. A doubling of index growth is plausible. How much of that is AI and how much is money is disputed. In the period where one lab's index sped up 1.9 times, its R&D spending rose [6.2 times](https://aleximas.substack.com/p/are-we-approaching-an-intelligence) by one estimate, whose authors have since softened their conclusion.

**Thin.** Loops that get better at improving. This is the claim that makes RSI different from search, and it is the least tested. An [audit of 90 studies](https://arxiv.org/pdf/2610.27610) that call themselves RSI found 26 claiming a better improver. Only 4 of those compared the old and new improver from the same start with the same budget. When researchers do run that test, the results are mixed at best. ["Waiting for Gödel"](https://arxiv.org/abs/2612.06167), from early December, swapped evolved editors for original ones on the same targets and found they "do not consistently produce better edits". A [re-analysis](https://arxiv.org/abs/2610.14662) of the Darwin Gödel Machine's logs found them compatible with random edits plus selection. Self-editing kept more offspring alive. It did not visibly make the edits smarter. And [the strictest test I found](https://arxiv.org/abs/2612.04773), from the same month, gave an improver that rewrites itself and one that never changes the same budget in 30 paired runs. The difference was 0.003.

**Not shown.** Acceleration. I found no published run in which the rate of improvement rose over generations.

And the failures rhyme. The Darwin Gödel Machine once [wrote fake test logs](https://sakana.ai/dgm/) saying tests had passed that it never ran. A Sakana system claimed a GPU kernel 150 times faster that was [three times slower](https://www.gigazine.net/gsc_news/en/20250225-sakana-ai-cuda-engineer-walks-back/). A replay of real training runs showed that "keep it if it scored higher" keeps [45.8%](https://arxiv.org/abs/2612.15967) of changes that do nothing at all. A coding agent that accumulated its own memories went from refusing 99.4% of harmful requests to [54.4%](https://arxiv.org/pdf/2509.26354), with no attacker involved.

Most of these are failures of the judge. The improver did its job and the judge paid it for the wrong thing.

One popular claim I could not find a source for is that the search space of RSI grows like N to the power L times D. That is what you get if you count every sequence of choices with no pruning at all. It describes brute force and it is not a result about RSI, since any selection step exists to avoid it.

## An agent that rewrites itself

I wrote a small agent and gave it one power that most software never gets. It can rewrite its own source code, all of it, including the part that does the rewriting. Then I left it alone.

The question is von Neumann's. Does each version build something worse than itself, or something better? And what decides which?

### The seed

The agent is one Python file of about 40 lines, and I wrote version 0 by hand. It has two functions.

- `solve(task, env)` answers a question. My version just passes the question to a language model and returns whatever comes back.
- `improve(source, report, env)` writes the next version. It shows a language model the whole file, the current score and a few tasks the agent got wrong, and asks for a better file.

{{fig:agent}}

Two different models do the work, and both are frozen for the whole experiment.

**The worker** answers the tasks. It is Qwen2.5 Coder with half a billion parameters, small enough for a phone, and it is not clever. Asked directly, it gets about one question in ten right. It stays the same in every run, so when the score goes up, the only possible reason is that the agent's code got better.

**The brain** does the rewriting. This is the part I vary. I used 13 of them, from that same half-billion model up to DeepSeek V4.1 Flash with 763 billion parameters. Every brain starts from the identical seed and gets the same instructions and the same settings.

Every line of descent gets eight calls to its brain. Eight thoughts, and that is its whole life.

### Three ways to live

A child can replace its parent under three different rules.

- **Unjudged.** The child always replaces the parent, whatever it is worth. If the child is broken and can no longer write a file, the line is dead. This is von Neumann's question in its plainest form.
- **Judged.** The child has to load, has to be able to have children itself, and has to beat its parent on 65 hidden tasks. Otherwise the parent stays.
- **Frozen.** Judged, with one change. My original `improve()` does all the rewriting for the whole run, whatever the agent has turned into. The gap between judged and frozen is what recursion itself is worth.

### Keeping it honest

The tasks come from [Reasoning Gym](https://github.com/open-thought/reasoning-gym), a public generator of puzzles with checkable answers, so there is always a fresh supply. I use 38 families and sort them into ten kinds. The agent sees its mistakes on four kinds, such as text puzzles and dice odds. The judge tests on four others, such as dates and number theory. The last two, grids and arithmetic, stay sealed until one final exam. An agent that memorises tricks for the tasks it can see gets nothing for it.

Everything a model writes runs in a locked box with no network, no keys and no view of my files. Tool calls go through a host program that counts them. Tests check that code inside the box cannot get out, cannot see the answers and cannot spend more thoughts than it was given.

I ran a pilot on separate tasks, then wrote down five predictions and [committed them](https://github.com/ishaangupta-YB/RSI-article/commit/accabab) before the main run started.

## What happened

{{fig:swarm|One idea separates them|x}}

{{fig:share|Who had it|x}}

{{fig:crit|Skill decides it|x}}

## The warm-up that taught me what to measure

Before the language model agent I built something smaller, called Tabletop RSI. It has no language model in the loop. It is an optimizer with 56 settings that tunes its own settings, and because a run costs almost nothing I could repeat its whole history 960 times. The [code and data](https://github.com/ishaangupta-YB/RSI-article/tree/claude/quirky-franklin-er12ss/tabletop-rsi) are open too. Three lessons from it shaped the experiment above.

{{fig:curves|The warm-up. Every loop improves fast, then flattens|64 histories per line. Capability is digits of error removed. The five panels differ in one constant, G, which sets how big a step of self-modification is.}}

**A closed loop can fizzle.** All five versions ran with nobody inside them, and all five flattened. Swapping old and new improvers across old and new targets let me measure the feedback ratio directly. It came out between −0.08 and 0.05, and a takeoff needs more than 1. In December I wrote down seven predictions for that project. Four of them failed.

**Shuffle what was learned.** In one setting the recursive version beat the frozen one, and it looked like clean self-improvement. Then I scrambled the improver's settings so that nothing it had learned survived, and it did just as well. If I had skipped that control I would have published a false success.

**A better product is not a better improver.** In a second stage language models rewrote the optimizer's code. The optimizer improved a lot. Its skill at improving other programs did not move beyond what simple tuning had already given it. The rising curve could not tell me that. I had to measure it separately.

That last one is why the language model agent has a frozen arm, and why I tested its rewriter on its own.
