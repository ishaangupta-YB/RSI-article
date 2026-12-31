
"""Version 4. Robust Python-first agent with advanced error recovery and strict output cleaning."""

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
    Solve tasks by aggressively using Python for logic, math, and string manipulation.
    """
    
    # Strategy 1: Python-First. 
    # We instruct the model to treat the task as a programming problem.
    python_prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task. "
        "The script must print ONLY the final answer on the last line. "
        "For math, use arbitrary precision integers if needed. "
        "For hex/bit tasks, use Python's hex() and handle signedness logic. "
        "For lists, print them as comma-separated values if requested. "
        "For string manipulation (reversing, ciphers), use Python string methods. "
        "Do not include any conversational text in the stdout. "
        "Example: if task is 'reverse abc', print 'cba'."
    )

    code_to_run = ""
    for attempt in range(3):
        code_reply = env.small(python_prompt, temperature=0.0)
        code = extract(code_reply)
        
        # If the model gives a direct answer instead of code, try to return it
        if not any(kw in code for kw in ["def ", "import ", "print", "=", "+", "-", "/", "*", "[", "'", '"', "range"]):
             # Check if it's a simple direct answer
             ans = code.strip().split('\n')[-1].replace("Final Answer:", "").strip()
             # Basic heuristic: if it's a single word/number, it's likely the answer
             if len(ans.split()) <= 3:
                return ans

        result = env.python(code)
        
        if result["stderr"]:
            python_prompt = (
                f"The previous Python code failed with error: {result['stderr']}\n"
                f"Original Task: {task}\n"
                "Please fix the code and provide the full corrected script. "
                "Ensure you handle all edge cases and use standard libraries."
            )
            continue
        
        stdout = result["stdout"].strip()
        if stdout:
            # Clean common artifacts: remove quotes, trailing periods, and extra text
            lines = stdout.split('\n')
            ans = lines[-1].strip()
            # Remove quotes around the result
            if (ans.startswith("'") and ans.endswith("'")) or (ans.startswith('"') and ans.endswith('"')):
                ans = ans[1:-1]
            # If the model printed "The answer is: 5", try to extract the last part
            if ":" in ans and len(ans.split(":")[-1].strip()) < len(ans):
                ans = ans.split(":")[-1].strip()
            
            # If the answer is a list representation like ['a', 'b'], clean it
            if ans.startswith('[') and ans.endswith(']'):
                # Try to convert to comma separated if that's what the task wants
                # But for now, just clean the quotes
                ans = ans[1:-1].replace("'", "").replace('"', "")
            
            return ans

    # Strategy 2: Fallback to Chain of Thought
    cot_prompt = (
        f"Task: {task}\n\n"
        "Solve this step-by-step. Show your reasoning clearly. "
        "At the very end, provide the final answer on a new line starting with 'Final Answer: '"
    )
    cot_reply = env.small(cot_prompt, temperature=0.0)
    
    if "Final Answer:" in cot_reply:
        ans = cot_reply.split("Final Answer:")[-1].strip()
        if ans.endswith('.') and len(ans) > 1:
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
        "- Logic/Word Problems: Failed to account for relationships (e.g., siblings). Python needs to model the entities correctly.\n"
        "- Formatting: Failed to follow 'comma-separated list' instructions. The Python script must print the result in the EXACT format requested.\n"
        "- Complexity: Failed on binary swap/alternating string problems. The agent must use Python to simulate the logic.\n"
        "- Hex/Signedness: Failed on hex math. Python handles large integers, but the user wants specific hex formatting (e.g., -0x123).\n\n"
        "IMPROVEMENT STRATEGY:\n"
        "1. Improve the Python prompt to be extremely explicit about formatting requirements (e.g., 'If the task asks for a comma-separated list, use ', '.join(list) in your print statement').\n"
        "2. Add logic to the 'solve' function to better clean the stdout, specifically stripping 'The answer is:' or other conversational prefixes.\n"
        "3. For hex tasks, ensure the prompt encourages the model to handle negative numbers correctly (e.g., using hex(val) and prepending '-' if negative).\n"
        "4. Ensure the 'extract' function is very robust.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nFAILED TASKS:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    
    improved_source = env.big(prompt)
    return extract(improved_source)
