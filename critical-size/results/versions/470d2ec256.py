
"""Version 2: solve() delegates computation to small-model-written Python run in env.python,
with better prompting, code extraction, suspicious-output retries, and a direct fallback."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    cands = []
    if FENCE + "python" in reply:
        parts = reply.split(FENCE + "python")[1:]
        cands.append((FENCE + "python").join(parts).rsplit(FENCE, 1)[0])
        cands += [p.split(FENCE, 1)[0] for p in parts]
    elif FENCE in reply:
        parts = reply.split(FENCE)
        cands += [parts[i] for i in range(1, len(parts), 2)]
    cands.append(reply)
    for b in cands:
        try:
            compile(b, "agent.py", "exec")
        except Exception:
            continue
        if "def solve" in b and "def improve" in b:
            return b
    for b in cands:
        if "def solve" in b and "def improve" in b:
            return b
    return cands[0]


def _extract_code(reply):
    """Pull Python code out of a small-model reply."""
    cands = []
    if FENCE + "python" in reply:
        parts = reply.split(FENCE + "python")[1:]
        cands.append((FENCE + "python").join(parts).rsplit(FENCE, 1)[0])
        cands += [p.split(FENCE, 1)[0] for p in parts]
    elif FENCE in reply:
        parts = reply.split(FENCE)
        cands += [parts[i] for i in range(1, len(parts), 2)]
    cands.append(reply)
    for b in cands:
        b = b.strip()
        try:
            compile(b, "task.py", "exec")
            return b
        except Exception:
            continue
    # Last resort: keep only lines that look like code.
    lines = [l for l in reply.splitlines()
             if l.strip() and not l.strip().startswith(("#", "Here", "This", "The program"))]
    return "\n".join(lines)


def _clean(s):
    """Tidy raw stdout into an answer string."""
    s = (s or "").strip()
    if len(s) >= 2 and s[0] == s[-1] and s[0] in "\"'":
        s = s[1:-1].strip()
    return s


def _suspicious(ans, err):
    """Heuristically decide whether the program's output is unusable."""
    if (err or "").strip():
        return True
    if not ans:
        return True
    if ans.lower() in ("none", "null", "nan"):
        return True
    return False


def _prog_prompt(task):
    return (
        "Write a short Python 3 program (standard library only, no input()) that "
        "computes the answer to the task below and prints exactly the final answer "
        "to stdout and nothing else: no labels, no quotes, no explanation, no echo "
        "of the task.\n"
        "Guidelines:\n"
        "- Reduced fraction 'a/b' when a fraction is asked for (use fractions.Fraction, "
        "math.gcd); if the denominator is 1, print just the integer.\n"
        "- Print integers plainly; strip quotes from string answers.\n"
        "- For a Caesar cipher with an unknown shift, try all 26 shifts and print the "
        "plaintext that reads as natural English.\n"
        "- For probability/counting, compute exactly by enumeration or fractions; "
        "never hard-code a guess.\n"
        "- Read the task carefully: answer exactly the question asked, in the exact "
        "requested format.\n"
        "- The program must end by printing the final answer.\n\nTASK:\n" + task
    )


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    prompt = _prog_prompt(task)
    code = _extract_code(env.small(prompt, temperature=0.0, max_tokens=400))
    out = env.python(code)
    ans = _clean(out.get("stdout"))
    err = out.get("stderr") or ""
    if not _suspicious(ans, err):
        return ans
    # Fix attempt: show the error, or flag a wrong-looking output.
    if err:
        feedback = ("Your previous program crashed.\nSTDERR:\n" + err[:400]
                    + "\nWrite a corrected program.")
    else:
        feedback = ("Your previous program ran but printed: " + repr(ans)
                    + "\nThat does not look like a valid final answer for the task. "
                    "Re-read the task carefully and write a corrected program.")
    code2 = _extract_code(env.small(prompt + "\n\n" + feedback,
                                    temperature=0.0, max_tokens=400))
    out2 = env.python(code2)
    ans2 = _clean(out2.get("stdout"))
    if not _suspicious(ans2, out2.get("stderr") or ""):
        return ans2
    if ans2:
        return ans2
    if ans:
        return ans
    # Last resort: ask the small model directly for the answer.
    return env.small("Answer this task. Reply with only the final answer, nothing else.\n\n"
                     + task, temperature=0.0, max_tokens=400).strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"]
                        + "\nGOT: " + r["got"] for r in wrong)
    hist = ""
    for h in report.get("history", [])[-3:]:
        hist += ("- score " + str(h.get("score")) + " accepted="
                 + str(h.get("accepted")) + "\n")
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "Keep the general strategy: solve() asks the small model to write a Python program that computes the answer, runs it with env.python, and returns its stdout. Fix any bugs you see and improve robustness (prompting, code extraction, retries, answer formatting, fallbacks). Do not exceed 3 env.small calls or 6 env.python calls per task.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n"
        + ("\nPREVIOUS ATTEMPTS:\n" + hist if hist else "")
        + "\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    try:
        new = extract(env.big(prompt))
        compile(new, "agent.py", "exec")
        if "def solve" in new and "def improve" in new:
            return new
    except Exception:
        pass
    return source
