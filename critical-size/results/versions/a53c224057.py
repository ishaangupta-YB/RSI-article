
"""Version 4: robust code extraction (unclosed fences), tolerant run, concise-program prompt, error-feedback retry, direct fallback."""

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
    """Pull Python code out of a model reply (handles closed OR unclosed fences)."""
    if "```" in reply:
        chunks = reply.split("```")
        # Closed blocks: pairs (tag, body) at indices 1,2 / 3,4 / ...
        best = None
        i = 1
        while i < len(chunks):
            tag = chunks[i].strip().lower()
            if i + 1 < len(chunks):
                body = chunks[i + 1]
                if tag.startswith("python"):
                    return body.strip()
                if best is None and body.strip():
                    best = body
                i += 2
            else:
                # Unclosed fence: the tag chunk itself holds (possibly prefixed) code.
                body = chunks[i]
                if tag.startswith("python"):
                    body = body[len(chunks[i].strip()) and 0 or 0:] if False else chunks[i]
                    # strip a leading language word if present
                    words = body.split("\n", 1)
                    first = words[0].strip()
                    if first and not _looks_like_code(first):
                        body = words[1] if len(words) > 1 else ""
                    trimmed = body.strip()
                    if trimmed:
                        return trimmed
                if best is None and body.strip():
                    best = body
                i += 1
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
    ans = lines[-1]
    # Strip wrapping quotes if the program printed a repr/string literal.
    if len(ans) >= 2 and ans[0] == ans[-1] and ans[0] in "\"'":
        ans = ans[1:-1]
    return ans


def _repair(code):
    """Try small fixes for truncated code: complete dangling quotes/brackets/def."""
    for suffix in ("", "\npass"):
        try:
            compile(code + suffix, "task.py", "exec")
            return code + suffix
        except SyntaxError:
            continue
    lines = code.rstrip().split("\n")
    for drop in range(1, min(4, len(lines))):
        shorter = "\n".join(lines[:-drop])
        for suffix in ("", "\npass"):
            try:
                compile(shorter + suffix, "task.py", "exec")
                return shorter + suffix
            except SyntaxError:
                continue
    return None


def _run_code(code, env):
    """Run candidate code; return cleaned stdout if it produced any, else None."""
    if not code:
        return None
    try:
        compile(code, "task.py", "exec")
    except SyntaxError:
        code = _repair(code)
        if code is None:
            return None
    try:
        result = env.python(code)
    except Exception:
        return None
    out = (result.get("stdout") or "").strip()
    if out:
        return _clean_output(out)
    return None


def _stderr_of(code, env):
    try:
        r = env.python(code)
        return (r.get("stderr") or "").strip() or "no output produced"
    except Exception:
        return "runtime error"


_PROGRAM_PROMPT = (
    "Write a SHORT, COMPLETE Python 3 program (under 30 lines) that computes the answer "
    "to the task below.\n"
    "Rules:\n"
    "- Standard library only. No input(), no files, no network.\n"
    "- Hardcode every piece of data from the task as literals in the code.\n"
    "- Compute the answer with real arithmetic/logic in the code; never guess or hardcode "
    "the final answer itself.\n"
    "- End with exactly one print statement printing ONLY the final answer, formatted "
    "exactly as the task requests (e.g. reduced fraction like 331/816, hex like 0x3bc, "
    "plain sentence, etc.). Print nothing else.\n"
    "- Ignore any example answers shown in the task; they are examples of FORMAT only.\n"
    "- Reply with ONLY the code in one ```python block. Keep it brief so it is not cut off.\n\nTASK: "
)


def solve(task, env):
    """Answer one task: program first (with error-feedback retry), then direct answer."""
    answer = None
    err_msg = None

    for attempt in range(2):
        prompt = _PROGRAM_PROMPT + task
        if attempt == 1 and err_msg:
            prompt = (_PROGRAM_PROMPT + task +
                      "\n\nA previous attempt failed with this error:\n" + err_msg[:300] +
                      "\nFix the bug and reply with only the corrected code.")
        try:
            reply = env.small(prompt, temperature=0.0, max_tokens=400)
        except Exception:
            reply = ""
        code = _extract_code(reply)
        out = _run_code(code, env)
        if out is not None:
            answer = out
            break
        if code:
            err_msg = _stderr_of(code, env)
        else:
            err_msg = "no code could be extracted from the reply"

    # Direct answer fallback if no program worked.
    if answer is None:
        try:
            direct = env.small(
                task + "\n\nReply with only the final answer, nothing else.",
                temperature=0.0, max_tokens=200).strip()
            if direct:
                answer = direct.splitlines()[-1].strip()
        except Exception:
            pass

    return answer if answer is not None else ""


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
```

Key changes and why:
1. **Unclosed fences handled**: truncated replies (very likely at 400 tokens with verbose code) previously yielded garbage or nothing → direct fallback answered wrong. Now the trailing chunk after an unclosed 