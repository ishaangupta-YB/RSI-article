"""Build the page from the text and the result files. No number in a chart is typed by hand. Figures of the older project are read from its own results."""
import html, importlib.util, json, re, sys
from pathlib import Path
import markdown, numpy as np
from scipy import stats
H = Path(__file__).resolve().parent; P = H.parents[1]; ROOT = P.parent; R = P / "results"
sys.path.insert(0, str(H)); import diagrams
rows = lambda f: [json.loads(l) for l in open(R / f)] if (R / f).exists() else []
rnd = lambda x, k=4: None if x is None else round(float(x), k)
TITLE = "How smart must a machine be to improve itself?"


def curve(l, n):
    """Score after each brain call, and the call at which the line died."""
    y, used = [l["start"]], 0
    for b in l["births"]: k = max(1, b["big"]); y += [y[-1]] * (k - 1) + [b["now"]]; used += k
    y = (y + [y[-1]] * n)[:n + 1]; return dict(y=[rnd(v) for v in y], dead=None if l["alive"] else min(used, n), gain=rnd(l["end"] - l["start"]), end=l["end"])


def ci(x): x = np.asarray(x, float); h = 1.96 * np.sqrt(max(x.mean() * (1 - x.mean()), 1e-9) / len(x)); return x.mean(), h


def data():
    B = json.loads((P / "brains.json").read_text()) + json.loads((P / "brains_more.json").read_text()); L = rows("lines.jsonl") + rows("lines_more.jsonl"); S = {d["brain"]: d["skill"] for d in rows("skill.jsonl")}; out = []
    for b in B:
        mine = [l for l in L if l["brain"] == b["id"]]
        if not mine: continue
        f = dict(nofile=0, worse=0, same=0, better=0); whole = all(sum(l["arm"] == a for l in mine) >= 3 for a in ("unjudged", "judged"))      # no averages for brains with unfinished lines
        for l in mine:
            for x in l["births"]: f["nofile" if x["fate"] in ("no child", "failed check") or str(x.get("why", "")).startswith("load") else "same" if x["fate"] == "copy" else x["fate"]] += 1
        out.append(dict(name=b["name"], label=b["label"].replace(" (the worker itself)", ""), params=b["params_b"], skill=rnd(S.get(b["id"])), fates=f, **{k: [curve(l, 8) for l in mine if l["arm"] == a] if whole else [] for k, a in (("un", "unjudged"), ("ju", "judged"), ("fr", "frozen"))}))
    out.sort(key=lambda b: (b["skill"] if b["skill"] is not None else (b["params"] or 500) / 1e4, b["params"] or 500)); D = dict(brains=out)
    D["heroStart"] = [b["name"] for b in out if b["un"] and b["ju"]].index("gemma-26b"); D["heroY"] = round(np.ceil(max(v for b in out for k in ("un", "ju") for l in b[k] for v in l["y"]) * 5) / 5, 1)
    D["critX"] = round(np.ceil(max([b["skill"] or 0 for b in out] + [.2]) * 5) / 5, 1); D["critLabels"] = json.loads((H / "labels.json").read_text())
    g = [100 * np.mean([l["gain"] for l in b[k]]) for b in out for k in ("un", "ju", "fr") if b[k]]; D["armsX"] = [float(np.floor(min(g) / 10) * 10), float(np.ceil(max(g) / 10) * 10)]
    E = {(d["version"], d["set"]): d for d in rows("exam.jsonl")}
    if E and L:
        bits = lambda v, s="sealed": [int(c) for c in E[v, s]["right"]]; v0 = next(b["parent"] for l in L for b in l["births"] if b["n"] == 0); X = []
        def add(name, vs, ours):
            m = np.mean([bits(v) for v in vs], 0); h = 1.96 * m.std(ddof=1) / np.sqrt(len(m)); X.append(dict(name=name, v=rnd(100 * m.mean(), 2), lo=rnd(100 * max(0, m.mean() - h), 2), hi=rnd(100 * (m.mean() + h), 2), ours=ours))
        add("The seed I wrote", [v0], 0); add("Program-writing agent I wrote by hand", [json.loads((P / "article/refs.json").read_text())["coder"]], 0)
        for b in out:
            v = [l["final"] for l in L if l["brain"] == next(q["id"] for q in B if q["name"] == b["name"]) and l["arm"] == "judged"]
            if b["ju"] and v and all((x, "sealed") in E for x in v) and any(x != v0 for x in v): add(b["label"], v, 1)
        D["exam"] = X; D["examX"] = float(np.ceil(max(x["hi"] for x in X) / 10) * 10)
    LL = rows("lines_long.jsonl")
    if LL:
        D["long"] = [dict(label=b["label"], x=list(range(25)), s=[dict(name=n, c=c, y=[rnd(v) for v in np.mean([curve(l, 24)["y"] for l in LL if l["brain"] == b["id"] and l["arm"] == a], 0)]) for a, c, n in (("unjudged", "c", "no judge"), ("judged", "a", "judged"))]) for b in B if all(sum(l["brain"] == b["id"] and l["arm"] == a for l in LL) >= 3 for a in ("unjudged", "judged"))]
        if D["long"]: D["longY"] = round(np.ceil(max(max(s["y"]) for w in D["long"] for s in w["s"]) * 5) / 5, 1)
    I = rows("improver.jsonl")
    if I:
        D["improver"] = []
        for b in B:
            for mid, pn in ((False, "from the seed"), (True, "from a middling version")):
                q = {e: np.array([100 * r["score"] for r in I if r["brain"] == b["id"] and r["mid"] == mid and r["evolved"] == e]) for e in (False, True)}
                if len(q[True]) < 2: continue
                z = {e: dict(v=rnd(v.mean(), 2), lo=rnd(v.mean() - stats.t.ppf(.975, len(v) - 1) * stats.sem(v), 2), hi=rnd(v.mean() + stats.t.ppf(.975, len(v) - 1) * stats.sem(v), 2)) for e, v in q.items()}
                D["improver"].append(dict(name=f"{b['label']}, {pn}", seed=z[False], evo=z[True]))
        D["impX"] = [0, float(np.ceil(max(max(r["seed"]["hi"], r["evo"]["hi"]) for r in D["improver"]) / 10) * 10)]
    f = R / "ideas.json"
    if f.exists():
        q = json.loads(f.read_text()); by = {b["name"]: b for b in q["brains"]}; D["ideas"] = dict(w=q["scores_with"], o=q["scores_without"], rows=[dict(label=b["label"], had=by[b["name"]]["had_idea"], of=by[b["name"]]["births_from_seed"]) for b in out if b["name"] in by]); D["ideaX"] = round(float(np.ceil(max(q["scores_with"]) * 10) / 10), 1)
    sp = importlib.util.spec_from_file_location("old_build", ROOT / "article/page/build.py"); old = importlib.util.module_from_spec(sp); sp.loader.exec_module(old); q = old.data(); D.update({k: q[k] for k in ("curves", "foreign")})
    return D


