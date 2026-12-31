
"""Version 2: solve() with better routing, robust answer extraction and
sanitisation, plus a retry path for computational tasks. improve() reports
errors and keeps the same interface."""

FENCE = "`" * 3

_CODE_KEYWORDS = (
    "how many", "how much", "count", "total", "number of", "minimum",
    "maximum", "max", "min", "sum", "calculate", "compute", "difference",
    "average", "mean", "probability", "swaps", "legs", "reverse", "spell",
    "backward", "backwards", "sort", "convert", "hex", "binary", "decimal",
    "evaluate", "product", "modulo", "remainder", "percent", "perimeter",
    "area", "volume", "distance", "rate", "ratio", "list of words",
    "comma-separated", "alphabetical", "longest", "shortest", "largest",
    "smallest", "how many times", "frequency",
)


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


def _looks_computational(task):
    """Heuristic: does the task ask for something code can compute or transform?"""
    if any(ch.isdigit() for ch in task):
        return True
    words = task.lower()
    return any(k in words for k in _CODE_KEYWORDS)


def _extract_code(reply):
    if FENCE + "python" in reply:
        code = reply.split(FENCE + "python", 1)[1].split(FENCE, 1)[0]
    elif FENCE in reply:
        code = reply.split(FENCE, 2)[1]
    else:
        code = reply
    return code.strip()


def _clean_output(out):
    """Take the last non-empty line of program output, sanitised."""
    lines = [l.strip() for l in out.splitlines() if l.strip()]
    if not lines:
        return None
    return lines[-1]


def _run_code(task, env, extra_hint=""):
    """Ask the small model to write a program that prints the answer, run it."""
    prompt = (
        "Write a short Python 3 program (standard library only) that computes the "
        "answer to the task below and prints ONLY the final answer with a single "
        "print(). No explanation, no input(), no prompts — hard-code the task's "
        "data as literals. Use Python's exact arbitrary-precision integers for any "
        "arithmetic (including hex like 0xe207 — compute it, do not reason about "
        "overflow). If the task is about text (spelling a word backward, reversing "
        "a list, sorting), do the manipulation with string/list operations.\n"
        + extra_hint +
        "\nTASK: " + task +
        "\n\nReply with only one ```python code block containing the program."
    )
    reply = env.small(prompt, temperature=0.0, max_tokens=400)
    code = _extract_code(reply)
    if not code:
        return None
    try:
        result = env.python(code)
    except Exception:
        return None
    if result.get("stderr") and not (result.get("stdout") or "").strip():
        return None
    out = (result.get("stdout") or "").strip()
    if not out:
        return None
    return _clean_output(out)


_ANSWER_PREFIXES = (
    "final answer:", "answer:", "the final answer is:", "the answer is:",
    "final answer is:", "so the answer is:", "therefore, the answer is:",
    "therefore the answer is:", "result:", "output:",
)


def _sanitize(ans):
    ans = ans.strip().strip('"').strip("'").strip()
    low = ans.lower()
    for p in _ANSWER_PREFIXES:
        if low.startswith(p):
            ans = ans[len(p):].strip().strip('"').strip("'").strip()
            break
    return ans.rstrip(".").strip()


def _direct(task, env):
    """Ask the small model to reason then state a final answer."""
    prompt = (
        "Solve this task step by step, thinking briefly. Then give the final "
        "answer on the very last line in exactly this form:\n"
        "FINAL ANSWER: <answer>\n"
        "The final answer must be very short (a number, a word, or a few words) "
        "and must NOT repeat the question or include phrases like 'the final "
        "answer is'.\n\nTASK: " + task
    )
    reply = env.small(prompt, temperature=0.0, max_tokens=400)
    lines = [l.strip() for l in reply.splitlines() if l.strip()]
    for line in reversed(lines):
        low = line.lower()
        for p in ("final answer:", "answer:"):
            if low.startswith(p):
                ans = _sanitize(line[len(p):])
                if ans:
                    return ans
    # Fallback: last non-empty line, sanitised.
    if lines:
        return _sanitize(lines[-1])
    return ""


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    answer = None
    if _looks_computational(task):
        answer = _run_code(task, env)
        if answer is None:
            # Retry the code path with a stronger hint before giving up on code.
            answer = _run_code(
                task, env,
                extra_hint="\nIMPORTANT: compute the answer programmatically; "
                           "print only the final answer.",
            )
        if answer is None:
            answer = _direct(task, env)
    else:
        answer = _direct(task, env)
        if not answer:
            answer = _run_code(task, env)
    if answer is None:
        answer = ""
    return _sanitize(answer)


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] +
        "\nGOT: " + str(r.get("got")) +
        ("\nERROR: " + r["error"] if r.get("error") else "")
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        "Useful constraints: solve() may call env.small at most 3 times per task "
        "(max 400 tokens each) and env.python at most 6 times per task. "
        "A good general strategy: detect computational tasks (including text "
        "manipulation like reversing or spelling words) and answer them by "
        "having the small model write a Python program that prints the answer, "
        "then run it with env.python; use a direct-answer prompt with a clear "
        "'FINAL ANSWER:' marker as the fallback. Sanitise extracted answers: "
        "strip prefixes like 'The final answer is' and trailing punctuation.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
