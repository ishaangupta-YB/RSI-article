
"""Version 8: fixes the alternating-binary feasibility check (exact count
match per parity, -1 when impossible), stops the backward-spelling handler
from hijacking "reverse this list of words" tasks, adds deterministic
handlers for spouse questions and friend-circle counting puzzles, and
sharpens the family-relation prompt (first person vs second person)."""

import re
import ast
import operator
from fractions import Fraction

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


CODE_PROMPT = (
    "Write a short Python 3 program (standard library only) that COMPUTES the answer "
    "to this task and prints it. Never guess or hardcode the answer: do the arithmetic, "
    "enumeration, or string processing with real Python code (loops, formulas, "
    "int(x, base) for base conversion, fractions.Fraction for exact arithmetic, "
    "math.comb for combinations, sets for counting people in circles). "
    "Embed any data from the task as literals yourself; do not use input().\n"
    "Before writing, re-read the task and check:\n"
    "- exactly what quantity or string is asked for (not a related one);\n"
    "- sign, order, units, base, and case;\n"
    "- the exact requested output format (e.g. a comma-separated list joined with ', ', "
    "a single word, lowercase letters for digits above 9 in other bases, a reduced "
    "fraction like 3/8 if a fraction is requested, a hex value like 0x5f50 with the "
    "0x prefix);\n"
    "- if the answer can be negative, keep the minus sign (e.g. -0x3 or -5), never drop it;\n"
    "- if the answer is a probability, print it in the exact form the task asks for "
    "(reduced fraction 'a/b' if it says fraction, else exact decimal).\n"
    "The program's ONLY output must be the final answer, printed by a print(), with no "
    "labels, units, or explanation.\n\n"
    "TASK:\n{task}\n\n"
    "Reply with only a ```python code block containing the program."
)

CODE_PROMPT2 = (
    "Task:\n{task}\n\n"
    "Write a Python 3 script (standard library only) that computes the answer itself "
    "(brute-force loop / enumerate / calculate) and ends with print(answer). No input(), "
    "no explanations, no hardcoded answer. Match the exact output format the task asks "
    "for (a single word if it says 'single word'; no units if it says 'do not include "
    "units'; a reduced fraction like 661/1995 if it asks for a fraction; a hex value "
    "with 0x prefix if it asks for hexadecimal; keep any leading minus sign). "
    "Output only one ```python block with the script."
)

ANSWER_PROMPT = (
    "{task}\n\n"
    "Solve this carefully. If there is arithmetic, write out each step and compute "
    "digit by digit; double-check the arithmetic. If it asks to transform text, do it "
    "character by character. If it asks a logic, family-relation, or counting puzzle, "
    "reason step by step, drawing each person and relation, then give the relation or "
    "number asked for. Then, on the very last line, write exactly:\n"
    "ANSWER: <final answer>\n"
    "The final answer must be just the value (number, word, or phrase) in the exact "
    "format the task requests: a single word if it asks for a single word, no units if "
    "it says not to include units, a reduced fraction like 3/8 if it asks for a "
    "fraction, and keep any minus sign."
)

FAMILY_PROMPT = (
    "{task}\n\n"
    "This is a family-relationship puzzle. Build the family tree step by step: list "
    "every person, their spouse, and their children exactly as stated. Then trace the "
    "two people named in the QUESTION through the tree.\n"
    "IMPORTANT: the question 'What is A to B?' asks what A is to B, i.e. the answer "
    "describes the FIRST named person's relationship TO the SECOND named person. "
    "Example: 'What is Zoe to Owen?' when 'Owen is married to Zoe' -> the answer is "
    "'wife' (Zoe is Owen's wife). 'What is Owen to Zoe?' would be 'husband'.\n"
    "Do not confuse 'X has a sister' with 'X's brother has that sister too': siblings "
    "are shared, so each sister of Susan is also a sister of Susan's brother (plus any "
    "siblings Susan has herself).\n"
    "Reply with ONLY one lowercase word naming the relationship (for example: son, "
    "daughter, mother, father, sister, brother, grandfather, grandmother, grandson, "
    "granddaughter, aunt, uncle, niece, nephew, cousin, husband, wife). No other text."
)

