
"""Version 2: solve() writes Python via the small model, runs it, retries with
error context, then falls back to a direct answer with robust extraction."""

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


def _get_code(reply):
    """Pull the first plausible code block out of a reply."""
    for marker in (FENCE + "python", FENCE):
        parts = reply.split(marker)[1:]
        if parts:
            return parts[0].split(FENCE, 1)[0]
    return ""


def _clean(text):
    """Trim a model reply down to a bare answer string."""
    text = text.strip()
    # Strip common lead-ins.
    low = text.lower()
    for prefix in ("answer:", "the answer is", "final answer:", "final answer"):
        if low.startswith(prefix):
            text = text[len(prefix):].lstrip(" :")
            break
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    if not lines:
        return ""
    for l in reversed(lines):
        if len(l) <= 120 and not l.endswith(":"):
            return l.strip(" .\"")
    return lines[-1].strip(" .\"")


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    prog_prompt = (
        "Write a short Python 3 program (standard library only, no input()) that "
        "reads the task below, computes the answer, and prints ONLY the final "
        "answer with print(). Print it in exactly the format the task asks for "
        "(reduced fraction, comma-separated list, single word, etc.). No "
        "explanation, no extra text.\n\n"
        "TASK: " + task + "\n\n"
        "Reply with only the program in one " + FENCE + "python code block."
    )
    prompt = prog_prompt
    for attempt in range(2):
        reply = env.small(prompt, temperature=0.0 if attempt == 0 else 0.4, max_tokens=400)
        code = _get_code(reply)
        if not code.strip():
            continue
        try:
            result = env.python(code)
        except Exception:
            continue
        out = (result.get("stdout") or "").strip()
        err = (result.get("stderr") or "").strip()
        if out:
            lines = [l.strip() for l in out.splitlines() if l.strip()]
            return lines[-1].strip()
        if attempt == 0:
            prompt = (
                "Write a short Python 3 program (standard library only, no input()) that "
                "solves this task and prints ONLY the final answer with print().\n\n"
                "TASK: " + task + "\n\n"
                "A previous attempt failed. Its stderr was:\n" + err[:300] +
                "\n\nReply with only the fixed program in one " + FENCE + "python code block."
            )
    # Fallback: ask the small model directly for the answer.
    reply = env.small(
        "TASK: " + task + "\n\nReply with ONLY the final answer, nothing else. "
        "No explanation, no prefix like 'Answer:'. Match the exact format the task requests.",
        max_tokens=400)
    return _clean(reply)


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    right = [r for r in report["results"] if r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + (r["got"] or ("ERROR: " + str(r.get("error")))) for r in wrong)
    okcases = "\n".join("TASK: " + r["task"][:120] for r in right)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method, not just these cases.\n"
        "Constraints solve() must respect: at most 3 env.small calls per task (each max 400 tokens), at most 6 env.python runs per task.\n"
        "Current best strategy: have env.small write a Python program that computes the answer, run it with env.python, retry on failure, fall back to asking env.small directly. Consider when to skip the program and answer directly (e.g. plain wording questions), and how to extract the answer reliably.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nTASKS THAT PASSED:\n" + okcases
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
