
"""Version 3: deterministic solvers for many task families, then small-model-written programs, then direct answers."""

import re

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


def extract_code(reply):
    """Pull a Python program out of a model reply, tolerating missing fences."""
    if not reply:
        return None
    if FENCE in reply:
        parts = reply.split(FENCE + "python")[1:]
        if not parts:
            parts = reply.split(FENCE)[1:]
        for p in parts:
            code = p.split(FENCE, 1)[0]
            try:
                compile(code, "prog.py", "exec")
                return code
            except (SyntaxError, ValueError):
                continue
    try:
        compile(reply, "prog.py", "exec")
        return reply
    except (SyntaxError, ValueError):
        return None


# ---------- Deterministic solvers for common task families ----------

def try_backward_spell(task):
    m = re.search(r"spell (?:this|the) word backward[^:]*:\s*([A-Za-z]+)", task, re.I)
    if not m:
        m = re.search(r"backward[^:]*:\s*([A-Za-z]+)", task, re.I)
    if m:
        return m.group(1)[::-1]
    return None


def try_count_bits(task):
    m = re.search(r"how many\s+1\s*bits.*?number\s+(\d+)", task, re.I)
    if not m:
        m = re.search(r"number of\s+1\s*bits.*?(\d+)", task, re.I)
    if not m:
        m = re.search(r"popcount.*?(\d+)", task, re.I)
    if m:
        n = int(m.group(1))
        return str(bin(n).count("1"))
    return None


def try_dice_odds(task):
    m = re.search(r"dice[^:]*:\s*([0-9d,\s]+)", task, re.I)
    if not m:
        return None
    dice_spec = m.group(1)
    dice = re.findall(r"(\d*)d(\d+)", dice_spec)
    if not dice:
        return None
    dice = [(int(a) if a else 1, int(b)) for a, b in dice]
    m2 = re.search(r"rolling\s+(\d+)\s+or\s+(higher|more|greater)", task, re.I)
    if not m2:
        m2 = re.search(r"rolling\s+(\d+)\s+or\s+(lower|less)", task, re.I)
    if not m2:
        return None
    target = int(m2.group(1))
    direction = m2.group(2).lower()
    higher = direction in ("higher", "more", "greater")

    dist = {0: 1}
    for count, sides in dice:
        new = {}
        for s, c in dist.items():
            for face in range(1, sides + 1):
                new[s + face] = new.get(s + face, 0) + c
        dist = new
    total = sum(dist.values())
    if higher:
        good = sum(c for s, c in dist.items() if s >= target)
    else:
        good = sum(c for s, c in dist.items() if s <= target)
    from math import gcd
    g = gcd(good, total)
    return f"{good // g}/{total // g}"


def try_coin_flips(task):
    """'What is the probability of getting exactly K heads in N fair coin flips?'"""
    m = re.search(r"exactly\s+(\d+)\s+heads?\s+in\s+(\d+)\s+(?:fair\s+)?coin\s+flips?", task, re.I)
    if not m:
        return None
    k, n = int(m.group(1)), int(m.group(2))
    from math import comb
    num = comb(n, k)
    den = 2 ** n
    from math import gcd
    g = gcd(num, den)
    num //= g
    den //= g
    if den == 1:
        return str(num)
    # Return decimal if it's a clean decimal, else fraction
    # Try decimal
    from decimal import Decimal, getcontext
    getcontext().prec = 20
    d = Decimal(num) / Decimal(den)
    s = format(d, "f")
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return s


def try_caesar(task):
    m = re.search(r"caesar[^:]*:\s*(.+)", task, re.I)
    if not m:
        return None
    text = m.group(1).strip()
    text = re.split(r"\.\s+[A-Z]", text)[0].strip()
    letters = [c for c in text if c.isalpha()]
    if len(letters) < 5:
        return None
    common = "ETAOINSHRDLCUMWFGYPBVKJXQZ"
    best = None
    best_score = -1
    for shift in range(26):
        out = []
        for c in text:
            if c.isalpha():
                base = ord("A") if c.isupper() else ord("a")
                out.append(chr((ord(c) - base - shift) % 26 + base))
            else:
                out.append(c)
        cand = "".join(out)
        score = sum(common.index(ch.upper()) if ch.upper() in common else 26 for ch in cand if ch.isalpha()) * -1
        low = cand.lower()
        for w in (" the ", " and ", " of ", " to ", " is ", " it ", " for "):
            score += 5 * low.count(w)
        if score > best_score:
            best_score = score
            best = cand
    return best


def try_base_conversion(task):
    """Handle 'convert the base-N number X to base-M'."""
    m = re.search(r"convert\s+(?:the\s+)?base-(\d+)\s+number\s+([0-9a-zA-Z]+)\s+to\s+base-?(\d+)", task, re.I)
    if not m:
        m = re.search(r"convert\s+(\w+)\s+from\s+base\s+(\d+)\s+to\s+base\s+(\d+)", task, re.I)
        if m:
            num, sb, tb = m.group(1), int(m.group(2)), int(m.group(3))
        else:
            return None
    else:
        sb, num, tb = int(m.group(1)), m.group(2), int(m.group(3))
    n = int(num, sb)
    digits = "0123456789abcdefghijklmnopqrstuvwxyz"
    if n == 0:
        return "0"
    out = []
    while n:
        out.append(digits[n % tb])
        n //= tb
    return "".join(reversed(out))


