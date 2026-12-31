
"""Version 2. Improved solve() with robust code extraction, structured prompting, and multi-stage execution."""

FENCE = "`" * 3

def extract_code(text):
    """Robustly extract Python code from a string."""
    if "```python" in text:
        return text.split("```python")[1].split("```")[0].strip()
    elif "```" in text:
        return text.split("```")[1].split("```")[0].strip()
    return text.strip()

def solve(task, env):
    """
    Answer the task by leveraging env.small to write Python code and env.python to execute it.
    Uses a multi-step approach: 
    1. Direct Code Generation (Primary)
    2. Refined Code Generation (If primary fails)
    3. Direct Answer (Fallback)
    """

    # Attempt 1: Highly structured prompt for code generation
    # We explicitly tell the model to use libraries or logic to solve the specific task.
    prompt_1 = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task. The script must:\n"
        "1. Perform all calculations, logic, or parsing internally.\n"
        "2. Print ONLY the final answer as the very last line of output.\n"
        "3. Use robust methods (e.g., for base conversion use int(n, base), for math use math module).\n"
        "4. For probability, return a reduced fraction string like '1/60'.\n"
        "5. For Caesar ciphers, iterate through all possible shifts.\n"
        "6. For word problems, model the entities with variables.\n\n"
        "Provide the code in a ```python block."
    )

    reply = env.small(prompt_1)
    code = extract_code(reply)
    
    # Try running the code up to 3 times if it fails (to allow for different code versions)
    for _ in range(3):
        try:
            res = env.python(code)
            if not res["stderr"] and res["stdout"].strip():
                # Success!
                return res["stdout"].strip()
            elif res["stderr"]:
                # If there's an error, try to ask the model to fix it
                fix_prompt = (
                    f"The following Python code failed with error: {res['stderr']}\n"
                    f"Code:\n{code}\n"
                    f"Task: {task}\n"
                    "Please provide the corrected code in a ```python block."
                )
                reply = env.small(fix_prompt)
                code = extract_code(reply)
            else:
                break
        except Exception:
            break

    # Attempt 2: If code generation fails, try a simpler prompt to get just the answer
    # This is a fallback if the small model struggles to write code for a specific task.
    reply = env.small(f"Solve this task and provide only the final answer: {task}")
    return reply.strip()


def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    
    cases = ""
    if wrong:
        cases = "\n".join([f"TASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}" for r in wrong])

    prompt = (
        "You are an expert AI developer. Improve the 'solve' function to maximize the score.\n\n"
        "CURRENT FAILURES:\n"
        f"{cases}\n\n"
        "ANALYSIS OF FAILURES:\n"
        "- Some tasks require precise math (dice probabilities, area/perimeter).\n"
        "- Some tasks require base conversion (base-4 to base-15).\n"
        "- Some tasks require logic/counting (animal legs, family relationships).\n"
        "- Some tasks require string manipulation (reversing lists, Caesar ciphers).\n"
        "- The 'GOT' values suggest the model is either hallucinating or failing to use the Python tool effectively.\n\n"
        "IMPROVEMENT STRATEGY:\n"
        "1. The prompt to env.small must be extremely explicit about HOW to use Python (e.g., 'use itertools for combinations', 'use int(x, base) for base conversion').\n"
        "2. The extraction logic must be bulletproof.\n"
        "3. If the first code attempt fails, the agent should use the error message to 'self-debug' by sending the error back to env.small.\n"
        "4. Ensure the final output of the script is just the answer, nothing else.\n\n"
        "Return the complete new file in one ```python code block.\n\n"
        "CURRENT SOURCE:\n" + source
    )
    
    return extract_code(env.big(prompt))

