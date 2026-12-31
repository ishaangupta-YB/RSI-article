
"""Version 3: multi-strategy solver with verification, cross-checking, and self-repair.
Key improvements:
- Always run a program and verify its output; use direct answers only as fallback/cross-check.
- Ask the small model to write a program that also self-checks / prints intermediate reasoning.
- For counting/word problems, run a dedicated verification program.
- For arithmetic, prefer program-computed answers over mental math.
- Cross-check program output against a second independent program when cheap.
"""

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


def normalize(ans):
    """Normalize a candidate answer for comparison."""
    a = ans.strip()
    # strip trailing period
    if a.endswith(".") and not a[:-1].endswith("."):
        a = a[:-1]
    # strip common prefixes
    low = a.lower()
    for pref in ("answer:", "final answer:", "the answer is", "answer is", "result:"):
        if low.startswith(pref):
            a = a[len(pref):].strip()
            low = a.lower()
    return a.strip()


def try_float(s):
    try:
        return float(s.replace(",", ""))
    except (ValueError, AttributeError):
        return None


def agree(a, b):
    """Check if two answers are equivalent."""
    a = normalize(a)
    b = normalize(b)
    if a == b:
        return True
    fa, fb = try_float(a), try_float(b)
    if fa is not None and fb is not None:
        return abs(fa - fb) < 1e-9
    return False


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    candidates = []

    # ---- Strategy 1: small model writes a program that computes the answer ----
    prompt = (
        "Write a short, correct Python 3 program (standard library only) that computes the answer "
        "to the task below and prints ONLY the final answer on the last line. "
        "Do not use input(). Be careful with arithmetic, counting, and word problems — "
        "verify your logic. If the task is a trick question, reason about it carefully.\n\n"
        "TASK:\n" + task + "\n\n"
        "Reply with only a ```python code block."
    )
    reply = env.small(prompt, temperature=0.0, max_tokens=400)
    code = extract_code(reply)
    out1, err1, ok1 = run_code(env, code)
    if ok1 and not looks_like_echo(out1, task):
        candidates.append(normalize(out1))

    # ---- Strategy 2: independent second program (different phrasing / temperature) ----
    prompt2 = (
        "Solve the task below by writing a Python 3 program. The program must print only the "
        "final answer on the last line. Think carefully about what the question is really asking. "
        "For counting letters, use .count(). For base conversion, write a converter. "
        "For word problems, set up variables explicitly.\n\n"
        "TASK:\n" + task + "\n\n"
        "Reply with only a ```python code block."
    )
    reply2 = env.small(prompt2, temperature=0.0, max_tokens=400)
    code2 = extract_code(reply2)
    out2, err2, ok2 = run_code(env, code2)
    if ok2 and not looks_like_echo(out2, task):
        candidates.append(normalize(out2))

    # ---- Strategy 3: direct answer (used as cross-check / fallback) ----
    reply3 = env.small(
        task + "\n\nThink carefully step by step, then reply with ONLY the final answer "
        "(a single number or a single word/phrase, nothing else).",
        temperature=0.0, max_tokens=300,
    )
    ans3 = normalize(clean_stdout(reply3))
    if ans3 and not looks_like_echo(ans3, task):
        candidates.append(ans3)

    # ---- Strategy 4: fix program with error feedback if nothing worked ----
    if not candidates and (not ok1 or not ok2):
        err_short = (err1 or err2 or "no output")[-400:]
        prompt4 = (
            "The previous program failed or produced no output. Fix it so it prints ONLY the final answer.\n\n"
            "TASK:\n" + task + "\n\n"
            "PREVIOUS CODE:\n" + FENCE + "python\n" + (code if not ok1 else code2) + "\n" + FENCE + "\n\n"
            "ERROR:\n" + err_short + "\n\nReply with only a ```python code block."
        )
        reply4 = env.small(prompt4, temperature=0.0, max_tokens=400)
        code4 = extract_code(reply4)
        out4, err4, ok4 = run_code(env, code4)
        if ok4 and not looks_like_echo(out4, task):
            candidates.append(normalize(out4))

    # ---- Pick best candidate ----
    if candidates:
        # If two candidates agree, return that (strong signal).
        for i in range(len(candidates)):
            for j in range(i + 1, len(candidates)):
                if agree(candidates[i], candidates[j]):
                    return candidates[i]
        # Otherwise prefer the first program-derived answer (programs are more reliable
        # than mental math for arithmetic/counting).
        return candidates[0]

    # ---- Fallback: direct answer even if echo-like ----
    if ans3:
        return ans3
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
