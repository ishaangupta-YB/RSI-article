"""Inline SVG diagrams. Colours come from the page's CSS variables."""
def box(x, y, w, h, title, sub=(), fill="var(--wash)", stroke="none", dash=""):
    t = f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="6" fill="{fill}" stroke="{stroke}" stroke-width="1.5" {dash}/>'
    y0 = y + h / 2 - 8.5 * len(sub) + 5
    t += f'<text x="{x+w/2}" y="{y0}" text-anchor="middle" style="font-weight:600;font-size:15px">{title}</text>'
    for i, s in enumerate(sub): t += f'<text x="{x+w/2}" y="{y0+19*(i+1)}" text-anchor="middle" class="m" style="font-size:13.5px">{s}</text>'
    return t
def arr(d, c="var(--ink)"): return f'<path d="{d}" fill="none" stroke="{c}" stroke-width="2" marker-end="url(#ar{"a" if c=="var(--a)" else "b" if c=="var(--b)" else ""})"/>'
def lab(x, y, s, a="middle", w=400): return f'<text x="{x}" y="{y}" text-anchor="{a}" style="font-size:14px;font-weight:{w}">{s}</text>'
DEFS = "<defs>" + "".join(f'<marker id="ar{i}" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto"><path d="M0,0L8,4L0,8Z" fill="{c}"/></marker>' for i, c in (("", "var(--ink)"), ("a", "var(--a)"), ("b", "var(--b)"))) + "</defs>"
def svg(w, h, label, body): return f'<div class="wide" style="margin:0"><svg class="dia" style="min-width:{min(w,560)}px" viewBox="0 0 {w} {h}" role="img" aria-label="{label}">{DEFS}{body}</svg></div>'
def fig(title, body, cap): return f'<figure><h4>{title}</h4>{body}<figcaption>{cap}</figcaption></figure>'

LOOP = fig("Two forces decide whether the loop runs away", svg(760, 270, "Better AI speeds up research, which makes better AI. Harder problems slow research down.",
    box(40, 40, 200, 84, "Better AI", ["does more of the research"]) + box(520, 40, 200, 84, "Faster research", ["more ideas per month"])
    + arr("M240,66 L516,66", "var(--a)") + arr("M520,100 L244,100", "var(--a)") + lab(380, 56, "strength of feedback, λ · s · θ") + lab(380, 122, "new ideas make better AI")
    + box(520, 186, 200, 62, "Harder problems", ["β"]) + arr("M620,186 L620,128", "var(--b)") + lab(608, 162, "slows it down", "end")
    + lab(40, 208, "If blue wins, progress speeds up without limit.", "start") + lab(40, 232, "If orange wins, progress settles down.", "start")),
    "The feedback ratio compares the blue loop with the orange brake. Symbols as in Jones and colleagues, 2026.")

LADDER = fig("What each kind of system is allowed to change", svg(760, 330, "Table of which parts each system can change: the output, the agent's instructions or code, the part that proposes changes, and the judge.",
    "".join(lab(330 + 118 * i, 34, t, w=600) for i, t in enumerate(["Product", "Agent", "Improver", "Judge"]))
    + "".join(lab(20, 78 + 42 * r, n, "start") + "".join(
        f'<rect x="{282+118*i}" y="{57+42*r}" width="96" height="32" rx="5" fill="{"var(--a)" if v else "var(--wash)"}"/>' + f'<text x="{330+118*i}" y="{78+42*r}" text-anchor="middle" style="font-size:13px;fill:{"var(--bg)" if v else "var(--mute)"}">{"changes" if v else "fixed"}</text>'
        for i, v in enumerate(vs)) for r, (n, vs) in enumerate([("autoresearch, AlphaEvolve", (1, 0, 0, 0)), ("GEPA, Prime Agent", (1, 1, 0, 0)), ("Darwin Gödel Machine", (1, 1, 0, 0)), ("Hyperagents", (1, 1, 1, 0)), ("My two projects", (1, 1, 1, 0)), ("Open-ended RSI", (1, 1, 1, 1))]))
    ), "A simplified map. In the Darwin Gödel Machine the agent that gets rewritten also writes the next change, but the rule for choosing parents and the evaluation stay fixed. In all of the first five, people own the judge.")

