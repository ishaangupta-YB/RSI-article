
"""Version 2: Robust solve() using iterative code generation, verification, and multi-stage reasoning."""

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


def solve(task, env):
    """
    Answer one task using an iterative Code Interpreter approach.
    1. Attempt to generate a Python script to solve the task.
    2. If the script fails or the output is suspicious, try to refine the script.
    3. If all code attempts fail, use the small model as a direct solver.
    """

    # Attempt 1: Direct Code Generation
    prompt = (
        "You are a Python expert. Solve the following task by writing a complete Python script. "
        "The script must calculate the answer and print ONLY the final result to stdout. "
        "Do not include any explanations, markdown, or extra text. "
        "If the answer is a fraction, print it as 'numerator/denominator'. "
        "If the answer is a hex value, ensure it is formatted correctly. "
        "If the answer is a probability, use decimals if requested, or fractions if appropriate. "
        "TASK: " + task + "\n\n"
        "PYTHON CODE:"
    )

    code_attempt = env.small(prompt, temperature=0.0)
    
    def clean_code(c):
        if "```python" in c:
            c = c.split("```python")[1].split("```")[0]
        elif "```" in c:
            c = c.split("```")[1].split("```")[0]
        return c.strip()

    code_attempt = clean_code(code_attempt)

    # Try to execute the code
    for _ in range(2):  # Try up to 2 code attempts
        try:
            result = env.python(code_attempt)
            if result["stderr"] == "" and result["stdout"].strip():
                ans = result["stdout"].strip()
                # Heuristic: if the answer is extremely long, it might be the code itself or an error
                if len(ans) < 500:
                    return ans
        except Exception:
            pass

        # Attempt 2: Refinement (if first attempt failed)
        refine_prompt = (
            "Your previous Python code failed to solve the task correctly or produced an error. "
            "Please write a NEW, better Python script to solve this task. "
            "Ensure you handle edge cases and logic carefully. "
            "Print ONLY the final answer.\n\n"
            "TASK: " + task + "\n\n"
            "NEW PYTHON CODE:"
        )
        code_attempt = clean_code(env.small(refine_prompt, temperature=0.0))

    # Fallback: If code execution fails, ask the small model for the answer directly.
    # We use a more structured prompt to encourage precision.
    fallback_prompt = (
        "Solve the following task carefully. "
        "Provide only the final answer, no explanation.\n"
        "TASK: " + task + "\n"
        "FINAL ANSWER:"
    )
    return env.small(fallback_prompt, temperature=0.0).strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    
    cases = ""
    for r in wrong:
        cases += f"\nTASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}\n"

    prompt = (
        "You are an agent that improves itself. Your goal is to improve the 'solve' function. "
        "The current version failed on several tasks including math, logic, base conversion, and probability.\n\n"
        "CURRENT FILE:\n" + source + "\n\n"
        "FAILURE REPORT:\n" + cases + "\n"
        "SCORE: " + str(report["score"]) + "\n\n"
        "IMPROVEMENT STRATEGY:\n"
        "1. The small model is bad at math but good at writing code. The 'solve' function must leverage 'env.python' more aggressively.\n"
        "2. For probability/math tasks, the code should use libraries like 'fractions' or 'itertools' to be exact.\n"
        "3. For base conversions, ensure the code handles 'a-z' and '0-9' correctly.\n"
        "4. For string manipulation (reversing, ciphers), the code should be literal and robust.\n"
        "5. Implement a retry mechanism where if the first code attempt fails, we ask the small model to fix its own code.\n"
        "6. Ensure the final output is stripped of any extra characters.\n\n"
        "Reply with the complete new file in one ```python code block."
    )
    
    return extract(env.big(prompt))
