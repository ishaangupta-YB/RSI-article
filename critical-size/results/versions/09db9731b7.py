
"""Version 1: deterministic solvers first, then ask the small model to write a program."""

FENCE = "`" * 3

import re
import ast
import operator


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


# ---------- deterministic helpers ----------

_SAFE_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.FloorDiv: operator.floordiv,
    ast.Div: operator.truediv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
    ast.LShift: operator.lshift,
    ast.RShift: operator.rshift,
    ast.BitAnd: operator.and_,
    ast.BitOr: operator.or_,
    ast.BitXor: operator.xor,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
    ast.Invert: operator.invert,
}


def _safe_eval(expr):
    """Evaluate a pure arithmetic expression safely."""
    expr = expr.strip()
    # strip trailing punctuation / units
    expr = expr.rstrip(".,;:!?")
    node = ast.parse(expr, mode="eval").body

    def ev(n):
        if isinstance(n, ast.Constant):
            if isinstance(n.value, (int, float)):
                return n.value
            raise ValueError("bad const")
        if isinstance(n, ast.BinOp):
            return _SAFE_OPS[type(n.op)](ev(n.left), ev(n.right))
        if isinstance(n, ast.UnaryOp):
            return _SAFE_OPS[type(n.op)](ev(n.operand))
        if isinstance(n, ast.Expression):
            return ev(n.body)
        raise ValueError("bad node")

    return ev(node)


def _try_arithmetic(task):
    """Handle plain arithmetic / bitwise expressions."""
    t = task.strip()
    # Look for a line that is mostly an expression
    candidates = []
    # whole task
    candidates.append(t)
    # after a colon or "is" or "equals"
    for m in re.finditer(r"[:=]\s*([0-9a-fA-FxX\s\+\-\*/%<>&|^~\(\)\.]+)$", t):
        candidates.append(m.group(1))
    # lines
    for line in t.splitlines():
        line = line.strip()
        if line and re.fullmatch(r"[0-9a-fA-FxX\s\+\-\*/%<>&|^~\(\)\.]+", line):
            candidates.append(line)
    for c in candidates:
        c = c.strip().rstrip(".,;:!?")
        if not c:
            continue
        if not re.search(r"[0-9]", c):
            continue
        if not re.search(r"[\+\-\*/%<>&|^~]", c) and not re.fullmatch(r"0x[0-9a-fA-F]+|\d+", c):
            continue
        try:
            val = _safe_eval(c)
        except Exception:
            continue
        # format
        if isinstance(val, bool):
            return str(int(val))
        if isinstance(val, float) and val.is_integer():
            val = int(val)
        if isinstance(val, int):
            # if the expression used hex, answer in hex
            if re.search(r"0x[0-9a-fA-F]+", c):
                if val < 0:
                    return "-0x" + format(-val, "x")
                return "0x" + format(val, "x")
            return str(val)
        return str(val)
    return None


def _try_backward_spelling(task):
    """Handle 'spell this word backward' tasks."""
    t = task.strip()
    m = re.search(r"spell\s+(?:this\s+)?word\s+backward[^:]*:\s*([A-Za-z][A-Za-z'\-]*)", t, re.I)
    if m:
        return m.group(1)[::-1]
    m = re.search(r"backward[^:]*:\s*([A-Za-z][A-Za-z'\-]*)", t, re.I)
    if m and "word" in t.lower():
        return m.group(1)[::-1]
    return None


def _try_dice(task):
    """Handle dice probability tasks like '1d20, 1d14, 1d8, 1d6 ... 32 or higher'."""
    t = task
    dice = re.findall(r"(\d+)\s*d\s*(\d+)", t)
    if not dice:
        return None
    m = re.search(r"(?:rolling|roll|sum|total)[^\d]*(\d+)\s*(?:or\s+(?:higher|more|greater)|and\s+(?:higher|above))", t, re.I)
    if not m:
        m = re.search(r"(\d+)\s*(?:or\s+(?:higher|more|greater)|and\s+(?:higher|above))", t, re.I)
    if not m:
        return None
    target = int(m.group(1))
    # count combinations
    from itertools import product
    ranges = []
    total_dice = 0
    for n, s in dice:
        n, s = int(n), int(s)
        total_dice += n
        ranges.extend([range(1, s + 1)] * n)
    if total_dice > 8:
        # too many for brute force; use DP
        dp = {0: 1}
        for r in ranges:
            ndp = {}
            for k, v in dp.items():
                for face in r:
                    ndp[k + face] = ndp.get(k + face, 0) + v
            dp = ndp
        total = sum(dp.values())
        good = sum(v for k, v in dp.items() if k >= target)
    else:
        total = 0
        good = 0
        for combo in product(*ranges):
            total += 1
            if sum(combo) >= target:
                good += 1
    if total == 0:
        return None
    from math import gcd
    g = gcd(good, total)
    return f"{good // g}/{total // g}"


def _try_popcount(task):
    """Handle popcount / number of 1 bits tasks."""
    t = task.lower()
    if "popcount" in t or "number of 1" in t or "number of one" in t or "count the 1" in t:
        m = re.search(r"(?:of|for|in)\s+(0x[0-9a-fA-F]+|\d+)", task)
        if m:
            s = m.group(1)
            try:
                n = int(s, 0)
                return str(bin(n).count("1"))
            except Exception:
                pass
    return None