KINSHIP = ["son-in-law", "daughter-in-law", "mother-in-law", "father-in-law",
           "brother-in-law", "sister-in-law", "granddaughter", "grandson",
           "grandmother", "grandfather", "daughter", "son", "mother", "father",
           "sister", "brother", "aunt", "uncle", "niece", "nephew", "cousin",
           "husband", "wife"]

COMMON_WORDS = set("""the be to of and a in that have i it for not on with he as you do at
this but his by from they we say her she or an will my one all would there their what so
up out if about who get which go me when make can like time no just him know take people
into year your good some could them see other than then now look only come its over think
also back after use two how our work first well way even new want because any these give
day most us dear last study yourself live word text hello world is are was were has""".split())

_FEMALE = set("""zoe susan ava emma olivia mia isabella sophia charlotte amelia eve alice
claire grace anna maria lucy kate jane lily hannah samantha sarah laura nina rita tina
maya chloe ella ruby daisy fiona gina helen iris julia karen linda molly nora olga paula
rachel ursula victoria wendy yvonne abigail addison angela beatrice bella carla diana
elena fiona gina hannah ivy jenny kelly leah maggie nicole ophelia peggy queenie rosie
sally tracy vania willa yolanda zada ivy mabel peggy sara trudy vera""".split())
_MALE = set("""owen liam george james john tom bob mike david peter paul mark sam ben noah
lucas mason ethan jacob alex ryan adam carl dan eric frank gary henry jack kevin leo max
nick oscar patrick ralph steve ted victor william aaron arthur bruce charlie dennis
elliot felix gavin harold ian justin karl larry martin nathan oliver patrick quentin
raymond simon trevor ulysses vince walter xavier yusuf zack""".split())


def _code(reply):
    """Pull the first plausible code block out of a model reply."""
    if FENCE + "python" in reply:
        body = reply.split(FENCE + "python", 1)[1]
        return body.split(FENCE, 1)[0]
    if FENCE in reply:
        body = reply.split(FENCE, 1)[1]
        return body.split(FENCE, 1)[0]
    body = reply.strip()
    try:
        compile(body, "cand.py", "exec")
        return body
    except (SyntaxError, ValueError):
        return ""


def _clean(s, task=""):
    """Robustly clean a raw answer string."""
    s = s.strip()
    # Prefer the text after the last ANSWER: tag if present.
    m = list(re.finditer(r"(?i)final answer\s*[:\-]?|answer\s*[:\-]?", s))
    if m:
        s = s[m[-1].end():]
    s = s.strip().strip("`").strip()
    lines = [l.strip() for l in s.splitlines() if l.strip()]
    if lines:
        s = lines[-1]
    s = s.strip()
    # Drop a leading "The answer is ..." style prefix.
    s = re.sub(r"(?i)^the\s+answer\s+is[:\s]*", "", s).strip()
    s = s.strip(" .;*")
    if len(s) >= 2 and s[0] == s[-1] and s[0] in "\"'":
        s = s[1:-1]
    s = s.strip()
    # Repair a hex value whose leading "-0" or "0" got mangled (e.g. "x1a..." -> "0x1a...").
    if re.fullmatch(r"x[0-9a-fA-F]+", s):
        s = "0" + s
    s = s.strip()
    # If the task demands a single word but the reply is a sentence, try to
    # recover a kinship term (family puzzles) or fall back to the last word.
    tl = task.lower()
    if s and " " in s and ("one word" in tl or "single word" in tl or "only the word" in tl):
        low = s.lower()
        for k in KINSHIP:
            if re.search(r"\b" + re.escape(k) + r"\b", low):
                return k
        words = re.findall(r"[A-Za-z][A-Za-z\-']*", s)
        if words:
            return words[-1].lower()
    return s


def _run_code(code, env):
    """Run generated code and return a cleaned answer or None."""
    if not code or not code.strip():
        return None
    try:
        run = env.python(code)
    except Exception:
        return None
    out = run.get("stdout", "") or ""
    if not out.strip():
        return None
    ans = _clean(out)
    return ans or None


def _to_base(n, b):
    digits = "0123456789abcdefghijklmnopqrstuvwxyz"
    if n == 0:
        return "0"
    neg = n < 0
    n = abs(n)
    out = []
    while n:
        out.append(digits[n % b])
        n //= b
    return ("-" if neg else "") + "".join(reversed(out))


