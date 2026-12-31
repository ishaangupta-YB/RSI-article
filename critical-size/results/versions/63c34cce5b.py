
"""Version 1: solve() writes and runs a Python program via env.small/env.python,
with a step-by-step fallback. improve() asks env.big for a better whole file."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        parts = reply.split(FENCE)[1:]
        if not parts:
            raise ValueError("no file in the reply")
        blocks = [p.split(FENCE, 1)[0] for p in parts]
    else:
        blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [
            p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]


def _extract_code(reply):
    """Pull Python source out of a small-model reply."""
    if FENCE + "python" in reply:
        body = reply.split(FENCE + "python", 1)[1]
        return body.split(FENCE, 1)[0]
    if FENCE in reply:
        body = reply.split(FENCE, 1)[1]
        return body.split(FENCE, 1)[0]
    return reply


def _clean_answer(text):
    """Trim a raw answer down to the final value on the last meaningful line."""
    lines = [l.strip() for l in text.strip().splitlines() if l.strip()]
    if not lines:
        return ""
    ans = lines[-1]
    for pref in ("ANSWER:", "Answer:", "answer:", "Final answer:", "FINAL ANSWER:"):
        if ans.startswith(pref):
            ans = ans[len(pref):].strip()
    return ans.strip().strip('"').strip("'")


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Attempt 1: have the small model write a program that computes the answer.
    prog_prompt = (
        "Write a short Python 3 program (standard library only, no input()) that "
        "computes the answer to the task below and prints exactly one line: the "
        "final answer, with no explanation, no labels, and no code fences.\n\n"
        "TASK: " + task
    )
    try:
        code = _extract_code(env.small(prog_prompt, max_tokens=400))
        result = env.python(code)
        out = (result.get("stdout") or "").strip()
        err = (result.get("stderr") or "").strip()
        if out and not err:
            ans = _clean_answer(out)
            if ans:
                return ans
    except Exception:
        pass

    # Attempt 2: ask the small model to reason, then give a final ANSWER line.
    try:
        reply = env.small(
            "Solve this task step by step. On the last line write "
            "\"ANSWER: <final answer>\" with only the final answer.\n\nTASK: " + task,
            max_tokens=400)
        lines = [l.strip() for l in reply.splitlines() if l.strip()]
        for l in reversed(lines):
            if l.upper().startswith("ANSWER"):
                return _clean_answer(l)
        return _clean_answer(reply) or reply.strip()
    except Exception:
        pass

    # Attempt 3: plain direct answer.
    return env.small(task + "\n\nReply with only the final answer.").strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, "
        "so improve the general method, not just these cases.\n"
        "Constraints solve() must respect: at most 3 env.small calls per task (each "
        "under 400 tokens), at most 6 env.python runs per task, standard library only.\n"
        "The small model is weak at mental arithmetic and spelling but decent at "
        "writing short Python programs, so the current strategy is: (1) ask it to "
        "write a program that prints the final answer and run it with env.python; "
        "(2) fall back to step-by-step reasoning with a final ANSWER: line; "
        "(3) fall back to a direct answer. Consider making answer extraction and "
        "error handling more robust, and improve() prompts clearer.\n"
        "You may also change improve(), which writes the version after that. "
        "Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n"
        + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    try:
        return extract(env.big(prompt))
    except Exception:
        return source
