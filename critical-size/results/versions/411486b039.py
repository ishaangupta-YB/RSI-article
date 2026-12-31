
"""Version 6: hex arithmetic now evals bitwise/shift expressions and formats
as hex when asked; added percentage-of-total word-problem handler and
colleague-circle puzzle handler; family graph resolves 'They have a child'
pronouns to the last married couple."""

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

def _hex_fmt(val):
    if val < 0:
        return "-0x%x" % (-val)
    return "0x%x" % val


def try_hex_arith(task, env=None):
    """Hex arithmetic (incl. shifts/bitwise), or a single bare hex literal."""
    t = task.strip()
    if not re.search(r"0x[0-9a-fA-F]+", t):
        return None
    low = t.lower()
    wants_convert = bool(re.search(r"convert|to decimal|to binary|to octal|to base", low))
    # new: general hex expressions with shifts and bitwise ops
    if not wants_convert:
        best = None
        for chunk in re.findall(r"[0-9a-fA-Fx+\-*/%()&|^~<> \t]+", t):
            if "0x" not in chunk:
                continue
            try:
                val = eval(chunk, {"__builtins__": {}}, {})
            except Exception:
                continue
            if isinstance(val, int):
                best = val
        if best is not None and re.search(r"hex", low):
            return _hex_fmt(best)
    # old: pure hex arithmetic expression
    m = re.findall(r"0x[0-9a-fA-F]+|[+\-*/()%]|\(|\)", t)
    if m:
        cleaned = re.sub(r"0x[0-9a-fA-F]+", "H", t)
        cleaned = re.sub(r"[+\-*/()%()\s]", "", cleaned)
        if cleaned == "H" * cleaned.count("H") and "H" in cleaned:
            try:
                val = eval(t, {"__builtins__": {}}, {})
                if isinstance(val, int):
                    return _hex_fmt(val)
            except Exception:
                pass
    if wants_convert:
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


def try_base_convert(task, env=None):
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


def try_popcount(task, env=None):
    m = re.search(r"how many 1 bits.*?number\s+(\d+)", task, re.I | re.S)
    if not m:
        return None
    return str(bin(int(m.group(1))).count("1"))


def try_alternating_swaps(task, env=None):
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


def try_coins(task, env=None):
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


def try_spell_backward(task, env=None):
    """Spell a given word backward / reverse the letters of a word."""
    if not re.search(r"backward|backwards|reverse the (?:letters|word|spelling)", task, re.I):
        return None
    if re.search(r"list|string of (?:text|words)|sentence", task, re.I):
        return None
    m = re.search(r":\s*([A-Za-z]+)\s*[?.!]*\s*$", task.strip())
    if m:
        return m.group(1)[::-1].lower()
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


def try_legs(task, env=None):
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


def try_per_item(task, env=None):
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


def try_percent_total(task, env=None):
    """'A scored N. B scored M more than P% as many as A. Total?'"""
    m = re.search(
        r"(\w+)\s+(?:scored|had|got|earned|collected|received)\s+(\d+)[^.]*?"
        r"(\w+)\s+(?:scored|had|got|earned|collected|received)\s+(\d+)\s+"
        r"(more|less)\s+than\s+(\d+)%\s+as\s+many\s+as\s+\1",
        task, re.I,
    )
    if not m or m.group(1).lower() == m.group(3).lower():
        return None
    if not re.search(r"total|together|combined|in all|altogether", task, re.I):
        return None
    av = int(m.group(2))
    bv = int(m.group(4))
    sign = 1 if m.group(5).lower() == "more" else -1
    pct = Fraction(int(m.group(6)), 100)
    extra = Fraction(av) * pct
    if extra.denominator != 1:
        return None
    second = av + sign * extra.numerator + bv
    return str(av + second)


def try_colleagues(task, env):
    """Colleague-circle puzzles: how many female/male colleagues does the
    bridge person (colleague of both circles) have?"""
    mq = re.search(r"how many (male|female) colleagues does (\w+) have", task, re.I)
    if not mq:
        return None
    qgender, qname = mq.group(1).lower(), mq.group(2).lower()
    lists = {}
    for name, cnt, g in re.findall(r"(\w+) has (\d+) (male|female) colleagues", task, re.I):
        d = lists.setdefault(name.lower(), {"male": 0, "female": 0})
        d[g.lower()] += int(cnt)
    if len(lists) < 2:
        return None
    # find the bridge: someone described as a colleague of the owners
    sentences = re.split(r"(?<=[.!?])\s+", task)
    last_name = None
    edges = set()  # (bridge, owner)
    for s in sentences:
        names = [w for w in re.findall(r"\b[A-Z][a-z]+\b", s)
                 if w.lower() not in lists and w.lower() not in
                 ("she", "he", "they", "the", "all", "these", "there", "this")]
        if names:
            last_name = names[-1]
        for owner in re.findall(r"colleague of (\w+)", s, re.I):
            o = owner.lower()
            if o not in lists:
                continue
            msubj = re.search(r"(\w+)\s+is\s+(?:also\s+)?(?:a\s+)?colleague", s, re.I)
            subj = msubj.group(1).lower() if msubj else None
            if subj in ("she", "he", "they") or subj is None:
                subj = last_name.lower() if last_name else None
            if subj and subj != o and subj not in lists:
                edges.add((subj, o))
    if not edges:
        return None
    bridges = {b for b, o in edges}
    for b in bridges:
        owners_covered = {o for bb, o in edges if bb == b}
        if len(owners_covered) >= 2 and b == qname:
            bg = _gender(env, qname)
            if bg is None:
                return None
            total = 0
            for owner, cnts in lists.items():
                og = _gender(env, owner)
                if og is None:
                    return None
                total += cnts[qgender] - 1  # bridge herself is in this circle
                if og == qgender:
                    total += 1  # the owner is the bridge's colleague too
            return str(total)
    return None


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


def try_caesar(task, env=None):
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


def try_dice(task, env=None):
    """Probability of a sum threshold with mixed dice, as a reduced fraction."""
    clean = re.sub(r"'[^']*'", " ", task)
    clean = re.sub(r'"[^"]*"', " ", clean)
    dice = re.findall(r"([0-9]+)\s*d\s*([0-9]+)", clean, re.I)
    if not dice:
        return None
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


def try_reverse_list(task, env=None):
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


def try_sort_list(task, env=None):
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

    # parse sentence by sentence so "They have a child