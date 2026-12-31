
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
    Answer one task. Use the small model to generate a Python script to solve the task.
    The small model is unreliable at logic/math but good at writing scripts.
    We use a loop to allow the model to correct its own code based on runtime errors.
    """
    # System prompt to guide the small model to be a precise coder
    system_prompt = (
        "You are a Python expert. Write a script that solves the user's task. "
        "The script must print the final answer to stdout and nothing else. "
        "Avoid explanations. Use only the standard library."
    )
    
    prompt = f"Task: {task}\nWrite a Python script to solve this."
    
    current_code = ""
    for attempt in range(3):
        if attempt == 0:
            response = env.small(prompt, temperature=0.0, system=system_prompt)
        else:
            # Provide the previous code and the error to the model for fixing
            prompt = f"The following code failed:\n```python\n{current_code}\n```\nError: {last_error}\nFix it and provide the full corrected script."
            response = env.small(prompt, temperature=0.0, system=system_prompt)
        
        # Extract code from markdown
        if "```python" in response:
            current_code = response.split("```python")[1].split("```")[0].strip()
        elif "```" in response:
            current_code = response.split("```")[1].split("```")[0].strip()
        else:
            current_code = response.strip()
            
        try:
            res = env.python(current_code)
            if res["stderr"]:
                last_error = res["stderr"]
                continue # Try to fix the code
            if res["stdout"]:
                return res["stdout"].strip()
            else:
                last_error = "No output produced."
                continue
        except Exception as e:
            last_error = str(e)
            continue

    # Final Fallback: If code fails repeatedly, ask for a direct answer.
    return env.small(task + "\n\nProvide only the final answer.", temperature=0.0).strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:5]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The goal is to maximize the score on unseen tasks. The current strategy is to use the small model to write Python code.\n"
        "Analyze why the current version failed (e.g., poor code extraction, lack of error handling, or prompt quality).\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nFAILED CASES:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
