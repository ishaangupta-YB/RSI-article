# Intellectual history and theory of recursive self-improvement (RSI), 1931 to 2026

Notes compiled 2026-12-25. Labels:
- **[P]** = I opened the primary document and the wording or fact is there.
- **[S]** = known to me only through a secondary source, named.
- **UNVERIFIED** = do not print as fact or as a direct quote without a further check.

## 1. What is the correct dated timeline, 1931 to 2026?

### Takeaway
The idea is older than the usual story. I.J. Good printed the machine-designs-better-machine "explosion" in an IBM report dated 2 June 1959 (from a December 1958 lecture), six years before the famous 1965 chapter. Ray Solomonoff published a finite-time blow-up equation for AI progress in 1985.

### Cited Findings

**1931, Gödel [P]**
- Paper: "Über formal unentscheidbare Sätze der Principia Mathematica und verwandter Systeme I", Monatshefte für Mathematik und Physik 38 (1931), 173-198 — [scan of original](https://www.w-k-essler.de/pdfs/goedel.pdf)
- What the numbering does (p. 179): (1) each basic sign gets a natural number, e.g. "0" is 1, "f" is 3, the brackets are 11 and 13; (2) variables of type n get p^n for primes p > 13; (3) a finite sequence n1, n2, ..., nk is coded as the single number 2^n1 · 3^n2 · ... · pk^nk. Every sign and every finite series of signs thus gets its own number, one-to-one — [same scan, p. 179](https://www.w-k-essler.de/pdfs/goedel.pdf)
- Why it matters: the coding is mechanical in both directions, and proofs (sequences of formulas) get numbers too, so claims about the system can be restated as claims about numbers — [SEP, Gödel's Incompleteness Theorems, §2.3](https://plato.stanford.edu/entries/goedel-incompleteness/)

**1950, Turing [P]**
- "It may be used to help in making up its own programmes, or to predict the effect of alterations in its own structure. By observing the results of its own behaviour it can modify its own programmes so as to achieve some purpose more effectively. These are possibilities of the near future, rather than Utopian dreams." — [Computing Machinery and Intelligence](https://courses.cs.umbc.edu/471/papers/turing.pdf)
- Same paper, child-machine section: compares education of a machine with evolution, "Structure of the child machine = hereditary material", "Changes of the child machine = mutation" — [same](https://courses.cs.umbc.edu/471/papers/turing.pdf)

**c. 1951, Turing [P, in Copeland's edited reprint]**
- "...it seems probable that once the machine thinking method had started, it would not take long to outstrip our feeble powers. ... At some stage therefore we should have to expect the machines to take control, in the way that is mentioned in Samuel Butler's 'Erewhon'." Lecture: "Intelligent Machinery, A Heretical Theory" — [reprint with Copeland introduction](https://gwern.net/doc/ai/1951-turing.pdf). The King's College archive dates it "c. 1951" and calls it a lecture to the '51 Society, Manchester — [AMT/B/4](https://turingarchive.kings.cam.ac.uk/publications-lectures-and-talks-amtb/amt-b-4)
- This is about machines overtaking people. It does not describe machines redesigning themselves.

**1958, von Neumann via Ulam [S, via Vinge]**
- Ulam's paraphrase of a conversation: "...the ever accelerating progress of technology and changes in the mode of human life, which gives the appearance of approaching some essential singularity in the history of the race beyond which human affairs, as we know them, could not continue." Vinge cites Ulam, "Tribute to John von Neumann", Bulletin of the AMS 64(3) part 2, May 1958, pp. 1-49 — [Vinge 1993](https://edoras.sdsu.edu/~vinge/misc/singularity.html). This is Ulam's paraphrase, not a von Neumann quotation. Vinge adds that von Neumann seems to mean normal progress, not superhuman intellect.

**1959, Good [P] (usually missed)**
- "Once a machine is designed that is good enough, say at a cost of $100,000,000, it can be put to work designing an even better machine. At this point an "explosion" will clearly occur; all the problems of science and technology will be handed over to machines and it will no longer be necessary for people to work. Whether this will lead to a Utopia or to the extermination of the human race will depend on how the problem is handled by the machines." — ["Speculations on Perceptrons and Other Automata", IBM Research Lecture RC-115, 2 June 1959](https://gwern.net/doc/ai/nn/1959-good.pdf). A footnote says it is based on a lecture given at IBM Yorktown Heights on 17 December 1958.
- Good cites this report as ref. [34] in the 1965 "intelligence explosion" sentence itself, along with [44], his "The social implications of artificial intelligence" — [1965 chapter, p. 33 and reference list](https://gwern.net/doc/ai/1966-good.pdf)

**1965, Good [P]**
- Publication: Irving John Good, "Speculations Concerning the First Ultraintelligent Machine", Advances in Computers, vol. 6, Academic Press, pp. 31-88 — [reprint scan, headed "Volume 6, 1965"](https://vtechworks.lib.vt.edu/bitstream/handle/10919/89424/TechReport05-3.pdf); DOI 10.1016/S0065-2458(08)60418-0
- Year conflict: the reprint header says 1965; the publisher's DOI metadata says 1966 — [Crossref](https://api.crossref.org/works/10.1016/S0065-2458(08)60418-0). "1965" is the usual citation and is safe. Good's own note: based on talks of October 1962 and January 1963, first draft April 1963, amended May 1964.
- **Exact quote, p. 33:** "Let an ultraintelligent machine be defined as a machine that can far surpass all the intellectual activities of any man however clever. Since the design of machines is one of these intellectual activities, an ultraintelligent machine could design even better machines; there would then unquestionably be an "intelligence explosion," and the intelligence of man would be left far behind (see for example refs. [22], [34], [44]). Thus the first ultraintelligent machine is the last invention that man need ever make, provided that the machine is docile enough to tell us how to keep it under control." — [scan](https://vtechworks.lib.vt.edu/bitstream/handle/10919/89424/TechReport05-3.pdf). If the reference bracket is dropped, mark an ellipsis. Do not cut the "provided that" clause.
- Opening line, p. 31: "The survival of man depends on the early construction of an ultraintelligent machine." — [scan](https://vtechworks.lib.vt.edu/bitstream/handle/10919/89424/TechReport05-3.pdf)
- Missed forecast, p. 78: "It is more probable than not that, within the twentieth century, an ultraintelligent machine will be built and that it will be the last invention that man need make, since it will lead to an "intelligence explosion."" The next lines say the machine is likely to be achieved with "a very large artificial neural net" — [full scan](https://gwern.net/doc/ai/1966-good.pdf)

**1985, Solomonoff [P]**
- "The time scale of artificial intelligence: Reflections on social effects", Human Systems Management 5 (1985), 149-153 — [author's site](http://raysolomonoff.com/publications/timesc.pdf)
- "Milestone C. A critical point in AI development would be a machine that could usefully work on the problem of self-improvement." He notes that Newell and Simon failed to get the General Problem Solver to improve its own methods, and that Lenat had not got Eurisko to devise good heuristics for itself — [same](http://raysolomonoff.com/publications/timesc.pdf)
- His model: dc/dt = Rx and d(ln x)/dt = Ac, where c is the size of the (partly artificial) computer science community, x is computing power per dollar, R is the spending rate. For any R > 0, c goes to infinity at a finite time: 4.62 years for R = 1, 11.11 for R = 0.1, 21.51 for R = 0.01. He warns that such infinities usually mean the equations break down near that point — [same](http://raysolomonoff.com/publications/timesc.pdf)

**1987, Schmidhuber [P: author's page; I did not read the German thesis text]**
- "Evolutionary principles in self-referential learning. (On learning how to learn: The meta-meta-... hook.)", diploma thesis, Institut f. Informatik, Tech. Univ. Munich, 1987. Pages 7-13: metalevel genetic programming applied recursively "to the task of finding better program-modifying programs on lower levels". Pages 23-51: PSALM 1-3, credit-conserving competing agents — [author's page](https://people.idsia.ch/~juergen/diploma.html)
- Two cautions. "First" claims on that page are the author's own. The same author says Cramer (1985) wrote the first pure genetic programming paper and that Smith (1980) proposed a related approach — [GP page](https://people.idsia.ch/~juergen/gp.html). His current page calls the thesis his first paper on "recursive self-improvement" (RSI); that is a present-day label, and I found no evidence that the 1987 text uses the phrase — [metalearning page](https://people.idsia.ch/~juergen/metalearning.html)

**1993, Vinge [P]**
- "Within thirty years, we will have the technological means to create superhuman intelligence. Shortly after, the human era will be ended." VISION-21 Symposium, NASA Lewis Research Center and Ohio Aerospace Institute, 30-31 March 1993 (NASA CP-10129) — ["The Coming Technological Singularity"](https://edoras.sdsu.edu/~vinge/misc/singularity.html)
- He pinned it down: "I'll be surprised if this event occurs before 2005 or after 2030." — [same](https://edoras.sdsu.edu/~vinge/misc/singularity.html)

**2000 to 2008, Yudkowsky**
- 20 May 2000: Foresight posts Yudkowsky's announcement of "Coding a Transhuman AI 2.0a", with a "self-modifying or "seed" AI (one that can understand and rewrite its own source code)" [P for the announcement] — [Foresight](https://foresight.org/coding_a_transhuman_ai_20a_published)
- "A seed AI is an AI designed for self-understanding, self-modification, and recursive self-improvement." [P] — [Levels of Organization in General Intelligence, §3](https://intelligence.org/files/LOGI.pdf) (cited there as 2007; the text also refers to "circa 2002" computers, so it was written earlier)
- Same paper separates **weakly** self-improving processes (a fixed external improver acting on a growing pool, e.g. evolution, or human culture on constant brains) from **strongly** self-improving ones, where the improver itself is improved [P] — [§3.2](https://intelligence.org/files/LOGI.pdf). This is the cleanest early statement of the autoresearch versus RSI distinction.
- Origin of the term: "The origin of the term is not clear, but it was popularized by (and plausibly originated with) Yudkowsky (2001, 2008), extending an argument by Good (1965)." [P] — [Cunningham et al. 2026, fn. 2](https://arxiv.org/pdf/2609.15802). Say "popularized", not "coined".
- 1 December 2008: LessWrong post "Recursive Self-Improvement", part of the debate with Robin Hanson [P] — [post](https://www.lesswrong.com/posts/JBadX7rwdcRFzGuju/recursive-self-improvement)

**2000, Hutter (building on Solomonoff) [P]**
- AIXI: "A Theory of Universal Artificial Intelligence based on Algorithmic Complexity", 3 April 2000. Combines decision theory with Solomonoff induction; the abstract says "The major drawback of the AIXI model is that it is uncomputable" and gives a bounded variant AIXI-tl with computation time of order t·2^l — [arXiv cs/0004001](https://arxiv.org/abs/cs/0004001). AIXI is a theory of an optimal agent, not of self-improvement.
- 2012: "Can Intelligence Explode?" separates a speed explosion from an intelligence explosion and considers bounds on intelligence — [arXiv 1202.6177](https://arxiv.org/abs/1202.6177)

**2001 to 2002, autoconstructive evolution**
- Lee Spector and Alan Robinson, "Genetic Programming and Autoconstructive Evolution with the Push Programming Language", Genetic Programming and Evolvable Machines 3(1), 7-40, March 2002 — [Crossref record](https://api.crossref.org/works/10.1023/A:1014538503543)
- Definition: the evolving entities are themselves responsible for constructing their own offspring, and so for parts of the evolutionary process [S] — [Wikipedia](https://en.wikipedia.org/wiki/Autoconstructive_evolution)
- Earlier paper: Spector, "Autoconstructive Evolution: Push, PushGP, and Pushpop", GECCO-2001, pp. 137-146 [S, search summary only; UNVERIFIED pages] — [copy](https://typeset.io/pdf/autoconstructive-evolution-push-pushgp-and-pushpop-21qr3vzaoy.pdf)

**2003, Gödel machine**: see section 2.

**2014, Bostrom [S]**
- Model from Superintelligence: rate of change in intelligence = optimization power / recalcitrance. "Crossover" is the point after which most further improvement comes from the system itself — [reading-group summary of ch. 4](https://www.lesswrong.com/posts/GT8uvxBjidrmM3MCv/superintelligence-6-intelligence-explosion-kinetics). I did not open the book; do not present this as a quotation.
- Verified Bostrom wording, 2009 Edge answer [P]: a "seed AI" "applies its wits to create a smarter version of itself. This smarter version uses its greater intelligence to improve itself even further. The process is iterative, and each cycle is faster than its predecessor. The result is an intelligence explosion." — [PDF](https://nickbostrom.com/views/superintelligence.pdf)

**2017, Chollet**: see section 3.

**2022 to 2026, working self-referential systems [P, abstracts or text]**
- Kirsch and Schmidhuber, "Eliminating Meta Optimization Through Self-Referential Meta Learning", arXiv 29 Dec 2022 (first version at an ICML 2022 workshop). Fitness monotonic execution: a network modifies itself and better performers get more compute; tested on bandit and classic control tasks — [arXiv 2212.14392](https://arxiv.org/abs/2212.14392)
- Lange et al., "Discovering Evolution Strategies via Meta-Black-Box Optimization", ICLR 2023. A learned evolution strategy (LES) is used to meta-evolve its own parameters from a random start; a hill-climbing step copies the best version back into the outer loop — [arXiv 2211.11260, Figure 6 section](https://arxiv.org/pdf/2211.11260). A frozen pre-trained LES improved meta-fitness fastest, but its result did not generalize well to Brax control tasks, while the self-referentially trained one did (Figure 6, 5 runs). The authors only speculate about why (implicit regularization).
- Zelikman et al., STOP, October 2023: a scaffolding program improves itself, but "Since the language models themselves are not altered, this is not full recursive self-improvement." — [arXiv 2310.02304](https://arxiv.org/abs/2310.02304)
- Darwin Gödel Machine, May 2025: replaces proof with benchmark testing because "proving that most changes are net beneficial is impossible in practice" — [arXiv 2505.22954](https://arxiv.org/abs/2505.22954)
- AIDE², 22 Sep 2026: an agent rewriting its own research code found seven successive improvements in an autonomous 8-day run, judged on hidden evaluations — [arXiv 2609.26457](https://arxiv.org/abs/2609.26457)

### Inferences
- A defensible line for the essay: "Good used the word 'explosion' for this idea in 1958-59, and the full phrase 'intelligence explosion' in 1965." I have not shown that the full phrase appears nowhere before 1965.
- Turing 1950 describes program self-modification; Good 1959 adds the compounding loop; Solomonoff 1985 adds an equation.

### Gaps
- Journal details for Turing 1950 (usually Mind 59, 433-460) not checked against the journal.
- Yudkowsky's 2001 text ("General Intelligence and Seed AI") not opened; the 2001 date rests on Cunningham et al.
- Schmidhuber's 1993 self-referential network papers: cited by Kirsch and Schmidhuber, not opened here.
- Good's [44], "The social implications of artificial intelligence", not opened.

## 2. What does Schmidhuber's Gödel machine actually prove?

### Takeaway
Its searcher looks for a proof that rewriting itself now has higher utility than continuing to search. It guarantees nothing about how often such proofs exist, and it cannot use improvements it cannot prove.

### Cited Findings
All from [arXiv cs/0309048](https://arxiv.org/pdf/cs/0309048) [P] unless noted.
- Dates: submitted 25 Sep 2003 (v1), last revised 17 Dec 2006 (v5) — [abstract page](https://arxiv.org/abs/cs/0309048). Journal version: "Ultimate Cognition à la Gödel", Cognitive Computation 1(2):177-193, 2009 — [author's page](https://people.idsia.ch/~juergen/goedelmachine.html)
- The target theorem "essentially states: 'the immediate rewrite of p through current program switchprog on the given machine implies higher utility than leaving p as is'" (§2). The rewrite may replace everything, including the proof searcher.
- Theorem 4.1 (Global Optimality): given any formalizable utility function u and assuming the formal system A is consistent, a self-change found this way is globally optimal in this sense: "the utility of starting the execution of the present switchprog is higher than the utility of waiting for the proof searcher to produce an alternative switchprog later."
- Stated limits (§2.4): it "must ignore those self-improvements whose effectiveness it cannot prove", and one can construct cases where it can never prove any target theorem.
- The initial proof searcher is O()-optimal (Theorem 5.1), which can hide very large constants.
- The author's page says Gödel machines "formalize I. J. Good's informal remarks (1965) on an "intelligence explosion"" — [page](https://people.idsia.ch/~juergen/goedelmachine.html)

### Inferences
- "Globally optimal" is relative to u, to the axioms and to the initial search order. It does not mean "becomes maximally intelligent".
- The utility function is given in the initial code, so in the terms of section 4 this is improvement against a specified criterion, although the code (including the searcher) is fully rewritable.

### Gaps
- Two implementation papers by Steunebrink and Schmidhuber (2011, 2012) are listed on the author's page; not opened. I found no evidence of a full practical Gödel machine.

## 3. What has Chollet said, and do the video's claims hold up?

### Takeaway
The substance is right, with paraphrase presented as if it were his argument in his words. His 2017 essay says such systems show "linear or sigmoidal improvement". In October 2026 he reportedly said RSI is already happening but will not produce an explosion.

### Cited Findings

**Sources and dates**
- Essay title: "The Implausibility of Intelligence Explosion", listed as Nov 2017 on his own site with the summary "The notion of intelligence explosion comes from a profound misunderstanding of both the nature of intelligence and the behavior of recursively self-augmenting systems." [P] — [fchollet.com](https://fchollet.com/). The [Medium URL](https://medium.com/@francois.chollet/the-impossibility-of-intelligence-explosion-5be4a9eda6ec) says "impossibility"; the title says "implausibility".
- The Medium page returned HTTP 403 to me. The two quotes below are [S], as reproduced in Yudkowsky's reply (page last updated 7 Dec 2017) — [reply](https://www.lesswrong.com/w/a-reply-to-francois-chollet-on-intelligence-explosion):
  - "Recursively self-improving systems, because of contingent bottlenecks, diminishing returns, and counter-reactions arising from the broader context in which they exist, cannot achieve exponential progress in practice. Empirically, they tend to display linear or sigmoidal improvement."
  - "The first issue I see with the intelligence explosion theory is a failure to recognize that intelligence is necessarily part of a broader system — a vision of intelligence as a "brain in jar" that can be made arbitrarily intelligent independently of its situation."
- October 2026 X post, opening: "The real world abounds with recursively self-improving systems, but one in particular deserves attention: Science, modeled as a system (perhaps even as an agent, with goals and resources). If you want to really understand AI RSI, science should be your reference point." [S, search-index title] — [post](https://x.com/fchollet/status/2108617137241911723). X returned HTTP 402 to me. Search summaries date it 9 October 2026 and report that he believes AI RSI is already happening and will accelerate, that it will not lead to an "intelligence explosion", and that science needs exponential input for linear output. **UNVERIFIED wording and date: a person should open the post before quoting it.**

**Verdicts on the video's claims**

| Claim | Verdict | Source |
|---|---|---|
| "In 1965 I.J. Good made popular the phrase intelligence explosion" | **Mostly right.** The phrase is in the 1965 chapter. He had described the same "explosion" in print in 1959. "Introduced" or "used" is safer than "made popular"; I found no evidence on when it became popular. | [1965](https://vtechworks.lib.vt.edu/bitstream/handle/10919/89424/TechReport05-3.pdf), [1959](https://gwern.net/doc/ai/nn/1959-good.pdf) |
| "Gödel numbering assigned unique numbers to statements in 1931" | **Right but incomplete.** Numbers go to signs, to formulas and to whole proofs. The point is that statements about provability become statements about numbers. | [Gödel p. 179](https://www.w-k-essler.de/pdfs/goedel.pdf), [SEP](https://plato.stanford.edu/entries/goedel-incompleteness/) |
| "Gödel Machine in 2003 by Schmidhuber" | **Correct.** 25 Sep 2003 preprint. | [arXiv](https://arxiv.org/abs/cs/0309048) |
| "Chollet argues RSI follows an S-curve" | **Fair paraphrase, not a quote.** His wording is "linear or sigmoidal". A sigmoid is an S-curve; dropping "linear" changes the claim. | [quoted in reply](https://www.lesswrong.com/w/a-reply-to-francois-chollet-on-intelligence-explosion) |
| "Bottling up a brain in a jar and hoping it recursively improves is not feasible" | **Paraphrase; do not put in quotation marks.** His phrase is "brain in jar", used for the view he rejects. I found no source for the "bottling up" wording. | [same](https://www.lesswrong.com/w/a-reply-to-francois-chollet-on-intelligence-explosion) |
| "Search space complexity O(N^(L*D))" | **No source found. Do not attribute it to the literature.** | see Inferences |

### Inferences
- N^(L·D) is what you get by counting all sequences of L·D choices with N options each. That is the size of an unpruned brute-force search, not a result about RSI. If the essay keeps it, define N, L and D and call it the author's own illustration.

### Gaps
- Full text of the 2017 essay and of the October 2026 post, read at source. I found no 2026 Chollet statement using the words "S-curve".
- The search was a handful of queries, so "no source found" is not proof that none exists.

## 4. What are the competing definitions of RSI in 2026, and who uses which?

### Takeaway
There is no agreed definition. Authors disagree on whether RSI requires full autonomy, acceleration, or only that AI contributes to its own improvement. "Bounded versus open-ended" is one survey's taxonomy and turns on whether the evaluator is fixed.

### Cited Findings

| Definition | Who | Source |
|---|---|---|
| **Fully autonomous successor-building:** "an AI system capable of fully autonomously designing and developing its own successor. This is called recursive self-improvement. We are not there yet, and recursive self-improvement is not inevitable." | Anthropic Institute, "When AI builds itself", 4 June 2026 (Favaro and Clark) | [essay](https://www.anthropic.com/institute/recursive-self-improvement) [P] |
| **Bounded self-refinement:** improves "against a fixed, external evaluator; it is convergent and evaluable". **Open-ended RSI:** "modifies the system and the criteria or machinery of improvement itself, with no fixed external anchor; it is divergent in principle" | Chen, Wang and Qu survey of 1,250 papers | [arXiv 2607.07663](https://arxiv.org/pdf/2607.07663), §2.1 [P] |
| **Broad process:** "the process of AI facilitating its own research & development process, thereby leading to improved AI systems, that, in turn, can facilitate research progress even more, and so on" | Google DeepMind authors, "From AGI to ASI" | [arXiv 2606.12683](https://arxiv.org/pdf/2606.12683), §5.4 [P] |
| **Avoids the term:** uses "self-sustaining acceleration" ("When AI systems are sufficient for accelerating progress in AI capabilities without any growth in exogenous inputs") and "intelligence explosion" ("When AI capabilities go to infinity in finite time") | Cunningham et al. | [arXiv 2609.15802](https://arxiv.org/pdf/2609.15802), Table 1 [P] |
| **Agent rewriting its own code,** each accepted rewrite becoming the next editor | Weco AI, AIDE² | [arXiv 2609.26457](https://arxiv.org/pdf/2609.26457) [P] |
| **Weak versus strong recursion:** a technology as "a key input into the production of more and better versions of that same technology", versus one that "can autonomously plan and execute the development of its successor" | Dean Ball, 2026 | [S, quoted by FRI](https://forecastingresearch.org/research/recursive-self-improvement-v1); not found in the public text of his [Part I](https://www.hyperdimensional.co/p/on-recursive-self-improvement-part) |
| **Partial versus full RSI** | Wikipedia's framing | [article](https://en.wikipedia.org/wiki/Recursive_self-improvement) |

Lab thresholds, all [S] via the [Forecasting Research Institute review](https://forecastingresearch.org/research/recursive-self-improvement-v1) (published 24 Nov 2026, data to 20 Nov):
- OpenAI "Critical" includes a generational improvement in one fifth of the 2024 wall-clock time, sustained for several months. FRI says OpenAI's framework equates RSI with automated AI R&D, and that GPT-6.2 Astra met the lower "High" level.
- Anthropic's threshold is substitution for its research staff at competitive cost, or doubling the rate of capability progress with the doubling substantially attributable to automation.
- FRI reports that on 10 Nov 2026 Anthropic said it had met this threshold "based on what we expect from future models and our overall rate of progress", while saying Mythos 5.2 alone does not cross it. **Open the S-1/A before printing this.**
- FRI treats automated AI R&D as weaker than RSI, because it can be partial and need not accelerate anything.

The survey's status judgment: open-ended RSI "remains bounded by grounding requirements, collapse dynamics, and compute constraints on every side current evidence can measure" — [abstract](https://arxiv.org/pdf/2607.07663)

### Inferences
- Three separate questions get mixed together: Who does the work (AI-assisted to fully autonomous)? Is the yardstick fixed or mutable (bounded or open-ended)? Does progress speed up (fizzle, exponential, explosive)? An answer to one does not settle the others.
- The video's bounded/open-ended split matches the survey closely. Credit the survey rather than presenting it as standard usage.

### Gaps
- OpenAI, Anthropic RSP and S-1/A documents not opened directly.

## 5. What exactly are the economists' explosion conditions?

### Takeaway
Every model asks whether the feedback from better AI outweighs the rising difficulty of new ideas, but the parameters differ and cannot be swapped between papers. Automating all AI research is neither sufficient in general nor, in some models, necessary.

### Cited Findings

**Bloom, Jones, Van Reenen and Webb, AER 110(4), 1104-1144, April 2020 [P]**
- Not an explosion model. Growth = effective number of researchers × research productivity, and research productivity is falling. Doubling chip density takes more than 18 times as many researchers as in the early 1970s — [paper](https://web.stanford.edu/~chadj/IdeaPF.pdf)

**Aghion, B. Jones and C. Jones, "Artificial Intelligence and Economic Growth" [P]** — [annotated PDF](https://web.stanford.edu/~chadj/AJJ-AIandGrowth.pdf) (cited as 2017 or 2019 in later papers)
- Type I explosion: growth rates rise without bound but stay finite at any time. Type II: infinite output in finite time.
- Full automation of idea production: with dA/dt = K·A^φ, a Type II singularity occurs if φ > 0.
- Partial automation, Cobb-Douglas: define γ = [σ/(1−α)]·[β/(1−φ)], where α and β are the automated shares of goods and idea tasks. Singularity if **γ > 1**, possible with α and β both below 1. With α = β = φ = 1/2 the condition is σ > 1/2.
- With CES and elasticity of substitution below one, *all* tasks must be automated; otherwise labor is the bottleneck and growth does not explode.
- The author's posted PDF marks one step of the Example 3 proof "This last step is wrong" and credits Phil Trammell with a correct proof. The result stands; cite with care.

**Eth and Davidson, Forethought, 26 March 2025 [P]**
- r = number of times software doubles for each doubling of cumulative software R&D. **r > 1** gives a software intelligence explosion, r = 1 exponential growth, r < 1 a fizzle — [report](https://www.forethought.org/research/will-ai-r-and-d-automation-cause-a-software-intelligence-explosion)

**Davidson and Houlden, 2025 [P]**
- About 60% that a software intelligence explosion compresses more than 3 years of AI progress into under 1 year, about 20% for more than 10 years; r between 0.4 and 3.6 — [report](https://www.forethought.org/research/how-quick-and-big-would-a-software-intelligence-explosion-be)

**Whitfill and Wu, arXiv 2507.23181, August 2025 [P]** — [paper, §2.2](https://arxiv.org/pdf/2507.23181)
- σ is the elasticity of substitution between research compute and cognitive labor. Explosive growth in software if and only if: **φ > 1** when σ < 1; **φ + (1−γ)λ > 1** when σ = 1; **φ + λ > 1** when σ > 1.
- Two specifications disagree: the baseline finds substitutes, the "frontier experiments" model finds complements.

**Davidson, Halperin, Houlden and Korinek, NBER WP 35155, April 2026 [P, abstract]**
- "Growth becomes explosive if the combined strength of technological and economic feedback loops overcomes diminishing returns." Their simulation: fully automating software research plus 5% automation in other sectors "generates a singularity within six years" — [NBER](https://www.nber.org/papers/w35155)
- Formal statement as reported by Cunningham et al.: self-sustaining acceleration when **ρ(M) > 1**, the dominant eigenvalue of the feedback matrix — [arXiv 2609.15802, §2.6 box](https://arxiv.org/pdf/2609.15802)

**Cunningham et al., "The Economics of Recursive Self-Improvement", arXiv 2609.15802, 14 Sep 2026 [P]** — [paper](https://arxiv.org/pdf/2609.15802)
- Basic condition: the total elasticity of new algorithmic progress to the current level exceeds one, **ε(Ȧ,A) + ε(Ȧ,C)·ε(C,A) > 1** (own loop plus the loop through AI capabilities C). Below 1 fizzles, exactly 1 is exponential.
- Rearranged, eq. 5: **[ε(Ȧ,R)/(1−ε(Ȧ,A))]·ε(R,C)·ε(C,A) > 1**: return to R&D × research effort's response to capabilities × capabilities' response to algorithms.
- Calibration: met if one Epoch Capabilities Index point raises AI R&D productivity by at least 15%. Their rough estimate is about 9%, itself based on a 4x uplift survey they call "very likely to be an overestimate". They say this suggests no self-sustaining acceleration now, but do not rule it out soon.
- Broad capabilities need an extra "superelasticity" term, so AI R&D could accelerate without the wider economy doing so.
- A local acceleration need not last: "Self-sustaining acceleration at one point in time does not imply self-sustaining acceleration forever, because the elasticities are not necessarily constant."
- They note that Good's "unquestionably" does not follow if ideas get harder to find or loops are bottlenecked.

**Jones and Tonetti, "Past Automation and Future AI: How Weak Links Tame the Growth Explosion", NBER WP 36050, November 2026 [P]**
- Weak links are tasks still done by labor, with elasticity of substitution between tasks below 1. Explosive growth if **Φ = [λ/(1−φ)]·[θℓ + (s*K/(1−s*K))·θk] > 1**, even with zero population growth — [author draft, eq. 30](https://web.stanford.edu/~chadj/JonesTonetti_Automation.pdf)
- Calibrations: Φ = 1.44 (private business sector) and 2.84 ("Moore's Law Everywhere"). Both exceed 1, yet income becomes infinite only around 2150 and around 2050. Growth reaches 4.8% by 2075 in the first case — [same draft](https://web.stanford.edu/~chadj/JonesTonetti_Automation.pdf). These figures come from the author-site draft; check them against the [NBER version](https://www.nber.org/papers/w36050). NBER notes Jones has been employed full-time at Anthropic since 30 June 2026.

**Garicano and Imas, "Are we approaching an intelligence explosion?", 13 Nov 2026, revised 2 Dec 2026 [P]** — [Silicon Continent](https://www.siliconcontinent.com/p/are-we-approaching-an-intelligence)
- It is a Substack post, not a journal or NBER paper.
- Simple model: explosion if **φ > 1**. With AI doing research: **λψ + φ > 1**, where ψ is how strongly capability adds research input. This can explode even while ideas get harder to find (φ < 1).
- Finding: φ below 1 for every starting stock tried (0.46 to 0.67 in the starting-stock table; 0.84 central in the no-break fit).
- **The December revision weakened the November claim.** Whether spending alone explains the post-October-2025 speedup now depends on the assumed pre-2024 R&D stock. Using Anthropic's reported $0.6 billion, φ rises from 0.46 to 0.64, "some sign that AI is contributing to its own research input". Articles quoting the first version are out of date.
- Their 2027 test: 14 to 15 index points per doubling of total R&D means returns unchanged; clearly above 15 points toward an explosion; 9 to 10 means October 2025 was a one-time jump.
- Summary line: the analysis "does not rule out that we are approaching an intelligence explosion; it suggests that we are not in the middle of one."

**AI Futures Project [P]**
- Dec 2025 model (31 Dec 2025): "taste-only singularity" = after full AI R&D automation, with only research-taste improvements, successive doublings of AI R&D uplift get faster (**b < 1**, b being the ratio of successive doubling times). Not met in the median case (each doubling takes 20% longer); 38% of simulations have doublings that speed up — [post](https://blog.ai-futures.org/p/ai-futures-model-dec-2025-update)
- 10 Nov 2026 update: all its forecasters now think a Superhuman AI Researcher will likely arrive in 2027, assuming no deliberate slowdown, driven mainly by METR's estimate that Anthropic's progress is about 2x its historical rate (1.3x to 3x would not surprise METR) — [Q3.5 update](https://blog.aifutures.org/p/q35-timelines-update-looks-like-the). They published it quickly and flag possible modeling errors.

**Other 2026 theory [P, abstracts]**
- Toby Ord: a vertical asymptote needs the generation time of the loop to approach zero, and some growth is faster than exponential without one — [arXiv 2608.14426](https://arxiv.org/pdf/2608.14426)
- Burtsev: a reproduction number R_AI, self-amplifying when above 1; a system can cross that line before acceleration is visible, and fast progress can occur without it — [arXiv 2609.00137](https://arxiv.org/pdf/2609.00137)
- Zenil: argues LLM training objectives alone cannot reach a singularity without symbolic model synthesis. Its title changed; the survey cites an earlier one — [arXiv 2601.05280](https://arxiv.org/abs/2601.05280)

### Inferences
- November 2026 evidence conflicts. AI Futures reads the METR data as sharply shortening timelines; Garicano and Imas read the same speedup as largely bought with about 6x more R&D spending. Present both.
- φ is not the same measured quantity in each paper, since each defines the knowledge stock differently. Do not compare values across papers.

### Gaps
- Full NBER texts of WP 35155 and WP 36050 not opened.
- Garicano and Imas appendices not checked.
- The Jones et al. Anthropic Institute paper was skipped as instructed.
