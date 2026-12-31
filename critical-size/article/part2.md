## An agent that rewrites itself

I wrote a small agent and gave it one power that most software never gets. It can rewrite its own source code, all of it, including the part that does the rewriting. Then I left it alone.

The question is von Neumann's. Does each version build something worse than itself, or something better? And what decides which?

### The seed

The agent is one Python file of about 40 lines, and version 0 was written by hand. It has two functions.

- `solve(task, env)` answers a question. My version just passes the question to a language model and returns whatever comes back.
- `improve(source, report, env)` writes the next version. It shows a language model the whole file, the current score and a few tasks the agent got wrong, and asks for a better file.

{{fig:agent}}

Two different models do the work, and both are frozen for the whole experiment.

**The worker** answers the tasks. It is Qwen2.5 Coder with half a billion parameters, small enough for a phone, and it is not clever. Asked directly, it gets fewer than one question in ten right. It stays the same in every run, so when the score goes up, the only possible reason is that the agent's code got better.

**The brain** does the rewriting. This is the part I vary. The main run has 12 of them, from that same half-billion model up to DeepSeek V4.1 Flash with 763 billion parameters, and a follow-up adds more. Every brain starts from the identical seed and gets the same instructions and the same settings.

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
