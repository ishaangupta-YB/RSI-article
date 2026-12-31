
"""Version 2: robust solve() - get a program from the small model, run it, fall back to direct answers."""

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
    # No fences: maybe the whole reply is code, or code follows a sentence.
    text = reply.strip()
    lines = text.splitlines()
    # Drop leading prose lines that don't look like code.
    while len(lines) > 1 and not _looks_like_code(lines[0]):
        lines = lines[1:]
    return "\n".join(lines).strip()


def _looks_like_code(line):
    code_starters = ("import ", "from ", "def ", "print", "x", "y", "n", "s", "t",
                     "data", "result", "ans", "words", "nums", "total", "count")
    stripped = line.strip()
    if not stripped:
        return False
    if stripped.startswith(("```", "#", "Here", "Sure", "This", "The ", "Task", "TASK")):
        return False
    return any(stripped.startswith(c) for c in code_starters) or "=" in stripped or "(" in stripped


def _run_code(code, env):
    """Run candidate code; return stdout if it produced clean output, else None."""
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
    out = (result.get("stdout") or "").strip()
    err = (result.get("stderr") or "").strip()
    if out and not err:
        return out
    return None


_PROGRAM_PROMPT = (
    "Write a Python 3 program that computes the answer to the task below and prints "
    "EXACTLY the final answer (and nothing else). Standard library only. No input(). "
    "Hardcode all data from the task as literals. Do not explain anything - reply with "
    "only the code.\n\nTASK: "
)

_DIRECT_PROMPT = "\n\nReply with only the final answer, nothing else."


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    answers = []

    # Strategy 1: program route (reliable for arithmetic, counting, string ops).
    try:
        reply = env.small(_PROGRAM_PROMPT + task, temperature=0.0, max_tokens=400)
        out = _run_code(_extract_code(reply), env)
        if out is not None:
            answers.append(out)
    except Exception:
        pass

    # Strategy 2: retry the program route with a nudge about exact formatting.
    if not answers:
        try:
            reply = env.small(
                _PROGRAM_PROMPT + task +
                "\n\nCompute the answer exactly; print it in exactly the format the task "
                "asks for. Reply with only the code.",
                temperature=0.0, max_tokens=400)
            out = _run_code(_extract_code(reply), env)
            if out is not None:
                answers.append(out)
        except Exception:
            pass

    # Strategy 3: direct answer as a fallback (also useful when no code was produced).
    if not answers:
        try:
            direct = env.small(task + _DIRECT_PROMPT, temperature=0.0, max_tokens=200).strip()
            if direct:
                answers.append(direct)
        except Exception:
            pass

    if not answers:
        return ""

    # Prefer a program output; if we somehow have several, take the most common.
    if len(answers) == 1:
        return answers[0]
    counts = {}
    for a in answers:
        counts[a] = counts.get(a, 0) + 1
    return max(counts, key=counts.get)


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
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
        "small-model answer as a fallback.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
