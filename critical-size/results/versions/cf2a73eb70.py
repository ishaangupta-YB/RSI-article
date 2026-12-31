
"""Version 3: robust deterministic solvers for many task families, program-writing fallback, direct fallback."""

import re
from math import gcd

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
    """'Spell this word backward (example: sun -> nus): stag'"""
    # Prefer the text after the last colon, since examples contain colons too
    m = re.search(r"spell (?:this|the) word\s+backward[^:]*:\s*([A-Za-z]+)\s*\.?\s*$", task.strip(), re.I)
    if not m:
        m = re.search(r"backward[^:]*:\s*([A-Za-z]+)\s*\.?\s*$", task.strip(), re.I)
    if m:
        return m.group(1)[::-1]
    return None


def try_count_bits(task):
    """'How many 1 bits are there in the binary representation of the number 546511609?'"""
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
    """'I have these dice: 1d20, 1d17, 1d6, 1d6. What are the odds of rolling 29 or higher?'"""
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
    g = gcd(good, total)
    return f"{good // g}/{total // g}"


def try_caesar(task):
    """'Decrypt this Caesar cipher text: ZK ZJ KYV ...'"""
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
    best_score = -10**9
    for shift in range(26):
        out = []
        for c in text:
            if c.isalpha():
                base = ord("A") if c.isupper() else ord("a")
                out.append(chr((ord(c) - base - shift) % 26 + base))
            else:
                out.append(c)
        cand = "".join(out)
        score = -sum(common.index(ch.upper()) if ch.upper() in common else 26 for ch in cand if ch.isalpha())
        low = " " + cand.lower() + " "
        for w in (" the ", " and ", " of ", " to ", " is ", " it ", " for ", " in ", " that "):
            score += 5 * low.count(w)
        if score > best_score:
            best_score = score
            best = cand
    return best


def try_base_conversion(task):
    """'convert the base-7 number 1460 to base-8'  or 'convert 1460 from base 7 to base 8'"""
    m = re.search(r"convert\s+(?:the\s+)?base[- ](\d+)\s+number\s+([0-9a-zA-Z]+)\s+to\s+base[- ](\d+)", task, re.I)
    if not m:
        m = re.search(r"convert\s+([0-9a-zA-Z]+)\s+from\s+base[- ](\d+)\s+to\s+base[- ](\d+)", task, re.I)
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
    neg = n < 0
    n = abs(n)
    out = []
    while n:
        out.append(digits[n % tb])
        n //= tb
    s = "".join(reversed(out))
    return ("-" + s) if neg else s


def try_letter_count(task):
    """'How many times does the letter X appear in ...'"""
    m = re.search(r"letter\s+['\"]?(\w)['\"]?\s+appear(?:s)?\s+in\s+(.+)", task, re.I)
    if m:
        letter, text = m.group(1), m.group(2).strip().strip('"\'')
        return str(text.count(letter))
    return None


LEG_COUNTS = {
    "sheep": 4, "sheeps": 4, "cow": 4, "cows": 4, "horse": 4, "horses": 4,
    "deer": 4, "deers": 4, "tiger": 4, "tigers": 4, "lion": 4, "lions": 4,
    "dog": 4, "dogs": 4, "cat": 4, "cats": 4, "elephant": 4, "elephants": 4,
    "chicken": 2, "chickens": 2, "bird": 2, "birds": 2, "duck": 2, "ducks": 2,
    "goose": 2, "geese": 2, "turkey": 2, "turkeys": 2, "penguin": 2, "penguins": 2,
    "spider": 8, "spiders": 8, "octopus": 8, "octopuses": 8, "octopi": 8,
    "insect": 6, "insects": 6, "ant": 6, "ants": 6, "fly": 6, "flies": 6,
    "bee": 6, "bees": 6, "butterfly": 6, "butterflys": 6, "butterflies": 6,
    "beetle": 6, "beetles": 6, "snake": 0, "snakes": 0, "worm": 0, "worms": 0,
    "slug": 0, "slugs": 0, "sea slug": 0, "sea slugs": 0, "snail": 0, "snails": 0,
    "human": 2, "humans": 2, "person": 2, "people": 2, "man": 2, "men": 2,
    "woman": 2, "women": 2, "crab": 10, "crabs": 10, "scorpion": 8, "scorpions": 8,
    "frog": 4, "frogs": 4, "toad": 4, "toads": 4, "turtle": 4, "turtles": 4,
    "crocodile": 4, "crocodiles": 4, "alligator": 4, "alligators": 4,
    "mouse": 4, "mice": 4, "rat": 4, "rats": 4, "rabbit": 4, "rabbits": 4,
    "bear": 4, "bears": 4, "wolf": 4, "wolves": 4, "fox": 4, "foxes": 4,
    "monkey": 2, "monkeys": 2, "ape": 2, "apes": 2, "gorilla": 2, "gorillas": 2,
    "kangaroo": 2, "kangaroos": 2, "ostrich": 2, "ostriches": 2,
    "millipede": 1000, "millipedes": 1000, "centipede": 100, "centipedes": 100,
}


