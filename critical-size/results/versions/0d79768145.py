
"""Version 2. Improved solve() with multi-step reasoning and robust extraction."""

import re

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        # Fallback for cases where the model might not use the fence correctly
        if "def solve" in reply and "def improve" in reply:
            return reply.strip()
        raise ValueError("no file in the reply")
    
    # Attempt to find the block containing both required functions
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]

def solve(task, env):
    """
    Solve tasks using a multi-stage approach:
    1. Plan and write code.
    2. Execute and debug.
    3. If code fails or is empty, attempt a direct reasoning step.
    """
    
    # Stage 1: Code Generation
    # We explicitly ask for a script that handles edge cases and prints the final answer.
    prompt = (
        "You are an expert Python programmer. Solve the following task by writing a Python script.\n"
        "The script should perform all necessary calculations or logic and print ONLY the final answer.\n"
        "If the answer is a fraction, print it as 'numerator/denominator'.\n"
        "If the answer is a word, print just the word.\n\n"
        "TASK: " + task + "\n\n"
        "Write the Python code inside a ```python block."
    )
    
    code = ""
    code_resp = env.small(prompt, temperature=0.0)
    
    def get_code_from_text(text):
        match = re.search(r"```python\n(.*?)\n```", text, re.DOTALL)
        if match:
            return match.group(1)
        # Fallback: strip fences if they are malformed
        cleaned = text.replace("```python", "").replace("```", "").strip()
        return cleaned

    code = get_code_from_text(code_resp)

    # Stage 2: Execution and Debugging Loop
    # We have up to 3 calls to env.small and up to 6 calls to env.python.
    # We use the small model to fix the code if it crashes.
    for attempt in range(3):
        if not code.strip():
            break
            
        res = env.python(code)
        
        if res["stderr"] == "":
            stdout = res["stdout"].strip()
            if stdout:
                # Return the last non-empty line as the answer
                lines = [l for l in stdout.split('\n') if l.strip()]
                if lines:
                    return lines[-1].strip()
        
        # If we reach here, code failed or produced no output. Fix it.
        error_msg = res["stderr"] if res["stderr"] else "No output produced."
        prompt = (
            "The following Python code failed to solve the task.\n"
            "TASK: " + task + "\n"
            "CODE:\n" + code + "\n"
            "ERROR:\n" + error_msg + "\n"
            "Please provide a corrected version of the code in a ```python block. "
            "Ensure it prints the final answer clearly."
        )
        code_resp = env.small(prompt, temperature=0.0)
        code = get_code_from_text(code_resp)

    # Stage 3: Final Fallback
    # If code fails, try asking the small model to solve it directly without code.
    # This is useful for simple logic/relationship questions.
    fallback_prompt = (
        "Solve this task directly. Provide ONLY the final answer, nothing else.\n"
        "TASK: " + task
    )
    fallback_resp = env.small(fallback_prompt, temperature=0.0)
    return fallback_resp.strip()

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
        + "\n\nImprove the robustness of the code extraction, the debugging loop, or the prompt engineering to handle math, logic, and relationship tasks better.\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    
    # Use the big model to brainstorm improvements
    improved_code_raw = env.big(prompt)
    return extract(improved_code_raw)
