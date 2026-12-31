
"""Version 5: fixed dice-target regex ('rolling a 30 or higher'), added
spell-word-backward handler, extended family-relation questions to
'What is X to Y?' with a small-model gender fallback, and strengthened
the program-writing prompt for multi-step word problems."""

import re
import ast
from fractions import Fraction
from math import comb
from decimal import Decimal, getcontext

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        parts = reply.split(FENCE)[1:]
    if not parts:
        raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [
        p.split(FENCE, 1)[0] for p in parts
    ]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]


# ---------------- deterministic handlers ----------------

def try_hex_arith(task):
    """Pure hex arithmetic expressions, or a single bare hex literal."""
    t = task.strip()
    if not re.search(r"0x[0-9a-fA-F]+", t):
        return None
    m = re.findall(r"0x[0-9a-fA-F]+|[+\-*/()%]|\(|\)", t)
    if m:
        cleaned = re.sub(r"0x[0-9a-fA-F]+", "H", t)
        cleaned = re.sub(r"[+\-*/()%()\s]", "", cleaned)
        if cleaned == "H" * cleaned.count("H") and "H" in cleaned:
            try:
                val = eval(t, {"__builtins__": {}}, {})
                if isinstance(val, int):
                    if val < 0:
                        return "-0x%x" % (-val)
                    return "0x%x" % val
            except Exception:
                pass
    low = t.lower()
    if re.search(r"convert|decimal|binary|octal|to base", low):
        return None
    lits = re.findall(r"-?0x[0-9a-fA-F]+", t)
    if len(lits) == 1:
        tail = t[t.rfind(lits[0]) + len(lits[0]):].strip()
        if set(tail) <= set("?.! "):
            lit = lits[0]
            if not lit.startswith("0x") and not lit.startswith("-0x"):
                lit = "0x" + lit.lstrip("-")
            return lit.lower() if not lit.startswith("-") else lit
    return None


_BASE_WORDS = {
    "binary": 2, "bin": 2, "ternary": 3, "quaternary": 4, "octal": 8,
    "oct": 8, "decimal": 10, "denary": 10, "dec": 10,
    "hexadecimal": 16, "hex": 16, "duodecimal": 12,
}


def _base_num(word):
    w = word.lower().strip().rstrip(".")
    m = re.fullmatch(r"base[- ]?(\d+)", w)
    if m:
        return int(m.group(1))
    return _BASE_WORDS.get(w)


def _to_base(val, dst_base):
    digits = "0123456789abcdefghijklmnopqrstuvwxyz"
    if val == 0:
        return "0"
    neg = val < 0
    val = abs(val)
    out = ""
    while val:
        out = digits[val % dst_base] + out
        val //= dst_base
    return ("-" if neg else "") + out


def try_base_convert(task):
    m = re.search(
        r"convert the base[- ]?(\d+) number ([0-9a-z]+) to\s+(.+?)[.?!]*\s*$",
        task, re.I,
    )
    if m:
        src_base = int(m.group(1))
        num = m.group(2).strip().lower()
        dst_base = _base_num(m.group(3))
    else:
        m = re.search(
            r"convert\s+([0-9a-z]+)\s+from\s+(\S+?)\s+to\s+(\S+?)[.?!]*\s*$",
            task, re.I,
        )
        if not m:
            return None
        num = m.group(1).strip().lower()
        src_base = _base_num(m.group(2))
        dst_base = _base_num(m.group(3))
    if not src_base or not dst_base:
        return None
    if src_base < 2 or src_base > 36 or dst_base < 2 or dst_base > 36:
        return None
    try:
        val = int(num, src_base)
    except ValueError:
        return None
    return _to_base(val, dst_base)


def try_popcount(task):
    m = re.search(r"how many 1 bits.*?number\s+(\d+)", task, re.I | re.S)
    if not m:
        return None
    return str(bin(int(m.group(1))).count("1"))


def try_alternating_swaps(task):
    """Minimum swaps to make a binary string alternating."""
    m = re.search(r"([01]{3,})\s*(?:\?|\.|$)", task.strip())
    if not m:
        return None
    s = m.group(1)
    if not re.search(r"alternating", task, re.I):
        return None
    zeros = s.count("0")
    ones = s.count("1")
    if abs(zeros - ones) > 1:
        return "-1"
    if len(s) % 2 == 0 and zeros != ones:
        return "-1"
    best = None
    for start in ("0", "1"):
        mism = sum(
            1 for i, c in enumerate(s)
            if c != (str(i % 2) if start == "0" else str((i + 1) % 2))
        )
        cand = mism // 2
        if best is None or cand < best:
            best = cand
    return str(best)


