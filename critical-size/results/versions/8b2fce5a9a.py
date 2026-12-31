
"""Version 2. Improved solve() with robust Python execution, error-correcting loops, and improved extraction."""

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts: 
        # Fallback for cases where the model doesn't use the fence correctly
        import re
        code_blocks = re.findall(r"```python\s+(.*?)\s+```", reply, re.DOTALL)
        if code_blocks:
            return code_blocks[0]
        return reply
    
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try: 
            compile(b, "agent.py", "exec")
            if "def solve" in b and "def improve" in b: return b
        except: continue
        if "def solve" in b: return b
    return blocks[0]

def solve(task, env):
    """
    Improved solve() with a multi-stage strategy:
    1. Python-First: Attempt to write a script for math, counting, or complex logic.
    2. Self-Correction: If Python fails, feed the error back to the small model.
    3. Reasoning-First: If Python is clearly unsuitable, use CoT.
    4. Final fallback.
    """
    
    # --- STAGE 1: Python Execution ---
    # We attempt to solve via Python as the primary method for accuracy.
    code_prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this. The script must print ONLY the final answer to stdout. "
        "Do not include explanations in the output. For math, use exact fractions if needed (e.g., print(numerator, '/', denominator)). "
        "For probability, use the same format. For counting, just print the integer. "
        "Provide the code inside a ```python block."
    )
    
    code_reply = env.small(code_prompt)
    
    def run_code(code_str):
        if "```python" in code_str:
            code_str = code_str.split("```python")[1].split("```")[0].strip()
        elif "```" in code_str:
            code_str = code_str.split("```")[1].split("```")[0].strip()
        else:
            code_str = code_str.strip()
        
        # Clean common markdown artifacts
        code_str = code_str.replace("import math", "import math") 
        return env.python(code_str)

    # Try up to 2 times to fix Python code if it fails
    for attempt in range(2):
        try:
            res = run_code(code_reply)
            if res["stderr"] == "" and res["stdout"].strip():
                ans = res["stdout"].strip().split('\n')[0].strip()
                # If the answer is a float like 37.0 but expected was 37, we try to clean it
                if ans.endswith('.0'):
                    # Check if it's actually an integer
                    try:
                        if float(ans).is_integer():
                            ans = str(int(float(ans)))
                    except: pass
                return ans
            else:
                # If it failed, try to fix it
                error_msg = res["stderr"]
                code_reply = env.small(
                    f"The previous Python code failed with error: {error_msg}\n"
                    f"Original code:\n{code_reply}\n"
                    "Please fix the code and provide the full corrected code in a ```python block."
                )
        except Exception as e:
            code_reply = env.small(f"Error running code: {str(e)}. Fix the code: {code_reply}")

    # --- STAGE 2: Chain of Thought (Reasoning) ---
    # If Python fails, use CoT.
    cot_prompt = (
        f"Task: {task}\n\n"
        "Analyze the task carefully. Think step by step. "
        "If it involves counting, verify each occurrence. If it involves math, show the steps. "
        "Provide the final answer at the end in the format: 'Final Answer: <answer>'"
    )
    
    cot_reply = env.small(cot_prompt)
    if "Final Answer:" in cot_reply:
        ans = cot_reply.split("Final Answer:")[-1].strip().strip('\"').strip("'")
        # Basic cleanup for numeric results
        if ans.endswith('.0'):
            try:
                if float(ans).is_integer(): ans = str(int(float(ans)))
            except: pass
        return ans

    # --- STAGE 3: Direct Fallback ---
    fallback = env.small(f"Task: {task}\nAnswer with only the final result.")
    return fallback.strip().strip('\"').strip("'")


def improve(source, report, env):
    """Analyzes failures and generates a more robust version of the agent."""
    wrong = [r for r in report["results"] if not r["correct"]]
    
    # Create a summary of failures to help the big model understand patterns
    failure_summary = ""
    for i, r in enumerate(wrong[:8]):
        failure_summary += f"\n--- Failure {i+1} ---\nTask: {r['task']}\nExpected: {r['expected']}\nGot: {r['got']}\n"

    prompt = (
        "You are an expert AI engineer. Your goal is to improve the 'solve' function of an autonomous agent. "
        "The agent uses a small, unreliable model to solve tasks, sometimes via Python code and sometimes via reasoning.\n\n"
        "CURRENT PERFORMANCE:\n"
        f"Score: {report['score']}\n"
        f"Failures:\n{failure_summary}\n\n"
        "INSTRUCTIONS:\n"
        "1. Analyze why the agent failed. Common issues:\n"
        "   - Python code didn't print the correct format (e.g., expected '1/2' but got '0.5').\n"
        "   - Small model failed to write correct logic for math/counting.\n"
        "   - Python code failed due to syntax or runtime errors.\n"
        "   - The extraction of the answer was brittle.\n"
        "   - The agent didn't try to fix its own code.\n"
        "2. Improve the 'solve' function to be more robust. Implement better error handling, "
        "better code-fixing loops, and more careful answer extraction.\n"
        "3. Improve the 'extract' function to be more resilient to different markdown styles.\n"
        "4. Ensure the agent can handle different types of outputs (fractions, integers, strings).\n\n"
        "RULES:\n"
        "- The output must be a single, complete Python file.\n"
        "- Use only the standard library.\n"
        "- Keep the function signatures 'solve(task, env)' and 'improve(source, report, env)'.\n"
        "- Return the code in a single ```python block.\n\n"
        "ORIGINAL CODE:\n" + source
    )
    
    # Use the big model to generate the improvement
    improved_code = env.big(prompt)
    return extract(improved_code)
