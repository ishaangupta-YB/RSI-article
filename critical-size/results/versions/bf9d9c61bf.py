
"""Version 2. Robust code extraction, iterative debugging, and multi-strategy reasoning."""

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
            return b
        except: 
            continue
    return blocks[0]

def solve(task, env):
    """
    Solve tasks using a multi-stage approach:
    1. Attempt to generate and run a Python script (best for math/logic).
    2. If code fails, attempt to debug the code using the error message.
    3. If code is unsuitable, use CoT prompting for a direct answer.
    """

    def run_code(code):
        """Helper to run code and return stdout/stderr."""
        try:
            res = env.python(code)
            return res["stdout"].strip(), res["stderr"].strip()
        except Exception as e:
            return "", str(e)

    def clean_code(text):
        """Extract code from markdown blocks."""
        if "```python" in text:
            return text.split("```python")[1].split("```")[0].strip()
        elif "```" in text:
            return text.split("```")[1].split("```")[0].strip()
        return text.strip()

    # --- STRATEGY 1: Python Execution ---
    # We ask for a script that calculates the answer and prints it.
    prompt_code = (
        "Solve this task by writing a Python script. The script must print ONLY the final answer to stdout. "
        "Use the standard library. Do not include any other text in the output. "
        "Task: " + task + "\n\n"
        "Write the Python code inside a ```python block."
    )
    
    resp = env.small(prompt_code, temperature=0.0)
    code = clean_code(resp)
    
    # Try running the code
    stdout, stderr = run_code(code)
    
    # If it failed, try one round of self-correction (Attempt 2/3)
    if stderr:
        debug_prompt = (
            "The following Python code failed to solve the task: " + task + "\n"
            "Code:\n" + code + "\n"
            "Error: " + stderr + "\n"
            "Please fix the code and provide the corrected version in a ```python block. "
            "Ensure it prints only the final answer."
        )
        resp = env.small(debug_prompt, temperature=0.0)
        code = clean_code(resp)
        stdout, stderr = run_code(code)

    if not stderr and stdout:
        # Take the first line of stdout as the answer
        return stdout.split('\n')[0].strip()

    # --- STRATEGY 2: Chain of Thought (Fallback) ---
    # If code generation fails or is inappropriate, use CoT.
    # We use a structured prompt to force the model to provide a clear answer.
    cot_prompt = (
        "Solve the following task step by step. "
        "After your reasoning, provide the final answer on a new line starting with 'FINAL_ANSWER: '.\n\n"
        "Task: " + task
    )
    
    resp = env.small(cot_prompt, temperature=0.0)
    if "FINAL_ANSWER:" in resp:
        return resp.split("FINAL_ANSWER:")[-1].strip()
    
    # Final attempt: direct question
    return env.small(task + "\n\nProvide only the answer.", temperature=0.0).strip()


def improve(source, report, env):
    """Analyze failures and upgrade the agent's logic or extraction capabilities."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join(f"TASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}" for r in wrong)
    
    prompt = (
        "You are an expert AI engineer improving a self-improving agent. "
        "The agent uses a small, unreliable model (env.small) to solve tasks. "
        "The small model is good at writing code but bad at math and spelling. "
        "It is limited to 3 calls per task. "
        "The current agent uses a Python-first approach but fails on certain logic or formatting tasks.\n\n"
        + env.doc + "\n\n"
        "CURRENT CODE:\n" + source + "\n\n"
        "SCORE: " + str(report["score"]) + "\n"
        "FAILED TASKS:\n" + cases + "\n\n"
        "IMPROVEMENT GOALS:\n"
        "1. Improve code extraction (handle messy markdown).\n"
        "2. Implement error handling/debugging for the Python execution loop.\n"
        "3. Ensure the fallback (CoT) is robust if code fails.\n"
        "4. Make sure the agent doesn't waste calls on tasks that don't need code.\n\n"
        "Return the full improved source code in a single ```python block."
    )
    
    # Use the big model to reason about the improvement
    improved_code = env.big(prompt)
    return extract(improved_code)
