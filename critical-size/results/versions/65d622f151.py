
"""Version 3. Improved solve() with error-correction loops, robust parsing, and multi-strategy reasoning."""

import re

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try to find a code block containing solve and improve."""
    # Look for python blocks
    blocks = re.findall(r"```python\s*(.*?)\s*```", reply, re.DOTALL)
    if not blocks:
        # Fallback to any triple backtick block
        blocks = re.findall(r"```\s*(.*?)\s*```", reply, re.DOTALL)
    
    if not blocks:
        # Last ditch: find anything that looks like code
        if "def solve" in reply:
            return reply.split("def solve")[0] + "def solve" + reply.split("def solve")[1]
        return reply

    # Prefer the block that contains both required functions
    for b in blocks:
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]

def solve(task, env):
    """
    Answer tasks using a robust multi-stage approach:
    1. Attempt Python-based calculation/logic with an error-correction loop.
    2. Attempt a reasoning-heavy chain-of-thought prompt.
    3. Attempt a direct answer fallback.
    """

    def run_code(code):
        res = env.python(code)
        return res["stdout"].strip(), res["stderr"].strip()

    def try_python_strategy(prompt_template, task_text):
        """Tries to solve via Python, allowing for up to 2 correction attempts if stderr occurs."""
        current_prompt = prompt_template.format(task=task_text)
        
        for attempt in range(3):
            reply = env.small(current_prompt)
            code = extract(reply)
            # If extract failed to find a block, try the whole reply if it looks like code
            if not code or "def solve" in code: 
                # If the model returned the whole file, extract just the code part
                # This is a heuristic: we want the logic, not the whole script
                pass 

            stdout, stderr = run_code(code)
            
            if not stderr and stdout:
                return stdout
            
            if stderr:
                # Feedback loop: tell the model what went wrong
                current_prompt = (
                    f"The previous Python code failed with error: {stderr}\n"
                    f"Task: {task_text}\n"
                    f"Please fix the code and provide the full corrected script in a ```python block.\n"
                    f"The script must print ONLY the final answer."
                )
            else:
                # If no stderr but no stdout, the code might be logic-flawed
                current_prompt = (
                    f"The code ran but produced no output. Task: {task_text}\n"
                    f"Ensure your script prints the final answer to stdout.\n"
                    f"Provide the full corrected script in a ```python block."
                )
        return None

    # Strategy 1: Python-first (Best for math, counting, and complex logic)
    python_prompt = (
        "Task: {task}\n\n"
        "Write a Python script to solve this. "
        "1. For math/probability, use the 'fractions' module for exact results. "
        "2. For counting/logic, model the entities explicitly. "
        "3. The script MUST print ONLY the final answer to stdout. "
        "Do not print anything else. Wrap the code in a ```python block."
    )
    
    result = try_python_strategy(python_prompt, task)
    if result:
        # Clean up common noise in results
        return result.strip().strip('"').strip("'").strip('.')

    # Strategy 2: Reasoning + Code (Chain of Thought)
    # Use this if the first attempt didn't work (perhaps the model couldn't jump straight to code)
    reasoning_prompt = (
        "Task: {task}\n\n"
        "Solve this step-by-step. First, think carefully about the logic or math. "
        "Then, write a Python script to verify your answer and print it. "
        "The script must print ONLY the final answer. Wrap the code in a ```python block."
    )
    result = try_python_strategy(reasoning_prompt, task)
    if result:
        return result.strip().strip('"').strip("'").strip('.')

    # Strategy 3: Direct Answer (Fallback for linguistic/simple tasks)
    # We ask for the answer specifically to avoid conversational filler.
    fallback_prompt = (
        f"Task: {task}\n\n"
        "Provide the final answer only. No explanation. No extra text. "
        "If it's a single word, provide only that word."
    )
    ans = env.small(fallback_prompt).strip()
    # Basic cleaning
    ans = ans.split('\n')[0] # Take first line
    if ans.endswith('.'): ans = ans[:-1]
    if ans.endswith('"'): ans = ans[:-1]
    if ans.startswith('"'): ans = ans[1:]
    
    return ans

def improve(source, report, env):
    """Analyze failures and upgrade the agent's logic or prompting."""
    wrong = [r for r in report["results"] if not r["correct"]]
    
    # Create a summary of failures for the big model
    failure_summary = ""
    for i, r in enumerate(wrong[:12]):
        failure_summary += f"\n--- Failure {i+1} ---\nTask: {r['task']}\nExpected: {r['expected']}\nGot: {r['got']}\n"

    prompt = (
        "You are an expert AI developer improving a self-improving agent.\n"
        "The agent uses a 'small' model (weak, prone to errors) and a 'python' tool.\n"
        "The goal is to maximize the success rate of solve().\n\n"
        f"Current Score: {report['score']}\n"
        f"Failures:\n{failure_summary}\n\n"
        "Analysis of common failure modes:\n"
        "1. Math: Small model fails at probability or fractions. Suggest using 'fractions' module.\n"
        "2. Logic/Counting: Small model misses items or miscounts. Suggest explicit modeling.\n"
        "3. Linguistic: Small model provides 'married to X' instead of 'wife'. Suggest stricter output instructions.\n"
        "4. Cipher/Text: Small model fails to decrypt or hallucinates. Suggest specific decryption logic.\n"
        "5. Formatting: Output doesn't match expected (e.g., '0.12' vs '3/25'). Suggest formatting instructions.\n\n"
        "Improve the agent by:\n"
        "- Strengthening the Python strategy with error-correction loops.\n"
        "- Adding specific instructions for 'fractions' or 'exact' math in the prompt.\n"
        "- Improving the cleaning of the final output.\n"
        "- Making the 'extract' function more robust.\n\n"
        "YOUR CURRENT FILE:\n" + source + "\n\n"
        "Return the full improved source code in a single ```python block."
    )
    
    improved_code = env.big(prompt)
    return extract(improved_code)

