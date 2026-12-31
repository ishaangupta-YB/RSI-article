
"""Version 2. solve() now uses an ensemble: a generated Python script plus a
direct answer from the small model, with adjudication when they disagree.
Adds format fixing (0x prefixes, integer floats) and better code-gen prompts."""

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
    if FENCE + "python" in reply:
        try:
            return reply.split(FENCE + "python")[1].split(FENCE)[0].strip()
        except IndexError:
            pass
    # try any fenced block
    if FENCE in reply:
        chunks = reply.split(FENCE)
        for i in range(1, len(chunks), 2):
            c = chunks[i]
            if c.startswith("python"):
                c = c[len("python"):]
            if c.strip() and ("print" in c):
                return c.strip()
    if "print" in reply:
        return reply.strip()
    return None


def _fix_format(task, ans):
    ans = ans.strip().strip("`").strip()
    if len(ans) >= 2 and ans[0] == ans[-1] and ans[0] in "\"'":
        ans = ans[1:-1].strip()
    low = task.lower()
    # integral floats -> ints (e.g. -65.0 -> -65)
    if ans.lstrip("-").replace(".", "", 1).isdigit() and "." in ans:
        try:
            f = float(ans)
            if f == int(f):
                ans = str(int(f))
        except ValueError:
            pass
    # hex tasks whose examples show the 0x prefix
    if "0x" in task and "hex" in low:
        body = ans.lstrip("-").lower()
        if not body.startswith("0x"):
            ans = ("-" if ans.startswith("-") else "") + "0x" + ans.lstrip("-")
    return ans


def solve(task, env):
    # --- Attempt 1: small model writes a program, we run it ---
    code_prompt = (
        "Task:\n" + task + "\n\n"
        "Write a short Python 3 program (standard library only) that computes the answer.\n"
        "Rules:\n"
        "- Print exactly one line: the final answer, formatted exactly as the task requests.\n"
        "- Integers: no decimal point, no units, no extra words, no labels.\n"
        "- If the answer should be hexadecimal, include the 0x prefix when the task's examples do.\n"
        "- For cipher tasks, decode by trying every shift/key and pick the reading that is normal English.\n"
        "- For math word problems, translate carefully and double-check signs and who pays whom.\n"
        "- For string/algorithm puzzles, implement the exact procedure described.\n"
        "Reply with only the code in a " + FENCE + "python block."
    )
    code_out = None
    try:
        reply = env.small(code_prompt, temperature=0.0, max_tokens=400)
        code = _extract_code(reply)
        if code:
            res = env.python(code)
            err = (res.get("stderr") or "").strip()
            out = (res.get("stdout") or "").strip()
            if out and not err:
                code_out = out.splitlines()[-1].strip()
    except Exception:
        pass

    # --- Attempt 2: direct answer ---
    direct = None
    try:
        d = env.small(
            "Task:\n" + task + "\n\n"
            "Think step by step silently, then reply with ONLY the final answer, "
            "formatted exactly as the task requests. No units, no explanation, no period.",
            temperature=0.0, max_tokens=200)
        lines = [l.strip() for l in d.strip().splitlines() if l.strip()]
        if lines:
            direct = lines[-1]
    except Exception:
        pass

    candidates = []
    for c in (code_out, direct):
        if c and c not in candidates:
            candidates.append(c)

    if not candidates:
        return ""
    if len(candidates) == 1:
        return _fix_format(task, candidates[0])

    # --- Attempt 3: adjudicate disagreement ---
    try:
        adj = env.small(
            "Task:\n" + task + "\n\n"
            "Two candidate answers were produced:\nA: " + candidates[0] +
            "\nB: " + candidates[1] +
            "\n\nWork out the correct answer yourself, check the required output format, "
            "and reply with ONLY the correct final answer.",
            temperature=0.0, max_tokens=200)
        lines = [l.strip() for l in adj.strip().splitlines() if l.strip()]
        if lines:
            return _fix_format(task, lines[-1])
    except Exception:
        pass

    return _fix_format(task, candidates[-1])


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + str(r["got"])
        for r in wrong)
    history = "\n".join(
        "score " + str(h.get("score", "?")) + (" (accepted)" if h.get("accepted") else "")
        for h in report.get("history", []))

    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so "
        "improve the general method. You may also change improve(), which writes the version "
        "after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n"
        + ("PREVIOUS ATTEMPTS:\n" + history + "\n" if history else "")
        + "\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nStrategy notes: the current solve() generates code AND a direct answer and "
        "adjudicates disagreements; it also fixes output formats (0x prefixes, integral floats). "
        "Diagnose why the failures above happened and improve the general method: better prompts, "
        "better fallbacks, better use of the 3 small-model calls and 6 python runs. "
        "Keep solve() robust (never raise) and make sure it always returns a string.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
