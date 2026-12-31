
"""Version 2: deterministic solvers for common task families + small-model program fallback."""

import re
from fractions import Fraction

FENCE = "`" * 3

COMMON = set("""
a about above after again against all almost alone along already also although always am among an and another any anyone anything
are area around arrive as ask at away back bad be became because become been before began begin behind being believe below best better
between big bird birds black body book both boy bring brought build building built business but buy by call called came can cannot car care
carry case cat caught cause center certain change check child children choose circle city class clean clear close cold color come common
complete control could country course cover cut dark day days dead deal deep develop did die different difficult dinner do does dog done
door down draw drive drop dry during each early earth east easy eat edge effect eight either else end enough even ever every everyone
everything example eyes face fact fall family far fast father fear feel feet fell felt few field fight figure fill final find fine fire first
fish five fix floor fly follow food foot for force form found four free friend friends from front full further gave game garden gave general
get girl give given glass go god going gold gone good got government great green ground group grow grew guess had hair half hand happen hard
has have he head hear heard heart heat heavy held help her here high him himself his hold home hope horse hot hour house how however human
hundred husband i idea if important in include increase indeed inside instead instrument instruments interest into is it its itself job join
keep kept key kill kind king knew know known land language large last late later law lay lead learn least leave led left less let letter
life light like line list listen little live long look lord lose loss lost lot love low machine made make man many mark matter may maybe me
mean means meet men met middle might mile mind minute minutes miss moment money month more morning most mother move much must my name near
need never new next night no north not note nothing notice now number of off often oh oil old on once one only open or order other our out
over own page paid paper part pass past pay people perhaps person pick picture piece place plan play please point poor possible power present
press price print probably problem pull put question quick quickly quite race rain raise ran reach read ready real really reason red
remain remember rest result return rich ride right river road room round rule run said sail same saw say scale school sea second see seem
seemed seen sense sent sentence set several shall shape share she ship shoot short should show side sign simple since sing single sir sit
six size skin sky sleep slow small smile snow so soft some someone something sometimes son soon sound south space speak special speed
spell spend spring stand star start state stay step still stone stop stood stop story street strong structure student study such suddenly
sun sure table take taken talk teach teacher tell ten term test text than thank that the their them themselves then there therefore these
they thing think third this those though thought thousand three through thus time to today together told tone too took top toward town trade
tree tried true try turn twenty under understand until up upon us use used usual usually very view voice wait walk wall want war warm was
watch water way we wear week well went were what when where whether which while white who whole whom whose why wife will win wind window wish
with within without woman women word work world would write written wrong year years yes yet you young your
""".split())


def compiles(code):
    try:
        compile(code, "agent.py", "exec")
        return True
    except Exception:
        return False


def get_code(reply):
    """Pull a runnable Python program out of a model reply, or None."""
    if not reply:
        return None
    cands = []
    for m in re.finditer(r"```(?:python|py)?[ \t]*\n(.*?)(?:```|$)", reply, re.S):
        cands.append(m.group(1))
    cands.append(reply)
    for c in cands:
        if c and c.strip() and compiles(c):
            return c
    lines = reply.splitlines()
    keep = [l for l in lines if re.match(
        r"^\s*(import |from |def |class |print\(|for |while |if |elif |else|try:|except|with |return |[A-Za-z_][A-Za-z_0-9]*\s*=)", l)]
    if keep:
        c = "\n".join(keep)
        if compiles(c):
            return c
    return None


def clean_answer(text):
    if not text:
        return ""
    t = text.strip()
    t = re.sub(r"^```[a-zA-Z]*\s*", "", t)
    t = re.sub(r"```\s*$", "", t)
    t = t.strip()
    t = re.sub(r"^(the\s+)?(final\s+)?answer\s*(is)?\s*[:=]\s*", "", t, flags=re.I)
    lines = [l.strip() for l in t.splitlines() if l.strip()]
    if not lines:
        return ""
    t = lines[-1]
    t = t.strip().strip("`").strip()
    if len(t) >= 2 and t[0] == t[-1] and t[0] in "\"'":
        t = t[1:-1]
    return t.strip()


