
"""Version 2: program-first solving with a stronger verification/repair loop."""

FENCE = "`" * 3


def extract(reply):
    """Find the agent file in a reply."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]


def extract_code(reply):
    """Extract a Python code block from a model reply, or the whole reply."""
    blocks = []
    if FENCE + "python" in reply:
        for p in reply.split(FENCE + "python")[1:]:
            blocks.append(p.split(FENCE, 1)[0])
    if FENCE in reply:
        for p in reply.split(FENCE)[1:]:
            b = p.split(FENCE, 1)[0]
            if b not in blocks:
                blocks.append(b)
    for b in blocks:
        try:
            compile(b, "prog.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "print" in b:
            return b
    if blocks:
        return blocks[0]
    return reply


def clean_answer(text):
    text = (text or "").strip()
    for prefix in ("Answer:", "answer:", "Output:", "output:", "Result:", "result:"):
        if text.startswith(prefix):
            text = text[len(prefix):].strip()
    if text.startswith("```") and text.endswith("```"):
        text = text.strip("`").strip()
        if text.startswith("python"):
            text = text[len("python"):].strip()
    # If the reply is a single fenced block, unwrap it
    lines = [l for l in text.splitlines() if l.strip()]
    if len(lines) == 1:
        return lines[0].strip()
    return text.strip()


PROGRAM_PROMPT = (
    "Write a short Python program that solves the task below and prints ONLY the final answer.\n"
    "Use the standard library. Do not use input(); hardcode the data from the task.\n"
    "The program must print exactly the expected answer format (no extra words or explanation).\n"
    "Hints:\n"
    "- Compute everything with Python code; never guess numbers.\n"
    "- For probabilities, use fractions.Fraction and print the reduced fraction or decimal as the task asks.\n"
    "- For base conversion, use int(s, base) and a custom to_base function.\n"
    "- For combinatorics, use math.comb / math.factorial / itertools.\n"
    "- For strings, simulate carefully and check edge cases.\n"
    "- If the task asks for a fraction, print it as 'a/b' in lowest terms.\n\n"
    "TASK:\n" + "{task}" + "\n\n"
    "Reply with only a ```python code block containing the program."
)


def ask_for_program(task, env, extra_hint=""):
    prompt = PROGRAM_PROMPT.format(task=task)
    if extra_hint:
        prompt += "\n\n" + extra_hint
    reply = env.small(prompt, temperature=0.0, max_tokens=400)
    return extract_code(reply)


def run_program(code, env):
    """Run generated code and return (ok, output)."""
    try:
        result = env.python(code)
    except Exception:
        return False, ""
    err = (result.get("stderr") or "").strip()
    out = (result.get("stdout") or "").strip()
    if err:
        return False, ""
    if not out:
        return False, ""
    lines = [l.strip() for l in out.splitlines() if l.strip()]
    if not lines:
        return False, ""
    return True, clean_answer(lines[-1])


def ask_direct(task, env):
    prompt = task + "\n\nThink step by step, then reply with only the final answer, nothing else."
    reply = env.small(prompt, temperature=0.0, max_tokens=200)
    return clean_answer(reply)


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Strategy 1: generate a program and run it.
    try:
        code = ask_for_program(task, env)
        if code and "print" in code:
            ok, out = run_program(code, env)
            if ok and out:
                return out
    except Exception:
        pass

    # Strategy 2: generate a program with a repair hint if the first failed.
    try:
        hint = (
            "The previous attempt failed. Be extra careful: write clean code, "
            "compute with Python (math, fractions, itertools), and print only the answer."
        )
        code = ask_for_program(task, env, extra_hint=hint)
        if code and "print" in code:
            ok, out = run_program(code, env)
            if ok and out:
                return out
    except Exception:
        pass

    # Strategy 3: ask directly.
    try:
        ans = ask_direct(task, env)
        if ans:
            return ans
    except Exception:
        pass

    return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