def _fmt_frac(fr):
    """Exact decimal string when possible, else a reduced fraction."""
    dd = fr.denominator
    while dd % 2 == 0:
        dd //= 2
    while dd % 5 == 0:
        dd //= 5
    if dd == 1:
        getcontext().prec = 80
        v = Decimal(fr.numerator) / Decimal(fr.denominator)
        s = format(v, "f")
        if "." in s:
            s = s.rstrip("0").rstrip(".")
        return s or "0"
    return "%d/%d" % (fr.numerator, fr.denominator)


def try_coins(task):
    """Binomial probabilities for fair coin flips."""
    m = re.search(
        r"probability of getting (exactly|at least|at most|more than|fewer than|less than)\s+"
        r"(\d+)\s+heads in (\d+) fair coin flips",
        task, re.I,
    )
    if not m:
        return None
    mode = m.group(1).lower()
    k = int(m.group(2))
    n = int(m.group(3))
    if n < 1 or n > 60 or k < 0 or k > n:
        return None
    if mode == "exactly":
        ways = comb(n, k)
    elif mode == "at least":
        ways = sum(comb(n, i) for i in range(k, n + 1))
    elif mode == "at most":
        ways = sum(comb(n, i) for i in range(0, k + 1))
    elif mode in ("more than",):
        ways = sum(comb(n, i) for i in range(k + 1, n + 1))
    else:
        ways = sum(comb(n, i) for i in range(0, k))
    fr = Fraction(ways, 2 ** n)
    return _fmt_frac(fr)


def try_spell_backward(task):
    """Spell a given word backward / reverse the letters of a word."""
    if not re.search(r"backward|backwards|reverse the (?:letters|word|spelling)", task, re.I):
        return None
    if re.search(r"list|string of (?:text|words)|sentence", task, re.I):
        return None
    # word after the final colon
    m = re.search(r":\s*([A-Za-z]+)\s*[?.!]*\s*$", task.strip())
    if m:
        return m.group(1)[::-1].lower()
    # last word in the task
    words = re.findall(r"[A-Za-z]+", task)
    if not words:
        return None
    w = words[-1].lower()
    if w in ("backward", "backwards"):
        return None
    return w[::-1]


_LEGS = {
    "beetle": 6, "insect": 6, "ant": 6, "bee": 6, "wasp": 6, "butterfly": 6,
    "moth": 6, "fly": 6, "dragonfly": 6, "cricket": 6, "grasshopper": 6,
    "cockroach": 6, "ladybug": 6, "termite": 6, "mosquito": 6,
    "spider": 8, "tarantula": 8, "scorpion": 8, "octopus": 8,
    "dog": 4, "cat": 4, "lion": 4, "tiger": 4, "horse": 4, "cow": 4,
    "sheep": 4, "goat": 4, "pig": 4, "rabbit": 4, "fox": 4, "bear": 4,
    "deer": 4, "elephant": 4, "mouse": 4, "rat": 4, "wolf": 4,
    "donkey": 4, "zebra": 4, "giraffe": 4, "camel": 4, "llama": 4,
    "chicken": 2, "bird": 2, "duck": 2, "goose": 2, "ostrich": 2,
    "penguin": 2, "human": 2, "person": 2,
    "fish": 0, "snake": 0, "worm": 0, "snail": 0,
}


def _legs_word(w):
    w = w.lower().strip(".,")
    if w in _LEGS:
        return _LEGS[w]
    if w.endswith("s") and w[:-1] in _LEGS:
        return _LEGS[w[:-1]]
    if w.endswith("es") and w[:-2] in _LEGS:
        return _LEGS[w[:-2]]
    return None


def try_legs(task):
    """Total legs across a list of animals."""
    if not re.search(r"how many legs", task, re.I):
        return None
    m = re.search(r"(?:have|has|with|own)\s+(.+?)\s*[?.!]?\s*$", task, re.I | re.S)
    if not m:
        return None
    body = m.group(1)
    total = 0
    found = False
    for num, word in re.findall(r"(\d+)\s+([a-zA-Z]+)", body):
        legs = _legs_word(word)
        if legs is None:
            continue
        total += int(num) * legs
        found = True
    if not found:
        return None
    return str(total)


