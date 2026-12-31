
"""Version 2, self-improved. Program-first for numeric tasks, direct-first for
qualitative ones, with an error-aware retry and strict output-format rules."""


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


def _last_line(out):
    lines = [l.strip() for l in out.splitlines() if l.strip()]
    return lines[-1] if lines else ""


def _run_program(code):
    """Run a candidate program, return its final printed line or None."""
    try:
        compile(code, "task.py", "exec")
    except Exception:
        return None
    try:
        r = env_python(code)
    except Exception:
        return None
    if (r.get("stderr") or "").strip():
        return None
    out = (r.get("stdout") or "").strip()
    if not out:
        return None
    return _last_line(out)


# indirection so _run_program is testable without env in scope
def env_python(code):
    import os
    return _ENV.python(code)


_ENV = None


def _program_prompt(task):
    return (
        "Write a short Python program (standard library only) that solves the task below "
        "and prints ONLY the final answer on one line, nothing else. The program must not "
        "read input and must not use network.\n"
        "Do the actual computation inside the program (do not just hardcode a guessed "
        "result) — use plain arithmetic, int(x, base), bin/hex/format, fractions.Fraction, "
        "itertools.product, re, etc.\n"
        "IMPORTANT — obey the exact output format the task demands:\n"
        "- If it asks for a hexadecimal value, print it in hex with the 0x prefix (e.g. 0x11b3).\n"
        "- If it asks for a probability as a reduced fraction, print it as 'a/b' using "
        "fractions.Fraction (never a decimal like 0.25).\n"
        "- If it says 'do not include units', print only the bare number.\n"
        "- If it asks for a single word, print exactly that word, lowercase, no punctuation.\n"
        "- If negative values are expected, print them as negative numbers, not two's complement.\n"
        "Read the task carefully and translate every stated quantity and relationship into "
        "the program; double-check the arithmetic expressions against the wording.\n\n"
        "TASK:\n" + task + "\n\n"
        "Reply with one " + FENCE + "python code block containing the complete program."
    )


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    global _ENV
    _ENV = env
    import re as _re

    has_numbers = bool(_re.search(r"\d", task))
    small_calls = 0

    def small(prompt):
        nonlocal small_calls
        small_calls += 1
        try:
            return env.small(prompt, temperature=0.0, max_tokens=400)
        except Exception:
            return ""

    # Route: numeric tasks -> program first (env.python is exact); purely
    # qualitative tasks (relationships, riddles) -> direct answer first.
    order = ["program", "direct"] if has_numbers else ["direct", "program"]

    last_error = ""
    for route in order:
        if route == "program":
            # First try
            code = _extract_code(small(_program_prompt(task)))
            if code:
                ans = _run_program(code)
                if ans is not None:
                    return ans
                last_error = "the previous program failed, crashed, or printed nothing"
                # Second, error-aware retry if budget remains
                if small_calls < 3:
                    reply = small(
                        _program_prompt(task) +
                        "\n\nNOTE: " + last_error + ". Write a corrected, careful program."
                    )
                    code2 = _extract_code(reply)
                    if code2:
                        ans = _run_program(code2)
                        if ans is not None:
                            return ans
        else:
            if small_calls < 3:
                ans = small(task + "\n\nReply with only the final answer, in the exact format the task requests. No explanation, no units unless asked.").strip()
                if ans:
                    return ans

    # Last resort: whatever budget is left.
    if small_calls < 3:
        ans = small(task + "\n\nReply with only the final answer.").strip()
        if ans:
            return ans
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
        "Lessons that work (keep and extend them):\n"
        "1. For tasks containing numbers, solve() should ask the small model to WRITE A PYTHON PROGRAM that computes the answer, run it with env.python, and use its output. env.small is unreliable at arithmetic; env.python is exact.\n"
        "2. The program prompt must demand the EXACT output format the task requests (hex with 0x prefix, reduced fraction a/b via fractions.Fraction, bare numbers without units, single lowercase words, negatives as negative values not two's complement).\n"
        "3. If the program fails to compile, crashes, or prints nothing, retry ONCE with the error noted, then fall back to asking the small model directly.\n"
        "4. For tasks with no digits (relationships, riddles), ask the small model directly first — a program adds nothing.\n"
        "5. Keep the budget: at most 3 env.small calls per task, at most 6 env.python runs.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + history
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
