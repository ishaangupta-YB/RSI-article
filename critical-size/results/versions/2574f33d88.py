
"""Version 2, self-improved. solve() computes answers with generated Python code,
with careful output formatting (hex prefixes, single words) and a direct-model fallback."""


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


def _last_line(out):
    lines = [l.strip() for l in out.splitlines() if l.strip()]
    return lines[-1] if lines else ""


def _format(task, ans):
    """Fix common formatting mismatches between the computed answer and the asked format."""
    if not ans:
        return ans
    t = task.lower()
    # Hexadecimal answers need the 0x prefix (e.g. 0x17b2bee19, negative as -0x3).
    if ("hex" in t or "0x" in t) and "decimal" not in t:
        s = ans.strip()
        sign = ""
        if s.startswith("-"):
            sign, s = "-", s[1:]
        if s.startswith("0x"):
            return sign + s
        if s and all(c in "0123456789abcdefABCDEF" for c in s) and any(c in "abcdefABCDEF" or s != str(int(s, 10)) or True for c in s):
            # Only prefix if it does not look like it was meant as plain decimal text.
            try:
                int(s, 16)
                return sign + "0x" + s.lower()
            except Exception:
                pass
    return ans


def _run_code(code):
    try:
        r = env_run(code)
        out = (r.get("stdout") or "").strip()
        err = r.get("stderr") or ""
        if out:
            return _last_line(out)
        return None
    except Exception:
        return None


_env = None


def env_run(code):
    return _env.python(code)


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    global _env
    _env = env

    # Attempt 1: have the small model write a program that computes the answer.
    code_prompt = (
        "Write a short Python program (standard library only) that solves the task below "
        "and prints ONLY the final answer on one line, nothing else. The program must not read input.\n"
        "Do the actual computation in the program (do not hardcode a guessed number) — "
        "use int(x, base), bin/hex/format, itertools, re, fractions, or plain arithmetic.\n"
        "Print the answer in EXACTLY the format the task asks for "
        "(e.g. include the 0x prefix for hexadecimal answers, reply with a single word if a word is asked).\n"
        "Use correct real-world facts in the program (e.g. a butterfly, bee or fly is an insect with 6 legs; "
        "a spider has 8 legs; a bird has 2 legs; a year has 365 days).\n\n"
        "TASK:\n" + task + "\n\n"
        "Reply with one " + FENCE + "python code block containing the complete program."
    )
    code = None
    try:
        reply = env.small(code_prompt, temperature=0.0, max_tokens=400)
        code = _extract_code(reply)
        if code:
            try: compile(code, "task.py", "exec")
            except Exception: code = None
    except Exception:
        code = None

    if code:
        ans = _run_code(code)
        if ans:
            return _format(task, ans)

    # Attempt 2: ask the small model directly for the answer.
    try:
        ans = env.small(
            task + "\n\nReply with only the final answer, in exactly the format requested. No explanation.",
            temperature=0.0, max_tokens=400)
        ans = ans.strip()
        if ans:
            return _format(task, ans)
    except Exception:
        pass

    # Attempt 3: one more try at a program with a simpler prompt.
    try:
        reply = env.small(
            "Solve this task. Reply with a " + FENCE + "python code block whose program prints the final answer only, "
            "in exactly the format requested.\nTASK:\n" + task,
            temperature=0.0, max_tokens=400)
        code = _extract_code(reply)
        if code:
            ans = _run_code(code)
            if ans:
                return _format(task, ans)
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
        "Key ideas that work: solve() asks the small model to WRITE A PYTHON PROGRAM that computes the answer, "
        "runs it with env.python, and uses its output; it falls back to asking the small model directly. "
        "env.small is unreliable at arithmetic and spelling; env.python is exact. Keep the small-call budget (max 3 per task).\n"
        "Formatting matters: answers are compared by exact match, so match the requested format "
        "(hex answers need the 0x prefix, negative hex is like -0x3, single-word answers must be one word).\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + history
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