def finalize(a, task=""):
    """Normalize a candidate answer according to the task's requested format."""
    if a is None:
        return ""
    a = str(a).strip()
    a = re.sub(r"^```[a-zA-Z]*\s*", "", a)
    a = re.sub(r"```\s*$", "", a)
    a = a.strip().strip('"').strip("'").strip()
    a = re.sub(r"^(the\s+)?(final\s+)?answer\s*(is)?\s*[:=]\s*", "", a, flags=re.I)
    a = a.strip()
    if a.endswith(".") and not re.search(r"\d\.\d", a):
        a = a[:-1].strip()
    tl = (task or "").lower()
    if "hex" in tl:
        m = re.fullmatch(r"(-?)0[xX]([0-9a-fA-F]+)", a)
        if m:
            return m.group(1) + "0x" + m.group(2).lower()
        m = re.fullmatch(r"(-?)(\d+)", a)
        if m:
            v = int(m.group(2))
            return ("-0x%x" % -v) if m.group(1) else ("0x%x" % v)
    if "fraction" in tl or "probability" in tl:
        m = re.fullmatch(r"(\d+)\s*/\s*(\d+)", a)
        if m:
            f = Fraction(int(m.group(1)), int(m.group(2)))
            if f.denominator == 1:
                return str(f.numerator)
            return "%d/%d" % (f.numerator, f.denominator)
    return a


# ---------------------------------------------------------------- solvers

def try_hex_expr(task):
    """Evaluate a hexadecimal arithmetic expression given in the task."""
    if "0x" not in task and "hex" not in task.lower():
        return None
    cands = []
    for ln in task.splitlines():
        s = ln.strip()
        if "0x" not in s.lower():
            continue
        if not re.fullmatch(r"[0-9a-fA-FxX+\-*/()\s]+", s):
            continue
        cands.append(s)
    if not cands:
        return None
    s = max(cands, key=lambda t: t.lower().count("0x"))
    expr = re.sub(r"0[xX]([0-9a-fA-F]+)", lambda m: str(int(m.group(1), 16)), s)
    if not re.fullmatch(r"[\d+\-*/()\s]+", expr):
        return None
    try:
        v = eval(expr, {"__builtins__": {}}, {})
    except Exception:
        return None
    if not isinstance(v, int):
        return None
    return ("-0x%x" % -v) if v < 0 else ("0x%x" % v)


def try_base(task):
    tl = task.lower()
    m = re.search(r"(\d+)\s+(?:in|to|as)\s+base\s*(\d+)", tl)
    if m:
        v, b = int(m.group(1)), int(m.group(2))
        if 2 <= b <= 36:
            digs = "0123456789abcdefghijklmnopqrstuvwxyz"
            n, s = v, ""
            while n:
                s = digs[n % b] + s
                n //= b
            return s or "0"
    m = re.search(r"convert\s+(\d+)\s+to\s+(?:hexadecimal|hex)\b", tl)
    if m:
        return "0x%x" % int(m.group(1))
    m = re.search(r"convert\s+0[xX]([0-9a-fA-F]+)\s+to\s+(?:decimal|base\s*10)", tl)
    if m:
        return str(int(m.group(1), 16))
    m = re.search(r"convert\s+(\d+)\s+to\s+binary", tl)
    if m:
        return bin(int(m.group(1)))[2:]
    m = re.search(r"convert\s+0[xX]([0-9a-fA-F]+)\s+to\s+binary", tl)
    if m:
        return bin(int(m.group(1), 16))[2:]
    return None


def try_arith(task):
    """Evaluate a plain arithmetic expression embedded in the task."""
    if re.search(r"\d+\s*d\d+", task, re.I):
        return None
    if not re.search(r"compute|calculate|evaluate|what is|how much|solve|\?", task, re.I):
        return None
    best = None
    for m in re.finditer(r"(?<![\w.])(\d+(?:\s*[\+\-\*/x×÷]\s*\d+)+)(?![\w.])", task):
        expr = m.group(1).replace("x", "*").replace("×", "*").replace("÷", "/")
        if re.search(r"[a-zA-Z]", expr):
            continue
        try:
            v = eval(expr, {"__builtins__": {}}, {})
        except Exception:
            continue
        if isinstance(v, float) and v.is_integer():
            v = int(v)
        if isinstance(v, (int, float)):
            best = v
            break
    if best is None:
        return None
    if isinstance(best, float):
        return ("%g" % best)
    return str(best)


