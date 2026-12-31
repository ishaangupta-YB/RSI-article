
"""Version 3: Ask the small model for a program, run it, and cross-check with a second
independent program / direct answer. Strong prompt engineering + answer normalization +
multiple sampling to reduce single-shot errors."""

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


def run_code(env, code, stdin=""):
    """Run code, return (stdout_last_line, stderr, ok)."""
    try:
        compile(code, "prog.py", "exec")
    except (SyntaxError, ValueError) as e:
        return "", str(e), False
    res = env.python(code, stdin=stdin)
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


def normalize(ans):
    """Normalize an answer string for comparison."""
    if ans is None:
        return ""
    a = ans.strip()
    # Strip common wrappers
    for pref in ("answer:", "final answer:", "the answer is", "answer is", "result:"):
        if a.lower().startswith(pref):
            a = a[len(pref):].strip()
    a = a.strip().strip(".").strip()
    # Strip surrounding quotes
    if len(a) >= 2 and a[0] == a[-1] and a[0] in "\"'":
        a = a[1:-1]
    return a


def ask_program(env, task, extra="", temperature=0.0):
    """Ask the small model to write a program, run it, return (answer, code, ok)."""
    prompt = (
        "Write a short, correct Python 3 program (standard library only) that computes the answer "
        "to the task below and prints ONLY the final answer on the last line. "
        "Do not use input(). Print exactly one value, nothing else.\n"
        "Be extremely careful with arithmetic, counting, and spelling. "
        "If the task asks for a single word or a fraction or a number, print exactly that.\n\n"
        "TASK:\n" + task + "\n\n"
        + (extra + "\n\n" if extra else "")
        + "Reply with only a ```python code block."
    )
    reply = env.small(prompt, temperature=temperature, max_tokens=400)
    code = extract_code(reply)
    out, err, ok = run_code(env, code)
    return normalize(out), code, ok, err


def ask_direct(env, task, temperature=0.0):
    """Ask the small model to answer directly."""
    prompt = (
        "TASK:\n" + task + "\n\n"
        "Solve it carefully. If it requires arithmetic, count step by step. "
        "If it asks for a single word, reply with that single word. "
        "If it asks for a fraction, reply in the form a/b reduced. "
        "Reply with ONLY the final answer, nothing else."
    )
    reply = env.small(prompt, temperature=temperature, max_tokens=300)
    return normalize(clean_stdout(reply))


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    candidates = []

    # ---- Strategy 1: program (temperature 0) ----
    out1, code1, ok1, err1 = ask_program(env, task, temperature=0.0)
    if ok1 and not looks_like_echo(out1, task):
        candidates.append(out1)

    # ---- Strategy 2: direct answer ----
    ans2 = ask_direct(env, task, temperature=0.0)
    if ans2 and not looks_like_echo(ans2, task):
        candidates.append(ans2)

    # ---- Strategy 3: fix program if it failed, else second independent program ----
    if not ok1:
        err_short = (err1 or "no output")[-300:]
        out3, code3, ok3, err3 = ask_program(
            env, task,
            extra="The previous attempt failed or printed nothing. Here is the previous code:\n"
                  + FENCE + "python\n" + code1 + "\n" + FENCE
                  + "\nError/issue: " + err_short,
            temperature=0.0,
        )
        if ok3 and not looks_like_echo(out3, task):
            candidates.append(out3)
    else:
        # Ask for a second independent program to cross-check
        out3, code3, ok3, err3 = ask_program(
            env, task,
            extra="Write a fresh, independent solution. Re-derive the result from scratch.",
            temperature=0.0,
        )
        if ok3 and not looks_like_echo(out3, task):
            candidates.append(out3)

    # ---- Pick best candidate ----
    if candidates:
        from collections import Counter
        counts = Counter(candidates)
        best, n = counts.most_common(1)[0]
        if n >= 2:
            return best
        # No agreement: prefer a program-derived answer over a direct answer
        prog_cands = [c for c in candidates if c]
        if prog_cands:
            return prog_cands[0]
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
        + "\n\nKey lessons: answers must be exactly the requested format (single word, fraction, number). "
        "Use a program to compute whenever possible; cross-check with a second program; normalize the output.\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
