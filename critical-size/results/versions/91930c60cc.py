
"""Version 2. Deterministic solvers for common task families first, then Python-code-generation fallback."""

import re
import math

FENCE = "`" * 3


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


# ---------- Deterministic solvers ----------

LEG_TABLE = {
    "human": 2, "person": 2, "man": 2, "woman": 2, "boy": 2, "girl": 2, "baby": 2,
    "bird": 2, "chicken": 2, "duck": 2, "goose": 2, "penguin": 2, "ostrich": 2, "eagle": 2, "owl": 2, "parrot": 2, "swan": 2,
    "cat": 4, "dog": 4, "cow": 4, "horse": 4, "sheep": 4, "goat": 4, "pig": 4, "lion": 4, "tiger": 4, "bear": 4,
    "elephant": 4, "giraffe": 4, "zebra": 4, "deer": 4, "rabbit": 4, "mouse": 4, "rat": 4, "fox": 4, "wolf": 4,
    "camel": 4, "donkey": 4, "mule": 4, "buffalo": 4, "bison": 4, "moose": 4, "elk": 4, "antelope": 4, "rhino": 4, "hippo": 4,
    "spider": 8, "octopus": 8, "scorpion": 8, "tick": 8, "mite": 8,
    "insect": 6, "ant": 6, "bee": 6, "fly": 6, "firefly": 6, "mosquito": 6, "beetle": 6, "butterfly": 6,
    "cockroach": 6, "grasshopper": 6, "cricket": 6, "moth": 6, "wasp": 6, "ladybug": 6, "dragonfly": 6,
    "crab": 10, "lobster": 10, "shrimp": 10, "crayfish": 10, "scorpion": 8,
    "snake": 0, "worm": 0, "flatworm": 0, "jellyfish": 0, "whale": 0, "dolphin": 0, "fish": 0, "shark": 0,
    "eel": 0, "snail": 0, "slug": 0, "clam": 0, "oyster": 0, "mussel": 0, "squid": 0, "starfish": 0, "sea star": 0,
    "coral": 0, "sponge": 0, "leech": 0, "tadpole": 0,
}


def _singular(w):
    w = w.lower().strip()
    if w.endswith("ies") and len(w) > 3:
        return w[:-3] + "y"
    if w.endswith("ves") and len(w) > 3:
        return w[:-3] + "f"
    if w.endswith("s") and not w.endswith("ss") and len(w) > 1:
        return w[:-1]
    return w


def _legs_for(word):
    w = word.lower().strip()
    if w in LEG_TABLE:
        return LEG_TABLE[w]
    s = _singular(w)
    if s in LEG_TABLE:
        return LEG_TABLE[s]
    # try common alternates
    for cand in (w.rstrip("s"), s + "e", s.rstrip("e")):
        if cand in LEG_TABLE:
            return LEG_TABLE[cand]
    return None


def try_legs(task):
    t = task.lower()
    if "leg" not in t and "legs" not in t:
        return None
    if "how many legs" not in t and "total legs" not in t and "count how many legs" not in t:
        # still attempt if it mentions animals and legs
        if "legs" not in t:
            return None
    # find "N animal" patterns
    matches = re.findall(r"(\d+)\s+([a-zA-Z][a-zA-Z\s\-]*)", task)
    total = 0
    found_any = False
    for num, name in matches:
        name = name.strip().rstrip(",.;")
        # take first word or two
        words = name.split()
        if not words:
            continue
        # try two-word then one-word
        legs = None
        if len(words) >= 2:
            legs = _legs_for(words[0] + " " + words[1])
        if legs is None:
            legs = _legs_for(words[0])
        if legs is not None:
            total += int(num) * legs
            found_any = True
    if found_any:
        return str(total)
    return None


def try_reverse_list(task):
    t = task.lower()
    if "reverse" not in t:
        return None
    if "list of words" not in t and "list" not in t:
        return None
    # find the list after a colon
    m = re.search(r":\s*(.+)$", task, re.DOTALL)
    if not m:
        return None
    body = m.group(1).strip().rstrip(".")
    # split on commas
    items = [x.strip() for x in body.split(",") if x.strip()]
    if not items:
        return None
    items = list(reversed(items))
    return ", ".join(items)


