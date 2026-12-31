
"""Version 2: Improved solve() using a self-correcting loop and more robust code generation."""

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
    Answer one task using a multi-step verification loop.
    1. Generate Python code via env.small.
    2. Execute code via env.python.
    3. If output is suspicious or execution fails, attempt to fix the code or use fallback.
    """

    def attempt_code_execution(prompt_template, task_text):
        prompt = prompt_template.format(task=task_text)
        code_attempt = env.small(prompt, temperature=0.0)
        
        # Clean code attempt
        if "```python" in code_attempt:
            code_attempt = code_attempt.split("```python")[1].split("```")[0].strip()
        elif "```" in code_attempt:
            code_attempt = code_attempt.split("```")[1].split("```")[0].strip()
        code_attempt = code_attempt.strip()
        
        # Remove potential leading/trailing text that isn't code
        if not code_attempt.startswith(("import", "def", "class", "x =", "y =", "print", "from")):
            # Try to find the first line that looks like code if small model added chatter
            lines = code_attempt.split('\n')
            for i, line in enumerate(lines):
                if any(line.startswith(s) for s in ["import", "def", "class", "print", "x =", "y =", "z =", "n =", "val =", "ans ="]):
                    code_attempt = '\n'.join(lines[i:]).strip()
                    break

        try:
            result = env.python(code_attempt)
            if result["stderr"] == "" and result["stdout"].strip():
                return result["stdout"].strip(), True
        except Exception:
            pass
        return None, False

    # Strategy 1: Code Interpreter (Primary)
    code_prompt = (
        "You are a Python expert. Solve the following task by writing a complete Python script. "
        "The script must handle all logic, math, or string manipulations precisely. "
        "The script should print ONLY the final answer to stdout. "
        "For math, use high precision. For probability, output as a reduced fraction if requested. "
        "For hex, ensure the correct format. "
        "Do not include explanations, only the code.\n\n"
        "TASK: {task}\n\n"
        "PYTHON CODE:"
    )
    
    ans, success = attempt_code_execution(code_prompt, task)
    if success:
        # Simple heuristic: if the answer is just the task repeated, it likely failed logic
        if ans.lower() != task.lower() and len(ans) < 500:
            return ans

    # Strategy 2: Self-Correction (If code failed or output looks like a repeat)
    # We ask the small model to fix its own code or try a different logic.
    retry_prompt = (
        "The previous Python code failed to solve the task correctly. "
        "Please provide a NEW, improved Python script that solves the task. "
        "Ensure you handle edge cases and use robust logic. "
        "Print only the final answer.\n\n"
        "TASK: {task}\n\n"
        "PYTHON CODE:"
    )
    ans, success = attempt_code_execution(retry_prompt, task)
    if success:
        return ans

    # Strategy 3: Direct Small Model Call (Fallback)
    # Used for tasks that are more linguistic or when code generation is consistently failing.
    fallback_prompt = (
        "Solve this task directly. Provide ONLY the final answer, nothing else.\n"
        "TASK: " + task
    )
    return env.small(fallback_prompt, temperature=0.0).strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    
    cases = ""
    for r in wrong:
        cases += f"\nTASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}\n"

    prompt = (
        "You are an agent that improves itself. Your goal is to improve the 'solve' function to be extremely robust "
        "across math, logic, base conversions, probability, and string manipulation.\n\n"
        "CURRENT FILE:\n" + source + "\n\n"
        "FAILURE REPORT:\n" + cases + "\n"
        "SCORE: " + str(report["score"]) + "\n\n"
        "IMPROVEMENT GOALS:\n"
        "1. Improve the code cleaning logic (small model often includes markdown or text).\n"
        "2. Implement a retry mechanism: if the first code attempt fails or produces a result similar to the task, try again.\n"
        "3. Ensure the code generation prompt is extremely explicit about precision (fractions, hex, etc.).\n"
        "4. Add a more aggressive fallback for linguistic/logic tasks if code execution fails.\n"
        "5. Ensure the code handles large numbers and floating point precision correctly.\n\n"
        "Reply with the complete new file in one ```python code block."
    )
    
    return extract(env.big(prompt))
