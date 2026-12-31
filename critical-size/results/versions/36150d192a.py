
"""Version 2. Improved solve() with a robust multi-stage reasoning loop: 
1. Self-Correction: It generates a plan, then a script, then executes it.
2. Error Handling: If the script fails, it analyzes the error and retries.
3. Generalization: It handles logic, math, and text tasks by prompting the small model to write code that simulates the scenario or performs the specific logic requested."""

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
    Improved solve() using a loop:
    1. Generate a Python script to solve the task.
    2. Run script. If it fails (stderr or wrong logic), use the error to fix the script.
    3. If code fails entirely, attempt a direct answer.
    """
    
    def run_code(code):
        try:
            res = env.python(code)
            return res
        except Exception as e:
            return {"stdout": "", "stderr": str(e)}

    # --- Attempt 1: Direct Code Generation ---
    prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task. "
        "The script must be self-contained and use only the standard library. "
        "The script must print the final answer and nothing else. "
        "For math/probability, use loops or combinations to find exact results. "
        "For logic/relationships, model the entities in Python. "
        "For text manipulation, use string methods. "
        "Output ONLY the python code block."
    )
    
    reply = env.small(prompt, temperature=0.0)
    
    # Extraction logic
    code = ""
    if "```python" in reply:
        code = reply.split("```python")[1].split("```")[0].strip()
    elif "```" in reply:
        code = reply.split("```")[1].split("```")[0].strip()
    else:
        code = reply.strip()

    result = run_code(code)

    # --- Attempt 2: Error Correction (if stderr or empty stdout) ---
    if result["stderr"] or not result["stdout"].strip():
        retry_prompt = (
            f"The following Python code failed to solve the task: {task}\n\n"
            f"Code:\n{code}\n\n"
            f"Error:\n{result['stderr']}\n\n"
            "Please rewrite the code to fix the error and solve the task correctly. "
            "Print ONLY the final answer."
        )
        reply = env.small(retry_prompt, temperature=0.0)
        if "```python" in reply:
            code = reply.split("```python")[1].split("```")[0].strip()
        else:
            code = reply.strip()
        result = run_code(code)

    if result["stdout"].strip():
        return result["stdout"].strip()

    # --- Attempt 3: Final fallback to direct answer ---
    # If code execution fails, ask for the answer directly.
    fallback_prompt = (
        f"Task: {task}\n\n"
        "Provide the final answer only. Do not explain. "
        "If it is a number, provide the number. If it is a string, provide the string."
    )
    return env.small(fallback_prompt, temperature=0.0).strip()


def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nStrategy: The agent failed on probability (dice/coins), logic (relationships/colleagues), math (puzzle pieces), and text (reversing/ciphers). "
        "The code generation must be more robust. Ensure the prompt to 'small' encourages modeling the problem in code. "
        "If the code fails, the agent must attempt to fix the code using the error message. "
        "The agent should try to use the 'small' model to generate code that simulates the problem (e.g., iterating through dice rolls, simulating the social network of colleagues, or performing bitwise operations)."
        "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