def try_coin_prob(task):
    t = task.lower()
    if "coin" not in t and "flip" not in t:
        return None
    m = re.search(r"at least\s+(\d+)\s+heads?\s+in\s+(\d+)\s+(?:fair\s+)?coin", t)
    if not m:
        m = re.search(r"(\d+)\s+heads?\s+in\s+(\d+)\s+(?:fair\s+)?coin", t)
    if not m:
        return None
    k = int(m.group(1))
    n = int(m.group(2))
    total = 0
    for i in range(k, n + 1):
        total += math.comb(n, i)
    denom = 2 ** n
    g = math.gcd(total, denom)
    num = total // g
    den = denom // g
    if den == 1:
        return str(num)
    # return decimal if task asks for decimal, else fraction
    if "decimal" in t or "float" in t:
        return str(num / den)
    # default: many benchmarks expect decimal for probability
    # check if expected format hints
    if "fraction" in t:
        return f"{num}/{den}"
    # default to decimal with reasonable precision
    val = num / den
    # trim trailing zeros
    s = ("%.10f" % val).rstrip("0").rstrip(".")
    return s


def try_dice_odds(task):
    t = task.lower()
    if "dice" not in t and "die" not in t and "d20" not in t and "d6" not in t:
        return None
    # find dice specs like 1d20, 2d6
    specs = re.findall(r"(\d+)d(\d+)", t)
    if not specs:
        return None
    # find threshold "N or higher" / "at least N"
    m = re.search(r"(?:rolling|roll|at least|or higher|>=)\s*(\d+)", t)
    if not m:
        m = re.search(r"(\d+)\s+or\s+higher", t)
    if not m:
        return None
    threshold = int(m.group(1))
    # compute exact probability via convolution
    # dp[s] = number of ways to get sum s
    dp = {0: 1}
    for count, sides in specs:
        count = int(count)
        sides = int(sides)
        for _ in range(count):
            ndp = {}
            for s, ways in dp.items():
                for face in range(1, sides + 1):
                    ndp[s + face] = ndp.get(s + face, 0) + ways
            dp = ndp
    total_ways = sum(dp.values())
    good = sum(w for s, w in dp.items() if s >= threshold)
    g = math.gcd(good, total_ways)
    return f"{good // g}/{total_ways // g}"


def try_arithmetic(task):
    t = task.strip()
    # simple expression like "What is 3 + 5 * 2?"
    m = re.search(r"what is\s+([0-9+\-*/().\s^]+)\??", t, re.IGNORECASE)
    if m:
        expr = m.group(1).strip().replace("^", "**")
        if re.fullmatch(r"[0-9+\-*/().\s*]+", expr):
            try:
                val = eval(expr, {"__builtins__": {}}, {})
                if isinstance(val, float) and val.is_integer():
                    val = int(val)
                return str(val)
            except Exception:
                pass
    return None


def try_popcount(task):
    t = task.lower()
    if "popcount" not in t and "number of 1" not in t and "number of ones" not in t and "count the 1" not in t:
        return None
    m = re.search(r"(\d+)", task)
    if not m:
        return None
    n = int(m.group(1))
    return str(bin(n).count("1"))


def try_base_conversion(task):
    t = task.lower()
    if "base" not in t and "binary" not in t and "hex" not in t and "octal" not in t:
        return None
    # pattern: convert X from base A to base B
    m = re.search(r"convert\s+([0-9a-fA-F]+)\s+from\s+base\s+(\d+)\s+to\s+base\s+(\d+)", t)
    if m:
        val = int(m.group(1), int(m.group(2)))
        b = int(m.group(3))
        digits = "0123456789abcdefghijklmnopqrstuvwxyz"
        if val == 0:
            return "0"
        out = ""
        while val:
            out = digits[val % b] + out
            val //= b
        return out
    # binary to decimal
    m = re.search(r"binary\s+([01]+)\s+to\s+decimal", t)
    if m:
        return str(int(m.group(1), 2))
    m = re.search(r"decimal\s+(\d+)\s+to\s+binary", t)
    if m:
        return bin(int(m.group(1)))[2:]
    return None


