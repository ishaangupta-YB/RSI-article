
"""Version 2: richer deterministic handlers (dice odds, base conversion, hex/bit
expressions, family-tree relations) plus model-written programs with fallback."""

import re
import math

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts: raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try: compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError): continue
        if "def solve" in b and "def improve" in b: return b
    return blocks[0]


def extract_code(reply):
    """Pull Python code out of a reply: fenced blocks first, else whole reply."""
    parts = reply.split(FENCE + "python")[1:]
    cands = []
    for p in parts:
        cands.append(p.split(FENCE, 1)[0])
    if not cands:
        cands = [reply.split(FENCE + "python")[-1]]
    for c in cands:
        try:
            compile(c, "prog.py", "exec")
            if "print" in c: return c
        except (SyntaxError, ValueError):
            continue
    try:
        compile(reply, "prog.py", "exec")
        if "print" in reply: return reply
    except (SyntaxError, ValueError):
        pass
    return None


# ---------------- deterministic handlers ----------------

def reverse_words(t):
    m = re.search(r"[Rr]everse (?:this )?(?:list of )?words\s*:\s*(.+)", t, re.S)
    if m:
        words = [w.strip() for w in m.group(1).split(",") if w.strip()]
        return ", ".join(reversed(words))
    return None


def count_letter(t):
    m = re.search(r'[Hh]ow many times does (?:the letter )["\']?([A-Za-z])["\']? appear in (?:the )?text\s*:\s*["\'](.*?)["\']', t, re.S)
    if m:
        return str(m.group(2).count(m.group(1)))
    return None


def base_conv(t):
    m = re.search(r"base-?\s*(\d+)\s+number\s+([0-9a-zA-Z]+)\s+to\s+(?:base-?\s*(\d+)|([a-zA-Z]+))", t, re.I)
    if not m: return None
    src = int(m.group(1))
    try:
        val = int(m.group(2), src)
    except ValueError:
        return None
    if m.group(3):
        dst = int(m.group(3))
    else:
        w = m.group(4).lower()
        dst = {"binary": 2, "bin": 2, "hex": 16, "hexadecimal": 16, "octal": 8,
               "oct": 8, "decimal": 10, "dec": 10}.get(w)
        if dst is None: return None
    neg = val < 0
    val = abs(val)
    digs = "0123456789abcdefghijklmnopqrstuvwxyz"
    if val == 0: return "0"
    out = ""
    while val:
        out = digs[val % dst] + out
        val //= dst
    return ("-" if neg else "") + out


