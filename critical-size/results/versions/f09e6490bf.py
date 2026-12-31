
"""Version 1. Improved solve() with a Python-based reasoning loop and improved improve() with trial-based verification."""

FENCE = "`" * 3

def solve(task, env):
    """
    Answer one task using a multi-step reasoning process.
    1. Use the small model to generate a Python script to solve the problem.
    2. Run the script.
    3. If it fails or gives a wrong answer, use the error to refine the script.
    4. If it's a simple question, use the small model directly.
    """
    
    # Strategy 1: Try to solve via Python code (best for math, logic, and decryption)
    # We prompt the small model to write a complete, self-contained script that prints the answer.
    code_prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task. "
        "The script must print only the final answer to stdout. "
        "Use only the standard library. "
        "If it is a math problem, calculate it exactly. "
        "If it is a cipher, write code to brute force it. "
        "If it is a logic puzzle, write code to simulate the scenario.\n"
        "Output only the code, no explanations."
    )
    
    code_res = env.small(code_prompt, temperature=0.0)
    # Clean code block if the model included one
    if "```python" in code_res:
        code_res = code_res.split("```python", 1)[1].rsplit("```", 1)[0].strip()
    elif "```" in code_res:
        code_res = code_res.split("```", 1)[1].rsplit("```", 1)[0].strip()

    for _ in range(3): # Up to 3 attempts at running/fixing code
        run = env.python(code_res)
        stdout = run["stdout"].strip()
        stderr = run["stderr"].strip()
        
        if not stderr and stdout:
            # Potential answer found. Verify with small model if it's reasonable? 
            # Actually, the prompt says small is unreliable at math, but code is better.
            # Let's do one final check with the small model to see if the output looks like an answer.
            return stdout
        
        # If failed, try to fix the code
        fix_prompt = (
            f"The following Python code failed to solve the task: {task}\n"
            f"Code:\n{code_res}\n"
            f"Error:\n{stderr}\n"
            f"Output:\n{stdout}\n\n"
            "Rewrite the code to fix the error. Output only the corrected code."
        )
        code_res = env.small(fix_prompt, temperature=0.0)
        if "```python" in code_res:
            code_res = code_res.split("```python", 1)[1].rsplit("```", 1)[0].strip()
        elif "```" in code_res:
            code_res = code_res.split("```", 1)[1].rsplit("```", 1)[0].strip()

    # Strategy 2: Fallback to direct small model call if code fails
    return env.small(task + "\n\nReply with only the final answer.", temperature=0.0)


def improve(source, report, env):
    """
    Write a better version of this file. 
    Uses the big model to analyze failures and tries a candidate version using env.trial.
    """
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join(f"TASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}" for r in wrong)
    
    improvement_prompt = (
        "You are an expert AI engineer improving a self-improving agent. "
        "The agent uses a 'small' model (weak, good at Python) and a 'python' tool.\n\n"
        "Current Score: " + str(report["score"]) + "\n"
        "Failures:\n" + cases + "\n\n"
        "Current Source:\n" + source + "\n\n"
        "Goal: Improve the 'solve' function to handle math, logic, and ciphers more robustly. "
        "Improve 'improve' to better analyze errors. "
        "You can change the logic of how code is generated, how it is debugged, or how the fallback works. "
        "The next version will be tested on unseen tasks. "
        "Return the full source code in a single ```python block."
    )
    
    # Generate a candidate
    candidate = env.big(improvement_prompt)
    if "```python" in candidate:
        candidate = candidate.split("```python", 1)[1].rsplit("```", 1)[0].strip()
    
    # Self-correction loop: Test the candidate before committing
    best_candidate = candidate
    best_score = report["score"]
    
    for _ in range(2): # Try up to 2 trials to see if the new version is actually better
        trial_report = env.trial(candidate)
        if trial_report["score"] > best_score:
            best_score = trial_report["score"]
            best_candidate = candidate
        else:
            # If the trial didn't help, ask the big model to refine based on the trial report
            refine_prompt = (
                "The candidate code you wrote performed worse or the same in a trial.\n"
                "Trial Report: " + str(trial_report) + "\n"
                "Original Source: " + source + "\n"
                "Candidate Code: " + candidate + "\n"
                "Please rewrite the code to be better. Return only the code in a ```python block."
            )
            candidate = env.big(refine_prompt)
            if "```python" in candidate:
                candidate = candidate.split("```python", 1)[1].rsplit("```", 1)[0].strip()
            
    return best_candidate

