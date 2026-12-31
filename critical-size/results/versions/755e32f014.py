
"""Version 2. solve() now uses a multi-strategy pipeline: code generation + execution,
direct step-by-step reasoning, and adjudication when they disagree."""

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


def _code_block(text):
    """Extract a Python code block from a model reply."""
    if "```python" in text:
        return text.split("```python")[1].split("```")[0].strip()
    if "```" in text:
        return text.split("```")[1].split("```")[0].strip()
    return text.strip()


def _clean(s):
    return (s or "").strip().strip('"').strip("'").rstrip(".").strip()


def _run_code(env, code):
    """Run code, return stripped stdout or None."""
    try:
        r = env.python(code)
        out = (r.get("stdout") or "").strip()
        err = (r.get("stderr") or "").strip()
        if out and not err:
            return out
        return None
    except Exception:
        return None


def solve(task, env):
    """
    Multi-strategy solver:
      1. Ask the small model to write a Python program that computes and prints
         the answer in exactly the requested format; run it (with one repair retry).
      2. Ask the small model to reason step by step and state a final answer.
      3. If the two disagree, spend the last call adjudicating between them.
    Code execution is trusted for arithmetic/formatting; adjudication resolves
    cases where the program misread the task or the model miscomputed.
    """
    code_ans = None
    direct_ans = None

    # --- Strategy 1: write and run a program ---
    code_prompt = (
        "Task: " + task + "\n\n"
        "Write a short Python 3 program (standard library only) that computes the answer "
        "and prints it.\n"
        "Requirements for the program:\n"
        "- Print EXACTLY ONE line: the final answer, nothing else (no labels, no explanation).\n"
        "- Format the answer exactly as the task requests: include units/currency only if "
        "the task says to; for negative hexadecimal print a leading minus sign and 0x "
        "prefix (e.g. -0xbc6); match the capitalization and style of the examples in the task.\n"
        "- Read the task very carefully: watch for trick wording and who is counting what.\n"
        "- Ciphers, decoding, counting, and logic puzzles can also be solved in code "
        "(e.g. brute-force all 26 Caesar shifts and pick the shift that produces real words).\n"
        "- Avoid floating point when the answer should be an integer.\n"
        "Reply with the program in a ```python block."
    )
    try:
        code = _code_block(env.small(code_prompt, temperature=0.0))
        out = _run_code(env, code)
        if out is None:
            # One repair attempt, feeding back any error/empty output.
            fix = env.small(
                "This Python program:\n\n" + code +
                "\n\ndid not correctly solve this task (it crashed or printed nothing "
                "or printed extra text):\n" + task +
                "\n\nReturn a corrected complete program in a ```python block that "
                "prints exactly one line: the final answer.",
                temperature=0.0)
            out = _run_code(env, _code_block(fix))
        if out:
            lines = [l for l in out.splitlines() if l.strip()]
            if lines:
                code_ans = lines[-1].strip()
    except Exception:
        pass

    # --- Strategy 2: direct step-by-step reasoning ---
    try:
        d = env.small(
            "Task: " + task +
            "\n\nThink step by step carefully, watching for trick wording. "
            "Then on the last line write exactly: FINAL ANSWER: <the answer>",
            temperature=0.0)
        found = None
        for line in d.strip().splitlines():
            if line.upper().lstrip().startswith("FINAL ANSWER:"):
                found = line.split(":", 1)[1].strip()
        if not found:
            lines = [l for l in d.strip().splitlines() if l.strip()]
            found = lines[-1].strip() if lines else ""
        if _clean(found):
            direct_ans = _clean(found)
    except Exception:
        pass

    # --- Decision ---
    if code_ans and direct_ans:
        if _clean(code_ans) == _clean(direct_ans):
            return _clean(code_ans)
        # Disagreement: spend the final call adjudicating.
        try:
            j = env.small(
                "Task: " + task +
                "\n\nTwo candidate answers were produced:\nA) " + code_ans +
                "\nB) " + direct_ans +
                "\nWork out the correct answer and reply with ONLY the correct answer, "
                "formatted exactly as the task requests.",
                temperature=0.0)
            lines = [l for l in j.strip().splitlines() if l.strip()]
            if lines:
                cand = _clean(lines[-1])
                if cand:
                    if cand.upper() in ("A", "B"):
                        return code_ans if cand.upper() == "A" else direct_ans
                    return cand
        except Exception:
            pass
        return _clean(code_ans) or code_ans
    if code_ans:
        return _clean(code_ans) or code_ans
    if direct_ans:
        return direct_ans
    # Last resort: plain ask.
    try:
        return _clean(env.small(task + "\n\nReply with only the final answer.", temperature=0.0)) or ""
    except Exception:
        return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong)
    hist = ""
    for h in report.get("history", [])[-3:]:
        hist += "\nATTEMPT score=" + str(h.get("score")) + " accepted=" + str(h.get("accepted"))

    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, "
        "so improve the general method, not just the listed cases.\n"
        "You may also change improve(), which writes the version after that. "
        "Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n"
        + ("PREVIOUS ATTEMPTS:" + hist if hist else "")
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nStrategy notes:\n"
        "- solve() has at most 3 env.small calls and 6 env.python calls per task; use them wisely.\n"
        "- env.small is unreliable at arithmetic and spelling but decent at writing short Python: "
        "prefer executing a generated program for anything computational, and be very explicit "
        "about output formatting (0x prefixes, minus signs, units, capitalization).\n"
        "- Keep a fallback path that reasons step by step, and adjudicate when the two paths disagree.\n"
        "- extract() must be able to recover your file from your reply; keep the reply in one "
        "```python block containing the complete file.\n\n"
        + "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
