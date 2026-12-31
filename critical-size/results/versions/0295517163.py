
"""Version 3. Improved solve() with robust error recovery, automated code debugging, and specialized prompting."""

import re

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    # Try to find python code blocks
    blocks = re.findall(r"```python\s*(.*?)\s*```", reply, re.DOTALL)
    if not blocks:
        # Fallback to any triple backtick block
        blocks = re.findall(r"```\s*(.*?)\s*```", reply, re.DOTALL)
    
    if not blocks:
        # If no blocks found, try to see if the whole reply is code
        return reply.strip()

    # If multiple blocks, look for the one containing the required functions
    for b in blocks:
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]

def solve(task, env):
    """
    Answer one task using a robust multi-stage process:
    1. Code-first approach with an automated 'debug loop' if the code fails.
    2. Reasoning-first approach if code-first fails.
    3. Direct small-model fallback.
    """

    def run_code(code):
        res = env.python(code)
        return res["stdout"].strip(), res["stderr"].strip()

    # --- STAGE 1: CODE-FIRST WITH DEBUGGING ---
    # We attempt to solve the task by writing a script. 
    # If it errors, we feed the error back to the model to fix it.
    
    code_prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this. "
        "1. Use standard libraries only. "
        "2. If it's a math/counting problem, iterate or use combinatorics. "
        "3. If it's a string/cipher problem, implement the logic (e.g., Caesar shift). "
        "4. The script MUST print ONLY the final answer to stdout. "
        "5. No extra text or explanations in the output.\n"
        "Write only the code inside a ```python block."
    )

    reply = env.small(code_prompt)
    code = extract(reply)
    stdout, stderr = run_code(code)

    # If code failed (stderr), try to fix it once
    if stderr:
        fix_prompt = (
            f"The following Python code failed to solve the task: {task}\n"
            f"Code:\n{code}\n"
            f"Error: {stderr}\n"
            "Please fix the code and provide the corrected version in a ```python block. "
            "Ensure it prints ONLY the final answer."
        )
        reply = env.small(fix_prompt)
        code = extract(reply)
        stdout, stderr = run_code(code)

    if not stderr and stdout:
        # Clean up stdout (remove trailing dots/quotes/whitespace)
        ans = stdout.strip().rstrip('.')
        # Handle cases where model might print "Answer: 5"
        if ":" in ans:
            ans = ans.split(":", 1)[1].strip()
        return ans

    # --- STAGE 2: REASONING + CODE (Chain of Thought) ---
    # If Stage 1 failed, the task might be too complex for a direct code generation.
    # We ask for reasoning first.
    
    reasoning_prompt = (
        f"Task: {task}\n\n"
        "Solve this step-by-step. First, explain your reasoning carefully. "
        "Then, write a Python script that implements this reasoning to compute the final answer. "
        "The script must print ONLY the final answer. "
        "Wrap the code in a ```python block.\n"
    )
    
    reply = env.small(reasoning_prompt)
    code_match = re.search(r"```python\s*(.*?)\s*```", reply, re.DOTALL)
    if code_match:
        code = code_match.group(1)
        stdout, stderr = run_code(code)
        if not stderr and stdout:
            ans = stdout.strip().rstrip('.')
            if ":" in ans: ans = ans.split(":", 1)[1].strip()
            return ans

    # --- STAGE 3: DIRECT ANSWER (Linguistic/Simple) ---
    # For tasks like "Reverse this list", code might be overkill or the model 
    # might struggle to write the code but can do the task directly.
    
    fallback_prompt = (
        f"Task: {task}\n\n"
        "Provide the final answer only. No explanation. No extra text. "
        "If it's a list, follow the formatting requested. If it's a number, just the number."
    )
    ans = env.small(fallback_prompt).strip()
    
    # Final cleaning of the direct answer
    if ans.endswith('.'): ans = ans[:-1]
    if ans.startswith('"') and ans.endswith('"'): ans = ans[1:-1]
    if ans.startswith("'") and ans.endswith("'"): ans = ans[1:-1]
    
    return ans

def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = ""
    if wrong:
        cases = "\n\n".join(f"TASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}" for r in wrong[:10])
    
    prompt = (
        "You are an expert AI developer. You are improving a self-improving agent.\n"
        "The agent uses a 'small' model (weak, prone to errors) and a 'python' tool.\n"
        "The goal is to maximize the success rate of solve().\n\n"
        "Current Score: " + str(report["score"]) + "\n"
        "Failed Tasks:\n" + cases + "\n\n"
        "Analysis of failures:\n"
        "- Math/Counting: The model failed to count correctly (e.g., legs). This means the Python script was either wrong or not generated. Improve the prompt to emphasize counting logic.\n"
        "- String Manipulation: Failed on reversing or ciphers. The model might be hallucinating the transformation. Ensure the code-first approach is robust.\n"
        "- Probability: Failed on dice odds. This requires precise combinatorial math in Python.\n"
        "- Formatting: The 'GOT' answer might be close but not an exact match.\n\n"
        "Instructions for improvement:\n"
        "1. Refine the 'solve' logic to be more aggressive with the debug loop.\n"
        "2. Improve the 'extract' function to be extremely resilient to different markdown styles.\n"
        "3. Enhance the prompts to tell the small model specifically how to handle math, ciphers, and lists.\n"
        "4. Add a final cleaning step to the return value of solve() to handle common formatting artifacts (quotes, periods, 'Answer: ' prefixes).\n\n"
        "YOUR CURRENT FILE:\n" + source + "\n\n"
        "Return the full improved source code in a single ```python block."
    )
    
    improved_code = env.big(prompt)
    return extract(improved_code)
