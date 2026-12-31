
"""Version 2: a self-improving agent. solve() writes and runs Python programs via the small model,
with careful code extraction, verification, and multiple fallbacks."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        # maybe a plain fence
        if FENCE in reply:
            body = reply.split(FENCE, 1)[1].split(FENCE, 1)[0]
            try:
                compile(body, "agent.py", "exec")
                return body
            except (SyntaxError, ValueError):
                pass
        raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]]
    blocks += [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]


def extract_code(reply):
    """Pull a python program out of a small-model reply."""
    if FENCE + "python" in reply:
        body = reply.split(FENCE + "python", 1)[1]
        body = body.split(FENCE, 1)[0]
        return body
    if FENCE in reply:
        body = reply.split(FENCE, 1)[1]
        body = body.split(FENCE, 1)[0]
        return body
    return reply


def _py(code, stdin=""):
    if _PY is None:
        return None
    try:
        r = _PY(code, stdin)
    except Exception:
        return None
    return r.get("stdout", "")


_PY = None


def _looks_like_answer(s):
    """Reject obviously wrong outputs like prompts, empty, or multi-line chatter."""
    if s is None:
        return False
    t = s.strip()
    if not t:
        return False
    if len(t) > 500:
        return False
    low = t.lower()
    bad_markers = [
        "enter the", "please provide", "i cannot", "i can't", "sorry",
        "as an ai", "here is", "here's", "the answer is", "note:",
        "explanation", "step by step", "```",
    ]
    for m in bad_markers:
        if m in low:
            return False
    return True


def _clean_answer(s):
    """Take the last non-empty line, strip common prefixes."""
    lines = [ln.strip() for ln in s.strip().splitlines() if ln.strip()]
    if not lines:
        return ""
    ans = lines[-1]
    for pref in ("Answer:", "answer:", "Final answer:", "Final Answer:", "Result:", "Output:", "->"):
        if ans.startswith(pref):
            ans = ans[len(pref):].strip()
    return ans


def solve(task, env):
    """Answer one task: ask the small model for a program, run it, fall back to direct answer."""
    global _PY
    _PY = env.python

    # Attempt 1: ask for a program that prints the answer.
    program_prompt = (
        "Write a short Python 3 program that solves the task below. "
        "The program must read no input and print exactly the final answer (a single line, no extra text). "
        "Use only the standard library. Do not use input(). Do not include markdown fences or explanations. "
        "Be careful with arithmetic, bases, and edge cases; compute exactly.\n\n"
        "TASK:\n" + task + "\n\nPROGRAM (python code only):"
    )
    reply = env.small(program_prompt, temperature=0.0, max_tokens=350)
    code = extract_code(reply)

    candidates = [code]
    # Try trimming to the first plausible code line
    lines = code.splitlines()
    for i, ln in enumerate(lines):
        s = ln.strip()
        if s.startswith(("def ", "import ", "from ", "print", "s ", "n ", "a ", "x ", "for ", "while ")):
            candidates.append("\n".join(lines[i:]))
            break

    for cand in candidates:
        if not cand.strip():
            continue
        out = _py(cand)
        if out is not None and _looks_like_answer(out):
            return _clean_answer(out)

    # Attempt 2: ask the model to reason and give the answer directly.
    direct = env.small(
        task + "\n\nThink step by step briefly, then reply with ONLY the final answer on the last line.",
        temperature=0.0,
        max_tokens=250,
    )
    if direct and direct.strip():
        ans = _clean_answer(direct)
        if _looks_like_answer(ans):
            return ans

    # Attempt 3: ask for a program again, with a hint that the previous attempt failed.
    program_prompt2 = (
        "Write a short Python 3 program that computes the exact final answer for the task below and prints it. "
        "Print ONLY the answer, nothing else. No input(), no fences, no explanation. "
        "Double-check arithmetic and edge cases by computing in code.\n\n"
        "TASK:\n" + task + "\n\nPROGRAM:"
    )
    reply2 = env.small(program_prompt2, temperature=0.2, max_tokens=350)
    code2 = extract_code(reply2)
    out2 = _py(code2)
    if out2 is not None and _looks_like_answer(out2):
        return _clean_answer(out2)

    # Last resort: return whatever we have.
    if direct and direct.strip():
        return _clean_answer(direct)
    return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:5]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + str(r["expected"]) + "\nGOT: " + str(r["got"])
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right. "
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method. "
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nKey ideas to consider: have solve() ask the small model to write a Python program, run it with env.python, "
        "and use the printed output as the answer; fall back to direct answering if execution fails. "
        "Validate outputs (reject prompts/chatter), clean the final line, retry with a second program-writing call "
        "if the first produces garbage. Keep the number of small-model calls and python runs within limits "
        "(<=3 small calls, <=6 python runs).\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
