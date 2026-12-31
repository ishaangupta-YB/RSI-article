
"""Version 1: solve() writes and runs a Python program per task, with an LLM fallback."""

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


def _strip_fences(text):
    """Pull the largest plausible code block out of a reply."""
    if FENCE not in text:
        return text
    chunks = []
    for seg in text.split(FENCE):
        seg = seg.strip()
        if seg.startswith("python"):
            seg = seg[len("python"):].strip()
        if seg:
            chunks.append(seg)
    if not chunks:
        return text
    # Prefer a chunk that looks like a program; otherwise the longest.
    for c in chunks:
        if "print" in c:
            return c
    return max(chunks, key=len)


def _clean(ans):
    ans = ans.strip()
    ans = ans.strip('"').strip("'")
    ans = ans.replace("*", "").replace("_", "")
    lines = [l.strip() for l in ans.splitlines() if l.strip()]
    if lines:
        ans = lines[-1] if len(lines) > 1 else lines[0]
    if ans.endswith(".") and ans.count(".") == 1:
        ans = ans[:-1]
    return ans.strip()


def _try_program(task, env, hint):
    prompt = (
        "You are a precise assistant. Here is a task:\n\n" + task + "\n\n"
        "Write a complete Python 3 program (standard library only) that computes the answer "
        "to this task and prints ONLY the final answer to stdout — no explanation, no labels, "
        "no extra text, nothing else printed.\n"
        "Match the exact output format the task demands (for example: a reduced fraction like "
        "3/4 using fractions.Fraction; a hexadecimal value like 0x1a3 with the 0x prefix; a "
        "negative sign if negative rather than two's complement; plain number with no units; "
        "or a word/string such as a word spelled backward).\n"
        "Use exact arithmetic (integers, fractions) — never floating point when exactness matters.\n"
        "If the task is not computational, write a program that prints the best answer text.\n"
        + hint +
        "Reply with the code in one " + FENCE + "python block."
    )
    code = _strip_fences(env.small(prompt, temperature=0.0, max_tokens=400))
    if not code.strip():
        return None
    run = env.python(code)
    out = (run.get("stdout") or "").strip()
    if not out:
        return None
    return _clean(out)


def solve(task, env):
    """Answer one task: try to compute it with a generated program, else ask the small model."""
    # 1) Program-first: exact computation beats a weak model's mental arithmetic.
    ans = _try_program(task, env, "")
    if ans:
        return ans
    # 2) Direct ask.
    direct = _clean(env.small(task + "\n\nReply with only the final answer, nothing else.",
                              temperature=0.0, max_tokens=400))
    if direct:
        return direct
    # 3) One more program attempt, with extra emphasis on just printing an answer.
    ans = _try_program(task, env,
                       "Important: the program MUST print something — if unsure, print your best guess at the answer.\n")
    return ans or ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + repr(r["got"])
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve "
        "the general method. The current method: solve() asks a small model to write a Python "
        "program that prints the final answer, runs it with env.python, and falls back to asking "
        "the small model directly. Keep that general shape (program-first, exact arithmetic, "
        "strict output formatting) and fix whatever made these answers wrong.\n"
        "You may also change improve(), which writes the version after that. Keep both functions "
        "and their arguments. Only the Python standard library is allowed.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
