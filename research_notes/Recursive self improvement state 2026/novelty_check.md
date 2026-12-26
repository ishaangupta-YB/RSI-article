# Adversarial novelty check: "the transplant test"

Search date: 2026-12-25. "Opened" below means I pulled the PDF or page text and read the relevant passages, not necessarily every page. Anything seen only through a search summary is marked UNVERIFIED.

## 1. Is the core idea already published?

### Takeaway
Yes, the core idea is taken. The confound argument, the fix (hold the target constant, swap the improver, match the budget) and the improver/target decomposition were published in October and December 2026. I did not find a full generation-by-generation-by-budget factorial, or a λ/β estimate obtained from one.

### Cited Findings

**A. Surina, Foster, Kirsch, Hughes, "Waiting for Gödel: Do Self-Improving Agents Improve at Improving?" (3 Dec 2026). Closest prior art; opened.**
- States our motivation almost word for word (§1): "each self-edit changes both the agent making the next edit and the target it will edit. Changes in successive self-edit gains therefore reflect both changes in the agent's ability to improve a target and changes in the opportunities for improvement which that target permits. We propose a method that separates these effects" — [arXiv:2612.06167](https://arxiv.org/abs/2612.06167)
- Defines gain g(B; A) for editor A on target B, and "editor advantage" as the difference between two editors on one target under the same editing budget (§3.2) — [arXiv:2612.06167](https://arxiv.org/abs/2612.06167)
- Appendix C splits the change in successive gains into an "editor term" and a "target term" using the counterfactual g(A_n; A_{n+1}). This is our row/column decomposition for one adjacent pair — [arXiv:2612.06167](https://arxiv.org/abs/2612.06167)
- Runs a "multi-target editor swap" (§3.4, Fig. 2): 2 editors (A0 and one selected A_k) × m=3 archive targets spanning the reward range × 3 independent edits, on five models and three benchmarks — [arXiv:2612.06167](https://arxiv.org/abs/2612.06167)
- Result: "evolved editors do not consistently produce better edits than their initial counterparts". It also says a starting-prompt change substantially narrows the Hyperagents "w/o self-improve" gap (§4.4) — [arXiv:2612.06167](https://arxiv.org/abs/2612.06167)
- Not done, from the sections read: more than two editor snapshots per swap, a budget axis, or a fitted production function. It discusses q̇ = c·q^α only conceptually (§2). It leaves open "how these gains accumulate as the system develops" (§6) — [arXiv:2612.06167](https://arxiv.org/abs/2612.06167)

**B. "Auditing the Product, Not the Recursion" (20 Oct 2026). Kills the claim to have discovered the identification problem; opened.**
- Proposition 3, "Diagonal non-identification": if the improver is a deterministic function of the state, its effect is not identified from any number of runs. "identification therefore requires observations off the diagonal: applying an improver to a state with which it was not originally observed" (§4) — [arXiv:2610.27610](https://arxiv.org/abs/2610.27610)
- Names the design a "swap test", allows "a declared distribution of starting states with paired or randomized assignment", and says compounding claims need repeated swap tests over a stated horizon (Table 2, §4) — [arXiv:2610.27610](https://arxiv.org/abs/2610.27610)
- Census: of 26 studies claiming a better improver, only 4 (15%, interval 6–34) compare an earlier and a later improver from identical starts at matched budget (§6.2) — [arXiv:2610.27610](https://arxiv.org/abs/2610.27610)
- Not done: it is a census plus theory. It runs no improver × state × budget experiment and estimates no elasticities — [arXiv:2610.27610](https://arxiv.org/abs/2610.27610)

**C. "Better at Tasks, Better at Self-Improvement?" (10 Dec 2026). Already uses "factorial" for this; opened.**
- Audits HyperAgents with "a same-start factorial design (50 generations, 5 runs/cell on IMO-Test; full 6-cell breakdown in Appendix C)" (§3.2). The evolved meta-agent beats M0 by +5.6 pp from a repaired seed, but both finish below that seed — [arXiv:2612.16674](https://arxiv.org/abs/2612.16674)
- Appendix C also reports a checkpoint snapshot test (g25/g100 vs M0): +1.3 pp, p=0.1301, inconclusive — [arXiv:2612.16674](https://arxiv.org/abs/2612.16674)
- Not done: starts are raw, repaired or transferred seeds, not every generation. No budget axis or λ/β found in the sections read — [arXiv:2612.16674](https://arxiv.org/abs/2612.16674)

**D. Other improver swaps**
- AIDE² "ignition test" (§3.6): two outer-loop agents (AIDE47, AIDEhuman), same inner start, 3 seeds each, 50 steps. The authors call it "inconclusive" and stronger tests "prohibitively costly". One start state, no exponents — [arXiv:2609.26457](https://arxiv.org/abs/2609.26457)
- MetaRSI (Fig. 11c): one system, one budget, original vs meta-updated improver, 4.9 vs 7.2 points. Its advantage "grows with the gain the benchmark admits", which is an improver × headroom interaction. It also plots both paths decaying over five terms. No full cross — [arXiv:2609.06396](https://arxiv.org/abs/2609.06396)
- RSIFlow (Table 3): several meta-agent versions improve the same initial task agent. That is one column of our matrix — [arXiv:2610.21791](https://arxiv.org/abs/2610.21791)
- R³ (§4.4, Table 2, 23 Dec 2026): E0 and E4 each edit identical original 27B weights; successors score 0.1763 vs 0.1824. One start; the paper says persistence over multiple rounds is open — [arXiv:2612.35479](https://arxiv.org/abs/2612.35479)

### Inferences
- "Nobody separates better-improver from harder-frontier" is false. Saying it will sink the article.
- The remaining gap is scale and quantification: more than two improver snapshots, crossed with all frontier snapshots, crossed with K, then a fit and an advance prediction. The small matrices in LLM papers look cost-driven (AIDE² says so directly), and a cheap optimizer removes that limit.
- The field moved within weeks (A and C are from December 2026), so a further concurrent paper is plausible.

### Gaps
- Absence is not proof. My searches found no full G×G×K matrix, but I did not read all 114 papers in the census or anything unindexed.
- The survey credited with the "paired probe" ([preprints.org 202609.2680](https://www.preprints.org/manuscript/202609.2680)) was blocked. Its content is UNVERIFIED beyond how paper B describes it.

## 2. Component-by-component prior art

### Takeaway
Every component has a precedent. Self-application dates to 1987, generation-crossed matrices to 1995, and λ/β comes from economics.

### Cited Findings

**Self-improving agents**
- Hyperagents / DGM-H: defines imp@k as the gain of the best agent generated within k steps by a fixed meta agent from a given initial agent; reports imp@50 = 0.630 for transferred hyperagents vs 0.0 for the initial agent, and a "w/o self-improve" ablation — [arXiv:2603.19461](https://arxiv.org/abs/2603.19461)
- Limits of that evidence: the census says the transfer experiment "moves the task agent together with the meta agent", so it fails the strict same-start rule, and that evolving-vs-frozen arms visit different states — [arXiv:2610.27610](https://arxiv.org/abs/2610.27610)
- DGM: includes a "w/o self-improve" baseline whose "gains taper off quickly". This is a whole-run ablation, not a swap — [arXiv:2505.22954](https://arxiv.org/abs/2505.22954)
- STOP (Table 1): seed improver vs improved improver (T=4) on five unseen tasks from the same solution, e.g. 3SAT 21.2% vs 75.1%. Two improvers, one start per task, no difficulty term — [arXiv:2310.02304](https://arxiv.org/abs/2310.02304)
- Huxley-Gödel Machine: clade-level metaproductivity (CMP) scores an agent by its descendants' performance and uses that to guide search. It is a selection signal, not a crossed intervention — [arXiv:2510.21614](https://arxiv.org/abs/2510.21614)

**Self-referential optimizers (kills "optimizer run on its own genome" as a novelty)**
- Lange et al., ICLR 2023, §7 and Fig. 6: "We use LES to meta-evolve its own parameters θ starting from a random initialization and using hill climbing replacement", compared with a frozen pre-trained instance. Our Phase 1 loop is close to this. No snapshot × snapshot cross found — [arXiv:2211.11260](https://arxiv.org/abs/2211.11260)
- Metz et al. 2021: randomly initialized learned optimizers train themselves via population-based training and "experience a positive feedback loop" — [arXiv:2101.07367](https://arxiv.org/abs/2101.07367)
- VeLO, Figs. 50–51: learned optimizers train other learned optimizers, and a pre-trained one re-trains itself; its meta-loss diverges after 500 inner iterations — [arXiv:2211.09760](https://arxiv.org/abs/2211.09760)
- Kirsch & Schmidhuber: self-referential networks without explicit meta-optimization, via fitness monotonic execution — [arXiv:2212.14392](https://arxiv.org/abs/2212.14392)
- Schmidhuber 1987 is credited with "using genetic programming to improve itself" — [Metz et al., related work](https://arxiv.org/abs/2101.07367)

**LLM-designed optimizers**
- LLaMEA-HPO: the LLM writes optimizer code and a separate tuner handles hyper-parameters in the loop. This precedes our later phase, except that our tuner is the evolving optimizer itself — [arXiv:2410.16309](https://arxiv.org/abs/2410.16309)

**Economics**
- Jones (2026) states the quantity: feedback ratio λ·s_K·θ/β, explosion if above one. This is theory and calibration — [Jones working paper](https://www.anthropic.com/research/working-papers/2026-04/recursive-self-improvement-and-the-pace-of-ai-progress.pdf)
- Ho & Whitfill (Epoch, Nov 2025) call for experiments, including randomly allocating compute budgets to researchers, and define r = λ/β. The fetched summary found no old-vs-new improver cross — [Epoch](https://epoch.ai/gradient-updates/the-software-intelligence-explosion-debate-needs-experiments)
- Cunningham et al. make net acceleration depend on the product of elasticities around the loop, list data asks (including randomized labor and compute, with AI labor as a cheaper substitute), and leave estimation to future work (§4.4) — [arXiv:2609.15802](https://arxiv.org/abs/2609.15802)
- METR's expenditure horizon measures agent returns to spending on NanoGPT, and reports runs from an older record (#12) that it discarded because of contamination. That covers a budget axis and touches a frontier axis, without improver generations — [METR](https://metr.org/blog/2026-07-21-expenditure-horizon/)
- Burtsev defines a reproduction number comparing recursive feedback with frontier hardening; parameters are chosen for simulation, not estimated — [arXiv:2609.00137](https://arxiv.org/abs/2609.00137)

**Crossed-generation designs outside AI self-improvement**
- Time-shift experiments hold "one antagonist constant in time" and examine "the fitness of the other across multiple points in time", using revived frozen populations — [Koskella & Parr 2015](https://pmc.ncbi.nlm.nih.gov/articles/PMC4528495/)
- Cliff & Miller 1995 compare "elites from each successive generation against all of their ancestral opponents" as a stacked matrix (CIAO data), to measure progress when both sides co-evolve — [Tracking the Red Queen](https://typeset.io/pdf/tracking-the-red-queen-measurements-of-adaptive-progress-in-1tr4s666wa.pdf)

### Inferences
- "Transplant test" is a new name for an existing test. Call it a full-factorial extension of the editor swap / swap test, and cite time-shift and CIAO as ancestors.
- Combining self-application, a full cross and λ/β is recombination. It is respectable if presented that way.

### Gaps
- Full master-tournament matrices (all generations vs all generations, Nolfi & Floreano): UNVERIFIED, seen only in a search summary.
- Edmonds' Meta-GP paper, FunSearch-for-BBO and EvoTune: UNVERIFIED, not opened.

## 3. What novelty survives?

### Takeaway
A narrow claim about density and measurement survives, not a claim to the idea.

### Cited Findings
- The two closest papers leave the accumulation question open: Surina et al. (§6) — [arXiv:2612.06167](https://arxiv.org/abs/2612.06167); R³ — [arXiv:2612.35479](https://arxiv.org/abs/2612.35479)

### Inferences
Suggested wording: "Recent work showed that a self-improvement curve cannot separate a better improver from a harder frontier, and tested pairs of improvers on shared targets. We extend that swap test to a dense improver × frontier × compute factorial in a loop cheap enough to run it, fit an idea production function to the result, and test its forecast on unseen lineages. We found no earlier study that does this."

Do not claim: first to spot the confound; first to swap improvers; first factorial; first self-referential optimizer; evidence about whether real AI R&D will explode.

The prediction is the most defensible part, but only if it is registered before the long run and beats simple curve extrapolation.

### Gaps
- Whether a fit works at all in this toy is unknown until it is run.

## 4. What will a hostile reviewer say, and which controls answer it?

### Takeaway
The cross identifies the improver contrast on the tested states. It does not by itself identify λ/β. That needs a scale for Q, a functional form and noise corrections.

### Cited Findings
- Reward scale matters: a monotone transformation "can change whether successive gains increase or decrease" (§2) — [arXiv:2612.06167](https://arxiv.org/abs/2612.06167)
- Gains can shrink near a ceiling "even while the improver gets better" (§4) — [arXiv:2610.27610](https://arxiv.org/abs/2610.27610)
- Benchmark selection noise is large enough to mimic gains: M0's +5.4 pp validation gain was below the +7.6 pp expected from noise alone — [arXiv:2612.16674](https://arxiv.org/abs/2612.16674)

### Inferences (my analysis, not sourced)
| Objection | Why it bites | Control |
|---|---|---|
| Ceiling, not "ideas" | A bounded objective forces gains to zero near its optimum, so β may just describe the benchmark | Estimate the optimum; compare constant-β with a headroom model; repeat on tasks with different ceilings |
| Q has no natural unit | Rescaling Q changes λ/β | Define Q as compute-equivalent efficiency before running; report the ratio under alternative scales |
| Regression to the mean | Snapshots are picked for lucky scores, and the start score sits in both gain and Q_frontier, creating a false β | Re-score snapshots on fresh seeds; use separate evaluations for gain and Q |
| One λ for Q and K is assumed | The formula forces equal exponents | Fit them separately and test equality |
| K moves the frontier within a run | At large K the K-exponent mixes λ with β | Use small K for λ, or fit the integrated dynamics |
| Dropped failures | log(gain) discards zero or negative gains, which cluster at late frontiers | Fit in levels, or with a likelihood that keeps non-positive gains |
| Genome-specific fit | An improver may do well only near its own genome | Test the interaction and the diagonal; add frontiers from other lineages and random genomes matched on score |
| Pseudo-replication | Cells from one lineage are not independent | Many independent lineages; bootstrap over lineages |
| Q measured on the wrong task | Benchmark skill may not equal meta-optimization skill, which biases λ toward zero | Measure Q on held-out tasks and on a held-out meta-task; correct for measurement error |
| Forecast is curve fitting | Any smooth curve extrapolates a little | Pre-register; test new lineages; compare with power-law, saturating and frozen-improver baselines |
| Toy | No labor, data or changing automation share | State it: this validates an estimator, not a forecast for AI labs |

Two essential checks:
- **Synthetic recovery:** simulate loops with known λ/β, including <1 and >1, and show the pipeline recovers them. Without this the estimate is not credible.
- **Negative control:** shuffle or freeze improver snapshots; the row effect should vanish.

For the LLM phase, also separate a better tuner from better LLM proposals: cross tuner snapshots with a fixed, pre-generated set of rewrites.

### Gaps
- I found no published power analysis for this design, so the seeds needed per cell must come from a pilot.

## Refresh, 26 December 2026
- Burtsev, "Recursive Criticality of AI Self-Improvement" (https://arxiv.org/abs/2609.00137): theory only. Recursive reproduction number, compares feedback with local "hardening" of the frontier, including headroom 1 - x. Says use "requires estimates of recursive gain and frontier hardening across successive development cycles". Our assay measures both in a toy loop.
- Bobadilla-Suarez et al. (https://arxiv.org/abs/2609.34924): a loop with a fixed set of reachable changes hits diminishing returns, escape needs the set to grow. "we propose, but do not run, the experiment".
- Recurva (https://arxiv.org/abs/2612.29132): nested loops on LLM harnesses. "headroom acts on its own", acts as a ceiling. Prior evidence for a headroom law, no production function, no forecast.
- RSI-Harness (preprints.org 202612.0332): improver of harness improver, transfers across models. Page could not be read from here, only the search summary.
- No study found that fits an idea production function on a transplant factorial and tests a frozen forecast on new lineages.
