
"""Version 2, self-improved. solve() computes with generated Python code when the task
is computational, asks for a strict short answer otherwise, and sanity-checks outputs
against the format the task demands."""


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
    """Pull a python code block out of a small-model reply."""
    if FENCE + "python" in reply:
        part = reply.split(FENCE + "python", 1)[1]
    elif FENCE in reply:
        part = reply.split(FENCE, 1)[1]
    else:
        return None
    return part.split(FENCE, 1)[0]


def _format_hints(task):
    """Pull explicit format instructions out of the task text."""
    hints = []
    for sent in re.split(r"[\n.!?(]", task):
        s = sent.strip()
        low = s.lower()
        if any(k in low for k in ("answer with", "respond with", "provide you answer",
                                  "provide your answer", "reply with", "give your answer",
                                  "representing the", "as a reduced fraction",
                                  "comma-separated", "single word")) and len(s) < 200:
            hints.append(s)
    return " ".join(hints)


def _clean(out):
    """Tidy a raw answer string."""
    out = out.strip().strip('"').strip("'").strip()
    out = re.sub(r"^(the answer is|answer:|final answer:)\s*:?", "", out, flags=re.I).strip()
    return out


def _plausible(out, task):
    """Reject program output that clearly violates the requested format."""
    low = task.lower()
    words = out.split()
    if "single word" in low and len(words) != 1:
        return False
    if "comma-separated" in low and "," not in out:
        return False
    if re.search(r"reduced fraction|probability", low) and not re.fullmatch(r"-?\d+\s*/\s*\d+|-?\d+(\.\\d+)?", out.replace(" ", "")) and "/" not in out:
        # probability tasks usually want a fraction; reject prose
        if not re.fullmatch(r"-?\d+(\.\d+)?", out):
            return False
    if len(out) > 300:
        return False
    return True


import re


def _run_code(code, task):
    """Run generated code and return a cleaned, format-checked answer or None."""
    try: compile(code, "task.py", "exec")
    except Exception: return None
    try:
        r = env.python(code)
        out = (r.get("stdout") or "").strip()
    except Exception:
        return None
    if not out: return None
    lines = [l.strip() for l in out.splitlines() if l.strip()]
    out = _clean(lines[-1])
    if out and _plausible(out, task): return out
    return None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    hint = _format_hints(task)
    fmt = ("FORMAT: " + hint + "\n") if hint else ""

    # Attempt 1: small model writes a program that computes the answer.
    code_prompt = (
        "Write a short Python program (standard library only) that solves the task below "
        "and prints ONLY the final answer, nothing else. The program must not read input.\n"
        "Rules:\n"
        "- Do the actual computation in the program. NEVER hardcode a guessed final answer.\n"
        "- For probability/odds/counting problems, enumerate outcomes exhaustively "
        "(itertools.product over ranges) and use fractions.Fraction; reduce the fraction.\n"
        "- For word/list/letter problems, encode the exact strings from the task "
        "(keep capitalization and punctuation exactly) and manipulate them with code.\n"
        "- For logic/relationship riddles, encode the facts as variables and derive the answer.\n"
        + fmt +
        "\nTASK:\n" + task + "\n\n"
        "Reply with one " + FENCE + "python code block containing the complete program."
    )
    try:
        reply = env.small(code_prompt, temperature=0.0, max_tokens=400)
    except Exception:
        reply = ""
    code = _extract_code(reply)
    if code:
        ans = _run_code(code, task)
        if ans is not None: return ans

    # Attempt 2: ask the small model directly, strictly for the bare answer.
    try:
        ans = env.small(
            task + "\n\n" + fmt +
            "Reply with ONLY the final answer. Do not explain, do not restate the "
            "question, do not use a full sentence.",
            temperature=0.0, max_tokens=400)
    except Exception:
        ans = ""
    ans = _clean(ans)
    if ans and _plausible(ans, task): return ans
    if ans: return ans  # better than nothing

    # Attempt 3: last resort, one more code attempt with a plainer prompt.
    try:
        reply = env.small(
            "Solve this task. Reply with a " + FENCE + "python code block whose program "
            "prints the final answer only (compute it in code, never hardcode it).\n"
            + fmt + "TASK:\n" + task,
            temperature=0.0, max_tokens=400)
        code = _extract_code(reply)
        if code:
            ans = _run_code(code, task)
            if ans is not None: return ans
    except Exception:
        pass
    return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    history = ""
    for h in report.get("history", [])[-3:]:
        history += "\nEARLIER ATTEMPT score " + str(h.get("score")) + " accepted=" + str(h.get("accepted"))
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "Lessons that work:\n"
        "1. solve() should ask the small model to WRITE A PYTHON PROGRAM that computes the answer, run it with env.python, and use its output. env.small is unreliable at arithmetic; env.python is exact.\n"
        "2. The generated program must COMPUTE, never hardcode the final answer (a hardcoded guess was the top failure mode).\n"
        "3. For probability/odds tasks, instruct the program to enumerate outcomes exhaustively with itertools.product and use fractions.Fraction, reduced.\n"
        "4. Extract the task's explicit FORMAT instructions (e.g. 'single word', 'reduced fraction', 'comma-separated list') and put them in both prompts; also sanity-check the answer against that format and reject/retry if it violates it (e.g. a sentence when one word was asked).\n"
        "5. For string tasks, preserve exact capitalization and punctuation.\n"
        "6. Keep the small-call budget (max 3 per task) and the python-run budget (max 6).\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + history
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
