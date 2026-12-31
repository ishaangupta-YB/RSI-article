
"""Version 2: solve() tries local deterministic handlers for simple string/list
tasks, then has the small model write a Python program (run with env.python),
retrying once with the error message if the program crashed, and finally falls
back to asking the small model directly. Never trusts the small model's mental
arithmetic."""


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    fence = "`" * 3
    parts = reply.split(fence + "python")[1:]
    if not parts:
        raise ValueError("no file in the reply")
    blocks = [(fence + "python").join(parts).rsplit(fence, 1)[0]] + [
        p.split(fence, 1)[0] for p in parts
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
    """Pull a runnable Python program out of a model reply."""
    fence = "`" * 3
    if fence in reply:
        parts = reply.split(fence)
        for i in range(1, len(parts), 2):
            b = parts[i]
            if b.startswith("python"):
                b = b[len("python"):]
            b = b.strip("\n").strip()
            try:
                compile(b, "prog.py", "exec")
                return b
            except (SyntaxError, ValueError):
                continue
    r = reply.strip()
    if r.startswith(fence):
        r = r.lstrip(fence)
        if r.startswith("python"):
            r = r[len("python"):]
        r = r.rsplit(fence, 1)[0]
    try:
        compile(r, "prog.py", "exec")
        return r
    except (SyntaxError, ValueError):
        return None


def local_answer(task):
    """Handle a few simple, fully deterministic task shapes without any model."""
    t = task.strip()
    m = re.search(r"(?is)spell\s+(?:this|the)?\s*word\s+backward[^:]*:\s*([A-Za-z]+)\s*$", t)
    if m:
        return m.group(1)[::-1]
    m = re.search(r"(?is)reverse\s+this\s+list\s+of\s+words[^:]*:\s*(.+)", t)
    if m:
        words = [w.strip() for w in m.group(1).split(",") if w.strip()]
        if len(words) >= 2:
            return ", ".join(reversed(words))
    m = re.search(r"(?is)reverse\s+(?:the\s+)?(?:string|word)\s+[\"']?([A-Za-z0-9]+)[\"']?", t)
    if m:
        return m.group(1)[::-1]
    m = re.search(
        r"(?is)minimum\s+number\s+of\s+(?:character\s+)?swaps\s+to\s+make\s+"
        r"(?:it|the\s+(?:following\s+)?binary\s+string)\s+alternating.*?([01]{4,})",
        t,
    )
    if m:
        s = m.group(1)
        n = len(s)
        ones = s.count("1")
        if abs(ones - (n - ones)) > 1:
            return "-1"
        best = None
        for start in ("0", "1"):
            mism = 0
            for i, c in enumerate(s):
                want = start if i % 2 == 0 else ("1" if start == "0" else "0")
                if c != want:
                    mism += 1
            if s.count("0") == (n + 1) // 2 if start == "0" else s.count("0") == n // 2:
                cand = mism // 2
                if best is None or cand < best:
                    best = cand
        return str(best if best is not None else -1)
    return None


def run_program(task, env, extra=""):
    """Ask the small model for a program, run it.
    Returns (answer_or_None, error_message_or_None)."""
    prompt = (
        "Write a short Python 3 program (standard library only, no input(), "
        "no files, no randomness unless the task demands it) that solves this "
        "task and prints ONLY the final answer on one line - no explanation, "
        "no labels, no code fences.\n\nTASK:\n" + task + "\n\n"
        "Rules:\n"
        "- Copy every piece of data (numbers, strings, lists) from the TASK "
        "text into the program as literals, exactly as written. Do the "
        "arithmetic, counting, searching or simulation in Python; never do "
        "math in your head.\n"
        "- The program must always print exactly one final answer line.\n"
        "- Match the requested output format exactly: if the task asks for a "
        "hex value print it like 0x1f (with 0x, lowercase); a negative result "
        "gets a minus sign (e.g. -0x3), never two's-complement; reduced "
        "fractions like 3/4; plain numbers without commas or labels; words "
        "and comma-separated lists exactly as specified (mind spacing after "
        "commas).\n"
        + extra
    )
    code = extract_code(env.small(prompt, temperature=0.0, max_tokens=400))
    if not code:
        return None, "no runnable code in reply"
    try:
        r = env.python(code)
    except Exception as e:
        return None, "runner error: %s" % e
    err = (r.get("stderr") or "").strip()
    out = (r.get("stdout") or "").strip()
    lines = [ln.strip() for ln in out.splitlines() if ln.strip()] if out else []
    if not lines:
        return None, err or "no output"
    return lines[-1], None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    ans = local_answer(task)
    if ans is not None:
        return ans
    ans, err = run_program(task, env)
    if ans is not None:
        return ans
    # Retry the program, showing what went wrong.
    ans, err2 = run_program(
        task, env,
        extra="NOTE: your previous attempt failed with: "
              + (err or err2 or "unknown error")[:300]
              + " Fix the bug, double-check the logic and the required output "
                "format, and make sure the program always prints the answer.",
    )
    if ans is not None:
        return ans
    # Fallback: ask the small model directly.
    return env.small(
        task + "\n\nReply with only the final answer, exactly in the format "
               "the task requests, with no explanation.",
        temperature=0.0, max_tokens=400,
    )


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: "
        + str(r["got"]) for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, "
        "so improve the general method.\n"
        "The current solve() uses local handlers for simple string/list tasks, then "
        "asks a small model to write a Python program, runs it with env.python "
        "(retrying once with the error message if it crashed), and falls back to "
        "asking the small model directly. Keep that strength (never trust the small "
        "model's mental arithmetic), but fix whatever made tasks below fail: wrong "
        "output format, program errors, bad code extraction, or tasks that need a "
        "different strategy.\n"
        "You may also change improve(), which writes the version after that. Keep both "
        "functions and their arguments. Limits per task: at most 3 env.small calls "
        "(400 tokens each), at most 6 env.python runs.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n"
        + cases
        + "\n\nReply with the complete new file in one " + "`" * 3 + "python code block."
    )
    return extract(env.big(prompt))