def dice_odds(t):
    low = t.lower()
    if "fraction" not in low: return None
    dice = re.findall(r"\b(\d*)\s*d\s*(\d+)\b", low)
    if not dice: return None
    m = re.search(r"rolling\s+(\d+)\s+or\s+(higher|lower|less|more)", low)
    if not m: return None
    target = int(m.group(1))
    direction = m.group(2)
    higher = direction in ("higher", "more")
    ways = {0: 1}
    total = 1
    for cnt, sides in dice:
        c = int(cnt) if cnt else 1
        s = int(sides)
        for _ in range(c):
            total *= s
            nw = {}
            for v, k in ways.items():
                for f in range(1, s + 1):
                    nw[v + f] = nw.get(v + f, 0) + k
            ways = nw
    good = sum(k for v, k in ways.items() if (v >= target if higher else v <= target))
    if good == 0: return "0/1"
    if good == total: return "1/1"
    g = math.gcd(good, total)
    return "%d/%d" % (good // g, total // g)


def hex_expr(t):
    for line in reversed([l.strip() for l in t.splitlines()]):
        if "0x" not in line: continue
        if not re.fullmatch(r"[0-9a-fA-Fx()<>+\-*^&|~\s]+", line): continue
        if not re.search(r"[+\-*/^&|~<>]", line): continue
        expr = line.replace("^", "**")
        try:
            val = eval(expr, {"__builtins__": {}}, {})
        except Exception:
            return None
        if isinstance(val, float):
            val = int(val)
        if "hex" in t.lower():
            return hex(val)
        return str(val)
    return None


def arithmetic(t):
    m = re.search(r"([\d]+\s*(?:[+\-*/^().\s]*\d+)+)", t)
    if m and re.search(r"[+\-*/^]", m.group(1)):
        expr = m.group(1).replace("^", "**")
        try:
            val = eval(expr, {"__builtins__": {}}, {})
            if isinstance(val, float) and val.is_integer(): val = int(val)
            return str(val)
        except Exception:
            pass
    return None


# ---------------- family relations ----------------

GENDERS = {
    "michael": "m", "harry": "m", "david": "m", "james": "m", "john": "m", "tom": "m",
    "thomas": "m", "peter": "m", "paul": "m", "george": "m", "henry": "m", "jack": "m",
    "charlie": "m", "charles": "m", "daniel": "m", "matthew": "m", "luke": "m",
    "brian": "m", "kevin": "m", "sam": "m", "samuel": "m", "oliver": "m", "william": "m",
    "alex": "m", "adam": "m", "eric": "m", "ryan": "m", "simon": "m", "mark": "m",
    "steve": "m", "steven": "m", "mike": "m", "joseph": "m", "joe": "m", "ben": "m",
    "benjamin": "m", "noah": "m", "leo": "m", "max": "m", "oscar": "m", "ian": "m",
    "sophia": "f", "sophie": "f", "mia": "f", "zoe": "f", "karen": "f", "emma": "f",
    "olivia": "f", "ava": "f", "isabella": "f", "amelia": "f", "grace": "f", "alice": "f",
    "claire": "f", "clare": "f", "jane": "f", "mary": "f", "susan": "f", "linda": "f",
    "sarah": "f", "anna": "f", "ella": "f", "lucy": "f", "daisy": "f", "ruby": "f",
    "evie": "f", "hannah": "f", "kate": "f", "katie": "f", "julia": "f", "laura": "f",
    "nina": "f", "rachel": "f", "rebecca": "f", "victoria": "f", "wendy": "f",
    "emily": "f", "chloe": "f", "megan": "f", "holly": "f", "freya": "f", "poppy": "f",
    "isla": "f", "amelie": "f", "fiona": "f", "gina": "f", "helen": "f", "diane": "f",
    "maria": "f", "tina": "f", "nora": "f", "iris": "f",
}


def word(pair, g):
    if g == "m": return pair[0]
    if g == "f": return pair[1]
    return pair[2] if len(pair) > 2 else pair[0]


def gender(env, name, task):
    n = name.lower()
    if n in GENDERS: return GENDERS[n]
    if env is not None:
        try:
            r = env.small('In the following text, is the person named "' + name +
                          '" male or female? Reply with just one word: male or female.\n\n' + task,
                          temperature=0.0, max_tokens=10)
            w = (r or "").strip().lower()
            if w.startswith("m"): return "m"
            if w.startswith("f"): return "f"
        except Exception:
            pass
    return None


def family(task, env):
    if not re.search(r"married to", task, re.I): return None
    q = re.search(r"[Hh]ow is (\w+) related to (\w+)", task)
    if not q: return None
    a, b = q.group(1), q.group(2)
    parents = {}
    spouses = set()

    def add_parent(kid, par):
        parents.setdefault(kid, set()).add(par)

    last_couple = None
    for s in re.split(r"[.\n]", task):
        s = s.strip()
        if not s: continue
        m = re.search(r"(\w+) is married to (\w+)", s, re.I)
        if m:
            x, y = m.group(1), m.group(2)
            spouses.add(frozenset((x, y)))
            last_couple = (x, y)
            continue
        kids = None
        m = re.search(r"they have children called (.+)", s, re.I)
        if m:
            kids = [k for k in re.findall(r"[A-Za-z]+", m.group(1)) if k.lower() != "and"]
        else:
            m = re.search(r"they have a child called (\w+)", s, re.I)
            if m: kids = [m.group(1)]
        if kids and last_couple:
            for k in kids:
                add_parent(k, last_couple[0])
                add_parent(k, last_couple[1])
            continue
        m = re.search(r"(\w+) has (?:a child|children) called (.+)", s, re.I)
        if m:
            who = m.group(1)
            ks = [k for k in re.findall(r"[A-Za-z]+", m.group(2)) if k.lower() != "and"]
            for k in ks:
                add_parent(k, who)

    if a not in parents and a not in {p for s in spouses for p in s} and a not in {p for v in parents.values() for p in v}:
        return None
    if b not in parents and b not in {p for s in spouses for p in s} and b not in {p for v in parents.values() for p in v}:
        return None

    pa = parents.get(a, set())
    pb = parents.get(b, set())

    def sibs(x, y):
        return x != y and bool(parents.get(x, set()) & parents.get(y, set()))

    gA = gender(env, a, task)

    if b in pa: return word(("son", "daughter", "child"), gA)
    if a in pb: return word(("father", "mother", "parent"), gA)
    if frozenset((a, b)) in spouses: return word(("husband", "wife", "spouse"), gA)
    if sibs(a, b): return word(("brother", "sister", "sibling"), gA)
    if any(b in parents.get(p, set()) for p in pa):
        return word(("grandson", "granddaughter", "grandchild"), gA)
    if any(a in parents.get(p, set()) for p in pb):
        return word(("grandfather", "grandmother", "grandparent"), gA)
    if any(sibs(a, p) for p in pb):
        return word(("uncle", "aunt", "aunt/uncle"), gA)
    if any(sibs(b, p) for p in pa):
        return word(("nephew", "niece", "niece/nephew"), gA)
    if any(sibs(p, qq) for p in pa for qq in pb):
        return "cousin"
    sps = []
    for sp in spouses:
        if a in sp:
            sps.append(next(x for x in sp if x != a))
        if b in sp:
            pass
    for o in sps:
        if o in pb: return word(("son-in-law", "daughter-in-law", "child-in-law"), gA)
        if any(sibs(o, p) for p in pb): return word(("brother-in-law", "sister-in-law", "in-law"), gA)
        if any(o in parents.get(p, set()) for p in pb):
            return word(("grandfather", "grandmother", "grandparent"), gA)
    spb = []
    for sp in spouses:
        if b in sp:
            spb.append(next(x for x in sp if x != b))
    for o in spb:
        if o in pa: return word(("father-in-law", "mother-in-law", "parent-in-law"), gA)
        if any(sibs(o, p) for p in pa): return word(("brother-in-law", "sister-in-law", "in-law"), gA)
    if gA is None:
        return None
    return word(("relative", "relative", "relative"), gA)


def heuristic(task):
    """Cheap deterministic answers for very common task shapes."""
    t = task.strip()
    for fn in (reverse_words, count_letter, base_conv, dice_odds, hex_expr, arithmetic):
        try:
            r = fn(t)
        except Exception:
            r = None
        if r is not None: return r
    return None


# ---------------- model-driven path ----------------

CODEGEN = (
    "Write a Python 3 program that computes the answer to the task below and prints it. "
    "The program must print ONLY the final answer (exactly as it should be written), with no explanation, "
    "no labels, and no extra text. It must not read any input. Use only the standard library. "
    "Hard-code any data from the task into the program.\n\nTASK: "
)


def run_program(env, code):
    r = env.python(code)
    out = (r.get("stdout") or "").strip()
    err = (r.get("stderr") or "").strip()
    if err or not out: return None
    lines = [l for l in out.splitlines() if l.strip()]
    if not lines: return None
    return "\n".join(lines) if len(lines) == 1 else lines[-1]


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # 1) deterministic handlers
    h = heuristic(task)
    if h is not None: return h

    # 2) family-tree relations (may spend one small-model call on gender)
    f = family(task, env)
    if f is not None: return f

    # 3) ask the small model to write a program, run it
    code = extract_code(env.small(CODEGEN + task, temperature=0.0, max_tokens=400,
                                  system="You are an expert Python programmer."))
    if code:
        ans = run_program(env, code)
        if ans is not None: return ans
        # 4) one repair attempt with the error message
        r = env.python(code)
        err = (r.get("stderr") or "program produced no output")[:300]
        code2 = extract_code(env.small(CODEGEN + task + "\n\nYour previous program was:\n" + code +
                                       "\n\nIt failed like this: " + err +
                                       "\n\nWrite a corrected program.", temperature=0.0, max_tokens=400))
        if code2:
            ans = run_program(env, code2)
            if ans is not None: return ans

    # 5) fall back to answering directly
    return env.small(task + "\n\nReply with only the final answer, exactly in the requested format, nothing else.",
                     temperature=0.0, max_tokens=200).strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
