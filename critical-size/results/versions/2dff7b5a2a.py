
"""Version 1. Improved solve() to use Python for reasoning and improve() to analyze failure modes."""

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
    Answer one task. Use the small model to generate a Python script that solves the problem,
    then execute it to get the exact answer. This overcomes arithmetic and logic errors.
    """
    # Step 1: Ask the small model to write a Python script to solve the task.
    # We instruct it to print only the final answer.
    prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task. "
        "The script should calculate the result and print it using print(). "
        "Ensure the output matches the expected format (e.g., hex, fraction, or integer). "
        "Use only the standard library. Do not include explanations, just the code."
    )
    
    script_resp = env.small(prompt, temperature=0.0)
    
    # Step 2: Try to execute the generated script.
    # If it fails, we try one more time with a slightly different instruction.
    for attempt in range(2):
        try:
            # Clean up the response in case it includes markdown
            code = script_resp
            if "```python" in code:
                code = code.split("```python")[1].split("```")[0].strip()
            elif "```" in code:
                code = code.split("```")[1].split("```")[0].strip()
            
            result = env.python(code)
            if result["stderr"]:
                # If there is stderr but stdout is empty, it's a failure
                if not result["stdout"].strip():
                    raise Exception(result["stderr"])
            
            # Return the cleaned stdout
            return result["stdout"].strip()
        except Exception:
            if attempt == 0:
                prompt = (
                    f"The previous Python code failed. Task: {task}\n"
                    "Write a corrected Python script. Ensure it handles all constraints "
                    "and prints ONLY the final answer string. "
                    "Example: if the answer is a fraction, print '1/60'."
                )
                script_resp = env.small(prompt, temperature=0.0)
            else:
                # Last resort: just ask the small model for the answer directly
                return env.small(f"{task}\nReply with only the final answer.", temperature=0.0).strip()
    
    return ""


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
        + "\n\nAnalyze why the Python-based approach might have failed (e.g., code generation errors, wrong format, or complexity). "
        "Improve the 'solve' function to be more robust in generating or executing code, or to handle edge cases. "
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
