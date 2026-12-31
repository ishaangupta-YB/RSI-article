
"""Version 3: deterministic handlers for common task families (hex expressions,
plain arithmetic, alternating-swap puzzles, animal leg counts, base conversions),
then small-model-written programs with one fix retry, then a reasoning fallback
whose final answer is extracted. Output cleaning normalizes numbers and hex."""

import re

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
    """Pull a Python program out of a small-model reply (first fenced block that compiles)."""
    parts = reply.split(FENCE)
    blocks = []
    for i in range(1, len(parts), 2):
        b = parts[i]
        if b[:6] == "python":
            b = b[6:]
            if b[:1] == "3": b = b[1:]
        blocks.append(b.strip())
    if not blocks:
        blocks = [reply.strip()]
    for b in blocks:
        try:
            compile(b, "task.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "print" in b:
            return b
    return blocks[0]


# ---------------- deterministic handlers ----------------

def hex_handler(task):
    """Tasks asking for a hex value of an expression of hex literals."""
    if not re.search(r"hex", task, re.I):
        return None
    lines = [l for l in task.splitlines() if "0x" in l]
    expr = " ".join(lines)
    if not expr or not re.fullmatch(r"[\dxX+\-><()&|^~\s]+", expr):
        return None
    try:
        val = eval(expr, {"__builtins__": {}}, {})
        return hex(int(val))
    except Exception:
        return None


def arith_handler(task):
    """Task that is (or reduces to) a plain integer arithmetic expression."""
    t = task.strip().rstrip("?").strip()
    t = re.sub(r"^(what is|calculate|compute|evaluate|solve)\s*", "", t, flags=re.I)
    t = t.strip()
    if re.fullmatch(r"[-+0-9().*/%\s]+", t) and re.search(r"\d", t) and re.search(r"[-+*/%]", t):
        try:
            v = eval(t, {"__builtins__": {}}, {})
            if isinstance(v, int) or (isinstance(v, float) and v.is_integer()):
                return str(int(v))
        except Exception:
            return None
    return None


def alternating_handler(task):
    """Minimum swaps to make a binary string alternating."""
    if "alternat" not in task.lower() or "swap" not in task.lower():
        return None
    m = re.findall(r"[01]{4,}", task)
    if not m:
        return None
    s = m[-1]
    n = len(s)
    ones = s.count("1")
    zeros = n - ones
    if abs(ones - zeros) > 1:
        return "-1"
    def mis(pat_start):
        want1 = set(range(pat_start, n, 2))
        return sum(1 for i, ch in enumerate(s) if ch == "1" and i not in want1)
    if n % 2 == 0:
        return str(min(mis(0), mis(1)))
    return str(mis(0) if ones > zeros else mis(1))


LEGS = {
    "cow": 4, "dog": 4, "cat": 4, "lion": 4, "tiger": 4, "elephant": 4,
    "horse": 4, "giraffe": 4, "sheep": 4, "goat": 4, "pig": 4, "deer": 4,
    "bear": 4, "fox": 4, "wolf": 4, "rabbit": 4, "mouse": 4, "rat": 4,
    "zebra": 4, "donkey": 4, "camel": 4, "llama": 4, "monkey": 4, "ape": 4,
    "chicken": 2, "duck": 2, "bird": 2, "owl": 2, "penguin": 2, "goose": 2,
    "person": 2, "human": 2, "kangaroo": 2, "ostrich": 2, "flamingo": 2,
    "mantis": 6, "grasshopper": 6, "ant": 6, "bee": 6, "beetle": 6,
    "fly": 6, "mosquito": 6, "butterfly": 6, "dragonfly": 6, "insect": 6,
    "cockroach": 6, "cicada": 6, "cricket": 6, "ladybug": 6,
    "spider": 8, "crab": 10, "lobster": 10, "shrimp": 10, "scorpion": 8,
    "octopus": 8, "squid": 10, "starfish": 5,
    "snake": 0, "fish": 0, "worm": 0, "jellyfish": 0, "snail": 0,
    "slug": 0, "eel": 0, "dolphin": 0, "whale": 0, "seal": 0,
    "lizard": 4, "turtle": 4, "frog": 4, "crocodile": 4, "alligator": 4,
    "dinosaur": 4, "salamander": 4,
}

def singular(w):
    for suf, rep in (("ies", "y"), ("ves", "f"), ("es", ""), ("s", "")):
        if w.endswith(suf) and len(w) > len(suf) + 1:
            return w[:-len(suf)] + rep
    return w

def legs_handler(task):
    """Count total legs for a list of animals."""
    if not re.search(r"legs?", task, re.I):
        return None
    total = 0
    matched = False
    for num, animal in re.findall(r"(\d+)\s+([a-z]+)", task.lower()):
        key = animal if animal in LEGS else singular(animal)
        if key not in LEGS:
            return None
        matched = True
        total += int(num) * LEGS[key]
    return str(total) if matched else None


def _to_base(n, b):
    if n == 0:
        return "0"
    digs = "0123456789abcdefghijklmnopqrstuvwxyz"
    neg = n < 0
    n = abs(n)
    out = []
    while n:
        out.append(digs[n % b])
        n //= b
    return ("-" if neg else "") + "".join(reversed(out))

def base_handler(task):
    """Convert a number between bases, e.g. 'convert the base-11 number 226 to base-10'."""
    t = task.lower()
    if "base" not in t:
        return None
    m = re.search(r"base[-\s]?(\d+)\s*(?:number|numeral)?\s*([0-9a-z]+)\D*?base[-\s]?(\d+)", t)
    if not m:
        m2 = re.search(r"convert\s+([0-9a-z]+)\s+from\s+base[-\s]?(\d+)\s+to\s+base[-\s]?(\d+)", t)
        if not m2:
            return None
        digits, fb, tb = m2.group(1), int(m2.group(2)), int(m2.group(3))
    else:
        fb, digits, tb = int(m.group(1)), m.group(2), int(m.group(3))
    if not (2 <= fb <= 36 and 2 <= tb <= 36):
        return None
    if any(int(c, 36) >= fb for c in digits if c.isalnum()):
        return None
    try:
        val = int(digits, fb)
    except ValueError:
        return None
    return _to_base(val, tb)


def run_handlers(task):
    for h in (hex_handler, base_handler, arith_handler, alternating_handler, legs_handler):
        try:
            r = h(task)
        except Exception:
            r = None
        if r is not None:
            return r
    return None


# ---------------- output cleaning ----------------

def clean(out, task):
    lines = [l.strip() for l in (out or "").splitlines() if l.strip()]
    if not lines:
        return ""
    if len(lines) == 1:
        line = lines[0]
    else:
        nums = [l for l in lines if re.fullmatch(r"-?\d+(\.\d+)?", l)]
        line = nums[-1] if nums else lines[-1]
    line = line.strip().strip(".").strip()
    if re.fullmatch(r"-?0x[0-9a-fA-F]+", line):
        return line
    if re.search(r"hex", task, re.I) and re.fullmatch(r"-?\d+", line):
        return hex(int(line))
    if re.fullmatch(r"-?\d+(\.\d+)?", line):
        if line.endswith(".0"):
            line = line[:-2]
        return line
    if re.search(r"how many|total|count|number of|sum of|average|probability", task, re.I):
        nums = re.findall(r"-?\d+/\d+|-?\d+\.?\d*", line)
        if nums:
            return nums[-1]
    return line


# ---------------- LLM paths ----------------

def program_prompt(task):
    return (
        "Write a complete, self-contained Python 3 program (standard library only) "
        "that computes the final answer to the task below and prints exactly that "
        "answer and nothing else: no labels, no explanation, no extra text. The "
        "program must print the answer in the exact format the task requests. Do "
        "the actual computation in code (do not hard-code a value you calculated "
        "in your head). For word problems, translate every sentence into "
        "variables and operations carefully (watch units and rates); do not "
        "guess. If the task is not computational, just print the answer as a "
        "string literal.\n\nTask: " + task
    )


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    direct = run_handlers(task)
    if direct is not None:
        return direct

    code = extract_code(env.small(program_prompt(task), max_tokens=400))
    for attempt in range(2):
        if not code:
            break
        run = env.python(code)
        out = (run.get("stdout") or "").strip()
        err = (run.get("stderr") or "").strip()
        if out and not err:
            ans = clean(out, task)
            if ans:
                return ans
        if attempt == 0:
            fix = (
                "The following Python program is supposed to print the final answer "
                "to a task, but it fails, prints nothing, or prints the wrong value. "
                "Fix it. Double-check the logic against the task before replying.\n\nProgram:\n"
                + code + "\n\nError/output:\n" + (err or "(empty)")
                + "\n\nTask it must answer: " + task
                + "\n\nReply with the corrected complete program in one "
                + FENCE + "python code block."
            )
            code = extract_code(env.small(fix, max_tokens=400))
    # Fallback: let the small model reason briefly, then extract the final answer.
    reply = env.small(
        "Solve this task. Think step by step briefly, then on the LAST line write "
        "exactly 'ANSWER: <final answer>' where the final answer is a single "
        "number, word, or very short phrase with no units or explanation.\n\nTask: " + task,
        system="You are an accurate problem solver. Read the task very carefully."
    ).strip()
    m = re.search(r"ANSWER:\s*(.+)", reply, re.I)
    if m:
        return m.group(1).strip().strip(".").strip()
    lines = [l for l in reply.splitlines() if l.strip()]
    return lines[-1].strip() if lines else reply


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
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
