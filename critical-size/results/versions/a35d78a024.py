
"""Version 2. Robust Python-first approach with iterative debugging and structured reasoning."""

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
    Improved solve() strategy:
    1. Code-First: Generate a Python script. If it fails, use the error to debug/retry.
    2. Reasoning-Fallback: If code fails or is inappropriate, use CoT reasoning.
    3. Verification: Try to extract the answer from the CoT output or code output.
    """
    
    # --- Strategy 1: Python Scripting with Error Correction ---
    # We allow up to 3 attempts to write/fix code.
    code_attempts = 3
    last_error = ""
    
    for attempt in range(code_attempts):
        prompt = (
            f"Task: {task}\n\n"
            "Write a Python script to solve this task. The script must print the final answer as its only output. "
            "Ensure you handle all details (e.g., counting legs, base conversion, logic puzzles). "
            "Use the standard library only.\n"
        )
        if attempt > 0:
            prompt += f"\nYour previous code failed with error: {last_error}. Please fix it."
            
        code_reply = env.small(prompt)
        
        # Robust code extraction
        code = ""
        if "```python" in code_reply:
            code = code_reply.split("```python")[1].split("```")[0].strip()
        elif "```" in code_reply:
            code = code_reply.split("```")[1].split("```")[0].strip()
        else:
            code = code_reply.strip()
            
        # Clean up potential markdown artifacts
        if code.startswith("python"): code = code[6:].strip()

        try:
            if code:
                result = env.python(code)
                if result["stderr"] == "" and result["stdout"].strip():
                    # Success! Return the first line of output
                    ans = result["stdout"].strip().split('\n')[0].strip()
                    # Basic check: if the answer is 'None', it failed to print correctly
                    if ans != "None":
                        return ans
                else:
                    last_error = result["stderr"]
            else:
                last_error = "No code found in response."
        except Exception as e:
            last_error = str(e)

    # --- Strategy 2: Chain of Thought Reasoning ---
    # If code fails, we use CoT. We ask for a very specific format.
    cot_prompt = (
        f"Task: {task}\n\n"
        "Analyze the task carefully. Solve it step-by-step. "
        "Be extremely precise with logic and arithmetic. "
        "After your reasoning, provide the final answer in this exact format: "
        "Final Answer: <answer>"
    )
    
    cot_reply = env.small(cot_prompt)
    if "Final Answer:" in cot_reply:
        ans = cot_reply.split("Final Answer:")[-1].strip()
        # Clean up any trailing punctuation or quotes
        return ans.strip('\"\' .')
    
    # --- Strategy 3: Final Fallback ---
    # Direct answer attempt
    fallback = env.small(f"Task: {task}\nProvide only the final answer.")
    return fallback.strip('\"\' .')


def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join(f"TASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}" for r in wrong)
    
    prompt = (
        "You are an expert AI engineer improving a self-improving agent. "
        "The current agent uses a Python-first approach with error correction and a CoT fallback.\n\n"
        "RULES:\n"
        "- solve(task, env) must be robust.\n"
        "- env.small is weak at math/spelling but good at code.\n"
        "- env.python is the key to accuracy.\n"
        "- The next version will face unseen tasks (logic, math, string manipulation, etc.).\n\n"
        "CURRENT SCORE: " + str(report["score"]) + "\n"
        "FAILED TASKS:\n" + cases + "\n\n"
        "IMPROVEMENT GOALS:\n"
        "1. Improve the Python generation prompt to be more explicit about edge cases.\n"
        "2. Improve the code extraction logic.\n"
        "3. Improve the error-handling loop in solve().\n"
        "4. Ensure the CoT fallback is used effectively if code fails.\n\n"
        "CURRENT SOURCE:\n" + source + "\n\n"
        "Return the complete improved source code in one ```python block."
    )
    
    # Use the big model to generate the new source
    improved_source_raw = env.big(prompt)
    return extract(improved_source_raw)