def try_caesar(task):
    t = task.lower()
    if "caesar" not in t and "shift" not in t:
        return None
    m = re.search(r"shift\s+(?:by\s+)?(-?\d+)", t)
    if not m:
        return None
    shift = int(m.group(1))
    # find quoted text
    q = re.search(r"['\"]([^'\"]+)['\"]", task)
    if not q:
        return None
    text = q.group(1)
    out = []
    for ch in text:
        if ch.isalpha():
            base = ord("A") if ch.isupper() else ord("a")
            out.append(chr((ord(ch) - base + shift) % 26 + base))
        else:
            out.append(ch)
    return "".join(out)


def try_letter_count(task):
    t = task.lower()
    if "how many" not in t or "letter" not in t:
        return None
    m = re.search(r"letter\s+['\"]?([a-zA-Z])['\"]?", task)
    if not m:
        return None
    letter = m.group(1).lower()
    # find the word/text to search in quotes
    q = re.search(r"['\"]([^'\"]+)['\"]", task)
    if not q:
        # maybe "in the word X"
        q = re.search(r"in\s+(?:the\s+word\s+)?([a-zA-Z]+)", task, re.IGNORECASE)
    if not q:
        return None
    text = q.group(1)
    return str(text.lower().count(letter))


DETERMINISTIC_SOLVERS = [
    try_legs,
    try_reverse_list,
    try_coin_prob,
    try_dice_odds,
    try_arithmetic,
    try_popcount,
    try_base_conversion,
    try_caesar,
    try_letter_count,
]


def solve(task, env):
    # Phase 1: deterministic solvers
    for solver in DETERMINISTIC_SOLVERS:
        try:
            ans = solver(task)
            if ans is not None:
                return ans.strip()
        except Exception:
            continue

    # Phase 2: ask small model to write a Python program
    prompt = (
        f"Task: {task}\n\n"
        "Write a short Python script (standard library only) that computes the answer. "
        "Print ONLY the final answer, nothing else. No markdown, no explanation.\n"
        "```python\n"
    )
    reply = env.small(prompt, temperature=0.0, max_tokens=400)
    code = reply
    if "```python" in code:
        code = code.split("```python")[1].split("```")[0]
    elif "```" in code:
        code = code.split("```")[1].split("```")[0]
    code = code.strip()

    try:
        res = env.python(code)
        out = (res.get("stdout") or "").strip()
        if out and not res.get("stderr"):
            return out.splitlines()[-1].strip()
    except Exception:
        pass

    # Phase 3: retry once with a cleaner prompt
    retry_prompt = (
        "Write only Python code, no markdown, no explanation, that prints the answer to:\n"
        + task
    )
    reply2 = env.small(retry_prompt, temperature=0.0, max_tokens=400)
    code2 = reply2
    if "```python" in code2:
        code2 = code2.split("```python")[1].split("```")[0]
    elif "```" in code2:
        code2 = code2.split("```")[1].split("```")[0]
    code2 = code2.strip()
    try:
        res2 = env.python(code2)
        out2 = (res2.get("stdout") or "").strip()
        if out2 and not res2.get("stderr"):
            return out2.splitlines()[-1].strip()
    except Exception:
        pass

    # Phase 4: direct answer
    return env.small(task + "\n\nReply with only the final answer.", temperature=0.0, max_tokens=200).strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right. The next version will be tested on "
        "unseen kinds of tasks, so improve the general method. You may also change improve(). "
        "Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nStrategy: Add more deterministic regex-based solvers for common task families "
        "(word problems, probability, combinatorics, string manipulation, unit conversion, "
        "ciphers, counting). Run them BEFORE calling the small model. Then fall back to "
        "asking env.small to write a Python program, run it with env.python, and return stdout. "
        "Only fall back to a direct answer if the program fails. Be careful to strip markdown "
        "fences and take the last line of stdout.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