def try_per_item(task):
    """Cost lists multiplied by 'for each of N' recipients."""
    if not re.search(r"how many", task, re.I):
        return None
    m = re.search(r"for each of (\d+)", task, re.I)
    if not m:
        m = re.search(r"for (?:his|her|their) (\d+) \w+", task, re.I)
    if not m:
        return None
    mult = int(m.group(1))
    if mult < 1 or mult > 10000:
        return None
    costs = [int(x) for x in re.findall(r"(\d+)\s+for\s+(?:a|an|one|each)\b", task, re.I)]
    costs += [int(x) for x in re.findall(r"takes\s+(\d+)\s+\w+(?:\s+\w+)?\s+to\s+make", task, re.I)]
    if len(costs) < 2:
        return None
    return str(mult * sum(costs))


_CAESAR_WORDS = set(
    "THE AND OF TO IN A IS THAT IT FOR WITH WAS ARE AS BE ON NOT OR HAVE THEY "
    "FROM THIS WHICH ONE PROJECT GUTENBERG ELECTRONIC WORKS FOUNDATION "
    "COPYRIGHT COMPILATION COLLECTION LITERARY ARCHIVE TEXT TEXTS MAY ANY BY "
    "AN AT BUT ALL WE YOU HE SHE HIS HER ITS OUR YOUR CAN WILL".split()
)


def _caesar_shift(text, k):
    out = []
    for c in text:
        if "a" <= c <= "z":
            out.append(chr((ord(c) - 97 + k) % 26 + 97))
        elif "A" <= c <= "Z":
            out.append(chr((ord(c) - 65 + k) % 26 + 65))
        else:
            out.append(c)
    return "".join(out)


def try_caesar(task):
    if not re.search(r"caesar", task, re.I):
        return None
    m = re.search(
        r"text\s*:\s*(.+?)(?:\.?\s*(?:Provide|Respond|Your|Answer).*)?$",
        task, re.I | re.S,
    )
    if not m:
        return None
    cipher = m.group(1).strip().rstrip(".")
    if not re.search(r"[A-Za-z]", cipher):
        return None
    best = None
    for k in range(26):
        dec = _caesar_shift(cipher, k)
        words = re.findall(r"[A-Za-z]+", dec)
        score = sum(1 for w in words if w.upper() in _CAESAR_WORDS)
        if best is None or score > best[0]:
            best = (score, dec)
    if best and best[0] > 0:
        return best[1]
    return None


def try_dice(task):
    """Probability of a sum threshold with mixed dice, as a reduced fraction."""
    clean = re.sub(r"'[^']*'", " ", task)
    clean = re.sub(r'"[^"]*"', " ", clean)
    dice = re.findall(r"([0-9]+)\s*d\s*([0-9]+)", clean, re.I)
    if not dice:
        return None
    # target: 'rolling a 30 or higher', 'rolling 30 or more', 'at least 30', ...
    mt = re.search(
        r"(?:rolling|roll(?:ing)? a sum of|sum of)\s+(?:a\s+)?(\d+)\s*"
        r"or\s*(higher|more|less|lower|above|below|greater|fewer)",
        clean, re.I,
    )
    if mt:
        target = int(mt.group(1))
        word = mt.group(2).lower()
        higher = word in ("higher", "more", "above", "greater")
    else:
        mt = re.search(r"(at least|at most|exactly)\s+(\d+)", clean, re.I)
        if not mt:
            return None
        target = int(mt.group(2))
        w = mt.group(1).lower()
        higher = {"at least": True, "at most": False, "exactly": None}[w]
    dist = {0: 1}
    for n, s in dice:
        n, s = int(n), int(s)
        if n < 1 or s < 2 or n > 20 or s > 1000:
            return None
        for _ in range(n):
            nd = {}
            for summ, c in dist.items():
                for f in range(1, s + 1):
                    nd[summ + f] = nd.get(summ + f, 0) + c
            dist = nd
    allw = sum(dist.values())
    if higher is True:
        ways = sum(c for summ, c in dist.items() if summ >= target)
    elif higher is False:
        ways = sum(c for summ, c in dist.items() if summ <= target)
    else:
        ways = dist.get(target, 0)
    if ways == 0:
        return "0/1" if not higher else None
    fr = Fraction(ways, allw)
    return "%d/%d" % (fr.numerator, fr.denominator)


def try_reverse_list(task):
    m = re.search(
        r"reverse (?:this|the) list of ([a-z ]*)[:\s]+(.+)", task, re.I | re.S
    )
    if not m:
        return None
    body = m.group(2).strip().rstrip(".")
    items = [x.strip() for x in body.split(",") if x.strip()]
    if len(items) < 2:
        return None
    return ", ".join(reversed(items))


