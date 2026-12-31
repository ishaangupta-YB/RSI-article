
"""Version 1: solve() asks the small model to write a Python program, runs it, and falls back to direct answering."""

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


def extract_code(reply):
    """Pull a Python program out of a model reply, tolerating missing fences."""
    if FENCE in reply:
        parts = reply.split(FENCE + "python")[1:]
        if not parts:
            parts = reply.split(FENCE)[1:]
        for p in parts:
            code = p.split(FENCE, 1)[0]
            try:
                compile(code, "prog.py", "exec")
                return code
            except (SyntaxError, ValueError):
                continue
    try:
        compile(reply, "prog.py", "exec")
        return reply
    except (SyntaxError, ValueError):
        return None


PROG_PROMPT = """Write a short Python 3 program that solves the task below. It must read the task from standard input and print ONLY the final answer to standard output (no extra words, no explanation, no markdown).

Rules:
- Use only the standard library.
- Do arithmetic, base conversion, counting, and cipher decoding in Python code, never in your head.
- For "count how many times letter X appears in text Y": read the text, count occurrences (case-sensitive unless told otherwise), print the integer.
- For base conversion: parse the number in the source base, convert to the target base, use lowercase letters for digits above 9.
- For Caesar ciphers: try every shift 1-25 and print the one that yields English text.
- For hexadecimal/bit arithmetic: compute with Python ints and format with hex().
- Print exactly the answer the task asks for.

TASK:
{task}
"""


def run_program(code, task, env):
    """Execute candidate code with the task as stdin; return stripped stdout or None."""
    if not code:
        return None
    try:
        res = env.python(code, task)
    except Exception:
        return None
    out = (res.get("stdout") or "").strip()
    if not out:
        return None
    return out


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Call 1: have the small model write a program, run it, trust its stdout.
    try:
        reply = env.small(PROG_PROMPT.format(task=task), temperature=0.0, max_tokens=400)
        code = extract_code(reply)
        out = run_program(code, task, env)
        if out:
            return out
    except Exception:
        pass

    # Call 2: ask directly, with a nudge toward a terse answer.
    try:
        direct = env.small(
            task + "\n\nReply with only the final answer, no explanation.",
            temperature=0.0,
            max_tokens=200,
        )
        direct = (direct or "").strip()
        if direct:
            return direct
    except Exception:
        pass

    # Call 3: last-ditch program attempt with more explicit instruction.
    try:
        reply = env.small(
            "Write a Python 3 program that reads the task from stdin and prints only the final answer.\n\nTASK:\n"
            + task,
            temperature=0.0,
            max_tokens=400,
        )
        code = extract_code(reply)
        out = run_program(code, task, env)
        if out:
            return out
    except Exception:
        pass

    return ""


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
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nKey lessons: the small model is bad at arithmetic, spelling, counting, and ciphers, "
        "but good at writing short Python programs. Have solve() ask it to write a program, run it with env.python, "
        "and return stdout. Only fall back to direct answers if the program fails.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