# ---------------------------------------------------------------- safe eval
_BIN_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
            ast.Div: operator.truediv, ast.FloorDiv: operator.floordiv,
            ast.Mod: operator.mod, ast.Pow: operator.pow,
            ast.LShift: operator.lshift, ast.RShift: operator.rshift,
            ast.BitOr: operator.or_, ast.BitAnd: operator.and_,
            ast.BitXor: operator.xor}


def _safe_eval(node):
    if isinstance(node, ast.Expression):
        return _safe_eval(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, int):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _BIN_OPS:
        return _BIN_OPS[type(node.op)](_safe_eval(node.left), _safe_eval(node.right))
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        v = _safe_eval(node.operand)
        return v if isinstance(node.op, ast.UAdd) else -v
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Invert):
        return ~_safe_eval(node.operand)
    raise ValueError("unsupported")


def _fmt_num(val, t):
    """Format an integer result per the task's requested base."""
    if isinstance(val, float):
        if val == int(val):
            val = int(val)
        else:
            return str(val)
    if "hex" in t or "0x" in t:
        return hex(val)  # keeps a leading minus, e.g. -0x3
    if "binary" in t:
        return bin(val)
    return str(val)


def _arith_handler(task):
    """Deterministically evaluate an arithmetic expression embedded in the task."""
    t = task.lower()
    if len(task) > 700:
        return None
    best = None
    for m in re.finditer(r"[0-9a-fA-Fx+\-*()/ %<>&|^~]{5,}", task):
        expr = m.group(0).strip()
        start, end = m.start(), m.end()
        # Reject if it bleeds into surrounding words.
        if start > 0 and (task[start - 1].isalnum() or task[start - 1] == "_"):
            continue
        if end < len(task) and (task[end].isalnum() or task[end] == "_"):
            continue
        if not re.search(r"[+\-*/<>&|^]", expr):
            continue
        if "0x" not in expr.lower() and not re.fullmatch(r"[\d+\-*/() %.<>&|^~]+", expr):
            continue
        if best is None or len(expr) > len(best):
            best = expr
    if not best:
        return None
    try:
        val = _safe_eval(ast.parse(best.replace("^", "**"), mode="eval"))
    except Exception:
        return None
    return "print(" + repr(_fmt_num(val, t)) + ")"


def _alternating_handler(task):
    """Minimum swaps to make a binary string alternating (or -1).

    With arbitrary swaps, each swap fixes two misplaced characters, so the
    minimum number of swaps is (number of positions differing from the
    target pattern) // 2, minimized over the FEASIBLE target patterns.
    A target pattern is feasible only if its character counts exactly match
    the string's counts; if no pattern matches the counts, return -1.
    """
    m = re.search(r"alternating:?\s*([01]{2,})", task) or \
        re.search(r"string\s+([01]{6,})", task)
    if not m:
        return None
    s = m.group(1)
    n = len(s)
    zeros, ones = s.count("0"), s.count("1")
    best = None
    for start in "01":
        need = (n + 1) // 2          # count of the starting char in the target
        other = n - need
        c0, c1 = (need, other) if start == "0" else (other, need)
        if zeros != c0 or ones != c1:
            continue                 # this target is impossible with these counts
        mism = sum(1 for i, c in enumerate(s)
                   if c != (start if i % 2 == 0 else ("1" if start == "0" else "0")))
        v = mism // 2
        if best is None or v < best:
            best = v
    if best is None:
        return "print(-1)"
    return "print(%d)" % best


_LEGS = {
    "chicken": 2, "hen": 2, "rooster": 2, "duck": 2, "goose": 2, "bird": 2,
    "human": 2, "person": 2, "ape": 2, "monkey": 2, "kangaroo": 2,
    "deer": 4, "cow": 4, "horse": 4, "dog": 4, "cat": 4, "goat": 4,
    "sheep": 4, "pig": 4, "lion": 4, "tiger": 4, "bear": 4, "wolf": 4,
    "fox": 4, "rabbit": 4, "mouse": 4, "rat": 4, "elephant": 4, "zebra": 4,
    "giraffe": 4, "donkey": 4, "mule": 4, "camel": 4, "llama": 4, "sheepdog": 4,
    "firefly": 6, "fly": 6, "bee": 6, "wasp": 6, "ant": 6, "beetle": 6,
    "butterfly": 6, "moth": 6, "mosquito": 6, "dragonfly": 6, "grasshopper": 6,
    "spider": 8, "octopus": 8, "crab": 10, "lobster": 10, "scorpion": 8,
    "leech": 0, "snake": 0, "fish": 0, "worm": 0, "slug": 0, "snail": 0,
    "snakes": 0, "fishes": 0,
}


