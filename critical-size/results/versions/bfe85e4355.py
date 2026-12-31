
"""Version 1, self-improved. solve() tries to compute answers with generated Python code first."""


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
    """Pull a python code block out of a small-model reply."""
    if FENCE + "python" in reply:
        part = reply.split(FENCE + "python", 1)[1]
    elif FENCE in reply:
        part = reply.split(FENCE, 1)[1]
    else:
        return None
    return part.split(FENCE, 1)[0]


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Attempt 1: have the small model write a program that computes the answer.
    # Small models are bad at arithmetic but decent at writing short Python,
    # so offload all computation to env.python whenever possible.
    code_prompt = (
        "Write a short Python program (standard library only) that solves the task below "
        "and prints ONLY the final answer, nothing else. The program must not read input.\n"
        "Do the actual computation in the program (do not just hardcode a guessed number) — "
        "for example use int(x, base), bin/hex/format, itertools, re, or plain arithmetic.\n"
        "If the task is a word problem or riddle, encode the entities and constraints as "
        "variables in the program and let it compute the answer.\n\n"
        "TASK:\n" + task + "\n\n"
        "Reply with one " + FENCE + "python code block containing the complete program."
    )
    try:
        reply = env.small(code_prompt, temperature=0.0, max_tokens=400)
    except Exception:
        reply = ""
    code = _extract_code(reply)
    if code:
        try: compile(code, "task.py", "exec")
        except Exception: code = None
    if code:
        try:
            r = env.python(code)
            out = (r.get("stdout") or "").strip()
            if out:
                # If the program printed extra chatter, take the last non-empty line.
                lines = [l.strip() for l in out.splitlines() if l.strip()]
                if lines:
                    return lines[-1]
        except Exception:
            pass

    # Attempt 2: ask the small model directly for the answer.
    try:
        ans = env.small(task + "\n\nReply with only the final answer.", temperature=0.0, max_tokens=400)
    except Exception:
        ans = ""
    ans = ans.strip()
    if ans:
        return ans

    # Attempt 3: last resort, try one more direct program with a simpler prompt.
    try:
        reply = env.small(
            "Solve this task. Reply with a " + FENCE + "python code block whose program prints the final answer only.\nTASK:\n" + task,
            temperature=0.0, max_tokens=400)
        code = _extract_code(reply)
        if code:
            r = env.python(code)
            out = (r.get("stdout") or "").strip()
            if out:
                lines = [l.strip() for l in out.splitlines() if l.strip()]
                if lines:
                    return lines[-1]
    except Exception:
        pass
    return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    history = ""
    for h in report.get("history", [])[-3:]:
        history += "\nEARLIER ATTEMPT score " + str(h.get("score")) + " accepted=" + str(h.get("accepted"))
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "Key idea that works: solve() should ask the small model to WRITE A PYTHON PROGRAM that computes the answer, "
        "run it with env.python, and use its output; fall back to asking the small model directly. "
        "env.small is unreliable at arithmetic and spelling; env.python is exact. Keep the small-call budget (max 3 per task).\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + history
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
