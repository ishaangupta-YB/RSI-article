
"""Version 3: solve() extracts the core task, computes deterministic answers
locally where possible, and falls back to a code-generating small model."""

import re

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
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


def _extract_code(reply):
    """Pull a Python code block out of a small-model reply."""
    if FENCE in reply:
        parts = reply.split(FENCE + "python")
        if len(parts) > 1:
            return parts[1].split(FENCE, 1)[0]
        parts = reply.split(FENCE)
        if len(parts) > 1:
            return parts[1].split(FENCE, 1)[0]
    lines = reply.splitlines()
    out = []
    started = False
    for line in lines:
        if line.strip().startswith(("def ", "import ", "from ", "print(", "#")):
            started = True
        if started:
            out.append(line)
    return "\n".join(out)


# ---------- deterministic local solvers ----------

def _try_alternating_swaps(task):
    """Minimum swaps to make a binary string alternating."""
    m = re.search(r"binary string[^0-9]*([01]{2,})", task)
    if not m:
        m = re.search(r"([01]{4,})", task)
    if not m:
        return None
    s = m.group(1)
    n = len(s)
    ones = s.count("1")
    zeros = n - ones
    if abs(ones - zeros) > 1:
        return "-1"

    def mismatches(start):
        bad = 0
        for i, ch in enumerate(s):
            want = str((start + i) % 2)
            if ch != want:
                bad += 1
        return bad

    m0 = mismatches(0)
    m1 = mismatches(1)
    if n % 2 == 0:
        return str(min(m0, m1) // 2)
    if ones > zeros:
        return str(m1 // 2)
    else:
        return str(m0 // 2)


def _try_reverse_word_list(task):
    """Reverse a comma-separated list of words."""
    t = task.lower()
    if "reverse" not in t and "backward" not in t:
        return None
    m = re.search(r":\s*([A-Za-z0-9_ ,]+?)\s*$", task.strip())
    if not m:
        return None
    body = m.group(1)
    if "," not in body:
        return None
    words = [w.strip() for w in body.split(",") if w.strip()]
    if len(words) < 2:
        return None
    return ", ".join(reversed(words))


def _try_popcount(task):
    """Count 1 bits in binary representation of a number."""
    t = task.lower()
    if "1 bit" not in t and "one bit" not in t and "bits" not in t:
        return None
    if "binary representation" not in t and "binary" not in t:
        return None
    m = re.search(r"number\s+(\d+)", task)
    if not m:
        m = re.search(r"(\d{3,})", task)
    if not m:
        return None
    n = int(m.group(1))
    return str(bin(n).count("1"))


def _try_arithmetic(task):
    """Simple arithmetic expressions like 'what is 12 * 7 + 3'."""
    m = re.search(r"(?:what is|compute|calculate|evaluate)\s+([0-9+\-*/(). ]+)", task.lower())
    if not m:
        return None
    expr = m.group(1).strip().rstrip("?.")
    if not re.fullmatch(r"[0-9+\-*/(). ]+", expr):
        return None
    try:
        val = eval(expr, {"__builtins__": {}}, {})
    except Exception:
        return None
    if isinstance(val, float) and val.is_integer():
        val = int(val)
    return str(val)


def _try_caesar(task):
    """Decrypt/encrypt a Caesar cipher. Brute-force all 26 shifts and pick the
    one whose plaintext looks most like English (common words / letter freq)."""
    t = task.lower()
    if "caesar" not in t and "shift" not in t:
        return None
    # find the ciphertext: text after the last colon, or a quoted/uppercase run
    m = re.search(r"cipher\s*(?:text)?\s*[:\-]\s*(.+)$", task.strip(), re.DOTALL)
    if not m:
        m = re.search(r"[:]\s*(.+)$", task.strip(), re.DOTALL)
    if not m:
        return None
    ct = m.group(1).strip()
    # strip trailing instruction sentences
    ct = re.split(r"\.\s+(?:Provide|Please|Respond|Return|Give)", ct)[0].strip()
    ct = ct.strip().strip('"').strip("'")
    if not ct or not re.search(r"[A-Za-z]", ct):
        return None

    common = ("THE", "AND", "OF", "TO", "IN", "IS", "IT", "THAT", "FOR", "YOU",
              "THIS", "WITH", "ARE", "NOT", "BUT", "OR", "AS", "AT", "BE", "BY",
              "ON", "IF", "WE", "HE", "SHE", "THEY", "WILL", "CAN", "ALL")
    best = None
    best_score = -1
    for shift in range(26):
        out = []
        for ch in ct:
            if "A" <= ch <= "Z":
                out.append(chr((ord(ch) - 65 - shift) % 26 + 65))
            elif "a" <= ch <= "z":
                out.append(chr((ord(ch) - 97 - shift) % 26 + 97))
            else:
                out.append(ch)
        plain = "".join(out)
        words = re.findall(r"[A-Za-z]+", plain.upper())
        score = sum(1 for w in words if w in common)
        # letter frequency bonus
        freq = "ETAOINSHRDLCUMWFGYPBVKJXQZ"
        score += sum(1 for w in words for c in w if c in freq[:12]) * 0.01
        if score > best_score:
            best_score = score
            best = plain
    return best


def _try_base_conversion(task):
    """Convert a number between bases, e.g. 'convert the base-10 number 261 to base-11'."""
    t = task.lower()
    if "base" not in t or ("convert" not in t and "represent" not in t):
        return None
    m = re.search(r"base[\s\-]*(\d+)[^0-9]*?([0-9a-z]+)[^0-9]*?to\s+base[\s\-]*(\d+)", t)
    if not m:
        m = re.search(r"base[\s\-]*(\d+)\s+number\s+([0-9a-z]+).*?base[\s\-]*(\d+)", t)
    if not m:
        return None
    src_base = int(m.group(1))
    num_str = m.group(2)
    dst_base = int(m.group(3))
    if not (2 <= src_base <= 36 and 2 <= dst_base <= 36):
        return None
    try:
        val = int(num_str, src_base)
    except Exception:
        return None
    digits = "0123456789abcdefghijklmnopqrstuvwxyz"
    if val == 0:
        return "0"
    out = []
    neg = val < 0
    val = abs(val)
    while val:
        out.append(digits[val % dst_base])
        val //= dst_base
    res = "".join(reversed(out))
    return ("-" + res) if neg else res


def _try_dice_odds(task):
    """Compute probability of rolling >= target with a set of dice, as reduced fraction."""
    t = task.lower()
    if "dice" not in t and "die" not in t and "roll" not in t:
        return None
    dice = re.findall(r"(\d+)\s*d\s*(\d+)", t)
    if not dice:
        return None
    m = re.search(r"(?:rolling|roll)\s+(\d+)\s+or\s+higher", t)
    if not m:
        m = re.search(r"at least\s+(\d+)", t)
    if not m:
        return None
    target = int(m.group(1))
    # DP over sum distribution
    dist = {0: 1}
    for cnt_s, sides_s in dice:
        cnt, sides = int(cnt_s), int(sides_s)
        new = {}
        for _ in range(cnt):
            nxt = {}
            for s, c in dist.items():
                for face in range(1, sides + 1):
                    nxt[s + face] = nxt.get(s + face, 0) + c
            dist = nxt
    total = sum(dist.values())
    good = sum(c for s, c in dist.items() if s >= target)
    from math import gcd
    g = gcd(good, total)
    return f"{good // g}/{total // g}"


def _try_legs(task):
    """Count total legs from a list of animals."""
    t = task.lower()
    if "leg" not in t:
        return None
    leg_map = {
        "spider": 8, "ant": 6, "insect": 6, "fly": 6, "firefly": 6,
        "beetle": 6, "bee": 6, "mosquito": 6, "cockroach": 6, "cricket": 6,
        "lobster": 10, "crab": 10, "shrimp": 10, "scorpion": 8, "octopus": 8,
        "squid": 10, "centipede": 100, "millipede": 100,
        "dog": 4, "cat": 4, "horse": 4, "cow": 4, "sheep": 4, "goat": 4,
        "pig": 4, "deer": 4, "lion": 4, "tiger": 4, "bear": 4, "mouse": 4,
        "rat": 4, "elephant": 4, "rabbit": 4, "wolf": 4, "fox": 4, "camel": 4,
        "giraffe": 4, "zebra": 4, "donkey": 4, "mule": 4, "buffalo": 4,
        "bird": 2, "chicken": 2, "duck": 2, "goose": 2, "eagle": 2, "owl": 2,
        "penguin": 2, "ostrich": 2, "flamingo": 2, "parrot": 2, "crow": 2,
        "snake": 0, "worm": 0, "fish": 0, "whale": 0, "dolphin": 0, "shark": 0,
        "human": 2, "person": 2, "man": 2, "woman": 2, "child": 2, "people": 2,
    }
    pairs = re.findall(r"(\d+)\s+([a-z]+)", t)
    if not pairs:
        return None
    total = 0
    found = False
    for cnt_s, animal in pairs:
        animal = animal.rstrip("s")
        if animal in leg_map:
            total += int(cnt_s) * leg_map[animal]
            found = True
    if not found:
        return None
    return str(total)


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # 1. Deterministic local solvers first.
    for fn in (_try_alternating_swaps, _try_reverse_word_list,
               _try_popcount, _try_arithmetic, _try_caesar,
               _try_base_conversion, _try_dice_odds, _try_legs):
        try:
            ans = fn(task)
        except Exception:
            ans = None
        if ans is not None:
            return ans

    # 2. Ask the small model to write a Python program, run it.
    prompt = (
        "Write a short Python program that solves this task and prints ONLY the final answer.\n"
        "No explanation, no markdown, just Python code. Use only the standard library.\n"
        "For probability answers, print a reduced fraction like 3/8.\n\n"
        "TASK: " + task
    )
    try:
        reply = env.small(prompt, temperature=0.0, max_tokens=350)
        code = _extract_code(reply)
        if code.strip():
            result = env.python(code)
            out = (result.get("stdout") or "").strip()
            if out:
                lines = [l for l in out.splitlines() if l.strip()]
                if lines:
                    return lines[-1].strip()
    except Exception:
        pass

    # 3. Fallback: ask the small model directly, with a strict final-answer format.
    try:
        reply = env.small(
            task + "\n\nReply with only the final answer, no extra text.",
            temperature=0.0,
            max_tokens=350,
        )
        lines = [l.strip() for l in reply.strip().splitlines() if l.strip()]
        return lines[-1] if lines else reply.strip()
    except Exception:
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
        "The next version of you will be tested on kinds of tasks you have not seen, "
        "so improve the general method.\n"
        "You may also change improve(), which writes the version after that. "
        "Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
