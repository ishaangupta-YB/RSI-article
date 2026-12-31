
"""Version 4. Improved robustness in Python execution, extraction, and logic handling."""

import re

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    patterns = [r"```python\s*(.*?)\s*```", r"```\s*(.*?)\s*```"]
    for pattern in patterns:
        matches = re.findall(pattern, reply, re.DOTALL)
        if matches:
            for block in matches:
                try:
                    compile(block, "agent.py", "exec")
                    return block
                except: continue
            return matches[0]
    
    try:
        compile(reply, "agent.py", "exec")
        return reply
    except:
        pass
    return reply

def solve(task, env):
    """
    Solve tasks by aggressively using Python for all logic (math, strings, ciphers).
    """
    
    # Strategy 1: Python-Centric Approach
    # We instruct the model to treat the task as a programming problem.
    python_prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task. "
        "The script must be self-contained and print ONLY the final answer on the last line. "
        "If the task is a math word problem, parse the numbers and perform the operations carefully. "
        "If the task is a cipher, use a loop to shift characters. "
        "If the task is a list/sequence, ensure the output format matches the requirement (e.g., comma-separated). "
        "Example: For 'Reverse: A, B, C', print 'C, B, A'. "
        "Example: For 'How many pebbles...', perform the arithmetic in Python. "
        "Do not include any explanations in the stdout, only the final answer."
    )

    code = ""
    last_error = ""
    
    for attempt in range(3):
        if attempt == 0:
            code_reply = env.small(python_prompt, temperature=0.0)
        else:
            code_reply = env.small(
                f"The previous code failed:\n{last_error}\n"
                f"Original Task: {task}\n"
                "Please fix the code and provide the full corrected script. "
                "Ensure the logic is mathematically and logically sound.", 
                temperature=0.0
            )
            
        code = extract(code_reply)
        
        # If the model provides a direct answer instead of code
        if not any(kw in code for kw in ["def ", "import ", "print", "=", "+", "-", "/", "*", "[", "'", '"']):
             ans = code.strip().split('\n')[-1].replace("Final Answer:", "").strip()
             if ans: return ans

        result = env.python(code)
        
        if result["stderr"]:
            last_error = result["stderr"]
            continue
        
        stdout = result["stdout"].strip()
        if stdout:
            # Clean common artifacts
            ans = stdout.split('\n')[-1].strip()
            # Remove quotes if the model printed a string representation like "'result'"
            if (ans.startswith("'") and ans.endswith("'")) or (ans.startswith('"') and ans.endswith('"')):
                ans = ans[1:-1]
            # Remove trailing periods if it's not a number
            if not ans.replace('.', '', 1).isdigit() and ans.endswith('.'):
                ans = ans[:-1]
            return ans

    # Strategy 2: Fallback to Chain of Thought (if Python fails)
    cot_prompt = (
        f"Task: {task}\n\n"
        "Solve this step-by-step. Show your reasoning clearly. "
        "Perform all arithmetic carefully. "
        "At the very end, provide the final answer on a new line starting with 'Final Answer: '"
    )
    cot_reply = env.small(cot_prompt, temperature=0.0)
    
    if "Final Answer:" in cot_reply:
        ans = cot_reply.split("Final Answer:")[-1].strip()
        if ans.endswith('.') and len(ans) > 1 and not ans[-2:].isdigit():
            ans = ans[:-1]
        return ans
    
    return cot_reply.strip().split('\n')[-1]


def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an expert AI engineer improving a self-improving agent.\n"
        "The agent uses a small model (env.small) to solve tasks via Python code or CoT.\n\n"
        "ANALYSIS OF PREVIOUS FAILURES:\n"
        "1. Math logic: The agent failed a pebble problem because it likely miscounted or miscalculated. "
        "The solution MUST use Python's integer arithmetic to avoid mental math errors.\n"
        "2. Binary/Logic: The agent failed a swap-counting problem. It must use a robust algorithm in Python.\n"
        "3. Ciphers: The agent failed a Caesar cipher. It must iterate through the alphabet using Python.\n"
        "4. Empty output: The agent failed to extract an answer for a list reversal task.\n\n"
        "IMPROVEMENT STRATEGY:\n"
        "1. The 'solve' function must prioritize Python for EVERYTHING. Even if it's a word problem, "
        "the model should be prompted to write a script that defines variables and performs the math.\n"
        "2. Improve the 'extract' function to be more aggressive in finding code blocks.\n"
        "3. Improve the 'stdout' cleaning to handle quotes and trailing punctuation more intelligently.\n"
        "4. Ensure the prompt for the small model emphasizes that the output must be the EXACT answer "
        "and that the script must handle formatting (like comma-separated lists) explicitly.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nFAILED TASKS:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    
    improved_source = env.big(prompt)
    return extract(improved_source)
