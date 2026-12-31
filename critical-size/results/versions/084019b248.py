
"""Version 1: solve() asks the small model to write a Python program, runs it, and returns its output; falls back to a direct answer."""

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


def _extract_code(reply):
    """Pull Python code out of a model reply (handles markdown fences or raw code)."""
    if "```" in reply:
        chunks = reply.split("```")
        # chunks alternate: text, tag+newline, code, text, ...
        best = None
        for i in range(1, len(chunks), 2):
            tag = chunks[i].strip().lower()
            body = chunks[i + 1] if i + 1 < len(chunks) else ""
            if tag.startswith("python"):
                return body.strip()
            if best is None:
                best = body
        if best is not None:
            return best.strip()
    return reply.strip()


_PROGRAM_PROMPT = (
    "Write a short, self-contained Python 3 program (standard library only, no input(), "
    "no arguments) that computes the answer to the task below and prints EXACTLY the final "
    "answer and nothing else. Hardcode any data from the task. Do not explain anything.\n\n"
    "TASK: "
)

_DIRECT_PROMPT = "\n\nReply with only the final answer, nothing else."


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Strategy 1: have the small model write a program, run it, use its output.
    # This is much more reliable for arithmetic, counting, reversal, logic, etc.
    try:
        reply = env.small(_PROGRAM_PROMPT + task, temperature=0.0, max_tokens=400)
        code = _extract_code(reply)
        if code:
            result = env.python(code)
            out = (result.get("stdout") or "").strip()
            err = (result.get("stderr") or "").strip()
            if out and not err:
                return out
            if out:  # produced output despite a warning; prefer the output
                return out
    except Exception:
        pass

    # Strategy 2: retry the program route once with a nudge about robustness.
    try:
        reply = env.small(
            _PROGRAM_PROMPT + task + "\n\nBe careful: compute the answer exactly, "
            "format it exactly as the task requests.",
            temperature=0.0, max_tokens=400)
        code = _extract_code(reply)
        if code:
            result = env.python(code)
            out = (result.get("stdout") or "").strip()
            if out:
                return out
    except Exception:
        pass

    # Strategy 3: ask the small model directly for the answer.
    return env.small(task + _DIRECT_PROMPT)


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
        "The next version of you will be tested on kinds of tasks you have not seen, so "
        "improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both "
        "functions and their arguments.\n\n"
        "Notes on the environment: env.small is weak at arithmetic and spelling but decent "
        "at writing short Python programs; env.python runs a program and returns "
        "{'stdout', 'stderr'}. A good solve() usually has the small model write a program, "
        "runs it with env.python, and returns the program's printed answer, with a direct "
        "small-model answer as a fallback.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
