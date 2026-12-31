
"""Version 1: solve() uses the small model to write a Python program, runs it
with env.python to get a computed answer, and falls back to asking the small
model directly. improve() keeps the same structure with richer feedback."""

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


def _last_line(text):
    lines = [l.strip() for l in text.strip().splitlines() if l.strip()]
    return lines[-1] if lines else ""


def solve(task, env):
    """Answer one task. Return the answer as a string.

    Strategy: the small model is decent at writing short Python programs but
    bad at mental arithmetic, so we ask it to write a program that computes
    the answer, then run that program. If that fails, fall back to asking
    the small model for the answer directly.
    """
    program_prompts = [
        "Write a short Python 3 program (standard library only) that computes the answer to the task below and prints ONLY the final answer, with no explanation, no labels, and no extra text.\n\nTask: " + task,
        "Write a Python 3 program that solves this task. It must print exactly one line: the final answer only.\n\nTask: " + task,
    ]
    for prompt in program_prompts:
        try:
            code = env.small(prompt, temperature=0.0, max_tokens=400)
        except Exception:
            code = ""
        if not code or not code.strip():
            continue
        # Strip markdown fences if the model added them.
        if FENCE in code:
            chunks = code.split(FENCE)
            code = max(chunks, key=len)
        try:
            run = env.python(code)
        except Exception:
            run = {"stdout": "", "stderr": "env.python call failed"}
        out = (run.get("stdout") or "").strip()
        err = run.get("stderr") or ""
        if out:
            # If the program printed several lines, the answer is usually last.
            return _last_line(out)
        if not err:
            continue

    # Fallback: ask the small model directly for the answer.
    try:
        reply = env.small(task + "\n\nReply with only the final answer.", temperature=0.0, max_tokens=400)
    except Exception:
        reply = ""
    return (reply or "").strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + (r["got"] or ("ERROR: " + r.get("error", "")))
        for r in wrong
    )
    history = report.get("history") or []
    hist_note = ""
    if history:
        hist_note = "\n\nPREVIOUS ATTEMPTS (scores, newest last): " + ", ".join(
            str(h.get("score", "?")) + (" (accepted)" if h.get("accepted") else "") for h in history
        )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n"
        "Keep what works; fix what fails. Prefer general strategies (e.g. compute answers with env.python by having the small model write a program) over task-specific hacks.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n"
        + hist_note
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
