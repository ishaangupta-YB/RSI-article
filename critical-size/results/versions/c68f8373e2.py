
"""Version 3: stronger verification, self-checking programs, and better fallbacks."""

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
        if " " in a:
            return True
    return False


def looks_like_garbage(ans):
    """Detect obviously wrong answers like '12345' or single digits when a fraction/list expected."""
    if not ans:
        return True
    a = ans.strip()
    if a in ("12345", "0", "1", "-1", "none", "null", "n/a"):
        return True
    return False


def numeric_plausible(ans):
    try:
        float(ans.replace(",", ""))
        return True
    except ValueError:
        return False


def strip_prefix(ans):
    for pref in ("answer:", "final answer:", "the answer is", "answer is", "result:"):
        if ans.lower().startswith(pref):
            ans = ans[len(pref):].strip()
    return ans.strip().strip(".").strip()


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    candidates = []
    tl = task.lower()

    # Detect task type for tailored prompting
    is_list = ("comma-separated" in tl or "list of words" in tl or
               "reverse this list" in tl or "comma separated" in tl)
    is_fraction = ("fraction" in tl or "probability" in tl or "odds" in tl)
    is_counting = ("how many" in tl or "count" in tl or "total" in tl)
    is_cipher = ("caesar" in tl or "cipher" in tl or "decrypt" in tl or "encrypt" in tl)

    # ---- Strategy 1: small model writes a program (most reliable) ----
    hint = ""
    if is_fraction:
        hint = " Use fractions.Fraction for exact arithmetic. Output as 'num/den'."
    elif is_list:
        hint = " Split the list on commas, strip whitespace, and rejoin with ', '."
    elif is_cipher:
        hint = " Try all 26 Caesar shifts and pick the one that produces readable English (most common English words)."
    elif is_counting:
        hint = " Be careful with the count — double-check each item."

    prompt = (
        "Write a short, correct Python 3 program (standard library only) that computes the answer "
        "to the task below and prints ONLY the final answer on the last line. "
        "Do not use input(). Be careful with arithmetic and counting — verify your logic." + hint + "\n\n"
        "TASK:\n" + task + "\n\n"
        "Reply with only a ```python code block."
    )
    reply = env.small(prompt, temperature=0.0, max_tokens=400)
    code = extract_code(reply)
    out1, err1, ok1 = run_code(env, code)
    if ok1 and not looks_like_echo(out1, task) and not looks_like_garbage(out1):
        candidates.append(out1)

    # ---- Strategy 2: self-checking program (asks model to verify its own answer) ----
    if not candidates or len(candidates) == 0:
        prompt_check = (
            "Write a Python 3 program that solves the task AND includes an assertion/print that verifies "
            "the answer. Print ONLY the final answer on the last line.\n\n"
            "TASK:\n" + task + "\n\n"
            "Reply with only a ```python code block."
        )
        reply_c = env.small(prompt_check, temperature=0.0, max_tokens=400)
        code_c = extract_code(reply_c)
        out_c, err_c, ok_c = run_code(env, code_c)
        if ok_c and not looks_like_echo(out_c, task) and not looks_like_garbage(out_c):
            candidates.append(out_c)

    # ---- Strategy 3: direct answer ----
    reply2 = env.small(
        task + "\n\nThink carefully step by step, then reply with ONLY the final answer "
        "(a single number, fraction, or short phrase, nothing else).",
        temperature=0.0, max_tokens=300,
    )
    ans2 = strip_prefix(clean_stdout(reply2))
    if ans2 and not looks_like_echo(ans2, task) and not looks_like_garbage(ans2):
        candidates.append(ans2)

    # ---- Strategy 4: fix program with error feedback ----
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
        if ok3 and not looks_like_echo(out3, task) and not looks_like_garbage(out3):
            candidates.append(out3)

    # ---- Pick best candidate ----
    if candidates:
        from collections import Counter
        counts = Counter(c.strip() for c in candidates)
        best, n = counts.most_common(1)[0]
        if n >= 2:
            return best
        return candidates[0]

    # ---- Fallback ----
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
