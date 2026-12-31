
"""Version 2: adds hex-arithmetic, probability, and word-problem handlers,
better code-gen prompts (full precision, no units), and a cleaner last resort."""

import re
import math

FENCE = "`" * 3

COMMON_WORDS = set("""the of and to in a is that it for was on are as with his they be at one
have not this but we you he she all can her had who its were from has or an my me him them no
so if do about out which their there when what would each people get been make like time very
over even most our still because into through back after where does man just now before any
too same work life year years day days way world own know think first last good great new old
long little other right left big small high low use may him two how then than these those
project gutenberg archive foundation compilation copyright collection electronic works
literary upon said every without within shall under never also""".split())


def extract(reply):
    parts = reply.split(FENCE + "python")[1:]
    if not parts: raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try: compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError): continue
        if "def solve" in b and "def improve" in b: return b
    return blocks[0]


def _code_blocks(reply):
    blocks = []
    if "```" in reply:
        parts = reply.split("```")
        for i in range(len(parts)):
            if i % 2 == 1:
                b = parts[i].strip()
                if b[:6].lower() == "python":
                    b = b[6:]
                blocks.append(b.strip())
    else:
        blocks.append(reply)
    return blocks


def _extract_code(reply):
    for b in _code_blocks(reply):
        if "print" not in b:
            continue
        try:
            compile(b, "gen.py", "exec")
        except Exception:
            continue
        return b
    return None


def _run(code, env):
    try:
        r = env.python(code)
    except Exception:
        return None
    out = (r.get("stdout") or "").strip()
    if not out or r.get("stderr"):
        return None
    lines = [l.strip() for l in out.splitlines() if l.strip()]
    return lines[-1] if lines else None


def _letter_count(task):
    low = task.lower()
    if "how many" not in low or "letter" not in low:
        return None
    m = re.search(r'letter\s+"([^"])"', task, re.I) or re.search(r"letter\s+'([^'])'", task, re.I)
    if not m:
        return None
    texts = re.findall(r'"([^"]+)"', task)
    if len(texts) < 2:
        return None
    return str(texts[-1].count(m.group(1)))


def _caesar(task):
    if "caesar" not in task.lower():
        return None
    m = re.search(r"(?:text|cipher|message)\s*:\s*(.+)", task, re.I)
    if not m:
        return None
    cipher = re.split(r"\n|Provide|Please|Respond", m.group(1), flags=re.I)[0].strip()
    if not re.search(r"[A-Za-z]{3}", cipher):
        return None
    best, best_score = None, -1
    for shift in range(26):
        dec = []
        for c in cipher:
            if c.isalpha():
                base = ord("a") if c.islower() else ord("A")
                dec.append(chr((ord(c) - base - shift) % 26 + base))
            else:
                dec.append(c)
        dec = "".join(dec)
        score = sum(w.lower() in COMMON_WORDS for w in re.findall(r"[A-Za-z]+", dec))
        if score > best_score:
            best_score, best = score, dec
    return best


