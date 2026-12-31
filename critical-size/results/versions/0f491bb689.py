
"""Version 2: verify candidate answers by running code, cross-check, and use multiple strategies."""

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


def extract_code(reply):
    """Pull a python code block out of a model reply (loose)."""
    if FENCE + "python" in reply:
        body = reply.split(FENCE + "python", 1)[1]
        if FENCE in body:
            body = body.split(FENCE, 1)[0]
        return body.strip()
    if FENCE in reply:
        body = reply.split(FENCE, 1)[1]
        if FENCE in body:
            body = body.split(FENCE, 1)[0]
        return body.strip()
    return reply.strip()


def run_py(env, code, stdin=""):
    """Run code with env.python, returning (ok, stdout, stderr)."""
    try:
        r = env.python(code, stdin)
    except Exception as e:  # noqa
        return False, "", str(e)
    out = (r.get("stdout") or "").strip()
    err = (r.get("stderr") or "").strip()
    return (not err), out, err


def _clean(ans):
    """Normalize a candidate answer string."""
    if ans is None:
        return None
    s = str(ans).strip()
    if len(s) >= 2 and s[0] == s[-1] and s[0] in "\"'":
        s = s[1:-1].strip()
    return s


def _last_line(text):
    lines = [l.strip() for l in text.strip().splitlines() if l.strip()]
    return lines[-1] if lines else ""


def _looks_like_answer(s):
    """Heuristic: is this a plausible final answer rather than an explanation?"""
    if not s:
        return False
    s = s.strip()
    if len(s) > 200:
        return False
    # Reject lines that are clearly prose sentences.
    if s.endswith(".") and " " in s and len(s.split()) > 6:
        return False
    return True


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    candidates = []  # list of (answer, source_tag)

    # ---------- Strategy A: write a program that computes the answer ----------
    prompt_a = (
        "Write a short, correct Python 3 program that prints the answer to the "
        "problem below. The program must read nothing from stdin and print only "
        "the final answer (no explanation, no extra text). Use the standard "
        "library only. Prefer computing the answer programmatically over "
        "hard-coding it, and be careful with arithmetic, string counting, "
        "bit manipulation, and word problems.\n\n"
        "PROBLEM:\n" + task + "\n\n"
        "Reply with only the Python program in one ```python code block."
    )
    reply_a = env.small(prompt_a, temperature=0.0, max_tokens=400)
    code_a = extract_code(reply_a)
    ok_a, out_a, err_a = run_py(env, code_a)
    if ok_a and out_a:
        ans_a = _clean(_last_line(out_a))
        if ans_a:
            candidates.append((ans_a, "program"))

    # ---------- Strategy B: ask for a direct answer ----------
    prompt_b = (
        "Solve the problem below carefully. Think step by step, then on the "
        "last line output exactly the final answer with no extra words.\n\n"
        "PROBLEM:\n" + task + "\n\n"
        "End your reply with a line of the form:\nANSWER: <final answer>"
    )
    reply_b = env.small(prompt_b, temperature=0.0, max_tokens=400)
    ans_b = None
    if "ANSWER:" in reply_b:
        ans_b = _clean(reply_b.rsplit("ANSWER:", 1)[1].splitlines()[0])
    elif reply_b.strip():
        ans_b = _clean(_last_line(reply_b))
    if ans_b and _looks_like_answer(ans_b):
        candidates.append((ans_b, "direct"))

    # ---------- Strategy C: verify / fix the program ----------
    # If we have a program answer and a direct answer that disagree, or the
    # program failed, ask the model to review and correct.
    need_fix = (not ok_a) or (not out_a) or (
        ans_b and candidates and candidates[0][0] != ans_b
    )

    if need_fix and len(candidates) < 2:
        prompt_c = (
            "The following Python program was meant to solve the problem but "
            "may be wrong.\n\nPROBLEM:\n" + task + "\n\nPROGRAM:\n" + code_a +
            "\n\nSTDERR:\n" + err_a + "\nSTDOUT:\n" + out_a +
            "\n\nWrite a corrected Python 3 program that prints only the final "
            "answer. Reply with only the program in one ```python code block."
        )
        reply_c = env.small(prompt_c, temperature=0.0, max_tokens=400)
        code_c = extract_code(reply_c)
        ok_c, out_c, err_c = run_py(env, code_c)
        if ok_c and out_c:
            ans_c = _clean(_last_line(out_c))
            if ans_c:
                candidates.append((ans_c, "fixed_program"))

    # ---------- Choose the best candidate ----------
    # Prefer agreement between strategies; otherwise prefer a program answer
    # that ran cleanly (programs are more reliable than mental math).
    if not candidates:
        return ""

    # If two candidates agree, take that.
    answers = [c[0] for c in candidates]
    for a in answers:
        if answers.count(a) >= 2:
            return a

    # Prefer program-derived answers (they were actually executed).
    for a, tag in candidates:
        if tag in ("program", "fixed_program"):
            return a

    # Fall back to the direct answer.
    return candidates[0][0]


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:5]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, "
        "so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both "
        "functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nAnalyze WHY these failed and make the general method more robust "
        "(e.g., better program generation, verification, agreement between "
        "strategies, careful answer extraction). Reply with the complete new file "
        "in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