def code(v, a=None, z=None):
    s = (P / v).read_text(encoding="utf-8") if "/" in v else (R / f"versions/{v}.py").read_text(encoding="utf-8")
    if a: s = s[s.index(a):]
    if z and z in s[1:]: s = s[:s.index(z, 1)]
    return "<pre><code>" + html.escape(s.strip()) + "</code></pre>"


PARTS = [f for f in ("part1.md", "part2.md", "part3.md", "part3b.md", "part4.md", "part4c.md", "part4b.md", "part4d.md") if (P / "article" / f).exists()]


def slots():
    """Numbers for the text. Everything comes from facts.json and the other result files."""
    F = json.loads((R / "facts.json").read_text()); I = {b["name"]: b for b in json.loads((R / "ideas.json").read_text())["brains"]}; t = json.loads((R / "ideas.json").read_text())["total"]; O = json.loads((R / "one_line.json").read_text()); b = F["by_brain"]
    p = lambda x: f"{int(x + .5)}%"; pts = lambda x: f"{int(abs(x) + .5)}"; e = F["exam"]; fam = e["families"]; S = {d["name"]: 100 * d["skill"] for d in rows("skill.jsonl")}; above = [n for n in b if np.mean(b[n].get("judged", dict(gain=[0]))["gain"]) >= 10]; low = [n for n in b if "judged" in b[n] and n not in above]
    bu, au = F["below_unjudged"], F["above_unjudged"]
    V = json.loads((R / "verdict.json").read_text()); W = json.loads((R / "verdict_more.json").read_text()); rec = [100 * x for x in V["P3"]["by_brain"].values() if x > 0]; q = lambda x: f"{100 * x:.0f}"; q1 = lambda x: f"{100 * x:.1f}"
    extra = json.loads((P / "article/late.json").read_text()) if (P / "article/late.json").exists() else {}
    C = lambda b, a: sum(l["brain"] == b["id"] and l["arm"] == a for l in rows("lines_more.jsonl")); part = [b["label"] for b in json.loads((P / "brains_more.json").read_text()) if b["name"] in F["by_brain"] and min(C(b, "unjudged"), C(b, "judged")) < 3]; part = ", ".join(part[:-1]) + " and " + part[-1]
    return dict(FRESH=extra.get("FRESH", "That run is still going as I write. The result will be added here with its date, whichever way it comes out."), LONG=extra.get("LONG", "Eight rewrites are not many. Lines with 24 are still running, and I will add their result here with its date, whichever way it comes out."), incomplete=f"The first five rows cover the {V['brains']} main brains. A thirteenth, Gemma 4 12B, was so slow on my servers that I dropped it before it finished one rewrite. In the follow-up, {part} have unfinished lines, so the averages leave them out. Qwen3 VL 4B was on the list too and never ran." + ("" if "qwen3.5-35b" in S else " The provider had put Qwen3.5 35B to sleep, although the one judged line it finished went up by 26 points."), **{k: p(100 * json.loads((R / 'skill_lenient.json').read_text())[n][w]) for k, n, w in (('l8_soft', 'llama-8b', 'lenient'), ('l3', 'llama-3b', 'strict'), ('l3_soft', 'llama-3b', 'lenient'))}, pA_s=f"{W['A']['skill']:.2f}", pA_z=f"{W['A']['size']:.2f}", **{k: f"{100 * x + 0:.1f}" for k, x in zip(("c_gap", "c_lo", "c_hi"), W["C"]["evolved_minus_seed"])}, **{k: f"{100 * np.mean([r['score'] for r in rows('improver.jsonl') if r['evolved'] == e]):.0f}%" for k, e in (("c_evo", True), ("c_seed", False))}, b_late=f"{np.mean([W['B'][a]['per_call_9_to_24'] for a in ('judged', 'unjudged')]):.1f}", b_early=f"{np.mean([W['B'][a]['per_call_1_to_8'] for a in ('judged', 'unjudged')]):.1f}", rec_judge=f"{100 * V['P3']['same_on_judge_kinds'][0]:.1f}", rec_min=f"{min(rec):.0f}", rec_max=f"{max(rec):.0f}", p1_r=f"{V['P1']['spearman']:.2f}, p = {V['P1']['p']:.2f}", p2=q(V["P2"]["judged_minus_unjudged"][0]), p2_lo=q(V["P2"]["judged_minus_unjudged"][1]), p2_hi=q(V["P2"]["judged_minus_unjudged"][2]),
                p3=q1(V["P3"]["judged_minus_frozen_exam"][0]), p3_lo=q1(V["P3"]["judged_minus_frozen_exam"][1]), p3_hi=q1(V["P3"]["judged_minus_frozen_exam"][2]), p4_gain=q(V["P4"]["gain"][0]), p4_exam=q(V["P4"]["exam_gain"][0]), p5=p(100 * V["P5"]["share_in_first_3"]), pA_n=W["A"]["brains"], brains_born=F["brains_with_births"], births=F["births"], brains=F["brains_with_finished_lines"], versions=F["versions"], bj_lines=F["below_judged"]["lines"], aj_lines=F["above_judged"]["lines"], aj_min=pts(F["above_judged"]["min"]), aj_max=pts(F["above_judged"]["max"]), bu_dead=bu["dead"], bu_lines=bu["lines"], all_dead=bu["dead"] + au["dead"], all_un=bu["lines"] + au["lines"],
                best_without=p(100 * t["best_without"]), without=t["children_without"], with_idea=t["children_with_idea"], nemo_of=I["nemotron-30b"]["births_from_seed"], mini_of=I["minicpm5-2b"]["births_from_seed"], q8_of=I["qwen3-8b"]["births_from_seed"], q9_had=I["qwen3.5-9b"]["had_idea"], q9_of=I["qwen3.5-9b"]["births_from_seed"], q8=p(S["qwen3-8b"]), ds=p(S["deepseek-flash"]),
                skill_above_min=p(min(S[n] for n in above if n in S)), skill_below_max=p(max(S[n] for n in low if n in S)), gemma_j=pts(b["gemma-26b"]["judged"]["mean"]), mimo_j=pts(b["mimo-flash"]["judged"]["mean"]), gemma_u=pts(b["gemma-26b"]["unjudged"]["mean"]), mimo_u=pts(b["mimo-flash"]["unjudged"]["mean"]), fragile_dead=b["gemma-26b"]["unjudged"]["dead"] + b["mimo-flash"]["unjudged"]["dead"],
                ex_judge=p(e["above_judged_mean"]["judge"]), ex_sealed=p(e["above_judged_mean"]["sealed"]), ex_seed=p(e["seed"]["sealed"]), ex_hand=p(e["by_hand"]["sealed"]), fam_arith=p(np.mean([fam["basic_arithmetic"], fam["chain_sum"]])), one_bad=O["agents"] - O["kept_both_lines"], one_n=O["agents"], trials=F["births_with_a_trial"], first1=p(100 * F["share_in_first_call"]), first3=p(100 * F["share_of_gain_in_first_3_calls"]))