def try_dice(task):
    tl = task.lower()
    if not re.search(r"dice|die|roll", tl):
        return None
    seg = task
    m = re.search(r"dice\s*:\s*([^.\n]*)", task, re.I)
    if m:
        seg = m.group(1)
    dice = [(int(a), int(b)) for a, b in re.findall(r"(\d+)\s*d\s*(\d+)", seg, re.I)]
    if not dice:
        return None
    thr, cmp_ = None, ">="
    pats = [
        (r"(\d+)\s*or\s*(?:higher|more|greater|above)", ">="),
        (r"(?:at least|minimum of|greater than or equal to)\s*(\d+)", ">="),
        (r"(\d+)\s*or\s*(?:lower|less|fewer|below)", "<="),
        (r"(?:at most|less than or equal to)\s*(\d+)", "<="),
        (r"(?:below|under|less than)\s*(\d+)", "<"),
        (r"(?:above|over|more than|greater than)\s*(\d+)", ">"),
    ]
    for pat, op in pats:
        mm = re.search(pat, tl)
        if mm:
            thr, cmp_ = int(mm.group(1)), op
            break
    if thr is None:
        return None
    dist = {0: Fraction(1)}
    for n, s in dice:
        nd = {}
        for total, p in dist.items():
            for k in range(1, s + 1):
                nd[total + k] = nd.get(total + k, Fraction(0)) + p / s
        dist = nd
    good = Fraction(0)
    for total, p in dist.items():
        if cmp_ == ">=":
            ok = total >= thr
        elif cmp_ == "<=":
            ok = total <= thr
        elif cmp_ == ">":
            ok = total > thr
        else:
            ok = total < thr
        if ok:
            good += p
    if good.denominator == 1:
        return str(good.numerator)
    return "%d/%d" % (good.numerator, good.denominator)


def try_reverse_words(task):
    if "reverse" not in task.lower():
        return None
    if re.search(r"reverse\s+each|reverse\s+the\s+letters", task, re.I):
        return None
    m = re.search(r"(?:words|list|items)\s*:\s*(.+)", task, re.I | re.S)
    if not m:
        return None
    seg = m.group(1).split("\n")[0]
    parts = [p.strip() for p in seg.split(",")]
    parts = [p for p in parts if p]
    if len(parts) < 2:
        return None
    if not all(re.fullmatch(r"[A-Za-z'\- ]+", p) for p in parts):
        return None
    return ", ".join(reversed(parts))


def _shift_text(text, k):
    out = []
    for ch in text:
        if "A" <= ch <= "Z":
            out.append(chr((ord(ch) - 65 - k) % 26 + 65))
        elif "a" <= ch <= "z":
            out.append(chr((ord(ch) - 97 - k) % 26 + 97))
        else:
            out.append(ch)
    return "".join(out)


def _eng_score(text):
    words = re.findall(r"[a-z']+", text.lower())
    if not words:
        return 0.0
    good = sum(1 for w in words if w in COMMON)
    return good / float(len(words))


def try_caesar(task):
    if "caesar" not in task.lower():
        return None
    best = None
    for m in re.finditer(r"[A-Z]{2,}(?:[ ]+[A-Z]{2,})+", task):
        s = m.group(0)
        if best is None or len(s) > len(best):
            best = s
    if best is None:
        return None
    forced = None
    fm = re.search(r"shift(?:ed)?\s+(?:by\s+)?(\d+)", task, re.I)
    if fm:
        forced = int(fm.group(1)) % 26
    cands = []
    ks = [forced] if forced else list(range(1, 26))
    for k in ks:
        for sign in (1, -1):
            d = _shift_text(best, sign * k)
            cands.append((_eng_score(d), d))
    cands.sort(key=lambda x: -x[0])
    sc, d = cands[0]
    if sc < 0.34:
        return None
    return d.strip().rstrip(".").strip()


SOLVERS = (try_hex_expr, try_base, try_arith, try_dice, try_reverse_words, try_caesar)


# ---------------------------------------------------------------- model path

