
"""Version 4. Robust Python-first agent with improved logic extraction and error recovery."""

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
    Solve tasks by prioritizing Python execution for all logic, 
    including math, ciphers, and string manipulations.
    """
    
    # Strategy 1: Python-Centric Approach (The primary driver)
    # We instruct the model to treat the task as a programming problem.
    python_prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task. "
        "The script must print ONLY the final answer on the last line. "
        "Rules:\n"
        "1. If the task asks for a list, print elements separated by ', ' (e.g., 'a, b, c').\n"
        "2. For math, calculate precisely using integer or float logic.\n"
        "3. For ciphers or text manipulation, use Python string methods or loops.\n"
        "4. Do not include any explanations or extra text in the stdout.\n"
        "5. Ensure the final answer is printed via a single print() call at the end."
    )

    for attempt in range(3):
        code_reply = env.small(python_prompt, temperature=0.0)
        code = extract(code_reply)
        
        # Check if it's a direct answer (if the model bypassed code)
        # We check for common code indicators.
        if not any(kw in code for kw in ["def ", "import ", "print", "=", "+", "-", "/", "*", "[", "'", '"', "for "]):
             # It might be a direct answer. Let's try to clean it.
             ans = code.strip().split('\n')[-1].replace("Final Answer:", "").strip()
             # Basic check: if it's a single word or number, it's likely the answer.
             if len(ans.split()) <= 4:
                 return ans

        result = env.python(code)
        
        if result["stderr"]:
            python_prompt = (
                f"The previous Python code failed with error: {result['stderr']}\n"
                f"Original Task: {task}\n"
                "Please fix the code and provide the full corrected script. "
                "Ensure you use standard library only."
            )
            continue
        
        stdout = result["stdout"].strip()
        if stdout:
            # Clean common artifacts like quotes or extra whitespace
            ans = stdout.split('\n')[-1].strip()
            if (ans.startswith("'") and ans.endswith("'")) or (ans.startswith('"') and ans.endswith('"')):
                ans = ans[1:-1]
            # If the model printed a list representation like ['a', 'b'], convert to 'a, b'
            if ans.startswith('[') and ans.endswith(']'):
                try:
                    import ast
                    items = ast.literal_eval(ans)
                    if isinstance(items, list):
                        return ", ".join(map(str, items))
                except:
                    pass
            return ans

    # Strategy 2: Fallback to Chain of Thought (If Python fails)
    cot_prompt = (
        f"Task: {task}\n\n"
        "Solve this task step-by-step. "
        "Show your reasoning clearly. "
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
        "1. List Formatting: The agent failed to output 'is, for, posted' for a list reversal task. It likely outputted nothing or a Python list representation.\n"
        "2. Logic Errors: The agent failed a binary string swap task (got 1, expected 3). This suggests the Python code generated was logically flawed.\n"
        "3. Math/Word Problems: The agent failed a pebble counting problem (got 11, expected 41). It likely miscalculated the subtraction or the button logic.\n"
        "4. Caesar Cipher: The agent failed a decryption task (output was lowercase/incorrect). The small model's text generation is unreliable; it MUST use Python for ciphers.\n\n"
        "IMPROVEMENT STRATEGY:\n"
        "1. Strengthen the Python Prompt: Explicitly command the model to use Python for ALL logical, mathematical, and string transformations. Emphasize that even simple tasks like 'reversing a list' should be done via `print(', '.join(reversed_list))` to ensure correct formatting.\n"
        "2. Improve Output Cleaning: Add logic to handle cases where the Python script might output a list string like `['a', 'b']` and convert it to the expected `a, b` format.\n"
        "3. Robustness: Improve the `extract` and `solve` logic to better catch direct answers and handle errors.\n"
        "4. Mathematical precision: Remind the model in the prompt to carefully parse numbers from word problems.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nFAILED TASKS:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    
    improved_source = env.big(prompt)
    return extract(improved_source)
