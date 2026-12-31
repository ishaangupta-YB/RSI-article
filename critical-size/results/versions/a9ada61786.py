
"""Version 2: Robust solve() using a self-correcting Code Interpreter pattern."""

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
    Answer one task using a multi-stage approach:
    1. Attempt to solve via Python script generation (best for math/logic).
    2. If code fails or output is suspicious, retry with a more descriptive prompt.
    3. If code execution is impossible, fallback to direct small model reasoning.
    """

    def try_code(prompt_template, task_text):
        prompt = prompt_template.format(task=task_text)
        code_attempt = env.small(prompt, temperature=0.0)
        
        # Clean code attempt
        if "```python" in code_attempt:
            code_attempt = code_attempt.split("```python")[1].split("```")[0].strip()
        elif "```" in code_attempt:
            code_attempt = code_attempt.split("```")[1].split("```")[0].strip()
        code_attempt = code_attempt.strip()
        
        # Basic cleanup for common small model mistakes
        code_attempt = code_attempt.replace("import math", "import math\n")
        
        try:
            result = env.python(code_attempt)
            if result["stderr"] == "" and result["stdout"].strip():
                return result["stdout"].strip()
        except Exception:
            pass
        return None

    # Strategy 1: Pure Code Generation
    # We ask for a script that handles the specific task logic.
    code_prompt = (
        "You are a Python expert. Solve the following task by writing a complete Python script. "
        "The script should perform the necessary calculations or logic and print ONLY the final answer to stdout. "
        "For math, use precise calculations. For strings, use string manipulation. "
        "For probability, use exact fractions or high-precision floats as requested. "
        "Do not include any explanations, only the code.\n\n"
        "TASK: {task}\n\n"
        "PYTHON CODE:"
    )
    
    ans = try_code(code_prompt, task)
    if ans:
        return ans

    # Strategy 2: Iterative Refinement (Code + Reasoning)
    # If the first attempt failed, the code might have been too simple or buggy.
    # We try to provide a more structured prompt asking for a robust script.
    refine_prompt = (
        "You are an expert programmer. The previous attempt to solve this via code failed. "
        "Please write a robust Python script to solve this task. "
        "Ensure you handle edge cases (like hex formatting, large numbers, or specific string requirements). "
        "The script must print ONLY the final answer.\n\n"
        "TASK: {task}\n\n"
        "PYTHON CODE:"
    )
    ans = try_code(refine_prompt, task)
    if ans:
        return ans

    # Strategy 3: Fallback to direct Small Model response
    # This is used for tasks that are clearly linguistic or where code is overkill.
    # We add a instruction to be very careful about the format.
    fallback_prompt = (
        f"Task: {task}\n\n"
        "Instruction: Solve the task above. Provide ONLY the final answer. "
        "Do not include any introductory text, explanations, or markdown. "
        "If it's a math problem, provide the number. If it's a word, provide the word."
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
        "The current version fails on: math precision, logic puzzles, string manipulation, and formatting (like hex).\n\n"
        "CURRENT FILE:\n" + source + "\n\n"
        "FAILURE REPORT:\n" + cases + "\n"
        "SCORE: " + str(report["score"]) + "\n\n"
        "IMPROVEMENT STRATEGY:\n"
        "1. Improve the 'try_code' logic to be more resilient to small model errors.\n"
        "2. Ensure the prompt for code generation explicitly asks for specific formats (e.g., 'print the result as a hex string starting with 0x' or 'print the fraction as a/b').\n"
        "3. Add a second attempt at code generation with a more 'reasoning-heavy' prompt if the first fails.\n"
        "4. Ensure the fallback mechanism is a clean, direct answer.\n"
        "5. The 'solve' function should be able to handle complex logic like 'how many female colleagues' by generating code that builds the social graph.\n\n"
        "Reply with the complete new file in one ```python code block."
    )
    
    return extract(env.big(prompt))
