
"""Version 3: more attempts, better program prompt, error-feedback retry, direct fallback."""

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
    """Pull Python code out of a model reply (handles markdown fences or raw code)."""
    if "```" in reply:
        chunks = reply.split("```")
        best = None
        for i in range(1, len(chunks), 2):
            tag = chunks[i].strip().lower()
            body = chunks[i + 1] if i + 1 < len(chunks) else ""
            if tag.startswith("python"):
                return body.strip()
            if best is None:
                best = body
        if best is not None:
            return best.strip()
    text = reply.strip()
    lines = text.splitlines()
    while len(lines) > 1 and not _looks_like_code(lines[0]):
        lines = lines[1:]
    return "\n".join(lines).strip()


def _looks_like_code(line):
    stripped = line.strip()
    if not stripped:
        return False
    if stripped.startswith(("```", "#", "Here", "Sure", "This", "The ", "Task", "TASK")):
        return False
    return ("=" in stripped or "(" in stripped or stripped.startswith(
        ("import ", "from ", "def ", "print")))


def _clean_output(out):
    """Normalize program stdout to a single answer line."""
    lines = [l.strip() for l in out.strip().splitlines() if l.strip()]
    if not lines:
        return None
    # Prefer the last line: it is most likely the final printed answer.
    return lines[-1]


def _run_code(code, env):
    """Run candidate code; return cleaned stdout if it ran cleanly, else None."""
    if not code:
        return None
    try:
        compile(code, "task.py", "exec")
    except SyntaxError:
        return None
    try:
        result = env.python(code)
    except Exception:
        return None
    out = result.get("stdout") or ""
    err = (result.get("stderr") or "").strip()
    if out and not err:
        return _clean_output(out)
    return None


_PROGRAM_PROMPT = (
    "Write a complete Python 3 program that computes the answer to the task below.\n"
    "Rules:\n"
    "- Standard library only. No input(). No reading files.\n"
    "- Hardcode every piece of data from the task as literals in the code.\n"
    "- Compute the answer with real arithmetic/logic in the code (do not guess the answer).\n"
    "- End with a single print statement that prints EXACTLY the final answer and nothing else.\n"
    "- Match the exact output format the task asks for (e.g. if it wants hex like 0x3bc, "
    "print hex(value) or format it exactly as requested; if it wants plain text, print that text).\n"
    "- Reply with ONLY the code, inside one ```python block. No explanation.\n\nTASK: "
)


def solve(task, env):
    """Answer one task: program first (with one retry on error), then direct answer."""
    answers = []
    err_msg = None

    # Up to two program attempts; the second uses the first attempt's stderr.
    for attempt in range(2):
        prompt = _PROGRAM_PROMPT + task
        if attempt == 1 and err_msg:
            prompt = (_PROGRAM_PROMPT + task +
                      "\n\nA previous attempt at this program failed with this error:\n" +
                      err_msg[:200] +
                      "\nFix the bug and reply with only the corrected code.")
        try:
            reply = env.small(prompt, temperature=0.0, max_tokens=400)
        except Exception:
            reply = ""
        code = _extract_code(reply)
        out = _run_code(code, env)
        if out is not None:
            answers.append(out)
            break
        # Capture stderr from the failed run for the retry.
        try:
            if code:
                r = env.python(code)
                err_msg = (r.get("stderr") or "") or "no output produced"
        except Exception:
            err_msg = "runtime error"

    # Direct answer fallback if no program worked.
    if not answers:
        try:
            direct = env.small(task + "\n\nReply with only the final answer, nothing else.",
                               temperature=0.0, max_tokens=200).strip()
            if direct:
                answers.append(direct)
        except Exception:
            pass

    if not answers:
        return ""
    counts = {}
    for a in answers:
        counts[a] = counts.get(a, 0) + 1
    return max(counts, key=counts.get)


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so "
        "improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both "
        "functions and their arguments.\n\n"
        "Notes on the environment: env.small is weak at arithmetic and spelling but decent "
        "at writing short Python programs; env.python runs a program and returns "
        "{'stdout', 'stderr'}. A good solve() usually has the small model write a program, "
        "runs it with env.python, and returns the program's printed answer, with a direct "
        "small-model answer as a fallback.\n"
        "Diagnose WHY each wrong answer happened (bad program logic? wrong output format? "
        "no code produced?) and fix the root cause in solve().\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
