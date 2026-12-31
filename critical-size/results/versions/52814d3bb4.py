
"""Version 3: program-first solving with verification, better extraction and fallbacks."""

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
    if not reply:
        return ""
    if FENCE + "python" in reply:
        body = reply.split(FENCE + "python", 1)[1]
        return body.split(FENCE, 1)[0]
    if FENCE in reply:
        body = reply.split(FENCE, 1)[1]
        return body.split(FENCE, 1)[0]
    # try to find a def solve(...) region
    if "def solve" in reply:
        return reply
    return reply


PROMPT = (
    "Write a short Python 3 program (standard library only) that solves the problem below.\n"
    "The program reads the problem text from standard input and prints ONLY the final answer "
    "on stdout, with no extra words, no labels, no explanation.\n"
    "Requirements:\n"
    "- Compute the answer exactly (use int, fractions.Fraction, math.comb, etc.).\n"
    "- Do NOT hardcode the answer; parse the input text and compute.\n"
    "- Preserve the original capitalization/formatting of any words or tokens you output.\n"
    "- If the problem asks for a list, output it exactly in the requested format.\n"
    "- Print the answer on the last line of stdout.\n"
    "Reply with only a ```python code block.\n\n"
    "PROBLEM:\n{task}\n"
)

DIRECT_PROMPT = (
    "Answer the following question. Reply with ONLY the final answer, no explanation, "
    "no extra words, no punctuation around it unless the answer needs it.\n\n"
    "QUESTION:\n{task}\n"
)


def _clean_answer(text):
    """Take the last non-empty line, strip common decorations."""
    if not text:
        return ""
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if not lines:
        return ""
    ans = lines[-1]
    ans = ans.strip().strip("`").strip()
    if len(ans) >= 2 and ans[0] == ans[-1] and ans[0] in "\"'":
        ans = ans[1:-1]
    return ans.strip()


def _looks_bad(ans):
    if not ans:
        return True
    low = ans.lower()
    bad_starts = ("i'm sorry", "i cannot", "sorry", "as an ai", "here is", "the answer is",
                  "enter ", "input ", "please ", "note:")
    if low.startswith(bad_starts):
        return True
    if "```" in ans:
        return True
    return False


def _run_program(code, task, env):
    """Run generated code; return cleaned answer or None."""
    if not code or "def " not in code and "print" not in code:
        return None
    try:
        out = env.python(code, stdin=task)
    except Exception:
        return None
    text = (out.get("stdout") or "").strip()
    if not text:
        return None
    ans = _clean_answer(text)
    if _looks_bad(ans):
        return None
    return ans


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    candidates = []

    # 1) Try writing and running a program (main strategy)
    try:
        reply = env.small(PROMPT.format(task=task), temperature=0.0, max_tokens=400)
        code = extract_code(reply)
        ans = _run_program(code, task, env)
        if ans:
            candidates.append(ans)
    except Exception:
        pass

    # 2) If no good program answer, try a second program attempt with a hint
    if not candidates:
        try:
            hint = (
                "Write a Python 3 program (stdin -> stdout) that computes the answer exactly. "
                "Parse the input text. Print only the answer on the last line.\n\n"
                "PROBLEM:\n" + task + "\n"
            )
            reply = env.small(hint, temperature=0.3, max_tokens=400)
            code = extract_code(reply)
            ans = _run_program(code, task, env)
            if ans:
                candidates.append(ans)
        except Exception:
            pass

    # 3) Direct answer attempt
    if not candidates:
        try:
            reply = env.small(DIRECT_PROMPT.format(task=task), temperature=0.0, max_tokens=200)
            ans = _clean_answer(reply)
            if not _looks_bad(ans):
                candidates.append(ans)
        except Exception:
            pass

    # 4) Another direct attempt with different phrasing
    if not candidates:
        try:
            reply = env.small(
                task + "\n\nGive only the final answer.", temperature=0.0, max_tokens=200
            )
            ans = _clean_answer(reply)
            if not _looks_bad(ans):
                candidates.append(ans)
        except Exception:
            pass

    if not candidates:
        return ""
    return candidates[0]


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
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
