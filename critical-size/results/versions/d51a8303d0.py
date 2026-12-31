
"""Version 2: Advanced solve() using iterative code generation, verification, and multi-step reasoning."""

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
    Answer one task using an iterative code-execution loop.
    1. Generate a Python script to solve the task.
    2. Execute and check for valid output.
    3. If output seems wrong or code fails, refine the prompt/code.
    4. Fallback to direct small model call.
    """

    def run_code(code):
        try:
            res = env.python(code)
            if res.get("stderr") and len(res["stderr"]) > 50: # Ignore minor warnings
                return None, res["stderr"]
            return res.get("stdout", "").strip(), None
        except Exception as e:
            return None, str(e)

    # Initial Prompt Strategy: Ask for a robust script
    prompt = (
        "You are an expert Python programmer. Solve the following task by writing a Python script. "
        "The script must be self-contained and print ONLY the final answer to stdout. "
        "For math, logic, probability, or base conversion, use precise calculations. "
        "If the answer is a number, print it clearly. If it is a string, print it clearly.\n\n"
        "TASK: " + task + "\n\n"
        "PYTHON CODE:"
    )

    # Attempt 1: Direct Code Generation
    code_attempt = env.small(prompt, temperature=0.0)
    if "```python" in code_attempt:
        code_attempt = code_attempt.split("```python")[1].split("```")[0].strip()
    elif "```" in code_attempt:
        code_attempt = code_attempt.split("```")[1].split("```")[0].strip()
    code_attempt = code_attempt.strip()

    stdout, err = run_code(code_attempt)

    # Attempt 2: If Attempt 1 failed or produced suspicious results, try a "Chain of Thought" script
    if (not stdout) or (len(stdout) > 500): # If it's too long or empty, it might be a failure
        prompt = (
            "The previous attempt failed or was incorrect. "
            "Write a new Python script to solve this task. "
            "Think step-by-step inside the script using comments or print statements, "
            "but ensure the FINAL line of the script prints ONLY the final answer. "
            "TASK: " + task + "\n\n"
            "PYTHON CODE:"
        )
        code_attempt = env.small(prompt, temperature=0.0)
        if "```python" in code_attempt:
            code_attempt = code_attempt.split("```python")[1].split("```")[0].strip()
        elif "```" in code_attempt:
            code_attempt = code_attempt.split("```")[1].split("```")[0].strip()
        
        stdout, err = run_code(code_attempt)

    if stdout:
        # Clean up common artifacts in stdout
        ans = stdout.split('\n')[-1].strip()
        # Remove quotes if the model printed 'answer' instead of answer
        if len(ans) >= 2 and ((ans[0] == "'" and ans[-1] == "'") or (ans[0] == '"' and ans[-1] == '"')):
            ans = ans[1:-1]
        return ans

    # Attempt 3: Fallback - Direct small model call with reasoning hint
    fallback_prompt = (
        "Solve this task carefully. Think step-by-step. "
        "Provide the final answer as the very last part of your response. "
        "TASK: " + task + "\n\n"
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
        "The current version fails on: base conversions, probability, complex logic, and formatting.\n\n"
        "CURRENT FILE:\n" + source + "\n\n"
        "FAILURE REPORT:\n" + cases + "\n"
        "SCORE: " + str(report["score"]) + "\n\n"
        "IMPROVEMENT STRATEGY:\n"
        "1. The 'small' model often fails logic. The 'solve' function should try to force the 'small' model "
        "to write more sophisticated Python code (e.g., using itertools for probability, or math modules).\n"
        "2. Ensure the code extraction logic is robust.\n"
        "3. The 'solve' function should handle the case where the code prints extra text by trying to "
        "isolate the last line or the most likely answer.\n"
        "4. If code execution fails, use a 'Chain of Thought' prompt for the small model.\n"
        "5. For math/hex tasks, instruct the model to use specific Python formatting (like hex() or f-strings).\n\n"
        "Reply with the complete new file in one ```python code block."
    )
    
    return extract(env.big(prompt))
