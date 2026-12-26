## Tabletop RSI, a loop small enough to take apart

Here is the problem I wanted to solve. Everyone argues about whether better AI makes AI research faster than AI research gets harder. Nobody can run the experiment, since it would mean taking a 2026 model back to 2024 and measuring what it adds there. At a frontier lab you get one history and you cannot rerun it.

So I built a loop that is really recursive and costs almost nothing, where I can run the same history thousands of times.

### The simplest thing that can improve itself

The improver is an optimizer. You give it a function with some inputs, it tries inputs, sees scores, and tries better ones. This is an old and boring kind of program. It is also the smallest honest model of research I could think of, since it proposes, tests and learns from the result.

Its behaviour is set by 56 numbers. They decide things like how far to jump, how quickly to trust a trend, and how that should change as the search goes on. With all 56 at zero it is close to blind.

Now the useful part. "How good is the optimizer with these 56 numbers" is also a function with inputs and a score. So the optimizer can be pointed at itself with no special code.

{{fig:self}}

One generation goes like this.

1. The current optimizer gets 80 tries at finding better settings for itself, scored on 64 random problems.
2. The best settings go to a gate, which tests old against new on 200 fresh problems and accepts only a clear win.
3. If accepted, the new settings replace the old ones. The new version runs the next generation.

Every rerun can use fresh problems. Capability is measured on another 1,000 problems that no part of the loop ever sees. I report it as the average number of digits by which the optimizer shrinks the error, so 2.0 means the error is about a hundred times smaller than at the start.

I run five versions of this world. They differ in one constant, G, which sets how much one unit of change in a setting matters. A small G means self-modification is slow and cautious. A large G means every try is a big jump. Everything else is the same.

### Controls

A rising curve proves nothing about recursion, because a fixed improver also produces a rising curve. So every run has three siblings with the same compute and the same problems.

- **Frozen.** The original optimizer does all the improving. The product still improves. The improver never does.
- **Scrambled.** The improver gets the current settings in a shuffled order. It has changed as much as the recursive one, but the changes mean nothing.
- **Ungated.** Same as recursive, with no test before accepting.

### The swap

Comparing recursive with frozen tells you whether recursion paid off. It does not tell you why. For that I save the optimizer at generations 0, 2, 5 and 10, then let each version improve each other version.

{{fig:swap_dia}}

I can then fit the economists' equation to the grid and read off the two forces separately. I write φ for how much a better improver adds and β for how much harder a better target is to improve. The ratio φ/β plays the part of their feedback ratio.

Swapping improvers is not my idea. "Waiting for Gödel" and [another December paper](https://arxiv.org/abs/2612.16674) do it with language model agents, and biologists have done something similar with evolving microbes for years. Mikhail Burtsev's [theory paper](https://arxiv.org/abs/2609.00137) derives a ratio of the same kind and says that using it needs estimates of both forces across development cycles. What I add is a loop cheap enough to fill the whole grid at four compute budgets, fit the production function, freeze a forecast, and test it on histories nobody has seen. I searched for an earlier study that does this and found none. If you know one, tell me and I will correct this paragraph.

I also checked that the method can find an answer I already know. I made fake grids with a planted ratio on either side of 1, and it landed on the right side in 192 of 192. It is less good at sizes. When problems get harder slowly, it shrinks both numbers toward zero.

### A forecast I could not take back

It is easy to fit a story to results after you see them. So I split the work in two. On 80 exploratory histories I did whatever I wanted. Then I wrote down seven predictions and [committed them to git](https://github.com/ishaangupta-YB/RSI-article/commit/1bf7c97) with the exact numbers, and only then ran 960 new histories of 30 generations each. The confirmation script refuses to start if the forecast is not in the repository.
