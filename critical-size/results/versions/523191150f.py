
"""Version 1: solve() asks the small model to write a Python program, runs it,
and falls back to asking for the answer directly."""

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


CODE_PROMPT = (
    "Write a short Python 3 program (standard library only) that solves this task "
    "and prints the final answer, and nothing else, as its only output. "
    "Read any data from the task text yourself; do not use input(). "
    "Do not explain anything. The program must end by printing the answer.\n\nTASK:\n{task}\n\n"
    "Reply with only a ```python code block containing the program."
)

ANSWER_PROMPT = (
    "{task}\n\nSolve this carefully. Do any needed arithmetic or string manipulation "
    "step by step, then reply with ONLY the final answer on the last line, with no explanation."
)


def _code(reply):
    """Pull the first plausible code block out of a model reply."""
    if FENCE + "python" in reply:
        body = reply.split(FENCE + "python", 1)[1]
        return body.split(FENCE, 1)[0]
    if FENCE in reply:
        body = reply.split(FENCE, 1)[1]
        return body.split(FENCE, 1)[0]
    lines = reply.strip().splitlines()
    return "\n".join(lines)


def _clean(s):
    return s.strip().strip("`").strip()


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Attempt 1: have the small model write a program; run it.
    try:
        reply = env.small(CODE_PROMPT.format(task=task), max_tokens=400)
        code = _code(reply)
        if code.strip():
            run = env.python(code)
            out = _clean(run.get("stdout", ""))
            err = run.get("stderr", "")
            if out and not err:
                return out
            if out and err:
                return out  # printed answer despite warnings
    except Exception:
        pass
    # Attempt 2: ask for the answer directly.
    try:
        reply = env.small(ANSWER_PROMPT.format(task=task), max_tokens=400)
        lines = [l.strip() for l in reply.strip().splitlines() if l.strip()]
        if lines:
            return lines[-1]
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
        "Notes on the environment: env.small is weak at arithmetic and spelling but decent at writing "
        "short Python programs; env.python runs a program (standard library only, 4s). The current strategy: "
        "ask env.small to write a program that prints the answer, run it with env.python, and fall back to "
        "asking env.small for the answer directly. Improve this strategy: better prompts, better code "
        "extraction, better fallbacks, more robust answer cleaning.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
