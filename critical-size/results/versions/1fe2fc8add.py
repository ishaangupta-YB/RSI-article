
"""Version 2. solve() generates and executes Python with domain hints, retries on error, and falls back to a direct answer."""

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


def _code_of(reply):
    """Extract a python code block from a model reply; fall back to whole reply."""
    if "```python" in reply:
        return reply.split("```python")[1].split("```")[0].strip()
    if "```" in reply:
        return reply.split("```")[1].split("```")[0].strip()
    return reply.strip()


SCRIPT_PROMPT = """Task: {task}

Write a short Python 3 program (standard library only) that computes the answer and prints it.
Rules for the program:
- Print ONLY the final answer, exactly in the format the task requests, and nothing else.
- Do all arithmetic in code; never hardcode a guessed result.
- For probabilities or ratios use fractions.Fraction and print it as a reduced fraction like 3/8, unless the task asks for a decimal.
- If counting animal legs, use: butterfly 6, firefly 6, ant 6, bee 6, spider 8, cow 4, sheep 4, dog 4, horse 4, starfish 5, flatworm 0, jellyfish 0, worm 0, fish 0, bird 2, human 2, centipede is NOT 100 (compute per name only if a number is given).
- If the task is about dice or cards, enumerate outcomes with itertools.product or count combinations exactly.
- If the task is about manipulating text or lists (reversing, sorting, formatting), do that with string/list operations and print the result with the exact requested separator/spacing.
- Wrap the whole program in a single ```python code block.
"""


def solve(task, env):
    """
    Answer one task: generate a Python program with env.small, run it with
    env.python, retry once with the error message, then fall back to asking
    env.small for the answer directly.
    """
    prompt = SCRIPT_PROMPT.format(task=task)
    last_stdout = ""
    for attempt in range(2):
        reply = env.small(prompt if attempt == 0 else
                          prompt + "\nPrevious attempt failed:\n" + last_stdout,
                          temperature=0.0)
        code = _code_of(reply)
        try:
            result = env.python(code)
            out = (result.get("stdout") or "").strip()
            err = (result.get("stderr") or "").strip()
            if out and not err:
                return out.splitlines()[-1].strip()
            if out:
                last = out
            last_stdout = (err or out)[:300]
        except Exception as e:
            last_stdout = str(e)[:300]

    # Fallback: answer directly (last allowed small call).
    direct = env.small(
        task + "\n\nReply with ONLY the final answer, in exactly the format requested. "
        "No explanation, no working.", temperature=0.0)
    text = direct.strip()
    if "```" in text:  # model replied with code despite instructions
        text = _code_of(text)
    return text.strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + str(r.get("got")))
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, "
        "so improve the general method, not just the listed failures.\n"
        "You may also change improve(), which writes the version after that. "
        "Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nStrategy hints: solve() should generate a Python program with env.small and run it with "
        "env.python (at most 3 small calls, 6 python runs per task). Include domain hints in the "
        "generation prompt (exact fractions for probabilities, leg counts per animal, exact output "
        "formats). On failure, retry with the error message, then fall back to a direct answer. "
        "Keep prompts token-efficient (<=400 tokens).\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
