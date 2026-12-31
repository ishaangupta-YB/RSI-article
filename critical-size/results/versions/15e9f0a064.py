
"""Version 3. Improved solve() with specialized handling for non-math tasks and better extraction."""

import re

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    # Look for ```python ... ``` or ``` ... ```
    patterns = [r"```python\s*(.*?)\s*```", r"```\s*(.*?)\s*```"]
    for pattern in patterns:
        matches = re.findall(pattern, reply, re.DOTALL)
        if matches:
            for block in matches:
                try:
                    compile(block, "agent.py", "exec")
                    if "def solve" in block: return block
                except: continue
            return matches[0]
    
    # Fallback: if no blocks, check if the whole thing is code
    try:
        compile(reply, "agent.py", "exec")
        if "def solve" in reply: return reply
    except:
        pass
    return reply

def solve(task, env):
    """
    Solve tasks by deciding if they are computational (Python) or linguistic/logical.
    """
    
    # 1. Determine task type and use specialized prompts
    # We use a very fast check to see if we should just try Python immediately.
    # If it looks like a spelling or cipher task, Python is actually great for it.
    
    # Strategy 1: Python-Centric Approach
    # We instruct the model to write a script that handles the task.
    # Even for spelling/reversing, Python is more reliable than the small model's text generation.
    
    python_prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task. "
        "The script must print ONLY the final answer on the last line. "
        "If the task is linguistic (like reversing a word or decrypting), "
        "use Python strings/logic to compute the result. "
        "Example: For 'reverse unplanked', print 'deknalpnu'. "
        "Example: For math, print the number. "
        "Do not include any explanations in the stdout, only the answer."
    )

    for attempt in range(3):
        code_reply = env.small(python_prompt, temperature=0.0)
        code = extract(code_reply)
        
        # If the small model just gave a direct answer instead of code
        if not any(kw in code for kw in ["def ", "import ", "print", "=", "+", "-", "/", "*", "[", "'", '"']):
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
        # Clean up trailing punctuation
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
        "- Spelling/Reversing: The agent failed because it tried to 'reason' instead of using Python's string slicing.\n"
        "- Ciphers: The agent failed to use Python to iterate through the alphabet.\n"
        "- Math: The agent failed on word-problem logic. It must treat math as a programming problem.\n"
        "- Formatting: The agent outputted Python lists (['a', 'b']) instead of comma-separated strings ('a, b').\n\n"
        "IMPROVEMENT STRATEGY:\n"
        "1. Force the Python approach to be much more aggressive. Even for linguistic tasks (spelling, ciphers, reversing), "
        "Python is much more reliable than the small model's text output.\n"
        "2. In the Python prompt, explicitly tell the model to handle string manipulation, list formatting, and ciphers using Python.\n"
        "3. Ensure the 'extract' function is robust and the 'solve' function handles the cleaned output correctly.\n"
        "4. If the task involves a list, the Python script should print the elements joined by ', ' to match expected formats.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nFAILED TASKS:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    
    improved_source = env.big(prompt)
    return extract(improved_source)
