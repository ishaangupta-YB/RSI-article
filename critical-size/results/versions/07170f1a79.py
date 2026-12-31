
"""Version 2: compute answers with Python; add direct-answer fallback, letter counting, and relationship reasoning."""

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
- For letter-counting tasks, count occurrences of the letter in the quoted text using .count() or a loop.
- For "how many legs" tasks, use a dict of animal->legs (spider=8, butterfly=6, firefly=6, sheep=4, sea slug=0, etc.) and sum.
- For relationship tasks, reason about the family tree and print the single relationship word.
- For bit/counting tasks use int.bit_count(), bin(), etc.
- For probability/combinatorics use math.comb and fractions, then print a decimal.
- For hex/bitwise tasks with arbitrary precision, Python ints are already arbitrary precision; print with hex() or format(x, 'x'), and use a leading '-' for negative results.
- For "minimum swaps to make alternating" style tasks, implement the standard check: counts must differ by at most 1; then count mismatches against the two possible alternating patterns and take the min over valid patterns.
- If the task is a general algorithm problem, implement the algorithm.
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


def clean_answer(text):
    """Strip common prefixes and trailing punctuation from a direct answer."""
    t = text.strip()
    # Take first line if multi-line
    if "\n" in t:
        t = t.split("\n", 1)[0].strip()
    # Remove leading labels like "Answer:" or "The answer is"
    for pref in ("Answer:", "The answer is", "The answer is:", "Result:", "Output:"):
        if t.lower().startswith(pref.lower()):
            t = t[len(pref):].strip()
    # Strip trailing period if it's a single word/short phrase
    if t.endswith(".") and len(t.split()) <= 3:
        t = t[:-1].strip()
    return t


def solve(task, env):
    """Answer one task. Return the answer as a string."""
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
    # Fallback: direct answer from the small model, cleaned up.
    raw = env.small(
        task + "\n\nReply with ONLY the final answer, no explanation, no punctuation at the end.",
        temperature=0.0,
        max_tokens=200,
    )
    return clean_answer(raw)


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