def try_leg_count(task):
    """'how many legs are there in total if you have 10 sheeps, 12 sea slugs, ...'"""
    if "legs" not in task.lower():
        return None
    # find all "<number> <animal phrase>"
    items = re.findall(r"(\d+)\s+([a-zA-Z][a-zA-Z ]*?)(?=,|\.|\?|$|\band\b)", task)
    if not items:
        return None
    total = 0
    matched = False
    for count_s, name in items:
        name = name.strip().lower()
        # try longest match on LEG_COUNTS
        legs = None
        for k in sorted(LEG_COUNTS, key=len, reverse=True):
            if name == k or name.endswith(" " + k) or name.startswith(k + " "):
                legs = LEG_COUNTS[k]
                break
        if legs is None:
            # singular/plural fallback
            for cand in (name, name.rstrip("s"), name + "s"):
                if cand in LEG_COUNTS:
                    legs = LEG_COUNTS[cand]
                    break
        if legs is not None:
            total += int(count_s) * legs
            matched = True
    if matched:
        return str(total)
    return None


def try_arithmetic(task):
    """Simple 'what is A op B' expressions."""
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


def try_hex_arithmetic(task):
    """'((0xdebb >> 0x1) - 0xd422)' with arbitrary bit depth, signed result as -0x..."""
    # find a parenthesized or bare expression containing 0x
    exprs = re.findall(r"\(\([^()]*(?:\([^()]*\)[^()]*)*\)[^()]*\)", task)
    cand = None
    for e in exprs:
        if "0x" in e.lower():
            cand = e
            break
    if cand is None:
        m = re.search(r"([0-9a-fA-FxX+\-*/()<>&|^~ \t]+)", task)
        if m and "0x" in m.group(1).lower():
            cand = m.group(1).strip()
    if not cand:
        return None
    expr = cand.strip()
    if not re.fullmatch(r"[0-9a-fA-FxX+\-*/()<>&|^~ \t]+", expr):
        return None
    try:
        val = eval(expr, {"__builtins__": {}}, {})
    except Exception:
        return None
    if isinstance(val, bool):
        return None
    if isinstance(val, float):
        if not val.is_integer():
            return None
        val = int(val)
    if val < 0:
        return "-0x" + format(-val, "x")
    return "0x" + format(val, "x")


def try_roman(task):
    """Convert to/from Roman numerals."""
    m = re.search(r"convert\s+(\d+)\s+to\s+roman", task, re.I)
    if m:
        n = int(m.group(1))
        vals = [(1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"),
                (90, "XC"), (50, "L"), (40, "XL"), (10, "X"), (9, "IX"),
                (5, "V"), (4, "IV"), (1, "I")]
        out = []
        for v, s in vals:
            while n >= v:
                out.append(s)
                n -= v
        return "".join(out)
    m = re.search(r"convert\s+([IVXLCDM]+)\s+to\s+(?:a\s+)?(?:number|integer|decimal)", task, re.I)
    if m:
        s = m.group(1).upper()
        vals = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}
        total = 0
        prev = 0
        for ch in reversed(s):
            v = vals[ch]
            if v < prev:
                total -= v
            else:
                total += v
                prev = v
        return str(total)
    return None


