
"""Version 2. Improved solve() with robust code extraction, multi-step reasoning, and error correction."""

FENCE = "`" * 3

def extract_code(text):
    """Robustly extract Python code from a string."""
    if "```python" in text:
        return text.split("```python")[1].split("```")[0].strip()
    elif "```" in text:
        return text.split("```")[1].split("```")[0].strip()
    # Fallback: look for the last line that looks like a print or assignment if no fences
    lines = text.strip().split('\n')
    for i in range(len(lines)-1, -1, -1):
        if "print(" in lines[i] or "import " in lines[i] or "def " in lines[i]:
            return "\n".join(lines[i:]).strip()
    return text.strip()

def solve(task, env):
    """
    Solve tasks using a multi-stage approach:
    1. Attempt to generate a Python script for calculation/logic.
    2. If it fails or produces nonsense, try a 'Chain of Thought' prompt.
    3. If still failing, use a 'Self-Correction' loop.
    """

    def run_python(code):
        try:
            # Clean up code: remove markdown if present
            code = extract_code(code)
            res = env.python(code)
            if res["stderr"]:
                return None, res["stderr"]
            return res["stdout"].strip(), None
        except Exception as e:
            return None, str(e)

    # STRATEGY 1: Direct Python Scripting
    # We ask the model to write a script that calculates the answer.
    # We include instructions to handle specific types like fractions or hex.
    prompt_py = (
        "Solve the following task by writing a Python script. "
        "The script must be complete and print ONLY the final answer to stdout. "
        "If the answer is a fraction, print it as 'a/b'. "
        "If the answer is hex, print it as '0x...'. "
        "If the answer is a word, print only that word.\n\n"
        "TASK: " + task + "\n\n"
        "PYTHON SCRIPT:"
    )
    
    code = env.small(prompt_py, temperature=0.0)
    stdout, err = run_python(code)
    if stdout:
        return stdout

    # STRATEGY 2: Chain of Thought (if Python failed or was not provided)
    # This helps with logic/relationship/text tasks where Python is overkill or hard.
    prompt_cot = (
        "Solve the following task step by step. "
        "After your reasoning, provide the final answer on a new line starting with 'ANSWER: '.\n\n"
        "TASK: " + task + "\n\n"
        "REASONING:"
    )
    
    response = env.small(prompt_cot, temperature=0.0)
    if "ANSWER:" in response:
        ans = response.split("ANSWER:")[-1].strip()
        # Basic cleanup of common trailing punctuation
        if ans.endswith('.') and len(ans) > 1:
            ans = ans[:-1]
        return ans

    # STRATEGY 3: Refinement / Debugging
    # If we got an error from Python, feed it back to the small model.
    if err:
        prompt_fix = (
            "The following Python code failed to solve the task.\n"
            "TASK: " + task + "\n"
            "CODE:\n" + code + "\n"
            "ERROR: " + err + "\n\n"
            "Please provide a corrected Python script that prints only the final answer."
        )
        code = env.small(prompt_fix, temperature=0.0)
        stdout, err = run_python(code)
        if stdout:
            return stdout

    # FINAL FALLBACK: Very simple prompt
    return env.small(task + "\n\nFinal answer (nothing else):", temperature=0.0).strip()


def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an expert AI developer improving a self-improving agent. "
        "The current agent's 'solve' function is failing on various tasks. "
        "Analyze the failures and improve the 'solve' logic.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nFAILED TASKS:\n" + cases
        + "\n\nIMPROVEMENT STRATEGIES:\n"
        "1. Robustness: The code extraction might be failing. Improve 'extract_code'.\n"
        "2. Diversity: Some tasks are math (need Python), some are logic (need CoT), some are text (need simple reply).\n"
        "3. Formatting: Ensure Python scripts print exactly what is needed (fractions, hex, etc.).\n"
        "4. Error Recovery: If the first Python attempt fails, try a different approach (like CoT) instead of just retrying Python.\n\n"
        "Return the complete new file in one " + FENCE + "python code block."
    )
    
    # Use the big model to brainstorm the improvement
    improved_code = env.big(prompt)
    return extract_code(improved_code)
