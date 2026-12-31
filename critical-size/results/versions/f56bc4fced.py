
"""Version 2: solve() prefers Python programs written by the small model, with
better prompts, retries on error, and a much cleaner direct-answer fallback."""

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


def _clean(text):
    """Trim a model reply down to a bare answer string."""
    text = text.strip()
    if not text:
        return ""
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    if not lines:
        return ""
    # Pick the last short line that isn't a label or meta-commentary.
    bad_starts = ("the answer", "answer:", "answer is", "final answer", "so the",
                  "therefore", "thus", "the result", "result:")
    pick = None
    for l in reversed(lines):
        low = l.lower()
        if l.endswith(":"):
            continue
        if any(low.startswith(b) for b in bad_starts):
            # Strip the prefix and use the remainder if it exists.
            for b in bad_starts:
                if low.startswith(b):
                    rest = l[len(b):].lstrip(" :").strip()
                    if rest:
                        pick = rest
                    break
            if pick:
                break
            continue
        if len(l) <= 120:
            pick = l
            break
    if pick is None:
        pick = lines[-1]
    pick = pick.strip(" .")
    # Remove surrounding quotes.
    if len(pick) >= 2 and pick[0] == pick[-1] and pick[0] in "\"'":
        pick = pick[1:-1]
    return pick


def _code_from(reply):
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        parts = reply.split(FENCE)[1:]
        if not parts:
            return None
        return parts[0].rsplit(FENCE, 1)[0] if FENCE in parts[0] else None
    return parts[0].split(FENCE, 1)[0]


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    prog_prompt = (
        "Write a short Python 3 program (standard library only) that computes the "
        "answer to this task and prints ONLY the final answer with print(). "
        "No input(), no arguments, no comments, no explanation. Hard-code the task "
        "data as literals in the program and compute the result with real code "
        "(do not just print a guess). For string tasks manipulate the string; for "
        "counting or probability tasks compute the number exactly.\n\n"
        "TASK: " + task + "\n\n"
        "Reply with only the program in one " + FENCE + "python code block."
    )
    last_err = ""
    for attempt in range(2):
        reply = env.small(prog_prompt, temperature=0.0 if attempt == 0 else 0.5, max_tokens=400)
        code = _code_from(reply)
        if not code:
            continue
        try:
            result = env.python(code)
        except Exception:
            continue
        out = (result.get("stdout") or "").strip()
        err = (result.get("stderr") or "").strip()
        if out:
            lines = [l.strip() for l in out.splitlines() if l.strip()]
            ans = lines[-1]
            # Sanity check: if the program printed something absurdly long,
            # it probably printed the whole task instead of the answer.
            if len(ans) <= 200:
                return ans
            last_err = "output too long"
        elif err:
            last_err = err
        else:
            last_err = "no output"
        prog_prompt = (
            "Write a short Python 3 program (standard library only) that computes the "
            "answer to this task and prints ONLY the final answer with print(). "
            "No input(), no arguments, no explanation. Hard-code the task data as "
            "literals and compute the result with real code.\n\n"
            "TASK: " + task + "\n\n"
            "A previous attempt failed. Its error was:\n" + str(last_err)[:300] +
            "\n\nReply with only the fixed program in one " + FENCE + "python code block."
        )
    # Strategy 2: ask the small model directly for the answer.
    reply = env.small(
        task + "\n\nReply with ONLY the final answer, nothing else. No explanation, "
        "no restating of the question, no 'The answer is' - just the answer itself.",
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
