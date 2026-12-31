## The warm-up that taught me what to measure

Before the language model agent I built something smaller, called Tabletop RSI. It has no language model in the loop. It is an optimizer with 56 settings that tunes its own settings, and because a run costs almost nothing I could repeat its whole history 960 times. The [code and data](https://github.com/ishaangupta-YB/RSI-article/tree/claude/quirky-franklin-er12ss/tabletop-rsi) are open too. Three lessons from it shaped the experiment above.

{{fig:curves|The warm-up. Every loop improves fast, then flattens|64 histories per line. Capability is digits of error removed. The five panels differ in one constant, G, which sets how big a step of self-modification is.}}

**A closed loop can fizzle.** All five versions ran with nobody inside them, and all five flattened. Swapping old and new improvers across old and new targets let me measure the feedback ratio directly. It came out between −0.08 and 0.05, and a takeoff needs more than 1. In December I wrote down seven predictions for that project. Four of them failed.

**Shuffle what was learned.** In one setting the recursive version beat the frozen one, and it looked like clean self-improvement. Then I scrambled the improver's settings so that nothing it had learned survived, and it did just as well. If I had skipped that control I would have published a false success.

**A better product is not a better improver.** In a second stage language models rewrote the optimizer's code. The optimizer improved a lot. Its skill at improving other programs did not move beyond what simple tuning had already given it. The rising curve could not tell me that. I had to measure it separately.

That last one is why the language model agent has a frozen arm, and why I tested its rewriter on its own.