def try_sort_list(task):
    m = re.search(
        r"sort (?:this|the) list of ([a-z ]*)[:\s]+(.+)", task, re.I | re.S
    )
    if not m:
        return None
    kind = m.group(1).lower()
    body = m.group(2).strip().rstrip(".")
    items = [x.strip() for x in body.split(",") if x.strip()]
    if len(items) < 2:
        return None
    desc = re.search(r"descending|decreasing|reverse alphabet", task, re.I)
    if "number" in kind:
        try:
            nums = [Fraction(x) for x in items]
        except Exception:
            return None
        nums.sort(reverse=bool(desc))
        return ", ".join(str(n) for n in nums)
    items.sort(key=lambda s: s.lower(), reverse=bool(desc))
    return ", ".join(items)


def _gender(env, name):
    try:
        r = env.small(
            'Is the first name "%s" typically a male or female name? '
            "Answer with only one word: male or female." % name,
            temperature=0.0,
            max_tokens=10,
        )
    except Exception:
        return None
    r = (r or "").strip().lower()
    if r.startswith("m"):
        return "male"
    if r.startswith("f"):
        return "female"
    return None


def _spouse_word(env, a, b):
    g = _gender(env, a)
    if g == "male":
        return "husband"
    if g == "female":
        return "wife"
    # fallback: ask the small model directly
    try:
        r = env.small(
            '%s is married to %s. What is %s to %s? '
            'Answer with only one word: husband or wife.' % (a, b, a, b),
            temperature=0.0,
            max_tokens=10,
        )
    except Exception:
        return None
    r = (r or "").strip().lower()
    if "husband" in r:
        return "husband"
    if "wife" in r:
        return "wife"
    return None


def try_relations(task, env):
    """Family-relationship word problems answered from a parsed fact graph."""
    q = re.search(r"how is (\w+) related to (\w+)", task, re.I)
    if not q:
        q = re.search(r"what is (\w+) to (\w+)", task, re.I)
    if not q:
        return None
    a, b = q.group(1).lower(), q.group(2).lower()
    task_l = task.lower()
    spouse = {}
    parents = {}  # child -> set of parents (or sibling-of marker string)

    def add_spouse(x, y):
        spouse.setdefault(x, set()).add(y)
        spouse.setdefault(y, set()).add(x)

    def add_parent(p, c):
        parents.setdefault(c, set()).add(p)

    for x, y in re.findall(r"(\w+) is married to (\w+)", task_l):
        add_spouse(x, y)
    for x, y, c in re.findall(r"(\w+) and (\w+) have a child(?: called)? (\w+)", task_l):
        add_parent(x, c)
        add_parent(y, c)
    for x, c in re.findall(r"(\w+) (?:has|had) a child(?: called)? (\w+)", task_l):
        add_parent(x, c)
    for x, rel, y in re.findall(
        r"(\w+) is the (mother|father|son|daughter|brother|sister) of (\w+)", task_l
    ):
        if rel in ("mother", "father"):
            add_parent(x, y)
        elif rel in ("son", "daughter"):
            add_parent(y, x)
        else:
            parents.setdefault(x, "sibling-of:" + y)
            parents.setdefault(y, "sibling-of:" + x)

    def siblings_of(x):
        ps = parents.get(x)
        out = set()
        if isinstance(ps, set):
            for c, cps in parents.items():
                if isinstance(cps, set) and c != x and (cps & ps):
                    out.add(c)
        elif isinstance(ps, str) and ps.startswith("sibling-of:"):
            out.add(ps.split(":", 1)[1])
        return out

    def gendered(word_male, word_female):
        g = _gender(env, a)
        if g == "male":
            return word_male
        if g == "female":
            return word_female
        return None

    if b in spouse.get(a, ()):
        w = gendered("husband", "wife")
        if w:
            return w
        return _spouse_word(env, a, b)
    if isinstance(parents.get(b), set) and a in parents[b]:
        return gendered("son", "daughter")
    if isinstance(parents.get(a), set) and b in parents[a]:
        return gendered("father", "mother")
    if isinstance(parents.get(a), set):
        for p in parents[a]:
            if isinstance(parents.get(p), set) and b in parents[p]:
                return gendered("grandson", "granddaughter")
    if isinstance(parents.get(b), set):
        for p in parents[b]:
            if isinstance(parents.get(p), set) and a in parents[p]:
                return gendered("grandfather", "grandmother")
    if b in siblings_of(a):
        return gendered("brother", "sister")
    return None