def try_hex_arithmetic(task):
    """Expressions like ((0x55ab * 0x419a) - (0xbbf8 << 0x0)) -> hex answer."""
    if "0x" not in task.lower():
        return None
    # find expression line
    lines = [l.strip() for l in task.splitlines() if l.strip()]
    expr = None
    for l in lines:
        if "0x" in l.lower() and re.search(r"[+\-*/&|^<>]", l):
            # strip trailing period
            cand = l.rstrip(".")
            if re.fullmatch(r"[\s0-9a-fA-Fx()+\-*/&|^<>]+", cand):
                expr = cand
                break
    if not expr:
        return None
    try:
        val = eval(expr, {"__builtins__": {}}, {})
    except Exception:
        return None
    if not isinstance(val, int):
        return None
    if val < 0:
        return "-" + hex(-val)
    return hex(val)


def try_alternating_swaps(task):
    """Minimum swaps to make binary string alternating."""
    m = re.search(r"binary string alternating[:\s]+([01]+)", task, re.I)
    if not m:
        m = re.search(r"following binary string alternating[:\s]+([01]+)", task, re.I)
    if not m:
        return None
    s = m.group(1)
    n = len(s)
    ones = s.count("1")
    zeros = n - ones
    if abs(ones - zeros) > 1:
        return "-1"
    # target patterns
    def cost(pattern_start):
        mismatches = sum(1 for i, c in enumerate(s) if c != str((pattern_start + i) % 2))
        return mismatches // 2
    best = None
    if ones == zeros:
        best = min(cost(0), cost(1))
    elif ones > zeros:
        best = cost(1)
    else:
        best = cost(0)
    return str(best)


def try_letter_count(task):
    m = re.search(r"letter\s+['\"]?(\w)['\"]?\s+appear(?:s)?\s+in\s+(.+)", task, re.I)
    if m:
        letter, text = m.group(1), m.group(2).strip().strip('"\'')
        return str(text.count(letter))
    return None


def try_arithmetic(task):
    m = re.search(r"what\s+is\s+([0-9+\-*/().\s]+)\??", task, re.I)
    if m:
        expr = m.group(1).strip().rstrip("?")
        if re.fullmatch(r"[0-9+\-*/().\s]+", expr):
            try:
                val = eval(expr, {"__builtins__": {}}, {})
                if isinstance(val, float) and val.is_integer():
                    val = int(val)
                return str(val)
            except Exception:
                pass
    return None


DETERMINISTIC = [
    try_backward_spell,
    try_count_bits,
    try_dice_odds,
    try_coin_flips,
    try_caesar,
    try_base_conversion,
    try_hex_arithmetic,
    try_alternating_swaps,
    try_letter_count,
    try_arithmetic,
]


def deterministic_solve(task):
    for fn in DETERMINISTIC:
        try:
            r = fn(task)
            if r is not None and str(r).strip() != "":
                return str(r).strip()
        except Exception:
            continue
    return None


PROG_PROMPT = """Write a short Python 3 program that solves the task below. It must read the task from standard input and print ONLY the final answer to standard output (no extra words, no explanation, no markdown).

Rules:
- Use only the standard library.
- Do arithmetic, base conversion, counting, and cipher decoding in Python code, never in your head.
- For "count how many times letter X appears in text Y": read the text, count occurrences (case-sensitive unless told otherwise), print the integer.
- For base conversion: parse the number in the source base, convert to the target base, use lowercase letters for digits above 9.
- For Caesar ciphers: try every shift 1-25 and print the one that yields English text.
- For "spell this word backward": print the reversed word.
- For "how many 1 bits in binary representation of N": print bin(N).count('1').
- For dice odds: compute exact distribution over sums with DP, reduce fraction with math.gcd, print "num/den".
- For coin flip probabilities: compute comb(n,k)/2**n.
- For hexadecimal/bit arithmetic: compute with Python ints and format with hex().
- For "minimum swaps to make binary string alternating": count mismatches vs alternating patterns, divide by 2.
- Print exactly the answer the task asks for.

TASK:
{task}
"""


def run_program(code, task, env):
    if not code:
        return None
    try:
        res = env.python(code, task)
    except Exception:
        return None
    out = (res.get("stdout") or "").strip()
    if not out:
        return None
    return out


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # 0: deterministic solvers
    try:
        d = deterministic_solve(task)
        if d:
            return d
    except Exception:
        pass

    # 1: small model writes a program, we run it
    try:
        reply = env.small(PROG_PROMPT.format(task=task), temperature=0.0, max_tokens=400)
        code = extract_code(reply)
        out = run_program(code, task, env)
        if out:
            if out.strip() != task.strip():
                return out
    except Exception:
        pass

    # 2: ask directly
    try:
        direct = env.small(
            task + "\n\nReply with only the final answer, no explanation.",
            temperature=0.0,
            max_tokens=200,
        )
        direct = (direct or "").strip()
        if direct and direct != task.strip():
            return direct
    except Exception:
        pass

    # 3: last-ditch program attempt
    try:
        reply = env.small(
            "Write a Python 3 program that reads the task from stdin and prints only the final answer.\n\nTASK:\n"
            + task,
            temperature=0.0,
            max_tokens=400,
        )
        code = extract_code(reply)
        out = run_program(code, task, env)
        if out:
            return out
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
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nKey lessons: the small model is bad at arithmetic, spelling, counting, and ciphers, "
        "but good at writing short Python programs. Keep and extend deterministic regex-based solvers "
        "(backward spelling, popcount, dice probability, coin flip probability, Caesar cipher, base conversion, "
        "hex arithmetic, alternating binary string swaps, letter counting, simple arithmetic) and run them BEFORE "
        "asking the small model. Then have solve() ask the small model to write a program, run it with env.python, "
        "and return stdout. Only fall back to direct answers if the program fails.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
