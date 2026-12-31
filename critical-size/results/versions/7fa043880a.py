
"""Version 1: solve() turns the task into a small Python program, runs it, and falls back to asking the model directly."""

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


def _clean(text):
    """Trim a raw answer: keep the last non-empty line, strip filler."""
    lines = [l.strip() for l in text.strip().splitlines() if l.strip()]
    if not lines:
        return ""
    return lines[-1]


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Strategy 1: have the small model write a program that computes the answer.
    prog_prompt = (
        "Write a complete Python 3 program (standard library only) that computes and prints "
        "the answer to the following task. The program must print ONLY the final answer "
        "(a number, word, or short phrase) on the last line, with no explanation.\n\n"
        "TASK: " + task
    )
    try:
        prog = env.small(prog_prompt, temperature=0.0, max_tokens=400)
        # Extract code from the reply if it is fenced.
        code = prog
        if FENCE in prog:
            chunks = prog.split(FENCE)
            code = max(chunks, key=len)
        code = code.replace(FENCE + "python", "").replace(FENCE, "").strip()
        result = env.python(code)
        out = _clean(result.get("stdout", ""))
        if out:
            return out
    except Exception:
        pass

    # Strategy 2: ask the small model directly for the answer.
    try:
        direct = env.small(
            task + "\n\nThink step by step if needed, but the very last line of your reply "
            "must be only the final answer, nothing else.",
            temperature=0.0,
            max_tokens=400,
        )
        out = _clean(direct)
        if out:
            return out
    except Exception:
        pass

    return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "Useful facts: env.small() is a weak model, good at writing short Python programs but bad at "
        "mental arithmetic and spelling. env.python(code) runs a program (standard library only). "
        "A robust solve() converts tasks into small programs, runs them, and falls back to asking "
        "the model directly when no program output is available. Keep answers to the exact final "
        "value, trimmed.\n"
        "You may also change improve(), which writes the version after that. Keep both functions "
        "and their arguments. Only the Python standard library is available.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