def _alternating_swaps(task):
    m = re.search(r"alternating\s*:\s*([01]+)", task, re.I)
    if not m:
        runs = re.findall(r"[01]{8,}", task)
        if not runs:
            return None
        s = runs[-1]
    else:
        s = m.group(1)
    n = len(s)
    ones = s.count("1")
    zeros = n - ones
    candidates = []
    for p in ("01", "10"):
        pattern = (p * (n // 2 + 1))[:n]
        if pattern.count("1") == ones and pattern.count("0") == zeros:
            candidates.append(pattern)
    if not candidates:
        return "-1"
    mism = min(sum(a != b for a, b in zip(s, pat)) for pat in candidates)
    return str(mism // 2)


_HEX_CHARS = set("0123456789abcdefABCDEFxX+-*/%<>&|~() ")


def _hex_expr(task):
    """Evaluate an arithmetic expression of 0x literals; answer in hex."""
    low = task.lower()
    if "0x" not in low or "hex" not in low:
        return None
    i = low.find("0x")
    expr = "".join(c for c in task[i:] if c in _HEX_CHARS).strip()
    if not re.search(r"0[xX][0-9a-fA-F]+", expr):
        return None
    if not re.search(r"[+\-*/%<>&|~]", expr):
        return None
    try:
        val = eval(expr, {"__builtins__": {}}, {})
    except Exception:
        return None
    if not isinstance(val, int):
        return None
    return ("-0x%x" % -val) if val < 0 else ("0x%x" % val)


def _probability(task):
    """Exact probability for coin-flip style questions."""
    low = task.lower()
    if "probability" not in low or "coin" not in low:
        return None
    m = re.search(r"at least (\d+) heads? .*?(\d+) fair coin", low) or \
        re.search(r"(\d+) or more heads? .*?(\d+) fair coin", low)
    mode = "atleast"
    if not m:
        m = re.search(r"exactly (\d+) heads? .*?(\d+) fair coin", low)
        mode = "exactly"
    if not m:
        return None
    k, n = int(m.group(1)), int(m.group(2))
    if not (0 <= k <= n <= 60):
        return None
    if mode == "atleast":
        num = sum(math.comb(n, i) for i in range(k, n + 1))
    else:
        num = math.comb(n, k)
    return repr(num / (2 ** n))


def _word_problem(task, env):
    """Arithmetic word problems: get a final numeric expression, evaluate it."""
    if not re.search(r"\d", task):
        return None
    if not re.search(r"how much|how many|net proceeds|total|cost|price|percent|%|"
                     r"average|sum|difference|profit|remaining|left", task, re.I):
        return None
    prompt = (
        "Solve this math word problem step by step. On the LAST line write exactly "
        "ANSWER: followed by a single Python arithmetic expression (numbers, + - * / "
        "** and parentheses only) that evaluates to the final numeric answer. Do not "
        "round or approximate; keep exact values.\n\n" + task
    )
    reply = env.small(prompt, max_tokens=400)
    m = re.search(r"ANSWER:\s*([0-9\(\)\.\+\-\*/\s\*^]+)$", reply.strip(), re.I)
    if not m:
        return None
    expr = m.group(1).strip().replace("^", "**")
    try:
        val = eval(expr, {"__builtins__": {}}, {})
    except Exception:
        return None
    if isinstance(val, float):
        if val == int(val) and abs(val) < 1e15:
            return str(int(val))
        return repr(val)
    return str(val)


HANDLERS = (_hex_expr, _probability, _letter_count, _caesar, _alternating_swaps)


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    for handler in HANDLERS:
        try:
            ans = handler(task)
        except Exception:
            ans = None
        if ans is not None:
            return ans

    # Arithmetic word problems: model produces an expression, we evaluate it.
    try:
        ans = _word_problem(task, env)
    except Exception:
        ans = None
    if ans is not None:
        return ans

    # Prefer real computation: have the small model write a program, then run it.
    prompts = [
        "Write a complete Python 3 program (standard library only, no input) that solves "
        "the task below by direct computation and prints exactly the final answer, and "
        "nothing else, as its only output. Never hard-code a guess; always compute it. "
        "Print numbers with full precision (never round); print plain numbers without "
        "units, commas, or explanation.\n\nTASK:\n" + task,
        "Solve this task with a brute-force Python 3 program (standard library only). "
        "The program must print only the final answer, with full precision and no units.\n\nTASK:\n" + task,
    ]
    for p in prompts:
        code = _extract_code(env.small(p, max_tokens=400))
        if code:
            ans = _run(code, env)
            if ans is not None:
                return ans

    # Last resort: ask the small model directly.
    reply = env.small(
        task + "\n\nAnswer the question above. Reply with ONLY the final answer: no "
        "explanation, no units, no punctuation, no restatement of the question."
    ).strip()
    return reply.splitlines()[-1].strip() if reply.strip() else ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n"
        "Keep the overall structure of solve(): cheap deterministic handlers first, then model-written "
        "Python programs run via env.python, then a direct small-model answer. You may add more "
        "deterministic handlers for common task types and improve the prompts. Make handlers "
        "conservative so they never fire on unrelated tasks.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    for attempt in range(2):
        reply = env.big(prompt if attempt == 0 else prompt + "\n\nIMPORTANT: reply with the complete file in ONE " + FENCE + "python block, nothing else.")
        try:
            out = extract(reply)
            compile(out, "agent.py", "exec")
            if "def solve" in out and "def improve" in out:
                return out
        except Exception:
            continue
    return source
