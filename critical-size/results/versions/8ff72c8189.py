
"""Version 2. Improved solve() with a robust code-execution loop, error correction, and multi-stage verification."""

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    if FENCE + "python" in reply:
        parts = reply.split(FENCE + "python")[1:]
        # Try to find the block that contains both solve and improve
        for p in parts:
            block = p.split(FENCE)[0].strip()
            if "def solve" in block and "def improve" in block:
                return block
        # Fallback to the first block
        return parts[0].split(FENCE)[0].strip()
    return reply.strip()

def solve(task, env):
    """
    Improved solve() using a self-correction loop. 
    It attempts to write a Python script, runs it, and if it fails or produces 
    incorrect-looking results, it uses the error messages to fix the code.
    """
    
    def run_code(code):
        try:
            # Clean the code from potential markdown artifacts
            if "```python" in code:
                code = code.split("```python")[1].split("```")[0].strip()
            elif "```" in code:
                code = code.split("```")[1].split("```")[0].strip()
            
            res = env.python(code)
            return res
        except Exception as e:
            return {"stdout": "", "stderr": str(e)}

    # Attempt 1: Generate a script
    prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task. "
        "The script must be complete and self-contained. "
        "It should perform all logic (math, string manipulation, base conversion, etc.) "
        "and print ONLY the final answer as the very last line of output. "
        "Use the standard library only. Do not include explanations in the output."
    )
    
    resp = env.small(prompt, temperature=0.0)
    result = run_code(resp)
    
    # Attempt 2: If script failed or stderr exists, try to fix it
    if result["stderr"]:
        fix_prompt = (
            f"The following Python code failed to solve the task.\n"
            f"Task: {task}\n"
            f"Code:\n{resp}\n"
            f"Error: {result['stderr']}\n\n"
            "Please fix the code and provide the corrected version. "
            "Output only the corrected Python code inside a markdown block."
        )
        resp = env.small(fix_prompt, temperature=0.0)
        result = run_code(resp)

    # If we have a valid stdout, return it
    if result["stdout"].strip():
        # Check if the output looks like it might be a multi-line mess and take the last line
        lines = [l.strip() for l in result["stdout"].strip().split('\n') if l.strip()]
        if lines:
            return lines[-1]

    # Attempt 3: If coding fails, try a direct reasoning approach with the small model
    # We ask the model to think step-by-step and then provide the answer.
    direct_prompt = (
        f"Task: {task}\n\n"
        "Solve the task step-by-step. "
        "Finally, provide the answer on a new line starting with 'ANSWER: '."
    )
    resp = env.small(direct_prompt, temperature=0.0)
    if "ANSWER:" in resp:
        return resp.split("ANSWER:")[-1].strip()
    
    # Final Fallback: Just try the task directly
    return env.small(task + "\n\nReply with only the final answer.", temperature=0.0).strip()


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
        + "\n\nAnalysis of failures:\n"
        "1. Logic Errors: The small model might write code that is logically incorrect (e.g., wrong math, wrong base conversion).\n"
        "2. Formatting Errors: The small model might output extra text or the wrong format.\n"
        "3. Extraction Errors: The code extraction logic might be fragile.\n"
        "4. Reasoning Errors: For non-coding tasks, the model needs a better prompt structure.\n\n"
        "Improvements to consider:\n"
        "- Implement a more robust 'run_code' that cleans up markdown and handles errors.\n"
        "- Implement a 'retry' loop where the error from 'env.python' is fed back to 'env.small' to fix the code.\n"
        "- For non-coding tasks, use a 'Chain of Thought' prompt style.\n"
        "- Ensure the script prints only the final answer to avoid noise.\n"
        "- If the task is a cipher or string manipulation, suggest the model use specific Python methods.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
