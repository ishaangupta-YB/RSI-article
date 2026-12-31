
"""Version 1: solve() writes a Python program with the small model and runs it."""

FENCE = "`" * 3


def _extract_code(reply):
    if not reply:
        return None
    if FENCE + "python" in reply:
        part = reply.split(FENCE + "python", 1)[1]
        if FENCE in part:
            return part.split(FENCE, 1)[0].strip()
    if FENCE in reply:
        part = reply.split(FENCE, 1)[1]
        if FENCE in part:
            return part.split(FENCE, 1)[0].strip()
    if "print(" in reply:
        return reply.strip()
    return None


def _last_line(text):
    lines = [ln.strip() for ln in (text or "").splitlines() if ln.strip()]
    return lines[-1] if lines else ""


def solve(task, env):
    base_prompt = (
        "Write a short Python program that computes the answer to the task below and prints only the final answer.\n"
        "Rules: compute the answer in code (do not hardcode it); do not read from stdin; "
        "use only the standard library; print exactly one line containing the answer with no extra words.\n\n"
        "TASK:\n" + task + "\n\n"
        "Reply with only a " + FENCE + "python code block."
    )
    last_err = ""
    for _ in range(3):
        prompt = base_prompt
        if last_err:
            prompt += "\n\nPrevious attempt failed with: " + last_err
        reply = env.small(prompt, temperature=0.0, max_tokens=400)
        code = _extract_code(reply)
        if code is None:
            last_err = "no code block found in reply"
            continue
        try:
            res = env.python(code)
        except Exception as e:
            last_err = "python call failed: " + str(e)
            continue
        out = res.get("stdout") or ""
        err = (res.get("stderr") or "").strip()
        ans = _last_line(out)
        if ans and not err:
            return ans
        last_err = err or "program produced no output"
    return env.small(task + "\n\nReply with only the final answer.", max_tokens=400).strip()


def improve(source, report, env):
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
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    reply = env.big(prompt)
    if FENCE + "python" in reply:
        return reply.split(FENCE + "python", 1)[1].rsplit(FENCE, 1)[0]
    return reply.split(FENCE, 1)[1].rsplit(FENCE, 1)[0]
