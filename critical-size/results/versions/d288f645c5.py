
"""Version 2. solve() now uses candidate voting: a generated Python script and a
direct answer from the small model, with a third judging call when they disagree."""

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
    """Pull the most plausible runnable Python snippet out of a model reply."""
    if not reply:
        return None
    candidates = []
    if "```" in reply:
        parts = reply.split("```")
        for i in range(1, len(parts), 2):
            block = parts[i]
            if block.startswith("python"):
                block = block[6:]
            block = block.strip("\n")
            if block.strip():
                candidates.append(block)
    # whole reply as last resort (model may have emitted bare code)
    candidates.append(reply.strip())
    for c in candidates:
        try:
            compile(c, "task.py", "exec")
        except (SyntaxError, ValueError):
            continue
        return c
    return None


def _norm(s):
    return " ".join(s.strip().split()).rstrip(".").lower()


def solve(task, env):
    """
    General method: get two independent candidate answers
      1) a Python program written by env.small, executed with env.python
      2) a direct answer from env.small
    If they agree, return it. If they disagree, spend the last small call
    asking the model to judge between the two candidates.
    """
    calls = 0

    def small(prompt):
        nonlocal calls
        if calls >= 3:
            return None
        calls += 1
        try:
            return env.small(prompt, temperature=0.0, max_tokens=400)
        except Exception:
            return None

    # --- Candidate 1: generated program ---
    code_reply = small(
        task + "\n\n"
        "Write a short Python program (standard library only) that computes the "
        "answer to the task above and prints EXACTLY the final answer and nothing "
        "else (no labels, no explanation). Do all reading, arithmetic, text "
        "processing, ciphers, and logic in the program rather than in your head."
    )
    code_ans = None
    code = _extract_code(code_reply)
    if code is not None:
        try:
            result = env.python(code)
            err = result.get("stderr") or ""
            out = (result.get("stdout") or "").strip()
            if out and not err.strip():
                code_ans = out
        except Exception:
            code_ans = None

    # --- Candidate 2: direct answer ---
    direct_reply = small(
        "Task:\n" + task + "\n\n"
        "Think briefly, then reply with ONLY the final answer, nothing else."
    )
    direct_ans = direct_reply.strip() if direct_reply else None
    # strip stray code fences the small model sometimes wraps answers in
    if direct_ans:
        d = direct_ans
        if "```" in d:
            chunks = [c.strip() for c in d.split("```") if c.strip()]
            if chunks:
                d = chunks[-1]
                if d.startswith("python"):
                    d = d[6:].strip()
        direct_ans = d.strip() or None

    # --- Decide ---
    if code_ans and direct_ans:
        if _norm(code_ans) == _norm(direct_ans):
            return code_ans
        judge = small(
            "Task:\n" + task + "\n\n"
            "Two candidate answers were produced:\n"
            "A: " + code_ans + "\n"
            "B: " + direct_ans + "\n\n"
            "Work out the correct answer carefully, then reply with ONLY the "
            "correct final answer (it may be A, B, or something else)."
        )
        if judge:
            j = judge.strip()
            if _norm(j) == _norm(code_ans):
                return code_ans
            if _norm(j) == _norm(direct_ans):
                return direct_ans
            if j:
                return j
        return direct_ans
    if code_ans:
        return code_ans
    if direct_ans:
        return direct_ans
    return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )

    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, "
        "so improve the general method.\n"
        "You may also change improve(), which writes the version after that. "
        "Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nStrategy notes: the current solve() already generates a Python program and "
        "a direct answer and votes between them (with a judging call on disagreement). "
        "Keep that structure. Improve robustness: code extraction from messy replies, "
        "handling stderr/empty stdout, answer normalization (whitespace, trailing "
        "punctuation, stray fences), and make sure the small model is always asked to "
        "print/reply with ONLY the final answer. Consider when executing the generated "
        "program twice or feeding program output back helps, within the budgets "
        "(3 small calls, 6 python runs per task).\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