def try_int_arith(task):
    """Simple integer arithmetic stated in plain text or python-like syntax."""
    m = re.fullmatch(
        r"\s*(?:[Ww]hat is|[Cc]ompute|[Ee]valuate|[Cc]alculate)?\s*([0-9][0-9 ,+\-*/x×().\s]*)\s*[?.=!]*\s*",
        task.strip(),
    )
    if not m:
        return None
    expr = m.group(1)
    expr = expr.replace(",", "").replace("x", "*").replace("×", "*")
    if not re.fullmatch(r"[0-9+\-*/().\s]+", expr):
        return None
    try:
        val = eval(expr, {"__builtins__": {}}, {})
    except Exception:
        return None
    if isinstance(val, float) and val.is_integer():
        val = int(val)
    return str(val)


# ---------------- program-writing fallback ----------------

PROGRAM_PROMPT = """Write a short Python program (standard library only) that computes the answer to the task below and prints exactly the final answer (and nothing else) with print().

TASK:
{task}

Rules:
- Read the task very carefully, twice: every number and every phrase in it matters. Phrases like "for each of N" or "the amount of time he did on Sunday and Friday combined" require you to combine or multiply quantities exactly as described.
- Work out the steps of the problem on paper first (as comments), then translate each step into code.
- Compute the answer with code, do not guess.
- Print only the final answer, in the exact format the task requests. If the task does not ask for units, print just the bare number.
- If the answer is a probability given as a fraction, print it fully reduced like 3/7.
- The program must finish quickly.

Reply with only one ```python code block containing the program."""


def run_program(env, task):
    reply = env.small(PROGRAM_PROMPT.format(task=task), temperature=0.0, max_tokens=400)
    code = None
    parts = reply.split(FENCE + "python")
    if len(parts) > 1:
        code = parts[1].split(FENCE, 1)[0]
    else:
        m = re.search(r"```\n(.*?)```", reply, re.S)
        if m:
            code = m.group(1)
    if not code or not code.strip():
        return None
    try:
        res = env.python(code)
    except Exception:
        return None
    out = (res.get("stdout") or "").strip()
    if out:
        return out.splitlines()[-1].strip()
    return None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    for handler in (
        try_alternating_swaps,
        try_caesar,
        try_dice,
        try_base_convert,
        try_popcount,
        try_coins,
        try_spell_backward,
        try_legs,
        try_per_item,
        try_reverse_list,
        try_sort_list,
        try_hex_arith,
        try_int_arith,
    ):
        try:
            ans = handler(task)
        except Exception:
            ans = None
        if ans is not None:
            return str(ans)

    # family-relationship problems (needs env for gender guessing)
    try:
        ans = try_relations(task, env)
        if ans is not None:
            return str(ans)
    except Exception:
        pass

    # 1) ask the small model to write a program that computes the answer
    ans = run_program(env, task)
    if ans:
        return ans

    # 2) try once more with a hint that it should double-check
    try:
        reply = env.small(
            "Task:\n" + task + "\n\nWork through it carefully step by step, "
            "then reply with only the final answer in the exact format requested.",
            temperature=0.0,
            max_tokens=400,
        )
        m = re.search(r"final answer[^:]*:?\s*(.+)", reply, re.I | re.S)
        if m:
            return m.group(1).strip().splitlines()[0].strip()
        lines = [l.strip() for l in reply.strip().splitlines() if l.strip()]
        if lines:
            return lines[-1]
    except Exception:
        pass

    # 3) plain fallback
    try:
        reply = env.small(task + "\n\nReply with only the final answer.")
        lines = [l.strip() for l in reply.strip().splitlines() if l.strip()]
        return lines[-1] if lines else reply.strip()
    except Exception:
        return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + str(r["got"])
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        "Design notes on the current version: solve() first tries fast deterministic handlers "
        "(alternating binary swaps, Caesar cipher brute force with English-word scoring, mixed-dice "
        "probabilities with quoted example dice stripped out, base conversion including word bases "
        "like 'binary', popcount, binomial coin-flip probabilities with exact decimal formatting, "
        "spell-word-backward, animal-leg counting from a known-legs table, per-item cost sums "
        "multiplied by 'for each of N', family-relationship graphs handling both 'how is X related "
        "to Y' and 'what is X to Y' with small-model gender guessing plus a direct spouse fallback, "
        "list reversal and sorting, hex arithmetic and bare hex literals, plain integer arithmetic), "
        "then falls back to asking the small model to write a Python program which is run with env.python, "
        "then to direct small-model answers. Keep and strengthen this pipeline; add handlers for task families "
        "seen in the failures below only if they generalize.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
