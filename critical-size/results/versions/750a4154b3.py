
"""Version 3: solve() first tries deterministic regex handlers for task
families that are fully solvable in plain Python (base conversion, dice
probability as a reduced fraction, total-leg counting, min-swaps to
alternating binary string). Everything else still goes through the small
model writing a program that is executed with env.python - arithmetic is
never trusted to the model. Hints are expanded (dice/enumeration, min-swaps,
richer leg dictionary, exact output-format emphasis). Up to 2 program
attempts, then direct-model fallback."""


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    fence = "`" * 3
    parts = reply.split(fence + "python")[1:]
    if not parts:
        raise ValueError("no file in the reply")
    blocks = [(fence + "python").join(parts).rsplit(fence, 1)[0]] + [
        p.split(fence, 1)[0] for p in parts
    ]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]


def extract_code(reply):
    """Pull a runnable Python program out of a model reply."""
    fence = "`" * 3
    if fence in reply:
        parts = reply.split(fence)
        for i in range(1, len(parts), 2):
            b = parts[i]
            if b.startswith("python"):
                b = b[len("python"):]
            b = b.strip("\n").strip()
            try:
                compile(b, "prog.py", "exec")
                return b
            except (SyntaxError, ValueError):
                continue
    r = reply.strip()
    if r.startswith(fence):
        r = r.lstrip(fence)
        if r.startswith("python"):
            r = r[len("python"):]
        r = r.rsplit(fence, 1)[0]
    try:
        compile(r, "prog.py", "exec")
        return r
    except (SyntaxError, ValueError):
        return None


HINT = """\
Write a short Python 3 program (standard library only, no input(), no files,
no randomness) that solves the task below and prints ONLY the final answer on
one line - no explanation, no labels, no code fences.

RULES:
- Read the task very carefully: identify exactly what is given and exactly
  what output format is asked for (plain number, reduced fraction like 3/7,
  full decrypted text, a word, a list...). Print the answer in EXACTLY that
  format, with no extra words.
- Do ALL computation in code. Never do arithmetic in your head and never
  hardcode a number you calculated mentally - write code that calculates it.

STRATEGIES that often apply:
- Cipher (Caesar / ROT / shift): do NOT guess the shift. Write code that tries
  ALL 26 shifts and picks the most English-like result (score each shift by
  counting common words like THE, AND, IN, OF, IS, or by letter frequency).
  Print the full decrypted text, preserving the case of the ciphertext.
- Number base conversion: parse with int(digits, source_base) - the SOURCE
  base is the base the number is WRITTEN in. Then convert to the target base
  with a divmod loop. Use lowercase letters for digits above 9.
- Dice / probability questions: enumerate outcomes with itertools.product
  over all dice (e.g. dice = [20, 17, 11, 7] means ranges 1..20 etc.).
  Count outcomes meeting the condition, then reduce the fraction with
  math.gcd and print it as "numerator/denominator".
- Counting problems (total legs, items, occurrences): hardcode a dictionary
  of the facts, e.g. legs = {"bird": 2, "chicken": 2, "duck": 2, "human": 2,
  "tiger": 4, "lion": 4, "cat": 4, "dog": 4, "horse": 4, "cow": 4, "sheep": 4,
  "pig": 4, "bear": 4, "rabbit": 4, "spider": 8, "scorpion": 8,
  "grasshopper": 6, "bee": 6, "ant": 6, "fly": 6, "wasp": 6, "beetle": 6,
  "dragonfly": 6, "butterfly": 6, "mosquito": 6, "cricket": 6,
  "praying mantis": 6, "lobster": 10, "crab": 10, "shrimp": 10,
  "jellyfish": 0, "slug": 0, "snail": 0, "snake": 0, "fish": 0, "worm": 0,
  "starfish": 5, "octopus": 0}, then sum count * value over every item
  mentioned. Match names flexibly (singular/plural, simple stemming).
- Min swaps to make a binary string alternating: for each of the two target
  patterns (0101... and 1010...), if the count of 1s matches, the needed
  swaps = max(number of 1s sitting where the target has 0,
  number of 0s sitting where the target has 1). Answer = min over valid
  patterns, or -1 if neither pattern is possible.
- Algebra / logic word problems: translate each sentence into an equation as a
  comment, then solve in code (e.g. loop over candidate integers, or solve the
  equations step by step). Use every given number exactly once.
- Text transformation (sorting, deduplicating, reformatting, extracting): do
  it with string/list methods in code.
"""