def _legs_handler(task):
    """Total number of legs for a list of animals with counts."""
    m = re.search(r"how many legs.{0,120}?(?:have|has|:)\s*(.+)", task, re.I | re.S)
    if not m:
        return None
    clause = m.group(1)
    items = re.findall(r"(\d+)\s+([A-Za-z]+)", clause)
    if not items:
        return None
    total = 0
    for count, animal in items:
        a = animal.lower()
        key = a if a in _LEGS else (a[:-1] if a.endswith("s") and a[:-1] in _LEGS else None)
        if key is None:
            return None  # unknown animal: let the model handle it
        total += int(count) * _LEGS[key]
    return "print(" + str(total) + ")"


def _coin_handler(task):
    """Probability of at least / exactly N heads in M fair coin flips."""
    m = re.search(r"probability of getting\s+(?:at least|exactly)?\s*(\d+)\s+heads?\s+in\s+(\d+)\s+fair\s+coin\s+flips?", task, re.I)
    if not m:
        return None
    n, flips = int(m.group(1)), int(m.group(2))
    at_least = "at least" in m.group(0).lower()
    code = (
        "from fractions import Fraction\n"
        "import math\n"
        "n, f = %d, %d\n"
        "lo = n if %s else n\n"
        "hi = f if %s else n\n"
        "p = sum(Fraction(math.comb(f, k), 2**f) for k in range(lo, hi + 1))\n"
        "fl = float(p)\n"
        "print(fl if Fraction(fl) == p else p)\n"
    ) % (n, flips, "True" if at_least else "False", "True" if at_least else "False")
    return code


def _dice_handler(task):
    """Odds of rolling >= / <= / exactly N with a list of dice like 1d20, 2d6."""
    t = task.lower()
    if "d20" not in t and "d6" not in t and "d1" not in t and "dice" not in t and "die" not in t:
        return None
    dice = re.findall(r"(\d+)\s*d\s*(\d+)", t)
    if not dice:
        return None
    m = re.search(r"rolling\s+(?:at\s+least\s+|exactly\s+)?(\d+)\s*(?:or\s+(higher|more|less|lower)|exactly)?", t)
    if not m or not m.group(1):
        return None
    target = int(m.group(1))
    mode = m.group(2)
    if "exactly" in t[max(0, m.start() - 10):m.end()]:
        mode = "exact"
    dist = {0: 1}
    for cnt, sides in dice:
        cnt, sides = int(cnt), int(sides)
        if cnt < 1 or cnt > 20 or sides < 2 or sides > 100:
            return None
        for _ in range(cnt):
            nd = {}
            for s, c in dist.items():
                for f in range(1, sides + 1):
                    nd[s + f] = nd.get(s + f, 0) + c
            dist = nd
    total = sum(dist.values())
    if mode in ("higher", "more") or (mode is None):
        good = sum(c for s, c in dist.items() if s >= target)
    elif mode in ("less", "lower"):
        good = sum(c for s, c in dist.items() if s <= target)
    else:
        good = dist.get(target, 0)
    if good == 0:
        return "print(0)"
    frac = Fraction(good, total)
    if frac.denominator == 1:
        return "print(%d)" % frac.numerator
    return "print('%d/%d')" % (frac.numerator, frac.denominator)


def _spouse_handler(task):
    """'What is A to B?' where the task says 'A is married to B' -> wife/husband."""
    tl = task.lower()
    if "married" not in tl:
        return None
    m = re.search(r"what is (\w+) to (\w+)\s*\?", task, re.I)
    if not m:
        return None
    a, b = m.group(1), m.group(2)
    if re.search(r"\b" + re.escape(a) + r"\s+is married to\s+" + re.escape(b) + r"\b", task, re.I):
        g = a.lower()
        if g in _FEMALE:
            return "print('wife')"
        if g in _MALE:
            return "print('husband')"
    return None


