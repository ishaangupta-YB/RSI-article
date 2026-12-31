
"""Version 2: multi-strategy solver with verification and self-consistency."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        # Fall back to any fenced block.
        if FENCE in reply:
            body = reply.split(FENCE, 1)[1]
            if FENCE in body:
                body = body.split(FENCE, 1)[0]
            return body
        return reply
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
    if reply is None:
        return ""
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


def _clean(ans):
    """Normalize a candidate answer string."""
    if ans is None:
        return None
    s = str(ans).strip()
    if len(s) >= 2 and s[0] == s[-1] and s[0] in "\"'":
        s = s[1:-1].strip()
    return s


def _looks_like_answer(s):
    """Reject obvious non-answers (empty, tracebacks, prose)."""
    if not s:
        return False
    low = s.lower()
    if "traceback" in low or "error" in low and len(s) > 40:
        return False
    return True


def _run(env, code, stdin=""):
    """Run code via env.python, return (ok, stdout, stderr)."""
    if not code or not code.strip():
        return False, "", "empty program"
    try:
        r = env.python(code, stdin)
    except Exception as e:  # noqa
        return False, "", str(e)
    out = (r.get("stdout") or "").strip()
    err = (r.get("stderr") or "").strip()
    return (not err), out, err


def _final_line(out):
    """Take the last non-empty line of stdout as the answer."""
    if not out:
        return ""
    lines = [ln.strip() for ln in out.strip().splitlines() if ln.strip()]
    return lines[-1] if lines else ""


def _program_prompt(task, extra=""):
    return (
        "Write a short, correct Python 3 program that prints the answer to the "
        "problem below. The program must read nothing from stdin and print only "
        "the final answer (no explanation, no extra text). Use the standard "
        "library only. Compute the answer programmatically rather than guessing; "
        "be careful with arithmetic, bit operations, base conversion, "
        "probability (return a reduced fraction like 12/35 when asked), and "
        "counting problems. If the problem asks for a specific format (e.g. a "
        "hex value like 0x1a2b, a fraction, a single integer), print exactly "
        "that format.\n\n"
        "PROBLEM:\n" + task + "\n" + extra + "\n"
        "Reply with only the Python program in one ```python code block."
    )


def _answer_prompt(task):
    return (
        "Solve the problem below carefully. Think step by step, then on the "
        "last line output exactly the final answer with no extra words. "
        "Respect any requested format (fraction, hex, integer, word).\n\n"
        "PROBLEM:\n" + task + "\n\n"
        "End your reply with a line of the form:\nANSWER: <final answer>"
    )


def _parse_answer(reply):
    if not reply:
        return None
    if "ANSWER:" in reply:
        tail = reply.rsplit("ANSWER:", 1)[1]
        line = tail.strip().splitlines()[0] if tail.strip() else ""
        return _clean(line)
    lines = [ln.strip() for ln in reply.strip().splitlines() if ln.strip()]
    return _clean(lines[-1]) if lines else None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    candidates = []  # list of (answer, source_rank)

    # --- Strategy 1: program, temperature 0 ---
    code1 = ""
    out1 = ""
    err1 = ""
    try:
        reply1 = env.small(_program_prompt(task), temperature=0.0, max_tokens=400)
        code1 = extract_code(reply1)
        ok, out1, err1 = _run(env, code1)
        if ok and out1:
            ans = _clean(_final_line(out1))
            if _looks_like_answer(ans):
                candidates.append((ans, 0))
    except Exception:
        pass

    # --- Strategy 2: direct reasoning answer ---
    try:
        reply2 = env.small(_answer_prompt(task), temperature=0.0, max_tokens=400)
        ans2 = _parse_answer(reply2)
        if ans2 and _looks_like_answer(ans2):
            candidates.append((ans2, 1))
    except Exception:
        pass

    # --- Strategy 3: fix the program (or write a second program) ---
    try:
        extra = ""
        if code1:
            extra = (
                "\nA previous program failed or was uncertain.\n"
                "PREVIOUS PROGRAM:\n" + code1 + "\n"
                "STDERR:\n" + err1 + "\nSTDOUT:\n" + out1 + "\n"
                "Write a corrected program.\n"
            )
        reply3 = env.small(_program_prompt(task, extra), temperature=0.0,
                           max_tokens=400)
        code3 = extract_code(reply3)
        ok3, out3, err3 = _run(env, code3)
        if ok3 and out3:
            ans3 = _clean(_final_line(out3))
            if _looks_like_answer(ans3):
                candidates.append((ans3, 2))
    except Exception:
        pass

    if not candidates:
        # Last resort: return whatever stdout we had.
        return _clean(out1) if out1 else ""

    # Prefer a program-produced answer when two independent strategies agree,
    # otherwise take the highest-ranked (lowest rank number) candidate.
    counts = {}
    for ans, _ in candidates:
        counts[ans] = counts.get(ans, 0) + 1
    agreeing = [a for a, c in counts.items() if c >= 2]
    if agreeing:
        # Among agreeing answers, pick the one with the best (lowest) rank.
        best = min(agreeing, key=lambda a: min(r for x, r in candidates if x == a))
        return best
    candidates.sort(key=lambda t: t[1])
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
        + "\n\nFocus on general robustness: verify programs actually run, prefer "
        "programmatic computation over guessing, respect requested output formats, "
        "and combine multiple strategies with agreement checks. "
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
