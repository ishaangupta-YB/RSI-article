
"""Version 2: Better prompt engineering, retry logic, and answer extraction."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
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


def clean_code(code):
    """Remove markdown fences and whitespace from code."""
    code = code.strip()
    if code.startswith("```python"):
        code = code[len("```python"):]
    elif code.startswith("```"):
        code = code[len("```"):]
    if code.endswith("```"):
        code = code[:-3]
    return code.strip()


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Prompt for the small model to write a Python program
    prompt = f"""Write a Python program that solves the following task and prints ONLY the final answer.
No explanations, no labels, just the answer.
Use only standard library. No input().

TASK:
{task}

Write the complete Python code:"""

    best_answer = None
    best_confidence = -1

    for attempt in range(2):
        if attempt == 0:
            code = env.small(prompt, temperature=0.0, max_tokens=350)
        else:
            # Second attempt with a slightly different prompt
            prompt2 = f"""Solve this task by writing Python code that prints only the answer.

{task}

Write Python code that prints ONLY the final answer:"""
            code = env.small(prompt2, temperature=0.1, max_tokens=350)

        code = clean_code(code)

        if not code:
            continue

        try:
            result = env.python(code)
            stdout = result.get("stdout", "").strip()
            stderr = result.get("stderr", "").strip()

            if stdout and not stderr:
                return stdout
            elif stdout:
                # Got output but also errors - might still be valid
                if best_answer is None or len(stdout) > len(best_answer):
                    best_answer = stdout
                    best_confidence = 1
        except Exception:
            pass

    # Fallback: ask the small model directly
    answer = env.small(task + "\n\nReply with only the final answer, no explanation.", temperature=0.0)
    answer = answer.strip()
    if answer:
        return answer

    if best_answer:
        return best_answer

    return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n"
        "\n"
        "KEY INSIGHT: The small model is bad at mental arithmetic and reasoning, but decent at writing short Python programs. "
        "So solve() should ALWAYS ask the small model to write a Python program that computes the answer, then run that program with env.python(). "
        "This way, the actual computation is done by Python, not by the small model's flawed reasoning.\n"
        "\n"
        "Best practices for solve():\n"
        "1. Ask the small model to write a complete Python program that prints only the answer.\n"
        "2. Run that program with env.python() and return its stdout.\n"
        "3. If the program fails, fall back to asking the small model directly.\n"
        "4. Make sure the prompt to the small model is clear: 'Write a Python program that prints only the final answer.'\n"
        "\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