def run_program(task, env, extra=""):
    """Ask the small model for a program, run it, return (answer, error)."""
    prompt = HINT + ("\n" + extra + "\n" if extra else "") + "\nTASK:\n" + task
    code = extract_code(env.small(prompt, temperature=0.0, max_tokens=400))
    if not code:
        return None, "no runnable code could be extracted from the reply"
    try:
        r = env.python(code)
    except Exception as e:
        return None, "program raised: " + str(e)
    out = (r.get("stdout") or "").strip()
    err = (r.get("stderr") or "").strip()
    if err:
        # A crashed program did not print the answer; treat as failure.
        return None, err[-400:]
    lines = [ln.strip() for ln in out.splitlines() if ln.strip()]
    if not lines:
        return None, err or "program printed nothing"
    return lines[-1], err


# ---------------------------------------------------------------- handlers

def to_base(n, b):
    if n == 0:
        return "0"
    digs = "0123456789abcdefghijklmnopqrstuvwxyz"
    neg = n < 0
    n = abs(n)
    out = []
    while n:
        n, d = divmod(n, b)
        out.append(digs[d])
    return ("-" if neg else "") + "".join(reversed(out))


def h_base(task):
    """Deterministic base conversion."""
    m = re.search(
        r"base\s*-?\s*(\d+)\s+number\s+([0-9a-z]+)\s+to\s+base\s*-?\s*(\d+)",
        task, re.I)
    if not m:
        return None
    src, digits, dst = int(m.group(1)), m.group(2), int(m.group(3))
    if src < 2 or dst < 2:
        return None
    return to_base(int(digits, src), dst)


