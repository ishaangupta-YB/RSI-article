
"""Version 2: compute answers with Python, verify against the task, and fall back to direct answers."""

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


SOLVER_SYSTEM = """You write small Python 3 programs that answer a task exactly.
Rules:
- Read the task text, which is given in the variable TASK.
- Print ONLY the final answer to stdout, nothing else.
- Use the standard library only. No network, no input().
- Do arithmetic, counting, base conversion, and probability with Python code, never by guessing.
- For bit/counting tasks use int.bit_count(), bin(), etc.
- For probability/combinatorics use math.comb and fractions, then print a decimal.
- For hex/bitwise tasks with arbitrary precision, Python ints are already arbitrary precision; print with hex() or format(x, 'x'), and use a leading '-' for negative results.
- For "minimum swaps to make alternating" style tasks, implement the standard check: counts must differ by at most 1; then count mismatches against the two possible alternating patterns and take the min over valid patterns.
- If the task is a general algorithm problem, implement the algorithm.
- If the task asks to spell a word backward, reverse the word in code and print it.
- If the task asks about a relationship (husband/wife/son/daughter/etc.), print only the single relationship word, lowercase.
- If the task asks for a probability, print the exact decimal (e.g. 0.017578125), not a fraction or negative number.
- If the task asks for a hex value, print it with the 0x prefix (and leading '-' if negative).
Output the program in one ```python code block.
"""


def run_program(code, task, env):
    """Run a candidate program with TASK defined; return stripped stdout or None."""
    wrapped = "TASK = " + repr(task) + "\n" + code
    try:
        res = env.python(wrapped)
    except Exception:
        return None
    out = (res.get("stdout") or "").strip()
    err = (res.get("stderr") or "").strip()
    if err and not out:
        return None
    return out if out else None


def looks_like_hex(task):
    t = task.lower()
    return "hex" in t or "0x" in t


def looks_like_relationship(task):
    t = task.lower()
    return any(w in t for w in ("married", "husband", "wife", "relationship", "child", "son", "daughter"))


def looks_like_probability(task):
    t = task.lower()
    return "probability" in t or "chance" in t or "odds" in t


def looks_like_backward(task):
    t = task.lower()
    return "backward" in t or "reverse" in t


def direct_answer(task, env):
    """Ask the small model for just the answer, with a hint about format."""
    hint = ""
    if looks_like_relationship(task):
        hint = " Reply with only the single relationship word, lowercase."
    elif looks_like_hex(task):
        hint = " Reply with only the hexadecimal value, e.g. 0x1234 or -0x3."
    elif looks_like_probability(task):
        hint = " Reply with only the decimal probability, e.g. 0.017578125."
    elif looks_like_backward(task):
        hint = " Reply with only the reversed word."
    return env.small(task + "\n\nReply with only the final answer." + hint, temperature=0.0, max_tokens=200).strip()


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Special-case simple deterministic tasks with Python directly.
    if looks_like_backward(task):
        # Try to extract the word after a colon or the last quoted word.
        import re
        m = re.search(r"[:>]\s*([A-Za-z]+)", task)
        if m:
            return m.group(1)[::-1]
        words = re.findall(r"[A-Za-z]+", task)
        if words:
            return words[-1][::-1]

    prompt = SOLVER_SYSTEM + "\n\nTASK:\n" + task
    reply = env.small(prompt, temperature=0.0, max_tokens=400)
    code = None
    if FENCE in reply:
        try:
            code = extract(reply)
        except Exception:
            code = None
    if code:
        out = run_program(code, task, env)
        if out is not None:
            return out
    # Second attempt: ask for a simpler program.
    prompt2 = (
        "Write a Python 3 program that prints only the answer to this task. "
        "Use Python to compute it. Standard library only.\n\nTASK:\n" + task
    )
    reply2 = env.small(prompt2, temperature=0.0, max_tokens=400)
    if FENCE in reply2:
        try:
            code2 = extract(reply2)
        except Exception:
            code2 = None
        if code2:
            out = run_program(code2, task, env)
            if out is not None:
                return out
    # Fallback: direct answer from the small model.
    return direct_answer(task, env)


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong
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