SELF = fig("One program, three uses", svg(760, 250, "The same optimizer solves a task, tunes a task solver, and tunes itself.",
    "".join(box(20 + 250 * i, 60, 220, 74, t, [s], fill="var(--wash)") for i, (t, s) in enumerate([("Solve a problem", "search over x"), ("Tune an optimizer", "search over its 56 settings"), ("Tune itself", "search over its own settings")]))
    + "".join(lab(130 + 250 * i, 36, t, w=600) for i, t in enumerate(["ordinary use", "one level up", "self-application"]))
    + arr("M590,134 C570,214 690,214 672,138", "var(--a)") + lab(630, 222, "the result does the next round")
    + lab(20, 190, "The code is identical in all three.", "start") + lab(20, 214, "Only the function it is asked to improve changes.", "start")),
    "To an optimizer, a program with 56 settings and a score is one more problem to solve. Nothing special is needed to point it at itself.")

SWAP = fig("The swap that separates better tools from harder problems", svg(760, 290, "A grid. Rows are improvers of different ages, columns are optimizers to be improved of different ages.",
    lab(470, 28, "what gets improved", w=600) + "".join(lab(320 + 100 * i, 54, t) for i, t in enumerate(["start", "gen 2", "gen 5", "gen 10"]))
    + lab(20, 92, "who does the improving", "start", 600) + "".join(lab(258, 98 + 46 * r, t, "end") for r, t in enumerate(["start", "gen 2", "gen 5", "gen 10"]))
    + "".join(f'<rect x="{274+100*c}" y="{74+46*r}" width="92" height="38" rx="4" fill="{"var(--a)" if r==c else "var(--wash)"}"/>' for r in range(4) for c in range(4))
    + lab(20, 200, "Down a column, only", "start") + lab(20, 219, "the tool changes.", "start") + lab(320, 280, "Along a row, only the problem changes. Blue is all that an ordinary run ever shows you.", "start")
    ).replace('x="320" y="280"', 'x="180" y="280"'), "An ordinary self-improvement run walks the diagonal, where both things change at once. Filling in the rest of the grid costs extra compute and separates them.")

GATE = fig("How a rewrite earns its place", svg(760, 230, "Champion program, language models rewrite it, champion tunes the rewrites, gate tests on fresh tasks, winner becomes champion.",
    box(10, 60, 150, 80, "Champion", ["current optimizer"]) + box(205, 60, 150, 80, "Rewrite", ["language models", "edit its code"]) + box(400, 60, 150, 80, "Tune", ["champion tunes", "each rewrite"]) + box(595, 60, 155, 80, "Gate", ["must win twice", "on fresh tasks"], stroke="var(--b)")
    + arr("M160,100 L201,100") + arr("M355,100 L396,100") + arr("M550,100 L591,100") + arr("M672,140 C672,212 86,212 85,144", "var(--a)") + lab(380, 216, "winner becomes the champion and tunes the next round")
    + lab(672, 48, "fixed by me")), "Nobody approves anything by hand. The gate, the tasks and the budget are the only parts I set, and the loop cannot touch them.")
ALL = dict(loop=LOOP, ladder=LADDER, self=SELF, swap_dia=SWAP, gate=GATE)

AGENT = fig("One life of the agent", svg(760, 300, "The agent file has solve and improve. Solve uses the worker model. Improve uses the brain and writes a child. A judge compares child and parent on hidden tasks. The winner becomes the agent.",
    '<rect x="16" y="46" width="236" height="150" rx="8" fill="none" stroke="var(--ink)" stroke-width="1.5"/>' + lab(134, 34, "the agent, one file", w=600)
    + box(32, 62, 204, 54, "solve()", ["answers tasks"]) + box(32, 126, 204, 54, "improve()", ["rewrites this whole file"])
    + box(318, 62, 170, 54, "Worker, 0.5B", ["frozen, same for all"], stroke="var(--line)") + box(318, 126, 170, 54, "Brain", ["13 sizes, frozen"], fill="var(--wash)", stroke="var(--a)")
    + arr("M236,89 L314,89") + arr("M236,153 L314,153", "var(--a)") + box(560, 108, 180, 80, "Child", ["a new agent file"]) + arr("M488,153 L556,150", "var(--a)")
    + box(560, 222, 180, 60, "Judge", ["65 hidden tasks"], stroke="var(--b)") + arr("M650,188 L650,218")
    + arr("M560,254 C340,262 150,262 134,200", "var(--b)") + lab(330, 284, "if the child is better, it becomes the agent"))
    , "Blue is what the agent controls. The judge, the tasks and the two models are outside its reach. In the unjudged runs the judge is missing and every child becomes the agent.")
ALL["agent"] = AGENT
