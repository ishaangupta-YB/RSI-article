
"""Version 2. Improved solve() with a robust multi-stage execution loop, error correction, and specialized handling for code extraction and fallback."""

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts: 
        # Fallback for cases where the model might not use the fence correctly
        if "def solve" in reply and "def improve" in reply:
            return reply.strip()
        raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try: 
            compile(b, "agent.py", "exec")
            if "def solve" in b and "def improve" in b: return b
        except: continue
    return blocks[0]

def solve(task, env):
    """
    Advanced solver that uses a structured approach:
    1. Attempt to generate and run a Python script (best for math/logic).
    2. If script fails, attempt to debug the script using the error message.
    3. If coding fails, attempt a direct reasoning prompt.
    4. Final fallback to a simple query.
    """
    
    def run_code(code):
        """Helper to clean and run code."""
        if "```python" in code:
            code = code.split("```python")[1].split("```")[0].strip()
        elif "```" in code:
            code = code.split("```")[1].split("```")[0].strip()
        
        # Remove potential markdown or leading/trailing text if not caught
        code = code.strip()
        res = env.python(code)
        return res

    # --- STRATEGY 1: Python Scripting (The most reliable for math/logic) ---
    prompt_script = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task. "
        "The script must calculate the result and print ONLY the final answer string. "
        "Use the standard library. For text tasks, use string manipulation. "
        "For math, perform the arithmetic in the script. "
        "Ensure the last line is 'print(result)' where result is the final answer."
    )
    
    script_response = env.small(prompt_script, temperature=0.0)
    result = run_code(script_response)

    if result["stderr"] and result["stdout"] == "":
        # --- STRATEGY 2: Debugging (If script failed, try to fix it) ---
        debug_prompt = (
            f"The following Python code failed to solve the task: {task}\n"
            f"Code:\n{script_response}\n"
            f"Error: {result['stderr']}\n\n"
            "Please provide a corrected version of the code. "
            "Output ONLY the corrected Python code inside a code block."
        )
        script_response = env.small(debug_prompt, temperature=0.0)
        result = run_code(script_response)

    if result["stdout"]:
        # Clean up stdout (sometimes models print extra newlines or spaces)
        return result["stdout"].strip()

    # --- STRATEGY 3: Direct Reasoning (For simple or text-heavy tasks) ---
    # If code execution failed or didn't return anything, try asking for the answer directly.
    # We use a prompt that encourages the model to think about the logic first.
    direct_prompt = (
        f"Task: {task}\n\n"
        "Provide the final answer as requested by the task. "
        "Do not include any explanation, preamble, or extra text. "
        "Just the answer itself."
    )
    
    # We try the small model twice with different instructions if needed
    direct_response = env.small(direct_prompt, temperature=0.0)
    
    # Check if the response looks like it's just an answer or if it's a conversational mess
    # If it's very long, it's probably not the direct answer.
    if len(direct_response.split()) < 50:
        return direct_response.strip()

    # Final fallback: Very aggressive prompt
    final_fallback = env.small(f"Answer this task with exactly the required output: {task}", temperature=0.0)
    return final_fallback.strip()

def improve(source, report, env):
    """Analyze failures and upgrade the solve strategy."""
    wrong = [r for r in report["results"] if not r["correct"]]
    
    # Construct a detailed analysis for the big model
    analysis = "FAILURE ANALYSIS:\n"
    for r in wrong:
        analysis += f"- Task: {r['task']}\n  Expected: {r['expected']}\n  Got: {r['got']}\n"

    prompt = (
        "You are an expert AI engineer improving a self-improving agent.\n"
        "The agent's goal is to solve diverse tasks (math, logic, text manipulation, ciphers) using a small, weak LLM (env.small) and a Python interpreter (env.python).\n\n"
        "CURRENT STATUS:\n"
        f"Score: {report['score']}\n"
        f"{analysis}\n\n"
        "CURRENT CODE:\n"
        f"{source}\n\n"
        "OBJECTIVE:\n"
        "Improve the 'solve' function to handle the types of failures seen above.\n"
        "Common failure modes found in the report:\n"
        "1. Logic/Math errors: The small model might provide wrong numbers. The script should be more robust.\n"
        "2. Text manipulation errors: The small model might fail at reversing lists or ciphers. The Python script approach is better for these.\n"
        "3. Output formatting: The small model might include conversational filler. The extraction/cleaning must be more robust.\n"
        "4. Extraction failure: The code extraction logic might fail if the model doesn't use standard markdown.\n\n"
        "INSTRUCTIONS:\n"
        "1. Enhance the code extraction logic to be more resilient.\n"
        "2. Improve the 'solve' loop: try writing code, if it fails, try debugging the code, and if that fails, try a direct answer.\n"
        "3. Ensure the small model is prompted to be extremely concise when generating code.\n"
        "4. Return the entire improved source code in a single ```python block."
    )
    
    # Use the big model to generate the improvement
    improved_code = env.big(prompt, temperature=0.7)
    return extract(improved_code)