def page():
    body = "\n".join((P / "article" / f).read_text() for f in PARTS); sl = slots()
    for k, v in sl.items(): body = body.replace(f"@@{k}@@", str(v))
    if "@@" in body: print("OPEN SLOTS", sorted(set(re.findall(r"@@\w+@@", body))))
    m = (P / "article/meta.json").read_text().replace("@@brains_born@@", str(sl["brains_born"])); M = json.loads(m); D = data(); nav = []

    text = body

    def f(x):
        k = x.group(1)
        if k in diagrams.ALL: h = diagrams.ALL[k]
        elif k.startswith("code|"):                                    # {{fig:code|Title|label=file@from@to;label=file@from@to|Caption}}
            _, title, parts, cap = k.split("|", 3); h = diagrams.fig(title, '<div class="two">' + "".join(f"<div><h5>{a}</h5>{code(*b.split('@'))}</div>" for a, b in (p.split("=", 1) for p in parts.split(";"))) + "</div>", cap)
        else: name, title, cap = k.split("|", 2); h = diagrams.fig(title, f'<div data-fig="{name}"></div>', cap)
        return "\n\n" + h.replace("\n\n", "\n&#8203;\n") + "\n\n"
    body = re.sub(r"^\{\{fig:(.*?)\}\}$", f, body, flags=re.M); (P / "article/article.md").write_text(f"# {TITLE}\n\n" + text)
    h = markdown.markdown(body, extensions=["tables", "fenced_code", "toc", "md_in_html"]).replace("<table>", '<div class="wide"><table class="stack">').replace("</table>", "</table></div>")

    def lab(t):
        heads = [re.sub("<.*?>", "", x) for x in re.findall(r"<th.*?>(.*?)</th>", t.group(0))]
        def row(r): it = iter(heads); return re.sub(r"<td(.*?)>", lambda c: f'<td{c.group(1)} data-l="{next(it, "")}">', r.group(0))
        return re.sub(r"<tr>.*?</tr>", row, t.group(0), flags=re.S)
    h = re.sub(r"<table.*?</table>", lab, h, flags=re.S)
    for i, t in re.findall(r'<h2 id="(.*?)">(.*?)</h2>', h): s = M["nav"].get(t, t); nav.append(f'<a href="#{i}">{s}</a>') if s != "-" else None
    out = (H / "template.html").read_text(); lede = "".join(f"<p>{x}</p>" for x in M["lede"]) + f'<p class="by">{M["by"]}</p>'
    for k, v in dict(title=TITLE, search=M["search"], lede=lede, nav="".join(nav), body=h, data=json.dumps(D).replace("</", "<\\/"), js=(H / "charts.js").read_text()).items(): out = out.replace("{{%s}}" % k, v)
    assert not re.search(r"\{\{(fig|title|body|data|js|nav|lede|search)", out); (H / "index.html").write_text(out); print("built", len(out), "words", len(re.sub("<.*?>", " ", re.sub("<pre>.*?</pre>", "", h, flags=re.S)).split()))


if __name__ == "__main__": page()
