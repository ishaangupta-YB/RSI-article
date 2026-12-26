"""Join the parts into article.md. The two result paragraphs come from slots.json, written by hand after the runs finished."""
import json
from pathlib import Path
H = Path(__file__).parent; s = json.loads((H / "slots.json").read_text())
META = """---
title: When machines improve themselves
search: Long article on recursive self-improvement (RSI) with history, economics, lab positions, evidence, and Tabletop RSI, an experiment in which an optimizer improves itself.
lede: Recursive self-improvement is a machine that gets better at getting better. The idea is older than the computers that could run it. / I read the research, then built a loop small enough to rerun a thousand times. It improved itself with nobody in it. It never took off, and the reasons were not the ones I had written down. Drag the slider to see what everyone is arguing about.
by: 1 January 2027 · Code, data and prompts are open
nav: What recursive self-improvement is=What it is; Where the idea comes from=History; The equation underneath the argument=The equation; How people build it today=Systems; How the labs see it=Labs; Hype and reality=Hype and reality; Tabletop RSI, a loop small enough to take apart=The experiment; What happened=Results; The second loop, where the code changes=Second loop; What this says about real RSI=-; Where RSI goes from here=Future; My thoughts=My thoughts
---
"""
b = "\n".join((H / f"part{p}.md").read_text().strip() + "\n" for p in ("1", "2a", "2b", "2c", "3"))
for k, v in s.items(): b = b.replace(f"@@{k}@@", v)
assert "@@" not in b; (H / "article.md").write_text(META + b)
