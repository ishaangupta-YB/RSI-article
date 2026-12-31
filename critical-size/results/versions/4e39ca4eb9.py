
"""Version 2: compute-first strategy. env.small is weak at arithmetic and
text manipulation (spelling, reversing), but decent at writing short Python
programs -- so for almost every task we have env.small write a program that
computes the answer and run it with env.python. Direct answers are only a
fallback, and numeric direct answers are always re-derived by computation."""

FENCE = "`" * 3

PROG_PROMPT = (
    "Write a complete, short Python 3 program that computes the answer to the task "
    "below and prints exactly the final answer on a single line (just the answer, "
    "nothing else, no labels). Compute the answer with code (string operations, "
    "arithmetic, algorithms); never just print a hardcoded guess. If the task asks "
    "for a number in a specific format (hex, binary, negative value, etc.), print it "
    "in exactly that format. If it asks for a list, print it in exactly the requested "
    "format.\n\nTASK: "
)


def extract(source_reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = source_reply.split(FENCE + "python")[1:]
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
    """Pull a runnable Python program out of a reply, if any."""
    for fence in (FENCE + "python", FENCE):
        if fence in reply:
            parts = reply.split(fence)[1:]
            for part in parts:
                code = part.split(FENCE, 1)[0]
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


def run_program(code):
    """Run a program and return the last non-empty stdout line, or None."""
    if not code:
        return None
    try:
        result = env.python(code)
    except Exception:
        return None
    err = result.get("stderr") or ""
    if err.strip() and not (result.get("stdout") or "").strip():
        return None
    out = (result.get("stdout") or "").strip()
    if not out:
        return None
    lines = [ln.strip() for ln in out.splitlines() if ln.strip()]
    return lines[-1] if lines else None


def solve(task, env):
    """Answer one task. Return the answer as a string.

    Compute-first: have env.small write a Python program that computes the
    answer, run it, and return its output. Fall back to a direct answer from
    env.small; if that answer looks numeric while the task also has numbers,
    spend the last small call retrying the program.
    """
    # 1) Try to compute the answer with a generated program.
    program = env.small(PROG_PROMPT + task, temperature=0.0, max_tokens=400)
    code = extract_code(program)
    answer = run_program(code)
    if answer is not None:
        return answer

    # 2) Retry the program once with a more explicit prompt.
    retry = env.small(
        PROG_PROMPT + task + "\n\nIMPORTANT: the program must RUN without errors "
        "and print one final answer line. Keep it simple. Test your logic mentally "
        "before writing.",
        temperature=0.3,
        max_tokens=400,
    )
    answer = run_program(extract_code(retry))
    if answer is not None:
        return answer

    # 3) Fall back to a direct answer.
    direct = env.small(
        task + "\n\nReply with only the final answer, nothing else.",
        temperature=0.0,
        max_tokens=350,
    ).strip()
    if not direct:
        return ""
    # If the direct answer is numeric and the task mentions numbers, one more
    # computation attempt with a very targeted prompt.
    if any(c.isdigit() for c in direct) and any(c.isdigit() for c in task):
        last = env.small(
            "Write a short Python 3 program that prints the correct answer to this "
            "task. Print only the answer, nothing else.\n\nTASK: " + task,
            temperature=0.0,
            max_tokens=400,
        )
        answer = run_program(extract_code(last))
        if answer is not None:
            return answer
    return direct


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
        "You may also change improve(), which writes the version after that. "
        "Keep both functions and their arguments.\n\n"
        "Notes on the tools: env.small is unreliable at mental arithmetic and spelling but decent at "
        "writing short Python programs; env.python runs a program (standard library only). "
        "The current strategy is compute-first: it asks env.small to write a program that computes "
        "the answer, runs it, and only falls back to a direct answer if the program fails. "
        "Consider strengthening this: better program prompts, better code extraction, retries, "
        "output normalization, and smarter routing between computed and direct answers.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
