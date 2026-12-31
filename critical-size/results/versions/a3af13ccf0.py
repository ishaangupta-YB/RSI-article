
"""Version 2. solve() now: (1) gets a direct answer from the small model,
(2) asks the small model to write a Python program that computes the answer
(with hints toward brute-force enumeration and Fraction for probability),
(3) runs it with env.python, retrying once with the error message.
Program output is preferred because it avoids the small model's arithmetic
and truncation problems; direct answer is the fallback."""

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
    """Pull Python code out of a small-model reply."""
    if FENCE + "python" in reply:
        code = reply.split(FENCE + "python", 1)[1]
        code = code.split(FENCE, 1)[0]
    elif FENCE in reply:
        code = reply.split(FENCE, 1)[1].rsplit(FENCE, 1)[0]
    else:
        code = reply
    code = code.strip()
    try:
        compile(code, "task.py", "exec")
        return code
    except (SyntaxError, ValueError):
        return None


def run_code(env, code):
    """Run code; return the last non-empty stdout line, or None."""
    try:
        r = env.python(code)
    except Exception:
        return None
    if r.get("stderr"):
        return None
    lines = [l.strip() for l in r.get("stdout", "").strip().splitlines() if l.strip()]
    return lines[-1] if lines else None


def solve(task, env):
    # Attempt 1: direct answer (cheap, good for pure text tasks).
    direct = None
    try:
        direct = env.small(
            "Task: " + task + "\n\n"
            "Reply with ONLY the final answer, exactly in the format the task "
            "requests (e.g. comma-separated lists exactly as specified). No explanation.",
            temperature=0.0, max_tokens=200).strip()
    except Exception:
        direct = None

    # Attempt 2: have the small model write a program, then execute it.
    code_prompt = (
        "Task: " + task + "\n\n"
        "Write a complete Python 3 program (standard library only) that computes "
        "the answer and prints it. Rules:\n"
        "- It must print() exactly the final answer, formatted exactly as the task "
        "requests (match requested separators, fractions, wording).\n"
        "- For probability, counting, dice, cards or combinatorics: brute-force "
        "enumerate ALL outcomes with itertools/product or loops and use "
        "fractions.Fraction (reduced). Do NOT use probability formulas.\n"
        "- For arithmetic, compute it in code; never do mental math.\n"
        "- For text/word tasks, manipulate the string/list directly in code.\n"
        "- If the task needs factual data (animal legs, units, etc.), put a careful "
        "lookup table in the code.\n"
        "- No input(), no randomness, no files, no network.\n"
        "Reply with ONLY the code in a ```python block."
    )
    try:
        reply = env.small(code_prompt, temperature=0.0, max_tokens=400)
    except Exception:
        reply = ""
    code = extract_code(reply)
    out = run_code(env, code) if code else None

    # Attempt 3: one repair round with the error message.
    if out is None and code:
        try:
            r = env.python(code)
            err = (r.get("stderr") or "")[:300]
        except Exception as e:
            err = str(e)[:300]
        try:
            reply2 = env.small(
                code_prompt + "\n\nYour previous program failed with:\n" + err +
                "\n\nWrite the corrected complete program. Reply with ONLY the code in a ```python block.",
                temperature=0.0, max_tokens=400)
        except Exception:
            reply2 = ""
        code2 = extract_code(reply2)
        if code2:
            out = run_code(env, code2)

    if out is not None:
        return out
    if direct:
        return direct
    return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)

    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nStrategy: keep the robust pipeline in solve(): (1) a direct answer from env.small, "
        "(2) a generated Python program run via env.python with hints to brute-force counting/probability "
        "problems and use fractions.Fraction, (3) one repair retry with the error message. "
        "Prefer the executed program's output when it runs, since env.small is bad at arithmetic and "
        "sometimes truncates answers. Make output-format handling strict (print exactly the requested format, "
        "take the last non-empty stdout line). Consider how to decide between the direct answer and the "
        "program output on non-math tasks, and improve improve() to pass better strategy to the next version.\n\n"
        + "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
