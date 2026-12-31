
"""Version 2. Improved solve() with robust Python execution, error recovery, and multi-stage verification."""

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        # Fallback for different markdown styles
        if "```python" in reply:
            parts = [reply.split("```python")[1].split("```")[0]]
        else:
            return reply
    
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
            if "def solve" in b: return b
        except: continue
    return blocks[0]

def solve(task, env):
    """
    A robust solver that prioritizes Python execution for accuracy, 
    uses a multi-pass approach for code generation, and falls back to 
    reasoning if code fails.
    """

    def run_python_attempt(prompt_suffix):
        prompt = (
            f"Task: {task}\n\n"
            f"Instruction: {prompt_suffix}\n"
            "Write a Python script that calculates the answer and prints it. "
            "The output must be ONLY the final answer (no extra text). "
            "Use the standard library. If the answer is a hex value, print it as requested."
            "\n\n```python"
        )
        reply = env.small(prompt)
        
        # Extract code
        code = ""
        if "```python" in reply:
            code = reply.split("```python")[1].split("```")[0].strip()
        elif "```" in reply:
            code = reply.split("```")[1].split("```")[0].strip()
        else:
            code = reply.strip()
        
        # Clean up code (remove leading/trailing comments or text)
        if "import" not in code and "def" not in code and "print" not in code:
             # If the model just gave code without a block, try to find the print statement
             pass

        try:
            res = env.python(code)
            if res["stderr"] == "" and res["stdout"].strip():
                return res["stdout"].strip().split('\n')[0].strip()
            # If stderr exists, we might still have stdout
            if res["stdout"].strip():
                return res["stdout"].strip().split('\n')[0].strip()
        except:
            pass
        return None

    # Attempt 1: Direct Python execution (Best for Math/Logic/Base conversion)
    ans = run_python_attempt("Solve this using a Python script.")
    if ans: return ans

    # Attempt 2: Python execution with more guidance (if Attempt 1 failed)
    # This helps with tricky formatting or specific logic requirements
    ans = run_python_attempt("Think step by step inside the Python script using comments, then print the final answer.")
    if ans: return ans

    # Attempt 3: Reasoning (CoT) via Small Model
    # Used for word problems or when code fails to capture the logic
    cot_prompt = (
        f"Task: {task}\n\n"
        "Analyze the task carefully. "
        "1. Identify the core question. "
        "2. Perform step-by-step reasoning. "
        "3. State the final answer clearly. "
        "Format the final answer as: 'Final Answer: <answer>'"
    )
    cot_reply = env.small(cot_prompt)
    if "Final Answer:" in cot_reply:
        # Extract the part after "Final Answer:"
        parts = cot_reply.split("Final Answer:")
        return parts[-1].strip().strip('\"').strip("'")

    # Attempt 4: Final fallback - direct answer
    return env.small(f"Task: {task}\nReply with only the final answer.")

def improve(source, report, env):
    """Analyzes failures and generates a more robust version."""
    wrong = [r for r in report["results"] if not r["correct"]]
    
    # Construct a detailed failure analysis for the big model
    failure_analysis = ""
    for i, r in enumerate(wrong):
        failure_analysis += f"\n--- Failure {i+1} ---\n"
        failure_analysis += f"TASK: {r['task']}\n"
        failure_analysis += f"EXPECTED: {r['expected']}\n"
        failure_analysis += f"GOT: {r['got']}\n"
        if r.get("error"):
            failure_analysis += f"ERROR: {r['error']}\n"

    prompt = (
        "You are an expert AI engineer improving a self-improving agent. "
        "The agent's goal is to solve tasks using a small, unreliable model (env.small) "
        "and a Python interpreter (env.python). "
        "\n\n" + env.doc + "\n\n"
        "CURRENT SOURCE:\n" + source + "\n\n"
        "FAILURE REPORT:\n" + failure_analysis + "\n\n"
        "CRITICAL OBSERVATIONS FROM FAILURES:\n"
        "- Some tasks require precise math or base conversion (Python is better).\n"
        "- Some tasks require counting specific attributes (Python is better).\n"
        "- Some tasks involve hex formatting or negative numbers (Python is better).\n"
        "- The small model often fails to follow 'print only the answer' instructions.\n"
        "- Extraction of code from the small model's response must be extremely robust.\n\n"
        "INSTRUCTIONS:\n"
        "1. Improve 'solve' to be more resilient. Use multiple attempts with different prompting strategies.\n"
        "2. Ensure the Python code extraction handles various markdown formats and noise.\n"
        "3. For math/logic, favor Python. For reasoning, use CoT.\n"
        "4. Improve the 'run_python_attempt' logic to handle errors or empty outputs better.\n"
        "5. Return the full code in a ```python block."
    )
    
    # Use the big model to brainstorm the improvement
    improved_code_raw = env.big(prompt)
    return extract(improved_code_raw)
