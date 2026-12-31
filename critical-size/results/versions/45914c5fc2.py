
"""Version 2: compute answers by writing and running Python programs, with better prompting and verification."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        raise ValueError("no file in the reply")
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


def extract_code(reply):
    """Extract a Python code block from a model reply (for solve-time use)."""
    text = reply.strip()
    if FENCE in text:
        parts = text.split(FENCE)
        candidates = []
        for i, p in enumerate(parts):
            if i % 2 == 1:
                body = p
                if body.startswith("python"):
                    body = body[len("python"):]
                candidates.append(body)
        for c in candidates:
            try:
                compile(c, "prog.py", "exec")
                return c
            except SyntaxError:
                continue
    try:
        compile(text, "prog.py", "exec")
        return text
    except SyntaxError:
        return None


def clean_answer(s):
    """Strip common wrappers from an answer line."""
    s = s.strip()
    # remove surrounding quotes
    if len(s) >= 2 and s[0] == s[-1] and s[0] in "\"'":
        s = s[1:-1].strip()
    # remove leading "Answer:" style labels
    low = s.lower()
    for prefix in ("answer:", "final answer:", "result:", "output:"):
        if low.startswith(prefix):
            s = s[len(prefix):].strip()
            break
    return s.strip()


def run_program(code, stdin=""):
    """Run code, return (stdout_lines, stderr)."""
    result = env_python(code, stdin)
    out = (result.get("stdout") or "").strip()
    err = (result.get("stderr") or "").strip()
    lines = [l.strip() for l in out.splitlines() if l.strip()]
    return lines, err


def env_python(code, stdin=""):
    # placeholder replaced at runtime via closure
    return _PYTHON(code, stdin)


_PYTHON = None


def solve(task, env):
    """Write a small Python program that computes the answer, run it, return output."""
    global _PYTHON
    _PYTHON = env.python

    prompt = (
        "Write a short Python 3 program (standard library only) that computes the exact answer to the task below and prints ONLY the final answer to stdout, with no extra text, no labels, no explanation.\n"
        "Rules:\n"
        "- Use exact integer/rational arithmetic (fractions.Fraction, math.comb, itertools) where needed.\n"
        "- Do NOT hardcode the answer; compute it from the data in the task.\n"
        "- Read the task carefully. For word problems, parse the numbers/names from the text.\n"
        "- For relationship questions, build a family graph and infer the relation.\n"
        "- For counting legs, use per-animal leg counts (firefly 6, wasp 6, cockroach 6, chicken 2, crab 10, cat 4, elephant 4, grasshopper 6, spider 8, ant 6, bee 6, fly 6, dog 4, cow 4, horse 4, bird 2, snake 0, fish 0, octopus 8, squid 10).\n"
        "- For dice probabilities, enumerate all outcomes with itertools.product and count successes, then reduce with Fraction.\n"
        "- For string transforms (reverse, spell backward, etc.), apply the transform directly.\n"
        "- If the task asks for a hex value, print it like 0x1a. If it asks for a reduced fraction, print like 3/4. If it asks for an integer, print the integer. If it asks for one word, print one word.\n\n"
        "TASK:\n" + task + "\n\n"
        "Reply with only a ```python code block containing the program."
    )
    reply = env.small(prompt, temperature=0.0, max_tokens=400)
    code = extract_code(reply)

    if code is not None:
        lines, err = run_program(code)
        if lines:
            return clean_answer(lines[-1])
        # try repair once
        if err:
            prompt2 = (
                "This Python program failed or printed nothing. Fix it so it prints ONLY the final answer to stdout.\n\n"
                "TASK:\n" + task + "\n\nPROGRAM:\n" + code + "\n\nERROR:\n" + err[-500:] + "\n\n"
                "Reply with only a ```python code block containing the fixed program."
            )
            reply2 = env.small(prompt2, temperature=0.0, max_tokens=400)
            code2 = extract_code(reply2)
            if code2 is not None:
                lines2, _ = run_program(code2)
                if lines2:
                    return clean_answer(lines2[-1])

    # Fallback: ask the small model directly for the answer
    direct = env.small(
        "Answer the task below with ONLY the final answer, no explanation, no extra words.\n\nTASK:\n"
        + task
        + "\n\nFinal answer:",
        temperature=0.0,
        max_tokens=200,
    )
    return clean_answer(direct.strip().splitlines()[-1] if direct.strip() else "")


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:5]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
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
