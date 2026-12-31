
"""Version 1: Improved with a Python-based reasoning loop. 
The agent now uses its Python environment to verify logic and perform calculations,
which mitigates the small model's weaknesses in arithmetic and base conversion."""

FENCE = "`" * 3

def solve(task, env):
    """Answer one task using a code-generation approach to ensure accuracy."""
    # We prompt the small model to write a Python script that solves the problem.
    # This leverages the small model's strength in writing Python and the env.python's accuracy.
    prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task. "
        "The script must print the final answer as its only output. "
        "Do not include any other text or explanation in the stdout. "
        "Use only the standard library. If the task requires math, calculate it exactly."
    )
    
    # Try to solve it via Python code execution
    code_response = env.small(prompt, temperature=0.0)
    
    # Extract code block if the model wrapped it in triple backticks
    code = code_response
    if "```python" in code_response:
        code = code_response.split("```python", 1)[1].rsplit("```", 1)[0].strip()
    elif "```" in code_response:
        code = code_response.split("```", 1)[1].rsplit("```", 1)[0].strip()

    # Run the code
    result = env.python(code)
    
    if result["stderr"] == "" and result["stdout"].strip():
        # Success! Return the stdout
        return result["stdout"].strip()
    
    # Fallback: If code fails, try a direct small model call as a last resort
    return env.small(task + "\n\nReply with only the final answer.", temperature=0.0)


def improve(source, report, env):
    """Write a better version of this file using analysis of failures."""
    wrong = [r for r in report["results"] if not r["correct"]]
    
    # Build a detailed context for the big model
    cases = ""
    for i, r in enumerate(wrong):
        cases += f"\n--- FAILURE {i+1} ---\nTASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}\n"

    prompt = (
        "You are an expert self-improving AI agent. You are improving a single-file Python program.\n"
        "The program contains two functions: `solve(task, env)` and `improve(source, report, env)`.\n"
        "The `solve` function is the one being tested. It must use `env.small` (a weak model) "
        "and `env.python` (a code executor) to solve tasks.\n\n"
        "CURRENT STATE:\n"
        f"Current Score: {report['score']}\n"
        f"Failures:\n{cases}\n"
        "The failures show that the previous version failed at math, base conversion, and logic.\n"
        "The current strategy is to use the small model to write Python code and run it.\n"
        "Improve the strategy. For example, you could improve the prompt sent to the small model, "
        "add error handling, add a retry mechanism with a different prompt, or add a 'verification' step "
        "where the code is checked for common mistakes.\n\n"
        "RULES:\n"
        "- The output must be a single Python file.\n"
        "- Keep the function signatures `solve(task, env)` and `improve(source, report, env)`.\n"
        "- Use only the Python standard library.\n"
        "- The `solve` function must return a string.\n\n"
        "YOUR CURRENT FILE:\n" + source + "\n\n"
        "Return the improved code inside a single " + FENCE + "python code block."
    )
    
    reply = env.big(prompt)
    
    # Extract code from the big model's response
    if "```python" in reply:
        return reply.split("```python", 1)[1].rsplit("```", 1)[0].strip()
    elif "```" in reply:
        return reply.split("```", 1)[1].rsplit("```", 1)[0].strip()
    return reply
