
"""Version 2, self-improved. solve() uses deterministic handlers for common task
shapes and a small-model-written program as the general fallback."""

FENCE = "`" * 3

CODE_PROMPT = (
    "Write a short Python 3 program (standard library only) that computes the answer "
    "to the task below and prints exactly the final answer (and nothing else) on the "
    "last line of stdout.\n"
    "Rules:\n"
    "- The program must print the answer; do not explain.\n"
    "- Compute carefully; do not guess. Use exact arithmetic where possible.\n"
    "- If the answer is a number, print it plainly (no words, no commas).\n"
    "- If the answer is text or a list, print it exactly in the format the task requires.\n"
    "- If the task asks for impossibility, print -1 or whatever the task specifies.\n\n"
    "TASK: {task}\n\n"
    "Reply with only one ```python code block containing the program."
)

FIX_PROMPT = (
    "Your program for the task below failed or gave a wrong-looking result.\n"
    "TASK: {task}\n\nPROGRAM:\n{code}\n\nSTDOUT:\n{out}\nSTDERR:\n{err}\n\n"
    "Write a corrected short Python 3 program that prints only the final answer. "
    "Reply with only one ```python code block."
)

DIRECT_PROMPT = (
    "Answer the task below. Reply with only the final answer, nothing else.\n\nTASK: {task}"
)


def extract(reply):
    """Find the file in a reply."""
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


def extract_code(reply):
    """Extract a python code block from a reply (whole block if unterminated)."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        return reply.strip()
    first = parts[0]
    if FENCE in first:
        return first.split(FENCE, 1)[0]
    return first.strip()


def clean_answer(text):
    """Trim program stdout down to a likely answer line."""
    lines = [l.strip() for l in text.strip().splitlines() if l.strip()]
    return lines[-1] if lines else text.strip()


def _strip(s):
    return s.strip().strip("'.\"")


# ---------- deterministic handlers, each returns None if not applicable ----------

def h_reverse_list(task):
    low = task.lower()
    if "reverse" in low and "list of words" in low:
        idx = task.rfind(":")
        if idx == -1:
            return None
        tail = task[idx + 1:].strip()
        if not tail:
            return None
        items = [w.strip() for w in tail.split(",") if w.strip()]
        if len(items) < 2:
            return None
        return ", ".join(reversed(items))
    return None


def h_count_letter(task):
    low = task.lower()
    if ("how many times" in low and "letter" in low) or (
        "count" in low and "letter" in low and "appear" in low
    ):
        import re
        m = re.search(r'letter\s+"([^"])"', task, re.IGNORECASE)
        if not m:
            m = re.search(r"letter\s+'([^'])'", task, re.IGNORECASE)
        if not m:
            return None
        letter = m.group(1)
        # find the text: last quoted string in the task
        quotes = re.findall(r'"([^"]*)"', task)
        texts = [q for q in quotes if q != letter]
        if not texts:
            return None
        return str(texts[-1].count(letter))
    return None


def _to_base(n, b):
    if n == 0:
        return "0"
    digits = "0123456789abcdefghijklmnopqrstuvwxyz"
    neg = n < 0
    n = abs(n)
    out = []
    while n:
        out.append(digits[n % b])
        n //= b
    if neg:
        out.append("-")
    return "".join(reversed(out))


def h_base_convert(task):
    import re
    m = re.search(
        r"base[\s-]*(\d+)[^\n]*?number\s+([0-9a-zA-Z]+)[^\n]*?base[\s-]*(\d+)",
        task,
        re.IGNORECASE,
    )
    if not m:
        return None
    b1 = int(m.group(1))
    num = m.group(2)
    b2 = int(m.group(3))
    try:
        val = int(num, b1)
    except ValueError:
        return None
    return _to_base(val, b2)


def h_min_swaps(task):
    if "minimum number of" not in task.lower():
        return None
    if "swap" not in task.lower():
        return None
    import re
    m = re.search(r'["\']([01]+)["\']', task)
    if not m:
        return None
    s = m.group(1)
    zeros, ones = s.count("0"), s.count("1")
    if abs(zeros - ones) > 1:
        return "-1"
    best = None
    for start in "01":
        # mismatches against pattern starting with `start`
        mism = sum(1 for i, c in enumerate(s) if c != str(i % 2 ^ int(start == "1")))
        # simpler: pattern char is start if i even else the other
        other = "1" if start == "0" else "0"
        mism = sum(1 for i, c in enumerate(s) if c != (start if i % 2 == 0 else other))
        if mism % 2 == 0:
            cand = mism // 2
            if best is None or cand < best:
                best = cand
    if best is None:
        return "-1"
    return str(best)


def h_spell_backward(task):
    import re
    if re.search(r"spell.*backward", task, re.IGNORECASE):
        # word may be the last quoted token or last word
        m = re.findall(r'"([^"]+)"', task)
        target = m[-1] if m else task.split()[-1].strip("?.!:,\"'")
        if target and target.lower() not in ("this", "word", "backward"):
            return target[::-1]
    return None


HANDLERS = [
    h_reverse_list,
    h_count_letter,
    h_base_convert,
    h_min_swaps,
    h_spell_backward,
]


def solve(task, env):
    """Answer one task: deterministic handlers first, then a written program."""
    for h in HANDLERS:
        try:
            ans = h(task)
        except Exception:
            ans = None
        if ans is not None:
            return str(ans)

    prompt = CODE_PROMPT.format(task=task)
    code = extract_code(env.small(prompt, max_tokens=400))
    run = env.python(code)
    if not run["stderr"].strip() and run["stdout"].strip():
        return clean_answer(run["stdout"])

    # One repair attempt.
    fix = FIX_PROMPT.format(task=task, code=code, out=run["stdout"], err=run["stderr"])
    code2 = extract_code(env.small(fix, max_tokens=400))
    run2 = env.python(code2)
    if not run2["stderr"].strip() and run2["stdout"].strip():
        return clean_answer(run2["stdout"])

    # Last resort: ask the small model directly.
    direct = env.small(DIRECT_PROMPT.format(task=task), max_tokens=100)
    return direct.strip()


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
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
