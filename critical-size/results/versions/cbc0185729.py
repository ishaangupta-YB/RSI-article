
"""Version 4. Improved solve() with robust Python execution and logic verification."""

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
    Solve tasks by aggressively using Python for computation and logic.
    """
    
    # Strategy 1: Python-First approach.
    # We instruct the model to write a script that solves the problem.
    # For linguistic tasks, Python is much more reliable.
    python_prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task. "
        "The script must print ONLY the final answer on the last line. "
        "Guidelines:\n"
        "- If it is a spelling/reversing task, use string slicing: print(s[::-1]).\n"
        "- If it is a cipher, use a loop to shift characters.\n"
        "- If it is math, write the logic clearly.\n"
        "- If the answer is a list or sequence, print elements joined by a single space or as required by the task context.\n"
        "- Do not include any extra text, explanations, or markdown in the stdout."
    )

    code = ""
    for attempt in range(3):
        code_reply = env.small(python_prompt, temperature=0.0)
        code = extract(code_reply)
        
        # If the model just gave a direct answer instead of code
        if not any(kw in code for kw in ["def ", "import ", "print", "=", "+", "-", "/", "*", "[", "'", '"', "range", "for"]):
             # Check if it's a simple direct answer
             return code.strip().split('\n')[-1].replace("Final Answer:", "").strip()

        result = env.python(code)
        
        if result["stderr"]:
            python_prompt = (
                f"The previous Python code failed with error: {result['stderr']}\n"
                f"Original Task: {task}\n"
                "Please fix the code and provide the full corrected script."
            )
            continue
        
        stdout = result["stdout"].strip()
        if stdout:
            # Clean common artifacts
            ans = stdout.split('\n')[-1].strip()
            # Remove quotes if the model printed a string representation like "'result'"
            if (ans.startswith("'") and ans.endswith("'")) or (ans.startswith('"') and ans.endswith('"')):
                ans = ans[1:-1]
            return ans

    # Strategy 2: Fallback to Chain of Thought (for tasks where Python logic is hard to script)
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
        "- Spelling/Reversing: The model gave a partial answer ('peek' instead of 'gnipeek'). It likely didn't use Python properly or the extraction failed.\n"
        "- Ciphers: The model returned the original text instead of decrypting it. It failed to execute the logic.\n"
        "- Base Conversion: The model hallucinated a math result. It must use Python's `int(n, base)` and `format` or custom logic.\n"
        "- Logic/Word Problems: The model failed on 'Susan's brother' problem. It missed the relationship logic (Susan + 5 sisters = 6 sisters for the brother).\n\n"
        "IMPROVEMENT STRATEGY:\n"
        "1. Refine the Python prompt to be extremely explicit about using Python for ALL manipulation (strings, math, logic).\n"
        "2. Improve the extraction logic to be more resilient.\n"
        "3. In the Python prompt, emphasize that for logic puzzles, the script should define variables and print the final result.\n"
        "4. Ensure the model knows that for base conversion, it should use integer math or the built-in functions.\n"
        "5. If the small model's code is too short to be a script, we need to catch it.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nFAILED TASKS:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    
    improved_source = env.big(prompt)
    return extract(improved_source)
