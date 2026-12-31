
"""Version 2. Improved solve() with a self-correcting execution loop and a more robust reasoning process."""

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts: raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]

def solve(task, env):
    """
    Improved solve() using a multi-stage approach:
    1. Attempt to generate and run a Python script to solve the task.
    2. If the script fails or produces an error, use the error to self-correct.
    3. If all coding attempts fail, use the small model for a direct answer.
    """
    
    def run_script(prompt_content):
        """Helper to get code from small model and run it."""
        reply = env.small(prompt_content, temperature=0.0)
        code = ""
        if "```python" in reply:
            code = reply.split("```python")[1].split("```")[0].strip()
        else:
            code = reply.strip()
        
        # Clean up potential markdown residue if not caught by split
        if code.startswith("```"):
            lines = code.splitlines()
            if lines[0].startswith("```"): lines = lines[1:]
            if lines and lines[-1].startswith("```"): lines = lines[:-1]
            code = "\n".join(lines).strip()
            
        if not code:
            return None, "No code found"
            
        res = env.python(code)
        if res["stderr"]:
            return None, res["stderr"]
        return res["stdout"].strip(), None

    # Strategy 1: Direct Python Scripting with Error Correction
    # We provide a template to ensure the model knows how to output the result.
    prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task. "
        "The script must print ONLY the final answer as its last action. "
        "Use the standard library. If the task involves logic or math, "
        "write a script that implements the logic explicitly."
    )
    
    stdout, error = run_script(prompt)
    
    # If it failed, try one correction loop
    if error:
        correction_prompt = (
            f"The previous Python script failed with error: {error}\n"
            f"Original Task: {task}\n"
            "Please rewrite the Python script to fix this error. "
            "Ensure it prints only the final answer."
        )
        stdout, error = run_script(correction_prompt)

    if stdout:
        # Double check: if stdout is empty but no error, the model might have failed to print
        if not stdout and not error:
            pass # Fall through to direct answer
        else:
            return stdout

    # Strategy 2: Direct reasoning via small model (fallback)
    # We try to prompt the small model to be more careful.
    fallback_prompt = (
        f"Task: {task}\n\n"
        "Provide the final answer only. Do not explain. "
        "If it is a math problem, think step by step internally then output only the result."
    )
    return env.small(fallback_prompt, temperature=0.0).strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nANALYSIS OF FAILURES:\n"
        "1. Logic/Relationship tasks: The model might be hallucinating or misinterpreting relationships. Python is better for logic, but for text-based relationships, the model needs better prompting.\n"
        "2. Math/Hex: The model failed on hex math. This suggests the script it wrote was either wrong or it didn't write a script at all. Ensure the prompt encourages robust math code.\n"
        "3. Swap/Combinatorics: The model's code likely had a logical error in the swap counting algorithm.\n\n"
        "IMPROVEMENT PLAN:\n"
        "- Implement a more robust 'run_script' function that handles various code extraction edge cases.\n"
        "- Implement a 'self-correction' loop: if env.python returns an error, pass that error back to env.small to fix the code.\n"
        "- Improve the prompt to explicitly ask for 'thinking' or 'step-by-step' logic within the code to handle complex constraints.\n"
        "- Ensure the fallback mechanism is clean.\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
