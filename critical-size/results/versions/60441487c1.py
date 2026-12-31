
"""Version 2. Improved solve() with a self-correction loop, multi-stage reasoning, and robust code extraction."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts: 
        # Fallback if no markdown block is found
        return reply.strip()
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try: 
            compile(b, "agent.py", "exec")
            if "def solve" in b and "def improve" in b: 
                return b
        except: 
            continue
    return blocks[0]


def solve(task, env):
    """
    Solve tasks using a multi-stage approach:
    1. Generate a Python script to solve the task.
    2. If the script fails, analyze the error and retry with a corrected script.
    3. If coding fails, attempt a direct reasoning step.
    """

    def run_code(code):
        try:
            # Clean code from common markdown artifacts if present
            if "```python" in code:
                code = code.split("```python")[1].split("```")[0].strip()
            elif "```" in code:
                code = code.split("```")[1].split("```")[0].strip()
            
            res = env.python(code)
            if res["stderr"]:
                return None, res["stderr"]
            return res["stdout"].strip(), None
        except Exception as e:
            return None, str(e)

    # Stage 1: Generate and run a Python script
    prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task. "
        "The script must be self-contained and use only the standard library. "
        "Calculate the answer and print ONLY the final answer string. "
        "Example: if the answer is 1435, the last line should be 'print(1435)'."
    )
    
    script = env.small(prompt, temperature=0.0)
    stdout, stderr = run_code(script)

    # Stage 2: Self-Correction (if script failed)
    if stderr:
        retry_prompt = (
            f"The previous Python script failed.\n"
            f"Task: {task}\n"
            f"Script: {script}\n"
            f"Error: {stderr}\n\n"
            "Please write a corrected Python script that solves the task correctly. "
            "Ensure the final answer is printed clearly."
        )
        script = env.small(retry_prompt, temperature=0.0)
        stdout, stderr = run_code(script)

    if stdout:
        # Double check if the output looks like a single answer
        # Some models might print extra text; we try to extract the last line or digit sequence
        lines = stdout.splitlines()
        if lines:
            return lines[-1].strip()

    # Stage 3: Direct Reasoning (if coding fails or yields nothing)
    # We ask the model to think step-by-step and then provide the answer
    reasoning_prompt = (
        f"Task: {task}\n\n"
        "Solve this task step-by-step. After your reasoning, provide the final answer "
        "on a new line starting with 'ANSWER: '."
    )
    reasoning_reply = env.small(reasoning_prompt, temperature=0.0)
    
    if "ANSWER:" in reasoning_reply:
        return reasoning_reply.split("ANSWER:")[-1].strip()
    
    # Final fallback: just try to get the raw answer
    return env.small(f"What is the answer to this task? Provide ONLY the answer: {task}", temperature=0.0).strip()


def improve(source, report, env):
    """Analyze failures and improve the reasoning/coding strategy."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join(f"TASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}" for r in wrong)
    
    prompt = (
        "You are an expert developer improving an autonomous agent. "
        "The agent uses a small model to generate Python code to solve tasks. "
        "The goal is to maximize the 'solve' function's success rate across diverse tasks (math, logic, strings, etc.).\n\n"
        "CURRENT SOURCE:\n" + source + "\n\n"
        "FAILURE REPORT:\n" + cases + "\n\n"
        "OBSERVATIONS:\n"
        "1. Logic errors: The small model might generate code with logical flaws (e.g., incorrect math or misunderstanding constraints).\n"
        "2. Extraction errors: The code might not be extracted correctly from the model's response.\n"
        "3. Output errors: The model might print extra text instead of just the answer.\n\n"
        "IMPROVEMENT STRATEGY:\n"
        "- Improve the 'run_code' logic to be more robust.\n"
        "- Enhance the 'solve' function to include a 'self-correction' loop where it sees the error and tries again.\n"
        "- Refine the prompts to the small model to be more explicit about the output format (e.g., 'print(result)').\n"
        "- If the script fails, implement a more aggressive fallback to direct reasoning.\n"
        "- Ensure the agent handles different types of tasks (like Caesar ciphers or social logic) by encouraging code-based simulation.\n\n"
        "Return the complete improved source code in a single ```python block."
    )
    
    # Use the big model to generate the new source
    new_source = env.big(prompt)
    return extract(new_source)
