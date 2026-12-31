
"""Version 2. Improved solve() with a robust Python-execution-first strategy, 
error-correction loops, and a more sophisticated extraction mechanism."""

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    if FENCE + "python" in reply:
        parts = reply.split(FENCE + "python")[1:]
        # Try to find a block that contains both required functions
        for p in parts:
            block = p.split(FENCE)[0].strip()
            if "def solve" in block and "def improve" in block:
                return block
        # Fallback to the first block
        return parts[0].split(FENCE)[0].strip()
    return reply.strip()

def solve(task, env):
    """
    Attempts to solve a task by generating and executing Python code.
    Implements a retry loop with different prompting strategies if the first attempt fails.
    """
    
    def run_code(code):
        """Helper to run code and return the last printed line."""
        # Clean code from markdown if present
        if "```python" in code:
            code = code.split("```python")[1].split("```")[0].strip()
        elif "```" in code:
            code = code.split("```")[1].split("```")[0].strip()
            
        res = env.python(code)
        if res["stderr"]:
            return None, res["stderr"]
        if res["stdout"]:
            # Return the last non-empty line
            lines = [l.strip() for l in res["stdout"].splitlines() if l.strip()]
            return lines[-1] if lines else None, None
        return None, None

    # Strategy 1: Direct Python Script Generation
    # We explicitly tell the model to use Python for logic and print the result.
    prompt1 = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task. "
        "The script must: \n"
        "1. Perform all calculations, logic, or string manipulations.\n"
        "2. Print ONLY the final answer as the very last line of output.\n"
        "3. Use only the standard library.\n"
        "Example: If the task is 'What is 2+2', print '4'."
    )
    
    code, err = run_code(prompt1)
    if code:
        return code

    # Strategy 2: Self-Correction (if Strategy 1 failed or had stderr)
    if err:
        prompt2 = (
            f"The previous Python code failed with error: {err}\n"
            f"Task: {task}\n"
            "Please write a corrected Python script. Ensure it handles all edge cases "
            "and prints ONLY the final answer."
        )
        code, err = run_code(prompt2)
        if code:
            return code

    # Strategy 3: Zero-Shot (If code generation fails, ask for the answer directly)
    # This is a fallback for tasks that are purely linguistic or where the model 
    # refuses to write code.
    prompt3 = f"Task: {task}\n\nProvide only the final answer, nothing else."
    direct_answer = env.small(prompt3, temperature=0.0).strip()
    # Remove common markdown artifacts if the small model included them
    if direct_answer.startswith("```"):
        direct_answer = direct_answer.split("\n")[1].split("\n")[0].strip()
    
    return direct_answer

def improve(source, report, env):
    """Analyzes failures and improves the agent's reasoning and coding capabilities."""
    wrong = [r for r in report["results"] if not r["correct"]]
    
    # Analyze the nature of failures
    cases = ""
    for r in wrong:
        cases += f"\nTASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}\n"

    prompt = (
        "You are an expert AI engineer. You are improving a self-improving agent.\n"
        "The agent's `solve()` function uses `env.small` to write Python code and `env.python` to run it.\n"
        "The agent's goal is to maximize the success rate on a wide variety of tasks (math, logic, coding, ciphers).\n\n"
        "Current Performance Report:\n"
        f"Score: {report['score']}\n"
        f"Failures:\n{cases}\n\n"
        "Analysis of Failures:\n"
        "- If 'GOT' is a partial answer or wrong number: The Python script logic was flawed or the model didn't use Python for math.\n"
        "- If 'GOT' is the original task: The model failed to provide any answer/code.\n"
        "- If 'GOT' is a formatted version of the expected answer (e.g., missing '0x'): The model needs better formatting instructions.\n"
        "- If 'GOT' is a wrong string: The logic for string manipulation (like Caesar ciphers) is missing.\n\n"
        "Improvement Instructions:\n"
        "1. Make `solve()` more robust in extracting code from `env.small`'s output.\n"
        "2. Implement a more aggressive retry mechanism: if the first script fails, feed the error back to the model.\n"
        "3. Improve the prompt sent to `env.small` to ensure it understands it MUST use Python for any calculation.\n"
        "4. Add a fallback to a 'direct answer' mode if code generation is clearly not working.\n"
        "5. Ensure the `extract` function is very reliable.\n\n"
        "Return the complete updated source code in a single ```python block.\n\n"
        "CURRENT SOURCE:\n" + source
    )
    
    # Use the big model to reason about the improvements
    improved_code = env.big(prompt)
    return extract(improved_code)
