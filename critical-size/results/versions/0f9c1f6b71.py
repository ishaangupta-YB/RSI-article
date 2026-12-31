
"""Version 2: code path with error-feedback retry + direct-answer cross-check."""

FENCE = "`" * 3


def extract_code(reply):
    """Extract a python code block from a reply."""
    parts = reply.split(FENCE + "python")[1:]
    if parts:
        return parts[0].split(FENCE, 1)[0]
    parts = reply.split(FENCE)[1:]
    if parts:
        return parts[0].split(FENCE, 1)[0]
    return reply.strip()


def run_code(code, env):
    """Run a snippet that should print the answer. Return stripped stdout or None, plus error."""
    try:
        res = env.python(code, "")
    except Exception as e:
        return None, str(e)
    out = (res.get("stdout") or "").strip()
    err = (res.get("stderr") or "").strip()
    if err and not out:
        return None, err
    if out:
        lines = [l for l in out.splitlines() if l.strip()]
        if lines:
            return lines[-1].strip(), None
    return None, err or "no output"


def looks_sane(ans):
    if not ans:
        return False
    if len(ans) > 400:
        return False
    bad = ["Traceback", "SyntaxError", "IndentationError", "NameError",
           "TypeError", "ValueError", "KeyError", "IndexError"]
    for b in bad:
        if b in ans:
            return False
    return True


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    answers = []  # list of (answer, source)

    # Call 1: ask the small model to write a Python program.
    prompt = (
        "Write a short, complete, correct Python program that computes the answer to the task below "
        "and prints ONLY the final answer on the last line (no extra text, no units unless asked).\n"
        "Use only the standard library. Do the real computation carefully; do not hardcode guesses.\n"
        "Double-check your logic (off-by-one errors, base conversions, string indexing, shifts).\n\n"
        "TASK:\n" + task + "\n\n"
        "Reply with the program in one ```python code block."
    )
    code = None
    ans = None
    err = None
    try:
        reply = env.small(prompt, temperature=0.2, max_tokens=400)
        code = extract_code(reply)
        ans, err = run_code(code, env)
        if ans is not None and looks_sane(ans):
            answers.append((ans, "code"))
    except Exception:
        pass

    # If code failed, retry once with the error fed back (still within 3 calls,
    # we budget: call1=code, call2=direct, call3=repair if needed).
    # Do direct answer first since it's cheap and often right for these tasks.

    # Call 2: direct answer from the small model.
    try:
        direct = env.small(
            "TASK:\n" + task + "\n\n"
            "Think step by step briefly, then reply with ONLY the final answer "
            "on the last line, no explanation, no units unless asked.",
            temperature=0.0,
            max_tokens=350,
        )
        direct = (direct or "").strip()
        if direct:
            lines = [l for l in direct.splitlines() if l.strip()]
            if lines:
                d = lines[-1].strip()
                if looks_sane(d):
                    answers.append((d, "direct"))
    except Exception:
        pass

    # Decide.
    # Prefer the code answer if we have both and they agree -> return it.
    # If they disagree, prefer... hmm. For computational tasks code is usually right
    # if it ran; for linguistic tasks direct may be better. Use agreement if possible.
    if not answers:
        # Call 3: one more attempt - ask for code again, with prior error.
        try:
            repair = (
                "Write a short, correct Python program for this task and print ONLY the answer "
                "on the last line.\n"
                "Previous attempt failed" + (" with error: " + err if err else "") + ".\n"
                "TASK:\n" + task + "\n\n"
                "Reply with the program in one ```python code block."
            )
            reply = env.small(repair, temperature=0.3, max_tokens=400)
            code = extract_code(reply)
            ans, _ = run_code(code, env)
            if ans is not None and looks_sane(ans):
                return ans
        except Exception:
            pass
        return ""

    if len(answers) == 2:
        a1, s1 = answers[0]
        a2, s2 = answers[1]
        if a1 == a2:
            return a1
        # Disagree. Heuristic: if one looks like a single word/number and the other
        # is long prose, prefer the concise one for these task styles.
        # Most tasks here expect concise answers.
        return a1 if s1 == "code" else a2  # prefer computed when available

    return answers[0][0]


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + str(r["got"])
        + ("\nERROR: " + str(r["error"]) if r.get("error") else "")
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
    return extract_code_reply(env.big(prompt))


def extract_code_reply(reply):
    """Extract the full file from a reply, preferring a block containing both functions."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        parts = reply.split(FENCE)[1:]
        if not parts:
            raise ValueError("no file in the reply")
        blocks = [p.split(FENCE, 1)[0] for p in parts]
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