def _try_base_conversion(task):
    """Handle base conversion tasks."""
    t = task.lower()
    m = re.search(r"convert\s+(0x[0-9a-fA-F]+|\d+)\s+(?:from\s+)?(?:base\s*(\d+)|binary|decimal|hex(?:adecimal)?|octal)\s+to\s+(?:base\s*(\d+)|binary|decimal|hex(?:adecimal)?|octal)", task, re.I)
    if not m:
        return None
    val_s = m.group(1)
    try:
        if val_s.lower().startswith("0x"):
            n = int(val_s, 16)
        elif val_s.lower().startswith("0b"):
            n = int(val_s, 2)
        elif val_s.lower().startswith("0o"):
            n = int(val_s, 8)
        else:
            n = int(val_s, 10)
    except Exception:
        return None
    to = (m.group(4) or "").lower()
    if "bin" in to or to == "2":
        return bin(n)[2:]
    if "hex" in to or to == "16":
        return hex(n)[2:]
    if "oct" in to or to == "8":
        return oct(n)[2:]
    return str(n)


def _try_letter_count(task):
    """Handle 'how many letters' / 'how many times does X appear' tasks."""
    t = task.lower()
    m = re.search(r"how many times (?:does|do) (?:the )?(?:letter )?['\"]?([a-zA-Z])['\"]? (?:appear|occur)", task, re.I)
    if m:
        letter = m.group(1).lower()
        # find the quoted word or the last word
        qm = re.findall(r"['\"]([^'\"]+)['\"]", task)
        target = qm[-1] if qm else None
        if target is None:
            wm = re.search(r"in\s+(?:the\s+)?(?:word\s+)?['\"]?([a-zA-Z]+)['\"]?", task)
            if wm:
                target = wm.group(1)
        if target:
            return str(target.lower().count(letter))
    m = re.search(r"how many letters (?:are )?in\s+['\"]?([a-zA-Z]+)['\"]?", task, re.I)
    if m:
        return str(len(m.group(1)))
    return None


def _try_caesar(task):
    """Handle Caesar cipher tasks."""
    t = task.lower()
    if "caesar" not in t and "shift" not in t:
        return None
    m = re.search(r"shift\s+(?:by\s+)?(-?\d+)", task, re.I)
    if not m:
        return None
    shift = int(m.group(1))
    qm = re.findall(r"['\"]([a-zA-Z][a-zA-Z\s]*)['\"]", task)
    if not qm:
        return None
    text = qm[-1]
    out = []
    for ch in text:
        if ch.isalpha():
            base = ord("A") if ch.isupper() else ord("a")
            out.append(chr((ord(ch) - base + shift) % 26 + base))
        else:
            out.append(ch)
    return "".join(out)


def _try_simple_word_problem(task):
    """Handle simple 'X did half of N, then Y' style problems."""
    t = task.lower()
    # half of N
    m = re.search(r"half of (?:a |an |the )?(\d+)", t)
    if m and ("how many" in t or "total" in t or "altogether" in t):
        total = int(m.group(1)) // 2
        # add other numbers mentioned
        others = re.findall(r"(?:another|then|plus|and)\s+(?:a\s+|an\s+)?(\d+)", t)
        for o in others:
            total += int(o)
        # also any remaining standalone numbers after "half of N"
        return str(total)
    return None


DETERMINISTIC = [
    _try_backward_spelling,
    _try_dice,
    _try_popcount,
    _try_base_conversion,
    _try_letter_count,
    _try_caesar,
    _try_simple_word_problem,
    _try_arithmetic,
]


def _deterministic_solve(task):
    for fn in DETERMINISTIC:
        try:
            r = fn(task)
        except Exception:
            r = None
        if r is not None:
            return r
    return None


# ---------- small-model program writing ----------

PROGRAM_PROMPT = """Write a short Python program that solves the task below.
The program must read the task from standard input and print ONLY the final answer (no explanation, no extra text).
Use only the standard library. It must run in under 4 seconds.

TASK:
{task}

Reply with only the Python code in a single ```python code block.
"""


def _run_program(code, task):
    try:
        res = env_python(code, stdin=task)
    except Exception:
        return None
    out = (res.get("stdout") or "").strip()
    if not out:
        return None
    # take the last non-empty line
    lines = [l.strip() for l in out.splitlines() if l.strip()]
    if not lines:
        return None
    return lines[-1]


def env_python(code, stdin=""):
    # placeholder replaced at runtime
    raise RuntimeError("env_python not bound")


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # 1. deterministic solvers
    r = _deterministic_solve(task)
    if r is not None:
        return str(r).strip()

    # 2. ask the small model to write a program, then run it
    global env_python
    env_python = env.python
    try:
        reply = env.small(PROGRAM_PROMPT.format(task=task), temperature=0.0, max_tokens=400)
    except Exception:
        reply = ""
    code = None
    if reply:
        m = re.search(FENCE + r"python\s*(.*?)" + FENCE, reply, re.S)
        if m:
            code = m.group(1)
        else:
            m = re.search(FENCE + r"\s*(.*?)" + FENCE, reply, re.S)
            if m:
                code = m.group(1)
    if code:
        try:
            compile(code, "prog.py", "exec")
        except Exception:
            code = None
    if code:
        out = _run_program(code, task)
        if out:
            return out

    # 3. fallback: ask small model directly for the answer
    try:
        ans = env.small(task + "\n\nReply with only the final answer.", temperature=0.0, max_tokens=100)
    except Exception:
        ans = ""
    ans = (ans or "").strip()
    lines = [l.strip() for l in ans.splitlines() if l.strip()]
    return lines[-1] if lines else ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )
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
