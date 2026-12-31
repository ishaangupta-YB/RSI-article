
"""Version 2. Improved solve() using a multi-stage approach: thought-driven code generation, 
self-correction, and a final fallback to direct answering."""

import re

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts: 
        # Fallback for different markdown styles
        match = re.search(r"```python\s*(.*?)\s*```", reply, re.DOTALL)
        if match: return match.group(1)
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
    A robust solver that:
    1. Attempts to write a Python script to solve the task (best for math/logic).
    2. Uses a 'Chain of Thought' prompt to help the small model reason before coding.
    3. Attempts to debug the code if it fails.
    4. Falls back to a direct answer if coding fails.
    """

    def get_code(prompt):
        resp = env.small(prompt, temperature=0.0)
        # Robust extraction of python code
        code_match = re.search(r"```python\s*(.*?)\s*```", resp, re.DOTALL)
        if code_match:
            return code_match.group(1).strip()
        # If no markdown, try to see if the whole response is code
        if "import " in resp or "print(" in resp:
            return resp.strip()
        return None

    # Stage 1: Code-based solving with CoT
    # We ask the model to think first, then write code. This helps with logic.
    code_prompt = (
        f"Task: {task}\n\n"
        "First, think step-by-step about how to solve this using Python. "
        "Then, write a Python script that calculates the final answer. "
        "The script must print the final answer as its only output. "
        "Use only the standard library.\n\n"
        "Format your response as:\n"
        "THOUGHT: <your reasoning>\n"
        "```python\n<your code>\n```"
    )
    
    code = get_code(code_prompt)
    
    if code:
        # Try running the code
        result = env.python(code)
        
        # Stage 2: Debugging
        if result["stderr"]:
            debug_prompt = (
                f"The following Python code failed to solve the task.\n"
                f"Task: {task}\n"
                f"Code:\n{code}\n"
                f"Error: {result['stderr']}\n\n"
                "Please fix the code. Return ONLY the corrected code in a ```python block."
            )
            code = get_code(debug_prompt)
            if code:
                result = env.python(code)

        if result["stdout"]:
            # Clean up the output: take the last line or the first non-empty line
            lines = [l.strip() for l in result["stdout"].split('\n') if l.strip()]
            if lines:
                return lines[-1]

    # Stage 3: Direct Answer Fallback
    # If code fails or is not suitable (e.g., "What is Sophie to William?"), 
    # use the small model to answer directly.
    direct_prompt = (
        f"Task: {task}\n\n"
        "Provide the final answer only. No explanation, no preamble."
    )
    fallback_resp = env.small(direct_prompt, temperature=0.0).strip()
    
    # Clean up common small model artifacts
    fallback_resp = fallback_resp.replace("'", "").replace('"', "")
    return fallback_resp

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
        + "\n\nImprove the solve() function. Observations from failures:\n"
        "- Some tasks are logic/math (require code).\n"
        "- Some tasks are linguistics/relationships (code might be overkill or fail).\n"
        "- Some tasks require specific formatting (fractions, hex, etc.).\n"
        "- Code extraction must be extremely robust.\n\n"
        "Try to implement a strategy that distinguishes between 'computational' tasks and 'knowledge' tasks, "
        "or a more robust multi-stage retry loop. Ensure the output is cleaned of extra text."
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
