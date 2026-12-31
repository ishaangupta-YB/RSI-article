
"""Version 2: solve() delegates computation to small-model-written Python run in env.python.

Changes from v1:
- Stronger program-writing prompt: single-line output, exhaustive enumeration for
  probability, Fraction for reduced fractions, compute on the concrete data given.
- More robust code extraction (handles ```py, missing language tag, prose around code).
- Post-processing: strip quotes, take the last non-empty stdout line.
- Retry on error OR empty output; final fallback asks the small model directly.
"""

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


def _fenced_blocks(reply):
    """Yield candidate code blocks from a reply, widest first."""
    # Normalise fence variants: ```python, ```py, plain ```
    lines = reply.split("\n")
    blocks = []
    cur = None
    for ln in lines:
        s = ln.strip()
        if s.startswith("```"):
            tag = s[3:].strip().lower()
            if cur is None:
                cur = [] if tag in ("", "python", "py", "python3") else None
                if tag not in ("", "python", "py", "python3"):
                    # a non-python fence: treat opening as plain too (harmless)
                    cur = []
            else:
                blocks.append("\n".join(cur))
                cur = None
        elif cur is not None:
            cur.append(ln)
    if cur is not None:
        blocks.append("\n".join(cur))
    if not blocks:
        blocks = [reply]
    return blocks


def _extract_code(reply):
    """Pull Python code out of a small-model reply."""
    cands = _fenced_blocks(reply)
    # Also consider the whole reply minus a leading prose line.
    stripped = reply.strip()
    if "\n" in stripped:
        cands.append(stripped[stripped.index("\n") + 1:])
    cands.append(stripped)
    best = None
    for b in cands:
        b = b.strip()
        if not b:
            continue
        try:
            compile(b, "task.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "print" in b:
            return b
        if best is None:
            best = b
    return best if best is not None else stripped


def _clean_answer(stdout):
    """Tidy program output into a final-answer string."""
    lines = [l.strip() for l in (stdout or "").strip().split("\n") if l.strip()]
    if not lines:
        return ""
    ans = lines[-1]
    # Strip stray wrapping quotes.
    if len(ans) >= 2 and ans[0] == ans[-1] and ans[0] in "\"'":
        ans = ans[1:-1]
    return ans.strip()


def _program_prompt(task):
    return (
        "Write a short Python 3 program (standard library only, no input()) that "
        "computes the answer to the task below and prints EXACTLY the final answer "
        "to stdout: one single line, no labels, no explanation, no steps, no echo "
        "of the question.\n"
        "Guidelines:\n"
        "- Compute on the concrete data given in the task (the actual string, numbers, "
        "cipher text, etc.), do not solve a generic or different instance.\n"
        "- For probability/counting questions, enumerate the full outcome space with "
        "itertools.product (or count exactly) and print a reduced fraction using "
        "fractions.Fraction, formatted as 'a/b' (print '1' or '0' only if the "
        "probability is exactly 1 or 0).\n"
        "- If a reduced fraction is requested, use fractions.Fraction.\n"
        "- If the answer is a number, print it as a plain integer/decimal.\n"
        "- For word problems, encode the logic carefully; re-read the question and "
        "print exactly what it asks for.\n"
        "- The program must always print something.\n\n"
        "TASK:\n" + task
    )


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    prompt = _program_prompt(task)

    code = _extract_code(env.small(prompt, temperature=0.0, max_tokens=400))
    out = env.python(code)
    ans = _clean_answer(out.get("stdout"))
    err = (out.get("stderr") or "")[:400]

    if ans and not err:
        return ans

    # One retry with the error (or empty-output note) shown.
    note = err if err else "Your program printed nothing to stdout."
    retry = _extract_code(env.small(
        prompt + "\n\nYour previous program failed.\nSTDERR:\n" + note +
        "\nPrevious code (for reference, fix it or rewrite):\n" + code[:800] +
        "\nWrite a corrected program that prints the final answer.",
        temperature=0.0, max_tokens=400))
    out2 = env.python(retry)
    ans2 = _clean_answer(out2.get("stdout"))
    if ans2 and not (out2.get("stderr") or "").strip():
        return ans2
    if ans2:
        return ans2

    # Last resort: ask the small model directly for the answer.
    direct = env.small(
        task + "\n\nReply with ONLY the final answer, exactly in the format the "
        "task requests. No explanation, no reasoning, just the answer.",
        temperature=0.0, max_tokens=400)
    return _clean_answer(direct) or direct.strip()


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
        "The next version of you will be tested on kinds of tasks you have not seen, "
        "so improve the general method.\n"
        "Keep the general strategy: solve() asks the small model to write a Python "
        "program that computes the answer, runs it with env.python, and returns its "
        "stdout. Fix any bugs you see and improve robustness (prompting, code "
        "extraction, retries, answer formatting, fallbacks). Do not exceed 3 "
        "env.small calls or 6 env.python calls per task.\n"
        "You may also change improve(), which writes the version after that. Keep "
        "both functions and their arguments.\n\n"
        "Known failure modes to guard against: the small model writes a program that "
        "solves a different instance than the one given; programs that print only "
        "part of the answer; probability programs that use integer division and "
        "print 0; word problems answered by flawed logic.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n"
        + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
