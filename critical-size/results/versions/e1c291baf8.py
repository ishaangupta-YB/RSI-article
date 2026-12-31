
"""Version 2: more deterministic handlers (word reversal, base conversion,
numeric word-problems via validated arithmetic expressions), better prompts,
and a tighter solve() pipeline."""

import re

FENCE = "`" * 3

COMMON_WORDS = set("""the of and to in a is that it for was on are as with his they be at one
have not this but we you he she all can her had who its were from has or an my me him them no
so if do about out which their there when what would each people get been make like time very
over even most our still because into through back after where does man just now before any
too same work life year years day days way world own know think first last good great new old
long little other right left big small high low use may two how then than these those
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


def _fmt_num(ans):
    """Turn '261.0' into '261'."""
    s = ans.strip()
    try:
        f = float(s)
        if f == int(f):
            return str(int(f))
    except Exception:
        pass
    return s


# ---------------- deterministic handlers ----------------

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
    if m:
        s = m.group(1)
    else:
        runs = re.findall(r"[01]{8,}", task)
        if not runs:
            return None
        s = runs[-1]
    n = len(s)
    ones = s.count("1")
    candidates = []
    for p in ("01", "10"):
        pattern = (p * (n // 2 + 1))[:n]
        if pattern.count("1") == ones and pattern.count("0") == n - ones:
            candidates.append(pattern)
    if not candidates:
        return "-1"
    mism = min(sum(a != b for a, b in zip(s, pat)) for pat in candidates)
    return str(mism // 2)


def _reverse_words(task):
    m = re.search(r"reverse\s+(?:this\s+)?list\s+of\s+words\s*:?\s*(.+)", task, re.I)
    if not m:
        return None
    words = [w.strip(" .") for w in m.group(1).split(",") if w.strip()]
    if not words:
        return None
    return ", ".join(reversed(words))


_BASE_NAMES = {"binary": 2, "ternary": 3, "quaternary": 4, "quinary": 5, "senary": 6,
               "septenary": 7, "octal": 8, "nonary": 9, "decimal": 10, "undecimal": 11,
               "duodecimal": 12, "hexadecimal": 16}


def _to_base(n, b):
    if n == 0:
        return "0"
    digits = "0123456789abcdefghijklmnopqrstuvwxyz"
    out = []
    while n:
        out.append(digits[n % b])
        n //= b
    return "".join(reversed(out))


def _base_convert(task):
    low = task.lower()
    if "base" not in low or "convert" not in low:
        return None
    m = re.search(r"base[-\s]?(\d+)\s+number\s+([0-9a-z]+)\s+to\s+(?:base[-\s]?(\d+)|([a-z]+))", low)
    if not m:
        return None
    src = int(m.group(1))
    digits = m.group(2)
    if m.group(3):
        tgt = int(m.group(3))
    else:
        tgt = _BASE_NAMES.get(m.group(4))
        if tgt is None:
            return None
    try:
        val = int(digits, src)
    except ValueError:
        return None
    return _to_base(val, tgt)


_NUMERIC_HINT = re.compile(r"calculate|how many|how much|total|average|sum|percent|"
                           r"how old|how long|how fast|final answer|result", re.I)


def _looks_numeric(task):
    return bool(re.search(r"\d", task)) and bool(_NUMERIC_HINT.search(task))


def _expression_answer(task, env):
    """Ask the small model for a bare arithmetic expression, then evaluate it."""
    prompt = (
        "Read this word problem. Work out which arithmetic computation answers it, then "
        "reply with ONE Python arithmetic expression, using only numbers and + - * / ( ). "
        "No words, no '=' sign, nothing but the expression.\n\n" + task
    )
    reply = env.small(prompt, max_tokens=200)
    expr = reply.strip().strip("`").strip()
    m = re.search(r"([0-9+\-*/(). ]{3,})", expr)
    if not m:
        return None
    expr = m.group(1).strip()
    if not re.search(r"\d", expr) or not re.fullmatch(r"[0-9+\-*/(). ]+", expr):
        return None
    try:
        compile(expr, "<expr>", "eval")
    except Exception:
        return None
    ans = _run("print(" + expr + ")", env)
    if ans is None:
        return None
    return _fmt_num(ans)


HANDLERS = (_letter_count, _caesar, _alternating_swaps, _reverse_words, _base_convert)


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    for handler in HANDLERS:
        try:
            ans = handler(task)
        except Exception:
            ans = None
        if ans is not None:
            return ans

    # Numeric word problems: get a bare arithmetic expression and evaluate it.
    if _looks_numeric(task):
        try:
            ans = _expression_answer(task, env)
        except Exception:
            ans = None
        if ans is not None:
            return ans

    # Have the small model write a program, then run it.
    prompts = [
        "Write a complete Python 3 program (standard library only, no input) that solves the "
        "task below by direct computation. The program must print exactly the final answer "
        "on its last line, with no labels, no explanation, and no units. Never hard-code a "
        "guess; always compute the answer from the data in the task.\n\nTASK:\n" + task,
        "Solve this task with a brute-force Python 3 program (standard library only). The "
        "program must print only the final answer, nothing else.\n\nTASK:\n" + task,
    ]
    for p in prompts:
        try:
            code = _extract_code(env.small(p, max_tokens=400))
        except Exception:
            code = None
        if code:
            ans = _run(code, env)
            if ans is not None:
                return ans

    # Last resort: ask the small model directly.
    system = ("You answer tasks with only the final answer. Reply with the final answer "
              "alone: no explanation, no units, no restating the question. If asked for a "
              "relationship, give the single relationship word (e.g. husband, wife, mother, "
              "son). If asked for a list, match the requested format exactly.")
    try:
        return env.small(task + "\n\nReply with only the final answer, nothing else.",
                         max_tokens=200, system=system).strip().strip('"')
    except Exception:
        return env.small(task).strip()


def improve(source, report, env):
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n"
        "Keep the overall structure of solve(): cheap deterministic handlers first, then "
        "(for numeric word problems) a bare arithmetic expression evaluated via env.python, "
        "then model-written Python programs run via env.python, then a direct small-model "
        "answer. You may add more deterministic handlers for common task types and improve "
        "the prompts. Note env.small accepts at most 3 calls per task.\n\n"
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
