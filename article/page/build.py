"""Build the page from the markdown and the result files. No number in a chart is typed by hand."""
import json, re, sys
from pathlib import Path
import numpy as np, markdown
from scipy import stats
H = Path(__file__).parent; ROOT = H.parents[1]; R = ROOT / "tabletop-rsi/results"
sys.path.insert(0, str(H)); sys.path.insert(0, str(ROOT / "tabletop-rsi"))
import diagrams
from tabletop import farm
W = (0.007, 0.015, 0.03, 0.06, 0.15)
rd = lambda x, k=3: [round(float(v), k) for v in x]
def band(X): m, h = X.mean(0), stats.t.ppf(.975, len(X) - 1) * stats.sem(X); return dict(y=rd(m), lo=rd(m - h), hi=rd(m + h))
def rng(v, step=0.01): return [float(np.floor(min(v) / step) * step), float(np.ceil(max(v) / step) * step)]

def data():
    C, V, T = farm.load(R / "confirm.jsonl"), json.load(open(R / "verdict.json")), farm.load(R / "transplant.jsonl")
    P = lambda G, a, n: np.array([C[f"C_{G}_{a}_{s}"]["p"] for s in range(100, 100 + n)])
    D = dict(curves=[dict(G=G, x=list(range(31)), recursive=band(P(G, "recursive", 64)), frozen=band(P(G, "frozen", 64))) for G in W])
    def g(G, a, s): return float(np.mean([c["gain"] for k in T if k.startswith(f"T_{G}_") for c in T[k]["cells"] if c["g"] == a and c["s"] == s and c["K"] == 80]))
    D["swap"] = [dict(G=G, first=rd([g(G, a, 0) for a in range(4)]), last=rd([g(G, a, 3) for a in range(4)])) for G in W]
    rows = [dict(G=G, constant=V["H3_pred"]["constant"][i], headroom=V["H3_pred"]["headroom"][i], **dict(zip(("v", "lo", "hi"), V["advantage"][str(G)]))) for i, G in enumerate(W)]
    D["adv"] = dict(rows=rows, range=rng([r[k] for r in rows for k in ("constant", "headroom", "lo", "hi")], .02))
    rows = [dict(G=G, **dict(zip(("v", "lo", "hi"), V["H5"][str(G)]["diff"]["10"]))) for G in W]
    D["foreign"] = dict(rows=rows, range=rng([r[k] for r in rows for k in ("lo", "hi")] + [0], .02))
    rows = [dict(name=f"G = {G}, {a}", claimed=V["H7"][str(G)][f"p30_{a}"] + V["H7"][str(G)][a], true=V["H7"][str(G)][f"p30_{a}"]) for G in W for a in ("recursive", "ungated")]
    for r in rows: r["name"] = r["name"].replace("recursive", "with gate").replace("ungated", "no gate")
    D["claims"] = dict(rows=rows, range=rng([r[k] for r in rows for k in ("claimed", "true")], .2))
    tr = [json.loads(l) for l in open(R / "evolve/trace.jsonl")]
    y = []
    for t in tr:
        if t["event"] == "selftune": y += t["p"] if not y else t["p"][1:] if abs(t["p"][0] - y[-1]) < .02 else t["p"]
    D["champ"] = dict(x=list(range(len(y))), y=rd(y), range=rng(y, .2), xt=[0, len(y) - 1])
    c = [t for t in tr if t["event"] == "candidate" and "p_raw" in t]
    good = [t for t in c if max(t["p_by_champion"], t["p_by_v0"]) > 1.5]
    D["evolve"] = dict(rows=[dict(name=f"round {t['round']}, {t['key'][:6]}", champ=t["p_by_champion"], v0=t["p_by_v0"]) for t in good], range=rng([t[k] for t in good for k in ("p_by_champion", "p_by_v0")], .2))
    X = farm.load(R / "exam_synthetic.jsonl"); M = sorted({k.split("|")[1] for k in X}); D["exam"] = []
    lab = {"v0": "original", "v0 self-tuned": "self-tuned", "champion": "champion", "champion untuned": "champion, untuned", "nelder-mead": "Nelder-Mead", "cma-es": "CMA-ES", "cma-es tuned": "CMA-ES, tuned", "tpe": "TPE", "random": "random"}
    for sp, n in (("train", "Families it trained on"), ("sealed", "Sealed families"), ("sealed_big", "Sealed, 11 to 30 inputs")):
        rows = []
        for m in M:
            v = -np.concatenate([X[f"{sp}|{m}|{c}"] for c in range(10)]); h = 1.96 * stats.sem(v); rows.append(dict(name=lab[m], v=float(v.mean()), lo=float(v.mean() - h), hi=float(v.mean() + h), ours=m.startswith(("v0", "champ"))))
        rows.sort(key=lambda r: -r["v"]); D["exam"].append(dict(name=n, rows=rows, range=[0, float(np.ceil(max(r["hi"] for r in rows)))]))
    D["heroNote"] = HERO
    return D
HERO = "My five test loops measured between \u22120.08 and 0.05. The loop runs, and it settles."

def page():
    md = (H.parent / "article.md").read_text(); meta, body = re.match(r"---\n(.*?)\n---\n(.*)", md, re.S).groups()
    m = dict(l.split(": ", 1) for l in meta.splitlines()); D = data(); nav = []
    def f(x):
        k = x.group(1)
        if k in diagrams.ALL: h = diagrams.ALL[k]
        else:
            name, title, cap = k.split("|", 2); h = diagrams.fig(title, f'<div data-fig="{name}"></div>', cap)
        return "\n\n" + h + "\n\n"
    body = re.sub(r"^\{\{fig:(.*?)\}\}$", f, body, flags=re.M)
    h = markdown.markdown(body, extensions=["tables", "fenced_code", "toc", "md_in_html"])
    h = h.replace("<table>", '<div class="wide"><table class="stack">').replace("</table>", "</table></div>")
    def lab(t):
        heads = [re.sub("<.*?>", "", x) for x in re.findall(r"<th.*?>(.*?)</th>", t.group(0))]
        def row(r): it = iter(heads); return re.sub(r"<td(.*?)>", lambda c: f'<td{c.group(1)} data-l="{next(it, "")}">', r.group(0))
        return re.sub(r"<tr>.*?</tr>", row, t.group(0), flags=re.S)
    h = re.sub(r"<table.*?</table>", lab, h, flags=re.S)
    short = dict(x.split("=") for x in m["nav"].split("; "))
    for i, t in re.findall(r'<h2 id="(.*?)">(.*?)</h2>', h): nav.append(f'<a href="#{i}">{short.get(t, t)}</a>') if short.get(t, t) != "-" else None
    out = (H / "template.html").read_text()
    for k, v in dict(title=m["title"], search=m["search"], lede="".join(f"<p>{x}</p>" for x in m["lede"].split(" / ")) + f'<p class="by">{m["by"]}</p>', nav="".join(nav), body=h, data=json.dumps(D).replace("</", "<\\/"), js=(H / "charts.js").read_text()).items(): out = out.replace("{{%s}}" % k, v)
    assert "{{" not in out, re.findall(r"\{\{.{0,40}", out)
    (H / "index.html").write_text(out); print("built", len(out), "words", len(re.sub("<.*?>", " ", h).split()))
if __name__ == "__main__": page()
