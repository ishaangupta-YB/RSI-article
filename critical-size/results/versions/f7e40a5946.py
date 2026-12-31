
"""Version 1: solve() makes the small model write a Python program, runs it,
and falls back to asking for the answer directly. improve() tests candidates."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        parts = reply.split(FENCE)[1:-1]  # fences without the "python" tag
        if not parts:
            raise ValueError("no file in the reply")
        blocks = [parts[0].split(FENCE, 1)[0]]
    else:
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


def _strip_fences(text):
    """Remove markdown code fences from a model reply, if present."""
    t = text.strip()
    if FENCE in t:
        parts = t.split(FENCE)
        # take the longest chunk between fences, which is likely the code
        chunks = [p for p in parts if p.strip()]
        chunks = [p.split("\n", 1)[1] if p.strip().split("\n")[0].strip() in ("python", "py") else p for p in chunks]
        if chunks:
            t = max(chunks, key=len).strip()
    return t


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Strategy 1: have the small model write a program that computes the answer.
    code_prompt = (
        "Write a complete Python 3 program (standard library only) that computes "
        "the answer to the task below and prints exactly the final answer and "
        "nothing else, using print(). Do not read any input. Do not explain. "
        "Compute the answer with code rather than in your head.\n\nTASK:\n" + task
    )
    code = _strip_fences(env.small(code_prompt, max_tokens=400))
    if code:
        try:
            out = env.python(code)
            ans = (out.get("stdout") or "").strip()
            if ans:
                return ans[:2000]
        except Exception:
            pass

    # Strategy 2: ask the small model directly for the final answer.
    reply = env.small(
        task + "\n\nWork through the task carefully, then reply with only the "
        "final answer on the last line.",
        max_tokens=400,
    )
    lines = [ln.strip() for ln in reply.strip().splitlines() if ln.strip()]
    if lines:
        return lines[-1][:2000]
    return reply.strip()[:2000]


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python "
        "file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not "
        "seen, so improve the general method, not just these cases.\n"
        "You may also change improve(), which writes the version after that. "
        "Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n"
        + source
        + "\n\nYOUR SCORE: "
        + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n"
        + cases
        + "\n\nReply with the complete new file in one "
        + FENCE
        + "python code block."
    )

    best_source, best_score = source, report["score"]
    feedback = ""
    for _ in range(2):
        try:
            reply = env.big(prompt + feedback)
            candidate = extract(reply)
        except Exception:
            break
        try:
            rep = env.trial(candidate)
        except Exception:
            rep = None
        if rep is not None and rep.get("score", 0) > best_score:
            best_source, best_score = candidate, rep["score"]
            break
        feedback = (
            "\n\nA previous rewrite scored "
            + str(rep["score"] if rep else 0)
            + " (current best "
            + str(best_score)
            + "). Improve the general method further and reply with the complete new file in one "
            + FENCE
            + "python code block."
        )
    return best_source