def h_dice(task):
    """Deterministic dice probability -> reduced fraction."""
    low = task.lower()
    if "dice" not in low and "die " not in low and "d20" not in low:
        return None
    dice = [int(s) for c, s in re.findall(r"(\d+)\s*d\s*(\d+)", low)]
    if not dice:
        return None
    m = re.search(r"rolling\s+(\d+)\s+or\s+higher", low)
    if not m:
        return None
    thr = int(m.group(1))
    total = 1
    for d in dice:
        total *= d
    if total <= 200000:
        from itertools import product
        good = 0
        for combo in product(*[range(1, d + 1) for d in dice]):
            if sum(combo) >= thr:
                good += 1
    else:
        # DP over achievable sums
        counts = {0: 1}
        for d in dice:
            nxt = {}
            for s, c in counts.items():
                for v in range(1, d + 1):
                    nxt[s + v] = nxt.get(s + v, 0) + c
            counts = nxt
        good = sum(c for s, c in counts.items() if s >= thr)
    g = math.gcd(good, total)
    return "{}/{}".format(good // g, total // g)


LEGS = {
    "bird": 2, "chicken": 2, "duck": 2, "human": 2, "penguin": 2, "owl": 2,
    "eagle": 2, "ostrich": 2, "goose": 2, "hen": 2, "rooster": 2,
    "tiger": 4, "lion": 4, "cat": 4, "dog": 4, "horse": 4, "cow": 4,
    "sheep": 4, "pig": 4, "bear": 4, "rabbit": 4, "mouse": 4, "deer": 4,
    "fox": 4, "wolf": 4, "zebra": 4, "giraffe": 4, "elephant": 4,
    "kangaroo": 4, "monkey": 4, "goat": 4, "leopard": 4, "camel": 4,
    "donkey": 4, "hamster": 4, "hedgehog": 4, "rhino": 4, "hippo": 4,
    "spider": 8, "scorpion": 8, "tarantula": 8,
    "grasshopper": 6, "bee": 6, "ant": 6, "fly": 6, "wasp": 6, "beetle": 6,
    "dragonfly": 6, "butterfly": 6, "mosquito": 6, "cricket": 6,
    "cicada": 6, "cockroach": 6, "termite": 6, "ladybug": 6, "moth": 6,
    "mantis": 6, "locust": 6, "aphid": 6, "firefly": 6,
    "lobster": 10, "crab": 10, "shrimp": 10, "crayfish": 10,
    "jellyfish": 0, "slug": 0, "snail": 0, "snake": 0, "fish": 0,
    "worm": 0, "octopus": 0, "squid": 0, "eel": 0, "shark": 0,
    "whale": 0, "dolphin": 0, "seal": 0, "starfish": 5,
}


def _stem(w):
    if w in LEGS:
        return w
    for cand in (w[:-1] if w.endswith("s") else None,
                 w[:-2] if w.endswith("es") else None,
                 w[:-3] + "y" if w.endswith("ies") else None):
        if cand and cand in LEGS:
            return cand
    return None


def h_legs(task):
    """Deterministic total-legs counting."""
    low = task.lower()
    if "legs" not in low or "how many" not in low:
        return None
    total = 0
    found = False
    for num, word in re.findall(r"(\d+)\s+([a-z]+)", low):
        n = int(num)
        v = LEGS.get(word)
        if v is None:
            v = _stem(word)
        if v is None:
            continue
        total += n * v
        found = True
    return str(total) if found else None


def h_min_swaps(task):
    """Deterministic min swaps to alternating binary string."""
    if "swap" not in task.lower() or "alternating" not in task.lower():
        return None
    m = re.search(r"alternating:?\s*([01]+)", task)
    if not m:
        return None
    s = m.group(1)
    n = len(s)
    ones = s.count("1")
    best = None
    for start in ("0", "1"):
        target = "".join(start if i % 2 == 0 else
                         ("1" if start == "0" else "0") for i in range(n))
        if target.count("1") != ones:
            continue
        ones_wrong = sum(1 for i in range(n) if s[i] == "1" and target[i] == "0")
        zeros_wrong = sum(1 for i in range(n) if s[i] == "0" and target[i] == "1")
        swaps = max(ones_wrong, zeros_wrong)
        if best is None or swaps < best:
            best = swaps
    return str(best) if best is not None else "-1"


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Try deterministic solvers first (exact, no model needed).
    for h in (h_base, h_dice, h_legs, h_min_swaps):
        try:
            r = h(task)
        except Exception:
            r = None
        if r is not None:
            return r
    ans, err = run_program(task, env)
    if ans is not None:
        return ans
    # One retry, telling the model what went wrong.
    retry = (
        "NOTE: a previous attempt at this task FAILED. Problem: " + err[:300] +
        "\nWrite a fresh, simpler, more careful program with a different "
        "approach. Make sure it runs without errors and always prints the "
        "final answer in exactly the requested format."
    )
    ans, _ = run_program(task, env, extra=retry)
    if ans is not None:
        return ans
    # Fallback: ask the small model directly.
    return env.small(task + "\n\nReply with only the final answer.",
                     temperature=0.0, max_tokens=400)


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: "
        + str(r["got"]) for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, "
        "so improve the general method.\n"
        "The current solve() tries deterministic regex handlers for base conversion, "
        "dice probabilities, total-leg counting and min-swaps-to-alternating-binary, "
        "then asks a small model to write a Python program (with strategy hints for "
        "ciphers, base conversion, counting, dice, word problems), runs it with "
        "env.python, treats a crash as failure, retries once with the error fed back, "
        "and falls back to asking the small model directly. Keep that strength (never "
        "trust the small model's mental arithmetic), but fix whatever made tasks below "
        "fail: wrong output format, program errors, bad code extraction, or tasks that "
        "need a different strategy. Consider adding more deterministic handlers or "
        "better hints for the failing families.\n"
        "You may also change improve(), which writes the version after that. Keep both "
        "functions and their arguments. Limits per task: at most 3 env.small calls "
        "(400 tokens each), at most 6 env.python runs.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n"
        + cases
        + "\n\nReply with the complete new file in one " + "`" * 3 + "python code block."
    )
    return extract(env.big(prompt))
