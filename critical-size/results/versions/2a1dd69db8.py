
"""Version 1: a self-improving agent that solves tasks by writing and running Python programs."""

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
    """Find a Python code block in a reply (for the solver's helper programs)."""
    if FENCE + "python" in reply:
        body = reply.split(FENCE + "python", 1)[1]
        return body.split(FENCE, 1)[0]
    if FENCE in reply:
        body = reply.split(FENCE, 1)[1]
        return body.split(FENCE, 1)[0]
    return reply


SOLVER_PROMPT = """You are an expert problem solver and Python programmer.
Read the task below. Write a short, complete Python program that reads the task's input
from stdin (if the task embeds its own input, just hardcode it) and prints ONLY the final
answer to stdout, in exactly the format the task asks for (e.g. a single word, a number,
a comma-separated list, etc.).

Rules:
- Standard library only.
- Do not print explanations, only the answer.
- Be careful with arithmetic and spelling: let Python compute things.
- If the task asks for a single word or a specific format, print exactly that.

TASK:
{task}

Reply with only a Python code block."""


def run_code(env, code, stdin=""):
    try:
        res = env.python(code, stdin)
    except Exception as e:
        return None, str(e)
    out = (res.get("stdout") or "").strip()
    err = res.get("stderr") or ""
    if out:
        return out, err
    return None, err


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Step 1: ask the small model to write a Python program that solves the task.
    prompt = SOLVER_PROMPT.format(task=task)
    try:
        reply = env.small(prompt, temperature=0.0, max_tokens=400)
    except Exception:
        reply = ""
    code = extract_code(reply) if reply else ""
    answer = None
    if code and "print" in code:
        answer, err = run_code(env, code)
        if answer:
            # Clean up: take the last non-empty line if multiple lines.
            lines = [l.strip() for l in answer.splitlines() if l.strip()]
            if lines:
                answer = lines[-1] if len(lines) > 1 else lines[0]
                return answer.strip()

    # Step 2: fallback — ask the small model directly for the answer.
    try:
        reply2 = env.small(
            task + "\n\nThink step by step, then reply with ONLY the final answer, nothing else.",
            temperature=0.0,
            max_tokens=200,
        )
    except Exception:
        reply2 = ""
    if reply2:
        lines = [l.strip() for l in reply2.strip().splitlines() if l.strip()]
        if lines:
            return lines[-1].strip()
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
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nKey insight: the small model is bad at arithmetic and spelling but decent at writing short Python programs. "
        "So solve() should ask the small model to WRITE a Python program that computes the answer, run it with env.python, "
        "and return its stdout. Use the direct-answer fallback only if the program fails.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    try:
        reply = env.big(prompt)
        return extract(reply)
    except Exception:
        return source
