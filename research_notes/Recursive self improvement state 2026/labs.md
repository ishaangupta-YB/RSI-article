# How AI labs view and pursue recursive self-improvement (as of 25 December 2026)

Labels: **[SELF-REPORTED]** = the lab's own claim, not externally checked. **[INDEPENDENT]** = made by an outside party. **[SECONDARY]** = press or third-party account that I opened, primary not opened. **UNVERIFIED** = seen only in a search summary, or second-hand; do not print as fact. Unlabelled bullets are policy text, or statements quoted from the page itself. Linked pages were opened unless marked UNVERIFIED.

## Anthropic: what does it claim, do and commit to?

### Takeaway
Anthropic says an internal model has crossed its automated-R&D threshold and that capability progress runs at about twice its earlier rate, but it explicitly denies having full RSI. The 2x figure is sensitive to method, much of the evidence is redacted, and the restraint measures are partial, voluntary and mostly not applied to the model that crossed the line.

### Cited Findings
**December 2026 risk update**
- [SELF-REPORTED] Internal "Model 7" "crosses our Responsible Scaling Policy's (RSP) threshold for 'Automated R&D in key domains.'" The report adds: "This does not mean that we believe our models are capable of fully automating AI R&D—in fact, we believe this is not the case." — [AI R&D Risk Update, Dec 2026](https://anthropic.com/dec-2026-aird-risk-update)
- The test it applied was a doubled rate of progress that is plausibly attributable in substantial part to AI. It was not full substitution for researchers. Anthropic calls the determination a "complex judgment call". — [same](https://anthropic.com/dec-2026-aird-risk-update)
- [SELF-REPORTED] Its capability index (AECI) slope rose "2.17× (95% CI 1.74× to 2.67×), with a trend break around October 2025". It concedes "its confidence interval extends below 2×". — [same](https://anthropic.com/dec-2026-aird-risk-update)
- [SELF-REPORTED] Fragility disclosed in the same report: — [same, pp. 36–42](https://anthropic.com/dec-2026-aird-risk-update)
  - Changing the link function moves the estimate to 4.0× or 1.1×.
  - A 252-combination stress test on October data gave a 95% range of 1.0×–3.2× (median 2.1×). It was not repeated on current data.
  - Fifteen early computer-use scores were excluded "after seeing its effect"; including them gives 1.78×.
  - August's methodology would give 1.9×, or about 1.5×–1.6× with the computer-use scores.
  - The estimate moved 2.02× → 1.57× → 2.17× during the internal audit.
- [SELF-REPORTED] Attribution: the 2025 acceleration was mainly not AI-driven, while late 2026 "seems likely to be substantially AI-driven". A staff poll suggesting 12× speedup was rated "Very poor… likely a significant overestimate." — [same](https://anthropic.com/dec-2026-aird-risk-update)
- [SELF-REPORTED] "What fully autonomous contributions we do observe are still not a large contributor to overall AI progress." Full RSI is defined as "models that build their successors fully autonomously with no human intervention or understanding. We do not believe our models are capable of this today." — [same](https://anthropic.com/dec-2026-aird-risk-update)
- Forecast: "substantial further acceleration might become technically feasible in the next 3–12 months". Catastrophic risk was moved from "low" to "uncertain". — [same](https://anthropic.com/dec-2026-aird-risk-update)
- [SELF-REPORTED] Mitigations: — [same](https://anthropic.com/dec-2026-aird-risk-update)
  - The next major pretraining run is delayed at least six weeks, but "smaller-scale AI R&D, sub-frontier or experimental training runs, and post-training of existing base models continue".
  - A 14-day wait before using new frontier models for capabilities research is experimental and was not in effect for Model 7.
  - It admits "important gaps in our monitoring remain", and that its mitigations are "broadly not at the level" of its own "recommendations for industry-wide safety".

**Usage and output numbers**
- [SELF-REPORTED] August 2026: Claude "leads" 26% of AI R&D work and at least "collaborates" on more than 90%. It was not autonomous in any measured subset. — [Favaro & Wright](https://www.anthropic.com/institute/measuring-pace-of-ai-development)
- The rater was Claude itself. Exact model–human agreement was 59%, against 35% human–human; 97% were within one level. — [same](https://www.anthropic.com/institute/measuring-pace-of-ai-development)
- [SELF-REPORTED] About 6% of AI R&D compute went to safety in the week of 13–20 July; about 12% of AI-driven R&D compute did. — [same](https://www.anthropic.com/institute/measuring-pace-of-ai-development)
- [SELF-REPORTED] June 2026: more than 80% of merged code was Claude-authored (May), and engineers merged 8× as much code per day as in 2024. Anthropic itself says 8× is "almost certainly an overstatement of the true productivity gain". — [When AI builds itself](https://www.anthropic.com/institute/recursive-self-improvement)
- [SELF-REPORTED] On a fixed small-model training-code speedup task, Opus 4 averaged ~3× (May 2025) and Mythos Preview ~52× (April 2026). A skilled human needs 4–8 hours for 4×. — [same](https://www.anthropic.com/institute/recursive-self-improvement)
- [SELF-REPORTED] On an open AI-safety problem, agents recovered 97% of a performance gap versus 23% for two human researchers, using 800 cumulative hours and ~$18,000. The result "didn't transfer cleanly to production-scale models, and humans still chose the problem and created the scoring rubric". — [same](https://www.anthropic.com/institute/recursive-self-improvement)

**Stated position**
- Amodei, September: AI's "growing ability to build the next generation of AI… is called recursive self-improvement, and it is starting to happen across the industry, including at Anthropic"; it "must be pursued very carefully, if at all." The essay proposes embedded evaluators, then democratic and global coordination including an RSI "speed limit". — [We Must Pace the Frontier](https://darioamodei.com/post/we-must-pace-the-frontier)
- Amodei, November: RSI "is often treated as a binary when in fact it is a broad spectrum". Full RSI "would be dangerous and ill-advised for any AI company to do it". The essay suggests a legal waiting period of "60 to 90 days initially", against Anthropic's own 14 days. It also says "no one should trust self-regulation by large tech companies as a complete solution." — [Part 2](https://darioamodei.com/post/we-must-pace-the-frontier-part-2)
- Kaplan: "we must avoid recursive self-improvement without human oversight." The post argues pretraining loss is a poor pacing metric: it misses RL and can be gamed. How much AI speeds up research, and how far humans stay in the loop, "might be the most important thing to limit." — [Measuring Model Capabilities](https://www.anthropic.com/research/measuring-capabilities-pacing-frontier)

### Inferences
- "Threshold crossed" is a claim about pace, not autonomy. An essay should not render it as "Anthropic achieved RSI".
- Amodei's September phrase "driven primarily by" AI is stronger than the company's December report, which hedges attribution heavily.
- The pause covers one large pretraining run while post-training and smaller experiments continue. It is not a pause on AI-driven R&D.
- Incentives matter. The proposed rules would bind rivals too, the essays also favour chip export controls, and Kaplan's preferred metric differs from the one OpenAI proposes. None of this shows bad faith.

### Gaps
- Much of the attribution evidence is redacted, so outsiders cannot reproduce it.
- Model 7's identity and full evaluation results are not public in what I read.

## METR: what did the outside check of Anthropic establish?

### Takeaway
METR broadly supports a roughly 2x acceleration, and guesses that AI caused most of it, with wide uncertainty. It is the only external assessment of a lab's R&D acceleration that I found, and it had real access limits.

### Cited Findings
- [INDEPENDENT] Anthropic is "likely improving the capabilities of their models on well-specified tasks at around twice the rate they did between March 2024 and October 2025… we would not be surprised if the true acceleration was closer to 1.3x or 3x". — [METR, Nov 2026](https://metr.org/blog/2026-11-05-anthropic-ai-rd-acceleration-assessment/)
- [INDEPENDENT] AECI estimate 1.9× [1.5–2.8]. Alternative link functions give 1.1×–2.9×; measured against all frontier models it is 1.4×. — [same](https://metr.org/blog/2026-11-05-anthropic-ai-rd-acceleration-assessment/)
- [INDEPENDENT] A majority of the acceleration is "likely attributable" to AI, "perhaps ≈80%", which METR frames as a guess. Of 11 interviews, 5 were coded yes or leaning yes, 4 borderline or unclear, and 2 no. One researcher guessed 15–20%. — [same](https://metr.org/blog/2026-11-05-anthropic-ai-rd-acceleration-assessment/)
- [INDEPENDENT] "AI is not yet able to make highly significant and fully autonomous contributions to the most important parts" of the work. — [same](https://metr.org/blog/2026-11-05-anthropic-ai-rd-acceleration-assessment/)
- Limits METR disclosed: — [same](https://metr.org/blog/2026-11-05-anthropic-ai-rd-acceleration-assessment/)
  - "Anthropic redacted a majority of the evidence we found most informative", so "the public has to rely on METR's judgment much more than would be ideal".
  - Anthropic cancelled the compute-allocation verification component midway.
  - Claude was "deeply involved" in most of the data collection and in most of METR's own analysis.
  - Most data came through two Anthropic technical staff, though METR interviewed around 15 others.
  - METR considered how its criticism might affect future access, and felt some Anthropic feedback was "overly forceful". It does not think the conclusions were significantly distorted.
  - METR took no payment but used free tokens. One team member had received and declined an Anthropic job offer; their work was checked by an unconflicted colleague.
- [INDEPENDENT analysis of OpenAI's own data] OpenAI's pretraining loss has fallen roughly 4 to 10 times faster since early 2026 than in 2022–2025. METR lists compute, labour and AI uplift as possible causes. — [METR, Nov 24](https://metr.org/blog/2026-11-24-interpreting-a-recent-acceleration-in-pretraining-loss/)
- [INDEPENDENT] "OpenAI perplexity shows a trend break, but we don't see this in agentic capability measures like ECI and MCI." — [METR Notes](https://metr.org/notes/)

### Inferences
- METR corroborates the pace better than the cause. The 80% figure should always carry the word "guess".

### Gaps
- No equivalent external acceleration audit was found for OpenAI, Google, Meta, xAI or any Chinese lab.

## OpenAI: what are its goals, evidence and thresholds?

### Takeaway
OpenAI has the most explicit automation roadmap: it declared a "research intern" reached in September 2026 and targets an automated researcher by March 2028. Its own data still show frequent human intervention, and its chief scientist says automation explains only a smaller part of 2026's gains.

### Cited Findings
- [SELF-REPORTED] "According to our measurements, we have now reached the goal… of having an automated research intern by September of this year". It means a system that does "well-defined research tasks under human direction". OpenAI also reports "strong progress toward creating an automated AI researcher by March of 2028." — [Sept 2026](https://openai.com/index/research-acceleration-view-inside-openai/)
- "We do not yet know how to safely get all the way to aligned, full RSI." Labs "should be required to publicly track our progress toward RSI." — [same](https://openai.com/index/research-acceleration-view-inside-openai/)
- [SELF-REPORTED] 3.1 agent-workdays per human workday; more than half of successful 4–8 hour tasks needed at least one intervention. — [same](https://openai.com/index/research-acceleration-view-inside-openai/)
- [SELF-REPORTED] After a security incident it paused RL on its latest deployment-intended models for about two weeks. Astra's GPU allocation fell 59.2%, but about 85% of that was offset by other models. — [same](https://openai.com/index/research-acceleration-view-inside-openai/)
- [SELF-REPORTED] March to October, autonomous success rose from 23% to 46% on 2–4 hour tasks and from 13% to 35% on 4–8 hour tasks. By October there were 5.7 agent-workdays per researcher. Agents still "have poor taste". — [Jagged frontier, Nov, updated 23 Dec](https://openai.com/index/research-acceleration-jagged-frontier/)
- "our reporting should not be read as an intention to pursue full RSI". — [same](https://openai.com/index/research-acceleration-jagged-frontier/)
- [SELF-REPORTED] The 23 December update puts its OECI index up about 9 points in 2025 and a further 22 in 2026, after adding seven internal models. — [same](https://openai.com/index/research-acceleration-jagged-frontier/)
- Pachocki: full RSI is "something we should obviously avoid for the sake of maintaining human control". The post proposes "common limits" tied to log-perplexity and expects transformative capabilities at roughly 0.68–0.7, against below 0.8 now. — [Perplexity and Intelligence](https://openai.com/index/perplexity-and-intelligence/)
- [SELF-REPORTED] Pachocki's footnote attributes the 2026 pretraining acceleration "mostly to the outcomes of long term research and compute investments, and only in a smaller part to automation. However, for the most recent models, we have already seen meaningful design contributions coming from AI." — [same](https://openai.com/index/perplexity-and-intelligence/)
- Preparedness Framework, AI Self-improvement: High means impact "equivalent to giving every OpenAI researcher a highly performant mid-career research engineer assistant". Critical means "capable of recursively self improving (i.e., fully automated AI R&D)". At Critical: "Until we have specified safeguards and security controls that would meet a Critical standard, halt further development". — [Framework v2](https://cdn.openai.com/pdf/18a02b5d-6b67-4cec-ab64-68cdfbddebcd/preparedness-framework-v2.pdf)
- [SELF-REPORTED] GPT-6 Astra was rated below High. — [system card](https://deploymentsafety.openai.com/gpt-6-astra)
- [SELF-REPORTED] GPT-6.3 Astra (11 December) was rated High but below Critical. The below-Critical finding was inferred by proxy: a more capable model fell short on new assessments whose details are not yet published. — [system card](https://deploymentsafety.openai.com/gpt-6-3-astra)
- [SELF-REPORTED] On an internal NanoGPT task (two hours, one H100), GPT-6.3 Astra saved 89.43% of baseline training time, up from 42.87% for GPT-6.2 Astra; the best human solution to date saved 72.38%. Post-training did not move with it: 73.22% of the gap closed, against 74.79% for GPT-6.2. — [same](https://deploymentsafety.openai.com/gpt-6-3-astra)
- [SECONDARY] GPT-6.2 Astra was the first externally released model rated High. It missed both second-stage cutoffs cited: 42.87% on NanoGPT (cutoff 80%) and 74.79% on PostTrainBench Lite (cutoff 90%). The card treats cutoffs as indicative, so High is a judgment. — [HackerNoon](https://hackernoon.com/gpt-62-astra-scored-high-on-self-improvement-read-the-numbers-under-the-label)

### Inferences
- OpenAI set the intern definition, the measurements and the date, then judged itself to have met them.
- The 85% compute offset shows how a pause on one model can be neutralised by reallocation. The same question applies to Anthropic's partial pause.
- GPT-6.3's NanoGPT result is OpenAI's strongest number for narrow, human-beating optimisation of a training script. It is a small, fully specified task with a clear score, and post-training stayed flat, so it does not show general research ability.
- Disclaiming intent to pursue full RSI sits awkwardly beside a dated target for an automated researcher.

### Gaps
- No external audit of these figures was found. The GPT-6.2 system card itself was not opened.

## Google and Google DeepMind: is there evidence of a loop?

### Takeaway
DeepMind's Gemini 4 safety report is the main counterweight to the acceleration story. It finds no statistically significant speedup. Its executives and product teams nonetheless use self-improvement language, mostly for kernel optimisation and agent scaffolding.

### Cited Findings
- [SELF-REPORTED] "There is no significant end-to-end acceleration of AI R&D", "AI-driven or otherwise", and "we are far from full end-to-end automation". The risk from AI-driven AI R&D is "currently low." — [Gemini 4 Safety Report §3.4.2](https://storage.googleapis.com/deepmind-media/gemini/gemini_4_safety_report.pdf)
- [SELF-REPORTED] Public-model slope was 0.091 points/month [0.071, 0.108] before 1 April 2026 and 0.118 [0.053, 0.171] after. Gemini 4 Argon is above trend, which Google suspects reflects investment and training compute. — [same](https://storage.googleapis.com/deepmind-media/gemini/gemini_4_safety_report.pdf)
- [SELF-REPORTED] More than 75% of production code is AI-written, but fully delegated pull requests only rose from 7.5% to 11.9% (April–September). About 88% still need multi-turn human steering or human authorship. — [same](https://storage.googleapis.com/deepmind-media/gemini/gemini_4_safety_report.pdf)
- [SELF-REPORTED] Argon solved about half of the internal ML R&D attempts that completed, against a 90% alert threshold. Infrastructure timeouts stopped many trajectories, so Google gives no point estimate; it says the below-threshold finding holds even if all of them had succeeded. — [same](https://storage.googleapis.com/deepmind-media/gemini/gemini_4_safety_report.pdf)
- [INDEPENDENT, as reported by Google] Apollo tested ML-research sabotage capability over 10 business days. Argon nearly saturated all but the hardest setting, which lowered Apollo's confidence in the upper bound. — [same](https://storage.googleapis.com/deepmind-media/gemini/gemini_4_safety_report.pdf)
- The framework's two ML R&D critical levels are fully automating a Google AI research team at comparable cost, and substantially accelerating AI progress over historical rates. Neither was judged reached. — [Gemini 4 Argon FSF report](https://storage.googleapis.com/deepmind-media/gemini/gemini_4_argon_fsf_report.pdf)
- [SECONDARY] Kavukcuoglu said AI self-improvement helped build Gemini but that the lab is "still far from" AI planning and building its successor. The article cites AlphaEvolve's 23% kernel speedup and 1% training-time cut. — [WinBuzzer](https://winbuzzer.com/2026/11/30/deepmind-chief-says-ai-helped-build-better-gemini-models-xcxwbn/)
- Hassabis, July: "we will need robust safeguards to maintain control of increasingly agentic, recursively self-improving systems". The essay proposes a US standards body that could help by "coordinating a slowdown in development among the Frontier Labs if deemed necessary." — [essay](https://demishassabis.substack.com/p/a-framework-for-frontier-ai-and-the-dawning-of-a-new-age)
- [SELF-REPORTED] Project Chrysalis part 1 is a "research reference architecture" for self-evolving operations agents. In simulated outages, mitigation fell from 15–45 minutes to 1.8 seconds. Permanent changes need human sign-off. — [Google Developers](https://developers.googleblog.com/en/architecting-governed-self-evolving-ai-agents-on-gemini-agent-platform/)
- [SELF-REPORTED] Part 2: one unchanged skill, measured 20 times on 89 Terminal-Bench 2.0 tasks, scored anywhere from ~47% to ~68%. Google therefore gates changes on the same batch, fresh cases and sealed cases. — [Google Developers](https://developers.googleblog.com/en/self-evolving-ai-in-practice-six-emerging-enterprise-patterns/)
- UNVERIFIED, second-hand: a claim relayed by Ben Horowitz that Hassabis's team built a self-improving AI and paused it. — [Crypto Briefing](https://cryptobriefing.com/hassabis-deepmind-paused-self-improving-ai/)

### Inferences
- "No significant acceleration" is not proof of none. The post-April interval is wide enough to include a near-doubling (0.171 vs 0.091) as well as a slowdown.
- Chrysalis changes the harness around a fixed model. It is not a model improving its own training.
- The 47–68% noise band is a direct warning for any self-improving-agent demo: a small gain from one run is meaningless without repeats and a sealed test set.

### Gaps
- UNVERIFIED: Framework v3.1's Tracked Capability Levels and its coverage of internal deployment; the primary page returned little text.

## Meta, xAI and Microsoft: positions without evidence?

### Takeaway
All three have leaders who speak about self-improving AI. I found no comparable measurements from any of them.

### Cited Findings
- [SELF-REPORTED] Zuckerberg, 2025: "we have begun to see glimpses of our AI systems improving themselves. The improvement is slow for now, but undeniable." The letter gives no data. — [Meta](https://www.meta.com/superintelligence/)
- [SECONDARY] Alexandr Wang, November 2026: models are "clearly going to be intelligent enough to automate all of AI research", and "it is hard to imagine a world where humanity can maintain control over fully unconstrained recursive self-improvement." — [Fortune](https://fortune.com/2026/11/23/alexandr-wang-meta-superintelligence-arriving-riemann-hypothesis-nasdaq-ai-selloff/)
- [SECONDARY] Musk, March 2026: "humans are gradually getting less and less in the loop" on Grok. Musk put full automation possibly at the end of 2026, "but not later" than 2027. — [Fortune](https://fortune.com/2026/09/19/what-is-self-improvement-rsi-full-autonomy-openai-anthropic-xai/)
- Suleyman, November 2025: humanist superintelligence is "Not an unbounded and unlimited entity with high degrees of autonomy"; "We simply don't know what might emerge from autonomous, constantly evolving and improving systems". — [Microsoft AI](https://microsoft.ai/news/towards-humanist-superintelligence/)
- UNVERIFIED: Axios is reported to quote Suleyman the same day saying "we are also pursuing RSI, and we should." The page returned 403. — [Axios](https://www.axios.com/2025/11/06/microsoft-mustafa-suleyman-superintelligence)

### Inferences
- If the Axios quote holds, Microsoft's position is in tension with its own essay. Check it before using it.

### Gaps
- Meta's framework pages would not load, so whether it has an AI R&D threshold is unknown.
- No technical RSI disclosure was found for xAI. No 2026 Microsoft measurement was found.

## Sakana, Prime Intellect and startups founded on RSI: what is real?

### Takeaway
These groups are the most openly pro-RSI. The best public evidence, from Prime Intellect, shows agents closing much of a known gap without inventing a new method.

### Cited Findings
- [SELF-REPORTED] Sakana has a formal RSI Lab, with Jürgen Schmidhuber as Chief Scientific Advisor since September 2026. It says the Darwin Gödel Machine "more than doubled its baseline" on SWE-bench. — [Sakana](https://sakana.ai/rsi-lab/)
- [SELF-REPORTED, public traces] Prime Intellect ran 153 autonomous runs with 18 models, up to 8 days each, on the NanoGPT speedrun. Share of the gap closed: Fable 5 81.7%, Opus 5 53.6%, Kimi K3 52.2%, GPT-5.6 Sol 35.9%, DeepSeek V4 Pro 12.3%. — [results](https://primeintellect.ai/research/nanogpt-speedrun)
- "None of the runs produced a fundamentally new method". "Claims about recursive self-improvement are becoming more common, yet we still lack convincing evaluations of autonomous research." — [Prime Intellect](https://primeintellect.ai/blog/measuring-autonomous-research)
- [SECONDARY] Recursive Superintelligence raised $650M at a $4.65B valuation. — [The Next Web](https://thenextweb.com/news/recursive-superintelligence-self-improving-ai-funding)
- [SECONDARY] It then signed a $410M AWS deal. CEO Richard Socher: "The clearest path to superintelligence is to build AI that recursively improves itself". — [AI Business](https://aibusiness.com/generative-ai/vendor-developing-self-improving-ai-410m-aws-deal)
- [SECONDARY] Its first model, Flint (40B parameters, 2.5B active), was built with an automated research system that "helped with nearly every step". TechCrunch calls it "more limited: an AI research assistant overseen by people", and notes the firm did not say how much time was saved. — [TechCrunch](https://techcrunch.com/2026/10/21/recursive-launches-flint-a-laptop-coding-model-it-says-was-largely-built-by-ai/)
- [SELF-REPORTED] Ricursive Intelligence, a separate company from the AlphaChip team, targets "self-improving systems, starting with chip design". — [Ricursive](https://www.ricursive.com/)

### Inferences
- Prime Intellect is external to the model makers it tested, but it sells training infrastructure and ran its own benchmark. Its open traces make it checkable, which most lab claims are not.

### Gaps
- UNVERIFIED: Ricursive's reported $300M round at $4B; Mirendil's funding and plans. No evidence was found that Reflection AI was founded on RSI.

## Chinese labs: self-improving models?

### Takeaway
MiniMax, Z.ai and Moonshot each claim that a model helped build itself or its successor. The described work is scaffold tuning, kernels and inference infrastructure, with humans in charge.

### Cited Findings
- [SELF-REPORTED] MiniMax calls M2.7 "our first model deeply participating in its own evolution". It handles "30%-50%" of an RL team's workflow, and over 100 autonomous rounds produced a "30% performance improvement on internal evaluation sets". — [MiniMax](https://www.minimax.io/news/minimax-m27-en)
- The technical report describes "human-led experiment planning" and says "Human review triggers major iteration decisions". — [arXiv 2605.26494](https://arxiv.org/html/2605.26494)
- [SECONDARY] Z.ai says a GLM-5.3 "Infra Agent" helped build inference for GLM-5.3-Flash in under two weeks, with ~3× throughput. It also says RSI has not been reached. One fix was merged into an open-source library. — [Trending Topics](https://www.trendingtopics.eu/forget-agi-here-comes-rsi-z-ai-says-its-glm-model-built-its-own-inference-infra/)
- [SECONDARY] Founder Tang Jie: "[Recursive self-improvement] is the main research problem for [achieving] AGI". — [SCMP](https://scmp.com/tech/tech-trends/article/3372834/self-improving-ai-key-step-towards-agi-safety-key-zai-founder)
- [SECONDARY] About 60% of net proceeds from Z.ai's $5B raise go to GLM and a "fully self-training system". The same article covers a five-stage RSI roadmap paper by ByteDance, Tsinghua and Shanghai AI Lab authors. — [The Star](https://www.thestar.com.my/aseanplus/aseanplus-news/2026/09/16/chinese-researchers-chart-5-stage-path-toward-last-ai-built-by-humans)
- [SELF-REPORTED] Moonshot: "In the late stages of Kimi K3 development, an early version of Kimi K3 handled the majority of the team's kernel optimization works." — [Kimi K3](https://www.kimi.com/blog/kimi-k3)

### Inferences
- MiniMax's 30% gain comes from changing scaffolding and sampling settings, not weights. It is bounded harness optimisation on the company's own test sets.

### Gaps
- UNVERIFIED: DeepSeek leadership remarks on a "singularity". Nothing specific was found for Alibaba. No independent audit of any Chinese lab's claim was found.

## Governments and regulation: who covers RSI or internal deployment?

### Takeaway
RSI entered mainstream policy in late 2026, but I found no binding rule that limits it. California is furthest along, and US federal action consists of voluntary commitments and pending bills.

### Cited Findings
- UK AISI: "whether a fully autonomous loop is possible, is uncertain"; "most of the evidence about the pace of progress sits inside AI companies"; company figures "demonstrate growing use, rather than how much research AI is contributing". — [AISI primer, 30 Nov](https://www.aisi.gov.uk/blog/technical-primer-how-ai-is-being-used-to-build-ai)
- California executive order, 11 December: agencies must prepare for "the ability to enforce a cap on the development and use of RSI", and define "key metrics that AI developers should be disclosing to the state". The cap itself still needs legislation. — [Governor's office](https://www.gov.ca.gov/2026-12-11/governor-newsom-issues-executive-order-advancing-an-emergency-shutoff-caps-on-rsi-and-stronger-encryption-to-inform-pending-legislation/)
- In force: SB 53 requires large frontier developers to send the state "a summary of any assessment of catastrophic risk resulting from internal use of its frontier models." — [California AG](https://www.oag.ca.gov/sb53)
- [SECONDARY] The White House Accord on Super Intelligence (29 September; Google, Anthropic, Meta, OpenAI, xAI, Nvidia) is voluntary, with no penalties. — [Al Jazeera](https://aljazeera.com/economy/2026/9/30/how-does-trumps-white-house-ai-accord-work)
- [SECONDARY] The bipartisan RSI Safety Act (H.R. 11157, 24 November) would require quarterly reports and fast notice of material shifts. It bans nothing. — [Bloomberg Government](https://news.bgov.com/bloomberg-government-news/self-improving-ai-targeted-for-scrutiny-in-bipartisan-house-bill), [Quiver](https://www.quiverquant.com/news/Representative%20Josh%20Gottheimer%20introduces%20H.R.%2011157:%20RSI%20Safety%20Act%20of%202026)
- The Self-Improving AI Monitoring Act draft would have NIST assess autonomous AI R&D and collect developer metrics, including use "without human review". — [bill text](https://harriganforms.house.gov/UploadedFiles/WHITES_085_xml.pdf)
- [SECONDARY] Khanna's planned Human Control Over AI Act would ban recursively self-improving models until federal safeguards exist; the outlet had not seen the text. — [The Next Web](https://thenextweb.com/news/human-control-over-ai-act-khanna-self-improving-ai)
- EU: the General-Purpose AI Code lists "capabilities to automate AI research and development" and to "self-replicate, self-improve, or modify its own implementation environment" among those providers should consider. — [Code of Practice, Appendix 1](https://code-of-practice.ai/?section=safety-security)
- Whether the EU AI Act covers purely internal deployment is legally contested. — [arXiv 2512.05742](https://arxiv.org/abs/2512.05742)
- [SECONDARY] China's voluntary AI Safety Governance Framework 3.0 says AI "has demonstrated a self-accelerating trend of… recursive self-improvement" (translated). — [LessWrong analysis](https://www.lesswrong.com/posts/yyz2LAptjWgR7PKBD/trump-on-superintelligence-it-may-be-too-super-what-is-china)
- [INDEPENDENT forecast] A forecasting panel gives a 26% chance of a "fast year" driven by automated R&D by the end of 2027. — [MIT Technology Review](https://www.technologyreview.com/2026/12/09/1151901/ai-2027-report-checked-if-on-track/)

### Inferences
- Rules tied to public release miss the main case, because the models doing R&D may never be released.

### Gaps
- The Accord's primary text (403) and the SB 53 statute text were not opened. No EU AI Office statement specifically on RSI was found.
- Bill status was not checked on congress.gov, which would not load.

## Across the labs: what can an essay safely say?

### Takeaway
No major lab examined here claims a closed, human-free loop. They disagree on whether AI is already speeding up progress, and each is measuring with its own ruler.

### Cited Findings
- Anthropic reports about 2.17× faster progress. — [Dec update](https://anthropic.com/dec-2026-aird-risk-update)
- OpenAI reports faster 2026 gains, attributed only "in a smaller part to automation". — [Pachocki](https://openai.com/index/perplexity-and-intelligence/)
- Google DeepMind reports no significant acceleration. — [Gemini 4 report](https://storage.googleapis.com/deepmind-media/gemini/gemini_4_safety_report.pdf)

### Inferences
- These results are not directly comparable: the indices, model sets, breakpoints and cutoffs all differ.
- "RSI" is used for three different things: AI-assisted R&D (happening), self-optimising harnesses, kernels and infrastructure (demonstrated in narrow settings), and a full closed loop (claimed by none). The essay should say which one it means each time.
- Code share, agent-hours and tokens measure activity. They do not measure research progress.
- Anthropic, OpenAI and DeepMind leaders all call for outside constraints while continuing the work.

### Gaps
- No public dataset lets an outsider test AI's causal share of progress at any lab.