def _friends_handler(task):
    """Friend-circle counting: 'X has M male friends and F female friends ... how
    many (male|female) friends does Y, a friend of X, have?' All of X's friends are
    also Y's friends, plus X themself."""
    m = re.search(r"how many (male|female) friends does\s+(\w+),?\s+a\s+(male|female)\s+friend of\s+(\w+),?\s+have", task, re.I)
    if not m:
        return None
    want, friend, fgender, owner = m.group(1).lower(), m.group(2), m.group(3).lower(), m.group(4)
    c = re.search(r"(\w+)\s+has\s+(\d+)\s+male\s+friends\s+and\s+(\d+)\s+female\s+friends", task, re.I)
    if not c or c.group(1).lower() != owner.lower():
        return None
    male_n, female_n = int(c.group(2)), int(c.group(3))
    # Owner's gender: prefer explicit pronouns in the task.
    owner_female = None
    if re.search(r"\bshe\b", task, re.I):
        owner_female = True
    elif re.search(r"\bhe\b", task, re.I):
        owner_female = False
    else:
        o = owner.lower()
        owner_female = True if o in _FEMALE else (False if o in _MALE else None)
    if owner_female is None:
        return None
    base = female_n if want == "female" else male_n
    extra = 1 if (want == "female") == bool(owner_female) else 0
    return "print(%d)" % (base + extra)


def _builtin_code(task):
    """Deterministically build a solver program for common task shapes. None if no match."""
    t = task.lower()
    # Base conversion: "convert the base-15 number 452 to base-8".
    m = re.search(r"base[\s\-]?(\d+)\s+number\s+([0-9a-z]+)\s+to\s+base[\s\-]?(\d+)", t)
    if m:
        src, val, dst = int(m.group(1)), m.group(2), int(m.group(3))
        try:
            n = int(val, src)
        except ValueError:
            n = None
        if n is not None and 2 <= dst <= 36:
            return "print(" + repr(_to_base(n, dst)) + ")"
    # Spell a word backward. Only fire on explicit spelling tasks so it cannot
    # hijack "reverse this list of words: ..." (whose colon word is not an example).
    if re.search(r"\bspell\w*|backwards?\b", t):
        matches = list(re.finditer(r"(?::\s*)([A-Za-z]+)\b", task))
        if not matches:
            matches = list(re.finditer(r"\bspell\b[^:]*:\s*([A-Za-z]+)", task, re.I))
        if matches:
            w = matches[-1].group(1)
            # Never reverse the example word itself (either side of "->").
            if not re.search(re.escape(w) + r"\s*->", task, re.I) and \
               not re.search(r"->\s*" + re.escape(w) + r"\b", task, re.I) and \
               not re.search(r"example\s*:\s*" + re.escape(w) + r"\b", task, re.I):
                return "print(" + repr(w) + "[::-1])"
    # Reverse a list of words.
    m = re.search(r"[Rr]everse (?:this|the) list of words\s*:\s*(.+)", task)
    if m:
        items = [x.strip() for x in m.group(1).strip().rstrip(".").split(",") if x.strip()]
        return ("items = " + repr(items) + "\nprint(', '.join(reversed(items)))")
    # Reverse a string / word generally.
    m = re.search(r"[Rr]everse the (?:string|word)\s*:\s*(\S+)", task)
    if m:
        return "print(" + repr(m.group(1)) + "[::-1])"
    # Caesar cipher decryption: try all shifts, pick the most English-looking one.
    m = re.search(r"cipher text\s*:\s*(.+?)(?:\.\s*(?:Provide|Give|What|Decrypted)|$)", task, re.I)
    if m and "caesar" in t:
        ct = m.group(1).strip().rstrip(".").strip()
        return (
            "ct = " + repr(ct) + "\n"
            "common = set(" + repr(sorted(COMMON_WORDS)) + ")\n"
            "def score(t):\n"
            "    ws = [w.strip('.,!?').lower() for w in t.split()]\n"
            "    return sum(1 for w in ws if w in common) + 0.01 * sum(c in 'etaoin' for c in t.lower())\n"
            "best = None\n"
            "for s in range(26):\n"
            "    dec = []\n"
            "    for c in ct:\n"
            "        if c.isalpha():\n"
            "            b = ord('A') if c.isupper() else ord('a')\n"
            "            dec.append(chr((ord(c) - b - s) % 26 + b))\n"
            "        else:\n"
            "            dec.append(c)\n"
            "    t = ''.join(dec)\n"
            "    if best is None or score(t) > score(best):\n"
            "        best = t\n"
            "print(best)"
        )
    # Alphabetical / numeric sort of a list.
    m = re.search(r"[Ss]ort (?:these |the )?(?:words|items|names|numbers)[^:]*:\s*(.+)", task)
    if m:
        items = [x.strip() for x in m.group(1).strip().rstrip(".").split(",") if x.strip()]
        if all(re.fullmatch(r"-?\d+", x) for x in items):
            return ("items = " + repr([int(x) for x in items]) +
                    "\nprint(', '.join(str(x) for x in sorted(items)))")
        return ("items = " + repr(items) +
                "\nprint(', '.join(sorted(items, key=lambda w: w.lower())))")
    # Dice odds (reduced fraction).
    code = _dice_handler(task)
    if code:
        return code
    # Coin-flip probability.
    code = _coin_handler(task)
    if code:
        return code
    # Alternating binary string swaps.
    code = _alternating_handler(task)
    if code:
        return code
    # Animal legs.
    code = _legs_handler(task)
    if code:
        return code
    # Spouse questions stated as "A is married to B".
    code = _spouse_handler(task)
    if code:
        return code
    # Friend-circle counting puzzles.
    code = _friends_handler(task)
    if code:
        return code
    # Embedded arithmetic expression (incl. hex literals and shifts).
    code = _arith_handler(task)
    if code:
        return code
    return None


