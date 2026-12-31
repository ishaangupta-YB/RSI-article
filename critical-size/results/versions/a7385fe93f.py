
"""Version 2. Multi-strategy solve with better code prompting and answer salvage."""

import re
import math

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        parts = reply.split(FENCE)[1:]
        if not parts:
            raise ValueError("no file in the reply")
        blocks = [p.split(FENCE, 1)[0] for p in parts]
    else:
        blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [
            p.split(FENCE, 1)[0] for p in parts
        ]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    answers = []

    # Strategy 1: Ask the small model to write a Python program.
    try:
        prog_prompt = (
            "Write a short Python program that computes and prints the answer to this task. "
            "The program must print ONLY the final answer value (a number, word, or short string), "
            "with no extra text, no labels, no explanations.\n\n"
            "TASK:\n" + task + "\n\n"
            "Reply with only the Python code inside a ```python code block."
        )
        reply = env.small(prog_prompt, max_tokens=400)
        code = _extract_code(reply)
        if code:
            res = env.python(code, stdin="")
            out = (res.get("stdout") or "").strip()
            err = (res.get("stderr") or "")
            if out and "Traceback" not in err:
                ans = _clean_output(out)
                if ans:
                    answers.append(ans)
    except Exception:
        pass

    # Strategy 2: Directly ask the small model for the final answer.
    try:
        direct = env.small(
            task + "\n\nReply with ONLY the final answer, no explanation, no labels.",
            max_tokens=350,
        )
        ans = _salvage_answer(direct)
        if ans:
            answers.append(ans)
    except Exception:
        pass

    # Pick the best answer
    if not answers:
        return ""
    if len(answers) == 1:
        return answers[0]

    # If they agree (after normalization), return that
    if _norm(answers[0]) == _norm(answers[1]):
        return answers[0]

    # Prefer a numeric-looking answer if the task looks numeric
    for a in answers:
        if _looks_numeric(a) and _task_wants_number(task):
            return a
    # Prefer the shorter/cleaner one
    return answers[0] if len(answers[0]) <= len(answers[1]) else answers[1]


def _task_wants_number(task):
    t = task.lower()
    keywords = ["how many", "how much", "number", "count", "probability", "percent",
                "sum", "total", "difference", "product", "result"]
    return any(k in t for k in keywords)


def _looks_numeric(s):
    s = s.strip()
    try:
        float(s)
        return True
    except ValueError:
        return False


def _norm(s):
    return s.strip().lower().rstrip(".")


def _clean_output(out):
    """Extract the most likely answer from program stdout."""
    lines = [l.strip() for l in out.splitlines() if l.strip()]
    if not lines:
        return None
    # Prefer a single-line output
    if len(lines) == 1:
        return _salvage_answer(lines[0])
    # Otherwise take the last non-empty line (often the final print)
    return _salvage_answer(lines[-1])


def _extract_code(text):
    """Pull a python code block out of text."""
    for fence in (FENCE + "python", FENCE):
        if fence in text:
            try:
                after = text.split(fence, 1)[1]
                code = after.split(FENCE, 1)[0]
                compile(code, "<x>", "exec")
                return code
            except Exception:
                continue
    try:
        compile(text, "<x>", "exec")
        if "print" in text:
            return text
    except Exception:
        pass
    return None


def _salvage_answer(text):
    """Try to pull a clean final answer out of a noisy reply."""
    if text is None:
        return None
    t = text.strip()
    if not t:
        return None
    # strip common prefixes
    lower = t.lower()
    for p in ("answer:", "final answer:", "the answer is", "result:", "output:", "the result is"):
        if lower.startswith(p):
            t = t[len(p):].strip()
            lower = t.lower()
    # If it's a sentence like "The letter 'e' appears 1 time...", try to extract a number
    # Look for a standalone number
    m = re.search(r'\b\d+\b', t)
    if m and len(t) > 30:
        # might be prose with an embedded number; return just the number if task wants count
        return m.group(0)
    # strip trailing period only if not decimal
    lines = [l.strip() for l in t.splitlines() if l.strip()]
    if lines:
        first = lines[0]
        if first.endswith(".") and not (len(first) >= 2 and first[-2].isdigit()):
            first = first[:-1].strip()
        if first:
            return first
    return None


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + str(r["expected"]) + "\nGOT: " + str(r["got"])
        + (("\nERROR: " + str(r["error"])) if r.get("error") else "")
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
