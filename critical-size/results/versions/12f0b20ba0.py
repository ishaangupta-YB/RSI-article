
"""Version 2. Improved solve() using a multi-step reasoning loop and robust Python execution."""

import re

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        # Fallback: check if the whole reply is a code block
        if reply.strip().startswith("```python"):
            return reply.strip().split("```python")[1].rsplit("```", 1)[0].strip()
        raise ValueError("no file in the reply")
    
    # Try to find the block that contains both solve and improve
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        clean_b = b.strip()
        try:
            compile(clean_b, "agent.py", "exec")
            if "def solve" in clean_b and "def improve" in clean_b:
                return clean_b
        except Exception:
            continue
    return blocks[0].strip()

def solve(task, env):
    """
    Enhanced solve() using a Chain-of-Thought approach via Python.
    The small model is asked to write a 'reasoning script' that simulates 
    thinking steps and then prints the final answer.
    """
    
    def run_code(code):
        try:
            res = env.python(code)
            if res["stderr"]:
                return None, res["stderr"]
            return res["stdout"].strip(), None
        except Exception as e:
            return None, str(e)

    # Strategy: Ask the small model to write a Python script that performs 
    # the reasoning explicitly. This helps with logic, math, and spelling.
    
    system_prompt = (
        "You are a helpful assistant that solves tasks by writing Python code. "
        "To ensure accuracy, write a Python script that: \n"
        "1. Defines the variables/data from the task.\n"
        "2. Performs step-by-step calculations or logic.\n"
        "3. Prints the final result as the very last line.\n"
        "Use only the standard library. Do not include prose outside the code block."
    )

    prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this. The script must print the final answer. "
        "If the answer is a word, print(word). If it's a number, print(number).\n"
        "Example: For 'Reverse vagarisome', write 'print(\"emosiragav\")'."
    )

    # Attempt 1: Generate and Run Code
    code_resp = env.small(prompt, temperature=0.0, system=system_prompt)
    
    # Robust extraction
    code = ""
    code_match = re.search(r"```python\s*(.*?)\s*```", code_resp, re.DOTALL)
    if code_match:
        code = code_match.group(1)
    else:
        # If no markdown, try to find the first line that looks like code
        lines = code_resp.splitlines()
        code_lines = []
        for line in lines:
            if any(kw in line for kw in ["print(", "import ", "def ", "="]):
                code_lines.append(line)
        code = "\n".join(code_lines)

    if code:
        stdout, stderr = run_code(code)
        if stderr:
            # Attempt 2: Fix the code
            fix_prompt = (
                f"The following Python code failed to solve the task: {task}\n"
                f"Code:\n{code}\n"
                f"Error: {stderr}\n"
                "Please provide the corrected Python code only."
            )
            code_resp = env.small(fix_prompt, temperature=0.0, system=system_prompt)
            code_match = re.search(r"```python\s*(.*?)\s*```", code_resp, re.DOTALL)
            code = code_match.group(1) if code_match else code_resp.strip()
            stdout, stderr = run_code(code)
            
        if stdout:
            # Return the last line of stdout in case of multiple prints
            return stdout.split('\n')[-1].strip()

    # Attempt 3: If code fails, try a direct reasoning-heavy prompt
    # We ask the model to 'think' inside the prompt to improve quality
    thought_prompt = (
        f"Task: {task}\n\n"
        "Think step by step. First, analyze the problem. "
        "Second, perform the necessary calculations or transformations. "
        "Third, provide the final answer. "
        "Final answer must be on the last line, alone."
    )
    final_attempt = env.small(thought_prompt, temperature=0.0)
    
    # Try to extract the last line as the answer
    lines = [l.strip() for l in final_attempt.splitlines() if l.strip()]
    if lines:
        return lines[-1]
    
    return final_attempt.strip()

def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nImprove the solve() function. The previous version failed on logic, math, spelling, and formatting. "
        "Ensure the code extraction is extremely robust. Improve the 'fallback' mechanism. "
        "If the small model fails to write code, try to guide it to perform reasoning steps. "
        "Consider that 'small' models often struggle with complex logic unless explicitly told to break it down."
        "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