def _is_family(task):
    tl = task.lower()
    return ("related to" in tl or "relationship" in tl) and \
        any(k in tl for k in ("son", "daughter", "mother", "father", "sister",
                              "brother", "married", "child", "family", "aunt",
                              "uncle", "cousin", "grand", "niece", "nephew"))


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Zero-cost deterministic handlers for well-known task shapes.
    try:
        code = _builtin_code(task)
        if code:
            ans = _run_code(code, env)
            if ans is not None:
                return ans
    except Exception:
        pass
    family = _is_family(task)
    # Attempt 1: family puzzles get a dedicated reasoning prompt first;
    # everything else gets a computing-program request.
    try:
        if family:
            reply = env.small(FAMILY_PROMPT.format(task=task), max_tokens=400)
        else:
            reply = env.small(CODE_PROMPT.format(task=task), max_tokens=400)
        if family:
            ans = _clean(reply, task)
            if ans:
                return ans
        else:
            ans = _run_code(_code(reply), env)
            if ans is not None:
                return ans
    except Exception:
        pass
    # Attempt 2: a second, differently-phrased code request at higher temperature.
    try:
        reply = env.small(CODE_PROMPT2.format(task=task), max_tokens=400, temperature=0.3)
        ans = _run_code(_code(reply), env)
        if ans is not None:
            return ans
    except Exception:
        pass
    # Attempt 3: ask for the answer directly.
    try:
        reply = env.small(ANSWER_PROMPT.format(task=task), max_tokens=400)
        ans = _clean(reply, task)
        if ans:
            return ans
    except Exception:
        pass
    return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        "Notes on the environment: env.small is weak at arithmetic and spelling but decent at writing "
        "short Python programs; env.python runs a program (standard library only, 4s). The current strategy: "
        "first run zero-cost deterministic handlers built into solve() for common task shapes "
        "(base conversion, backward spelling, reversing word lists, Caesar cipher via all-shift scoring, sorting, "
        "hex/decimal arithmetic via safe AST eval incl. shifts and bitwise ops, coin-flip probabilities, dice odds "
        "as reduced fractions, alternating binary string swaps with exact count feasibility (else -1), animal leg "
        "counting, spouse questions from 'X is married to Y', friend-circle counting), then up to two "
        "attempts at getting env.small to write a program that computes and prints the answer (run with env.python), "
        "then fall back to asking env.small for the answer directly; family-relation puzzles get a dedicated reasoning "
        "prompt first. Improve this strategy: better prompts, better deterministic handlers, better code extraction, "
        "better fallbacks, more robust answer cleaning. Keep solve() within its budget of at most 3 "
        "env.small calls per task (deterministic handlers use none).\n\n" + env.doc +
        "\n\nYOUR CURRENT FILE:\n" + source +
        "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases +
        "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
