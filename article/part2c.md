### Did the better program become a better improver?

@@CROSS@@

### The final exam

During both loops I kept five families of problems sealed. I also kept larger problems, with 11 to 30 inputs where training stopped at 10, and eight tasks on real data. Then I scored everything once, next to standard optimizers. CMA-ES also got tuned on the training families, so tuning would not be a private advantage of mine.

{{fig:exam|The final champion on problems nobody trained on|Average over 200 problems per panel, 95% intervals, 400 evaluations each. Blue comes from the loop, grey is standard software.}}

On sealed families the original scores 1.62 and the champion 3.67, which is about a hundred times less remaining error. The champion beats tuned CMA-ES on 84% of those problems. Its lead over Nelder-Mead, a method from 1965, is small there and within noise. On larger sealed problems it beats every baseline I ran, winning against Nelder-Mead on 80% of them.

@@REAL@@

One caveat about fairness. The champion and its settings were shaped on 400-evaluation budgets and problems of this general style. The standard methods were built to work everywhere. A specialist beating generalists near its own ground is expected.
