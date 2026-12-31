
"""Version 3: robust code-execution-first solver with safe answer extraction and fallbacks."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        if FENCE in reply:
            parts = reply.split(FENCE)[1:]
        else:
            raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        return b
    return blocks[0]


def extract_code(reply):
    """Pull the first python code block (or bare code) out of a model reply."""
    if FENCE + "python" in reply:
        body = reply.split(FENCE + "python", 1)[1]
        body = body.split(FENCE, 1)[0]
        return body
    if FENCE in reply:
        body = reply.split(FENCE, 1)[1]
        body = body.split(FENCE, 1)[0]
        return body
    return reply


PROMPT = (
    "Write a short Python 3 program (standard library only) that reads the problem below "
    "from standard input and prints ONLY the final answer, with no extra words.\n"
    "The program must compute the answer exactly (use integer arithmetic, fractions, etc.).\n"
    "Do not hardcode the answer; the program must work for any similar input.\n"
    "Print the answer on the last line of stdout.\n"
    "Reply with only a ```python code block.\n\n"
    "PROBLEM:\n{task}\n"
)

DIRECT_PROMPT = (
    "Answer the following question. Reply with ONLY the final answer, no explanation, "
    "no extra words, no punctuation around it.\n\n"
    "QUESTION:\n{task}\n"
)


def _clean_answer(text):
    """Take the last non-empty line, strip common decorations."""
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if not lines:
        return ""
    ans = lines[-1]
    ans = ans.strip().strip("`").strip()
    if len(ans) >= 2 and ans[0] == ans[-1] and ans[0] in "\"'":
        ans = ans[1:-1]
    return ans.strip()


def _is_garbage(ans):
    """Detect obviously broken answers (repetition, refusal, empty)."""
    if not ans:
        return True
    low = ans.lower()
    if low.startswith(("i'm sorry", "i cannot", "sorry", "as an ai", "error", "traceback")):
        return True
    # repetition check: many repeated short substrings
    if len(ans) > 20:
        # check if answer is mostly one repeated pattern
        for size in range(1, 6):
            chunk = ans[:size]
            if chunk and ans.count(chunk) * size > len(ans) * 0.8:
                return True
    return False


def _run_code(code, task):
    """Run generated code, return cleaned answer or None."""
    try:
        out = env_python_global(code, task)
    except Exception:
        return None
    if not out:
        return None
    text = (out.get("stdout") or "").strip()
    if not text:
        return None
    ans = _clean_answer(text)
    if _is_garbage(ans):
        return None
    return ans


# placeholder so _run_code can be patched; we use a module-level closure instead
env_python_global = None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    global env_python_global
    env_python_global = env.python

    candidates = []

    # 1) Try writing and running a program
    try:
        reply = env.small(PROMPT.format(task=task), temperature=0.0, max_tokens=400)
        code = extract_code(reply)
        out = env.python(code, stdin=task)
        text = (out.get("stdout") or "").strip()
        if text:
            ans = _clean_answer(text)
            if not _is_garbage(ans):
                candidates.append(ans)
    except Exception:
        pass

    # 2) Ask the small model directly for the answer
    try:
        reply = env.small(DIRECT_PROMPT.format(task=task), temperature=0.0, max_tokens=200)
        ans = _clean_answer(reply)
        if not _is_garbage(ans):
            candidates.append(ans)
    except Exception:
        pass

    # 3) A second direct attempt with a different phrasing
    try:
        reply = env.small(
            task + "\n\nGive only the final answer.", temperature=0.0, max_tokens=200
        )
        ans = _clean_answer(reply)
        if not _is_garbage(ans):
            candidates.append(ans)
    except Exception:
        pass

    if not candidates:
        return ""
    return candidates[0]


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:5]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
