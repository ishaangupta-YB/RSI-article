
"""Version 1. Improved solve() with a Python-based verification loop and improved improve() logic."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts: raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try: compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError): continue
        if "def solve" in b and "def improve" in b: return b
    return blocks[0]


def solve(task, env):
    """
    Answer one task. Uses a multi-step approach:
    1. Attempt a direct answer.
    2. If the task looks like it requires logic/math/coding, write and run a Python script to verify.
    3. Use the small model to refine the answer based on code results.
    """
    # Strategy 1: Try to identify if the task is a coding/math problem that benefits from Python
    # We use a small prompt to the small model to decide if we should use Python.
    decision_prompt = (
        f"Task: {task}\n\n"
        "Should this task be solved using a Python script to ensure accuracy (e.g., math, logic, string manipulation, complex reasoning)? "
        "Answer only 'YES' or 'NO'."
    )
    decision = env.small(decision_prompt, temperature=0.0).strip().upper()

    if "YES" in decision:
        # Attempt to generate a python script to solve the task
        # We ask the small model to write a script that prints the answer.
        code_prompt = (
            f"Task: {task}\n\n"
            "Write a Python script to solve this task. The script must print the final answer as its only output. "
            "Use only the standard library. Do not include explanations, only code."
        )
        code_res = env.small(code_prompt, temperature=0.0)
        
        # Extract code from the small model's response (it might include markdown)
        import re
        code_match = re.search(r"```python\s*(.*?)\s*```", code_res, re.DOTALL)
        if code_match:
            code = code_match.group(1)
        else:
            code = code_res.strip()

        # Try running the code up to 3 times with slight variations if it fails
        for _ in range(3):
            try:
                result = env.python(code)
                if not result["stderr"] and result["stdout"].strip():
                    return result["stdout"].strip()
                # If it failed, try to ask the small model to fix the code
                fix_prompt = f"The following code failed with error:\n{result['stderr']}\n\nCode:\n{code}\n\nFix the code and return only the corrected Python code."
                code_res = env.small(fix_prompt, temperature=0.0)
                code_match = re.search(r"```python\s*(.*?)\s*```", code_res, re.DOTALL)
                code = code_match.group(1) if code_match else code_res.strip()
            except Exception:
                break

    # Strategy 2: Standard approach (direct small model call)
    # We try a few variations to catch reasoning errors.
    prompt_variants = [
        f"{task}\n\nReply with only the final answer.",
        f"{task}\n\nThink step by step, then provide the final answer on the last line. Reply with only the final answer.",
    ]
    
    for p in prompt_variants:
        ans = env.small(p, temperature=0.0).strip()
        # Basic heuristic: if the answer is too long, it might not be the "final answer" only
        if len(ans) < 100:
            return ans

    return ""


def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join(f"TASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}" for r in wrong)
    
    prompt = (
        "You are an expert AI engineer improving an autonomous agent. "
        "The agent's `solve` function is failing on tasks involving logic, spelling, and math.\n\n"
        "Current Improvements Strategy:\n"
        "1. The agent should use `env.python` more aggressively for any task that isn't a simple trivia question.\n"
        "2. The agent should attempt to write a script to verify its own logic.\n"
        "3. The agent must handle string manipulation (like spelling backward or ciphers) via Python to avoid 'small model' errors.\n\n"
        "The agent has access to:\n"
        "- env.small: weak model, good at short code, bad at math/spelling.\n"
        "- env.python: executes code.\n"
        "- env.big: strong model (you).\n"
        "- env.trial: tests the new version.\n\n"
        "Your goal is to rewrite the `solve` function to be more robust and general. "
        "Improve the logic so it can handle tasks it hasn't seen by using the Python tool as a 'reasoning engine'.\n\n"
        "YOUR CURRENT FILE:\n" + source + "\n\n"
        "SCORE: " + str(report["score"]) + "\n"
        "ERRORS:\n" + cases + "\n\n"
        "Return the complete new file in one ```python code block."
    )
    
    return extract(env.big(prompt))
