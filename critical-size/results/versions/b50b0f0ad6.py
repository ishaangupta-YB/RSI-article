
"""Version 2: ask the small model to write a program, run it, and verify/sanity-check the result.
Uses multiple strategies and cross-checks to improve general correctness."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]


def extract_code(reply):
    """Pull a python code block out of a small-model reply (or the whole reply)."""
    if FENCE in reply:
        parts = reply.split(FENCE + "python")
        if len(parts) > 1:
            return parts[1].split(FENCE, 1)[0]
        parts = reply.split(FENCE)
        if len(parts) >= 3:
            return parts[1]
    return reply.strip()


def clean_stdout(s):
    """Take the last non-empty line of stdout as the answer."""
    lines = [ln.strip() for ln in s.strip().splitlines() if ln.strip()]
    return lines[-1] if lines else ""


def run_code(env, code):
    """Run code, return (stdout_last_line, stderr, ok)."""
    try:
        compile(code, "prog.py", "exec")
    except (SyntaxError, ValueError) as e:
        return "", str(e), False
    res = env.python(code)
    out = clean_stdout(res.get("stdout", "") or "")
    err = (res.get("stderr", "") or "").strip()
    return out, err, (bool(out) and not err)


def looks_like_echo(ans, task):
    """Detect answers that just echo part of the task text (a common failure)."""
    if not ans:
        return True
    a = ans.strip().lower()
    t = task.lower()
    if a in t and len(a) > 3:
        # If the answer is a phrase lifted verbatim from the task, it's likely wrong
        # unless it's a short single token like a number or a name.
        if " " in a:
            return True
    return False


def numeric_plausible(ans):
    """Basic sanity: if answer is numeric, it should parse."""
    try:
        float(ans.replace(",", ""))
        return True
    except ValueError:
        return False


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    candidates = []

    # ---- Strategy 1: small model writes a program ----
    prompt = (
        "Write a short, correct Python 3 program (standard library only) that computes the answer "
        "to the task below and prints ONLY the final answer on the last line. "
        "Do not use input(). Be careful with arithmetic and counting — verify your logic.\n\n"
        "TASK:\n" + task + "\n\n"
        "Reply with only a ```python code block."
    )
    reply = env.small(prompt, temperature=0.0, max_tokens=400)
    code = extract_code(reply)
    out1, err1, ok1 = run_code(env, code)
    if ok1 and not looks_like_echo(out1, task):
        candidates.append(out1)

    # ---- Strategy 2: small model answers directly ----
    reply2 = env.small(
        task + "\n\nThink carefully step by step, then reply with ONLY the final answer "
        "(a single number or a single word/phrase, nothing else).",
        temperature=0.0, max_tokens=300,
    )
    ans2 = clean_stdout(reply2)
    # strip common prefixes
    for pref in ("answer:", "final answer:", "the answer is", "answer is"):
        if ans2.lower().startswith(pref):
            ans2 = ans2[len(pref):].strip()
    ans2 = ans2.strip().strip(".")
    if ans2 and not looks_like_echo(ans2, task):
        candidates.append(ans2)

    # ---- Strategy 3: fix program with error feedback ----
    if not ok1:
        err_short = (err1 or "no output")[-400:]
        prompt3 = (
            "The previous program failed or produced no output. Fix it so it prints ONLY the final answer.\n\n"
            "TASK:\n" + task + "\n\n"
            "PREVIOUS CODE:\n" + FENCE + "python\n" + code + "\n" + FENCE + "\n\n"
            "ERROR:\n" + err_short + "\n\nReply with only a ```python code block."
        )
        reply3 = env.small(prompt3, temperature=0.0, max_tokens=400)
        code3 = extract_code(reply3)
        out3, err3, ok3 = run_code(env, code3)
        if ok3 and not looks_like_echo(out3, task):
            candidates.append(out3)

    # ---- Pick best candidate ----
    if candidates:
        # Prefer a numeric answer if multiple exist and agree; else first non-echo.
        # If two candidates agree, return that.
        from collections import Counter
        counts = Counter(c.strip() for c in candidates)
        best, n = counts.most_common(1)[0]
        if n >= 2:
            return best
        return candidates[0]

    # ---- Fallback: direct answer even if echo-like ----
    if ans2:
        return ans2
    return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
