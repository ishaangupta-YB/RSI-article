## My thoughts

I started this wanting to show that humans can be taken out of the loop. In a small way it worked. An agent I wrote in 40 lines was rewritten by a language model, then rewritten again by the result, and it got five times better at problems it had never seen while I did nothing.

But look at what I kept. I chose the tasks. I wrote the judge. I decided what better means and how many thoughts each line would get. And the results say that this part was not a formality. Take the judge away and @@all_dead@@ of @@all_un@@ lines died.

So I no longer think the interesting question is when humans leave the loop. They are leaving it already, one step at a time, starting with the steps that are easy to check. The question is who owns the judge, and whether that person can still tell a real improvement from a convincing one.

The cliff worries me more than anything else here. We like to imagine that we will see self-improvement coming, as a line that bends upward and gives us time to talk. In my small world there was no bend. Models got better and better at the task, and their agents got nothing from it. The next model up, everything. If the real thing has that shape, the warning won't be in the curve we are watching.

I'd like machines to do most of the improving. I think that is worth building, for the same reason Good did, because our problems are bigger than we are. I want the ruler to stay in human hands until we understand the thing being measured much better than we do now.

Good put a condition at the end of his most famous sentence, and people keep cutting it off. Von Neumann put one in the middle of his. The process can become explosive "if properly arranged". The arranging is still our job.

### Sources, code and corrections

The texts that started this were the Anthropic Institute [working paper](https://www.anthropic.com/research/working-papers/2026-04/recursive-self-improvement-and-the-pace-of-ai-progress.pdf), Google's [six patterns](https://developers.googleblog.com/self-evolving-ai-in-practice-six-emerging-enterprise-patterns/), Prime Intellect's [Prime Agent](https://www.primeintellect.ai/blog/prime-agent) and [this video](https://youtu.be/dPesXIRFC2U). The closest experiments to mine are [Waiting for Gödel](https://arxiv.org/abs/2612.06167), which swaps old and new editors, and [Self-Modification Without Self-Improvement?](https://arxiv.org/abs/2612.04773), which compares a self-rewriting improver with a fixed one. [RSIFlow](https://arxiv.org/abs/2610.21791) tried three brains on one benchmark and found that the stronger one gained more. I found no earlier study that sweeps the brain from tiny to very large with the unjudged and frozen controls at each step. If you know one, tell me and I will correct this paragraph.

Claims by labs about their own systems are their claims. I did this project with an AI system. It wrote most of the code, ran the experiments and drafted the text, and where I say I ran or read something, it often did that part under my direction. That seems worth saying in an article about AI doing research. If something here is wrong, open an issue and I will fix it with a dated note.