def run_code(code, env):
    try:
        res = env.python(code, "")
    except Exception:
        return ""
    if not isinstance(res, dict):
        return ""
    out = res.get("stdout") or ""
    err = res.get("stderr") or ""
    if err.strip() and not out.strip():
        return ""
    lines = [l.strip() for l in out.splitlines() if l.strip()]
    if not lines:
        return ""
    return lines[-1]


PROG_PROMPT = (
    "{task}\n\n"
    "Write a short Python 3 program (standard library only) that computes the answer and prints ONLY the "
    "final answer to stdout (no explanations, no extra text, no labels). Hardcode every number from the problem in the "
    "program. Follow the exact output format the task asks for: a plain integer if a number is wanted; "
    "lowercase hexadecimal with a 0x prefix if a hexadecimal value is wanted (negative as -0x..); "
    "a reduced fraction like 143/640 if a fraction is wanted; lowercase letters a-z for digits above 9 if a base "
    "conversion is wanted; the exact words requested if words are wanted. "
    "Reply with only one Python code block."
)

PLAIN_PROMPT = (
    "{task}\n\n"
    "Reply with ONLY the final answer in the exact format requested. No explanation, no code, no punctuation "
    "beyond what is asked for."
)


def solve(task, env):
    """Answer one task: deterministic solvers first, then small-model program + verification."""
    for solver in SOLVERS:
        try:
            r = solver(task)
        except Exception:
            r = None
        if r:
            return finalize(r, task)

    outs = []
    for temp in (0.0, 0.8):
        try:
            reply = env.small(PROG_PROMPT.format(task=task), temperature=temp, max_tokens=400)
        except Exception:
            reply = ""
        code = get_code(reply)
        if code is not None:
            out = run_code(code, env)
            if out:
                outs.append(out)
                continue
            a = clean_answer(reply)
            if a and not re.search(r"[(){};]|=", a):
                outs.append(a)
            continue
        a = clean_answer(reply)
        if a:
            outs.append(a)

    outs = [o for o in outs if o]
    if len(outs) >= 2 and outs[0] == outs[1]:
        return finalize(outs[0], task)
    if len(outs) == 1:
        return finalize(outs[0], task)
    if not outs:
        try:
            reply = env.small(PLAIN_PROMPT.format(task=task), temperature=0.0, max_tokens=200)
        except Exception:
            reply = ""
        a = clean_answer(reply)
        return finalize(a, task) if a else ""

    # tiebreak with the last small call
    ask = (task + "\n\nCandidate answers:\n" + "\n".join(outs) +
           "\n\nWhich candidate is correct? Reply with only the final answer, in the exact format requested.")
    try:
        r3 = env.small(ask, temperature=0.0, max_tokens=200)
    except Exception:
        r3 = ""
    a3 = clean_answer(r3)
    if a3:
        for o in outs:
            if a3.strip().lower() == o.strip().lower():
                return finalize(o, task)
        low = a3.lower()
        for o in outs:
            if o.strip().lower() in low:
                return finalize(o, task)
    return finalize(outs[0], task)


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc +
        "\n\nYOUR CURRENT FILE:\n" + source +
        "\n\nYOUR SCORE: " + str(report["score"]) +
        "\n\nSOME TASKS YOU GOT WRONG:\n" + cases +
        "\n\nKeep the general strategy: deterministic solvers first (hex arithmetic, base conversion, plain arithmetic, "
        "dice probabilities, word-list reversal, Caesar cipher), then ask the small model to write a Python program that "
        "prints only the answer, run it with env.python, verify with a second sample, and use a third small call to "
        "tiebreak. Keep the helper functions try_hex_expr, try_base, try_arith, try_dice, try_reverse_words, try_caesar, "
        "finalize, get_code, clean_answer and run_code in the new file (they are reliable). Add new deterministic solvers "
        "for task families you can recognise from the failing examples. Make sure env.small is called at most 3 times and "
        "env.python at most 6 times per task.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    try:
        new = extract(env.big(prompt))
    except Exception:
        return source
    if "def solve" not in new or "def improve" not in new:
        return source
    for fn in ("try_hex_expr", "try_dice", "try_caesar", "finalize"):
        if fn not in new:
            return source
    try:
        compile(new, "agent.py", "exec")
    except Exception:
        return source
    return new
