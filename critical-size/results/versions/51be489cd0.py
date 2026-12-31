
"""Version 2: solve() gives the small model up to 3 attempts (with error
feedback) to write a Python program that computes the answer, runs it with
env.python, and falls back to asking the model directly. improve() rewrites
the whole file using the big model."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        raise ValueError("no file in the reply")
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


def get_code(reply):
    """Extract a runnable Python program from a model reply, or None."""
    for marker in (FENCE + "python", FENCE):
        if marker in reply:
            for seg in reply.split(marker)[1:]:
                block = seg.split(FENCE, 1)[0]
                try:
                    compile(block, "prog.py", "exec")
                    return block
                except (SyntaxError, ValueError):
                    continue
    try:
        compile(reply, "prog.py", "exec")
        return reply
    except (SyntaxError, ValueError):
        return None


def clean_output(text):
    """Reduce program stdout to the most likely final answer string."""
    lines = [l.strip() for l in text.strip().splitlines() if l.strip()]
    if not lines:
        return ""
    ans = lines[-1]
    for pref in ("Answer:", "answer:", "ANSWER:", "Final answer:", "final answer:",
                 "The answer is", "the answer is", "Result:", "Output:",
                 "The final answer is", "the final answer is"):
        if ans.startswith(pref):
            ans = ans[len(pref):].strip()
    # Strip trailing period from a sentence-like answer.
    if ans.endswith(".") and not ans.replace(".", "").isdigit():
        ans = ans[:-1].strip()
    return ans.strip()


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    base = (
        "Write a complete Python 3 program (standard library only) that computes the "
        "answer to the task below and prints the final answer.\n"
        "Rules:\n"
        "- Do not read input; hard-code the data from the task.\n"
        "- The program must print ONLY the final answer on its last line: no labels, "
        "no explanation, no extra text.\n"
        "- Use the exact output format the task requests. Examples: if it asks for a "
        "comma-separated list, print items separated by ', ' with no brackets or "
        "quotes; if it asks for a reduced fraction, print it as 'num/den' (never a "
        "decimal); if it says 'do not include units', print only the bare number.\n"
        "- If the answer is a whole number, print it as an integer, not a float.\n"
        "- Compute the answer with code (math, itertools, fractions, re, etc.); do "
        "not just print a guessed value.\n\n"
        "TASK:\n" + task + "\n\n"
        "Reply with the program in one " + FENCE + "python code block."
    )
    last_err = ""
    for attempt in range(3):
        prompt = base
        if attempt:
            prompt = base + ("\n\nYour previous program failed with this error:\n"
                             + last_err +
                             "\nWrite a corrected program. If the task is simple, "
                             "keep the program short and simple.")
        reply = env.small(prompt, max_tokens=400)
        code = get_code(reply)
        if code:
            try:
                r = env.python(code)
            except Exception as e:
                last_err = "env.python failed: " + str(e)[:200]
                continue
            out = (r.get("stdout") or "").strip()
            if out:
                ans = clean_output(out)
                if ans:
                    return ans
                last_err = "program printed nothing usable"
            else:
                last_err = (r.get("stderr") or "program printed nothing")[:300]
        else:
            last_err = ("reply contained no runnable Python code. Reply was: "
                        + reply[:150])
    # Fallback: ask the small model directly for the answer.
    try:
        direct = env.small(
            task + "\n\nReply with only the final answer, nothing else.",
            max_tokens=150,
        )
        ans = clean_output(direct)
        if ans:
            return ans
    except Exception:
        pass
    return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:5]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + str(r["got"])
        for r in wrong
    )
    history = ""
    for h in report.get("history", [])[-3:]:
        history += "\n- attempt score " + str(h.get("score")) + " accepted=" + str(h.get("accepted"))
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so "
        "improve the general method, not just the listed cases.\n"
        "Current strategy: solve() asks the small model to write a Python program that "
        "computes the answer, retries up to 3 times with error feedback, then falls "
        "back to asking the small model directly. Keep what works; fix what fails.\n"
        "You may also change improve(), which writes the version after that. Keep both "
        "functions and their arguments. Only the Python standard library is available.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + history
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