def try_factorial(task):
    m = re.search(r"(\d+)\s*!", task)
    if m and "factorial" in task.lower():
        n = int(m.group(1))
        r = 1
        for i in range(2, n + 1):
            r *= i
        return str(r)
    m = re.search(r"factorial\s+of\s+(\d+)", task, re.I)
    if m:
        n = int(m.group(1))
        r = 1
        for i in range(2, n + 1):
            r *= i
        return str(r)
    return None


def try_gcd_lcm(task):
    m = re.search(r"(?:gcd|greatest common divisor)\s+of\s+(\d+)\s+and\s+(\d+)", task, re.I)
    if m:
        return str(gcd(int(m.group(1)), int(m.group(2))))
    m = re.search(r"(?:lcm|least common multiple)\s+of\s+(\d+)\s+and\s+(\d+)", task, re.I)
    if m:
        a, b = int(m.group(1)), int(m.group(2))
        return str(a * b // gcd(a, b))
    return None


def try_prime(task):
    m = re.search(r"is\s+(\d+)\s+(?:a\s+)?prime", task, re.I)
    if m:
        n = int(m.group(1))
        if n < 2:
            return "no"
        if n % 2 == 0:
            return "yes" if n == 2 else "no"
        i = 3
        while i * i <= n:
            if n % i == 0:
                return "no"
            i += 2
        return "yes"
    return None


def try_reverse_string(task):
    m = re.search(r"reverse\s+(?:the\s+)?(?:string|word|text)\s+['\"]?([^'\"]+)['\"]?", task, re.I)
    if m:
        return m.group(1).strip()[::-1]
    return None


def try_count_vowels(task):
    m = re.search(r"how many vowels.*?in\s+['\"]?(.+?)['\"]?\s*$", task, re.I)
    if m:
        text = m.group(1)
        return str(sum(1 for c in text.lower() if c in "aeiou"))
    return None


def try_binary_ops(task):
    """Handle 'X AND Y', 'X OR Y', 'X XOR Y' in decimal or hex."""
    m = re.search(r"(\d+|0x[0-9a-fA-F]+)\s+(AND|OR|XOR|and|or|xor)\s+(\d+|0x[0-9a-fA-F]+)", task)
    if m:
        a = int(m.group(1), 0)
        op = m.group(2).upper()
        b = int(m.group(3), 0)
        if op == "AND":
            r = a & b
        elif op == "OR":
            r = a | b
        else:
            r = a ^ b
        if "hex" in task.lower():
            return "0x" + format(r, "x")
        return str(r)
    return None


DETERMINISTIC = [
    try_backward_spell,
    try_count_bits,
    try_dice_odds,
    try_caesar,
    try_base_conversion,
    try_letter_count,
    try_leg_count,
    try_hex_arithmetic,
    try_binary_ops,
    try_roman,
    try_factorial,
    try_gcd_lcm,
    try_prime,
    try_count_vowels,
    try_reverse_string,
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
- For hexadecimal/bit arithmetic: compute with Python ints and format with hex(). If negative, print "-0x..." form.
- For "how many legs" questions: sum count * legs_per_animal using a dictionary of common animals.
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
    try:
        d = deterministic_solve(task)
        if d:
            return d
    except Exception:
        pass

    try:
        reply = env.small(PROG_PROMPT.format(task=task), temperature=0.0, max_tokens=400)
        code = extract_code(reply)
        out = run_program(code, task, env)
        if out and out.strip() != task.strip():
            return out
    except Exception:
        pass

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
        "but good at writing short Python programs. Add deterministic regex-based solvers for common task families "
        "(backward spelling, popcount, dice probability, Caesar cipher, base conversion, letter counting, animal leg counting, "
        "hex/bit arithmetic, roman numerals, factorial, gcd/lcm, primality, vowel counting, string reversal, simple arithmetic) "
        "and run them BEFORE asking the small model. Make regexes tolerant of wording variations (e.g. 'base-7 number 1460 to base-8' "
        "and 'convert 1460 from base 7 to base 8'). For backward spelling, take the word after the LAST colon so examples don't confuse it. "
        "For hex arithmetic, evaluate the expression with Python and format negative results as -0x... . "
        "Then have solve() ask the small model to write a program, run it with env.python, and return stdout. "
        "Only fall back to direct answers if the program fails.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
