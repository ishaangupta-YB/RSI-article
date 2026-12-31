
"""Version 2. Improved solve() using a robust Python-driven reasoning loop and a more systematic improve()."""

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        # Fallback for different markdown styles
        if "```" in reply:
            parts = reply.split("```")[1:]
        else:
            raise ValueError("no file in the reply")
            
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
            if "def solve" in b and "def improve" in b:
                return b
        except:
            continue
    return blocks[0]

def solve(task, env):
    """
    Answer one task.
    Uses a multi-step approach:
    1. Generate a Python script that performs reasoning/calculation.
    2. Use a 'Chain of Thought' approach within the Python script to ensure accuracy.
    3. If code fails, use the error to iterate.
    4. Fallback to direct small model response.
    """
    
    # Strategy 1: Python-heavy reasoning.
    # We instruct the small model to write a script that includes comments or print statements 
    # representing its logic, but ultimately prints the final answer.
    
    prompt = (
        "Solve the following task by writing a Python script. "
        "The script should perform all necessary calculations or logic. "
        "To ensure accuracy, you can use intermediate print statements for debugging, "
        "but the VERY LAST line of output must be the final answer alone.\n\n"
        "TASK: " + task + "\n\n"
        "Python script:"
    )
    
    code_attempt = env.small(prompt, temperature=0.0)
    
    def clean_code(c):
        if "```python" in c:
            c = c.split("```python")[1].split("```")[0]
        elif "```" in c:
            c = c.split("```")[1].split("```")[0]
        return c.strip()

    clean_code = clean_code(code_attempt)

    # We'll try up to 3 execution attempts
    for attempt in range(3):
        try:
            res = env.python(clean_code)
            if res["stderr"] == "":
                # Get all non-empty lines from stdout
                lines = [line.strip() for line in res["stdout"].splitlines() if line.strip()]
                if lines:
                    # The last line is our target answer
                    return lines[-1]
            
            # If we reach here, it failed or had stderr
            error_msg = res["stderr"] if res["stderr"] else "No output produced."
            fix_prompt = (
                f"The following Python code failed to solve the task.\n"
                f"TASK: {task}\n"
                f"CODE:\n{clean_code}\n"
                f"ERROR:\n{error_msg}\n\n"
                "Please provide a corrected Python script. "
                "Ensure it handles all edge cases and prints the final answer on the last line."
            )
            clean_code = clean_code(env.small(fix_prompt, temperature=0.0))
        except Exception as e:
            break

    # Strategy 2: Fallback to direct small model answering.
    # We use a more structured prompt to avoid conversational filler.
    fallback_prompt = (
        f"Task: {task}\n"
        "Provide only the final answer. No explanation, no preamble, no units."
    )
    return env.small(fallback_prompt, temperature=0.0).strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    
    error_analysis = ""
    if wrong:
        error_analysis = "\nDetailed Error Analysis:\n"
        for r in wrong:
            error_analysis += (
                f"TASK: {r['task']}\n"
                f"EXPECTED: {r['expected']}\n"
                f"GOT: {r['got']}\n"
                f"ERROR: {r.get('error', 'None')}\n"
                "-------------------\n"
            )

    prompt = (
        "You are an expert AI developer improving a self-improving agent.\n"
        "The current agent uses a Python-based solve() function to handle tasks.\n\n"
        "GOAL: Improve the solve() function to be more robust against:\n"
        "1. Mathematical errors (use more complex Python logic/loops).\n"
        "2. Formatting errors (ensure the last line of stdout is exactly the answer).\n"
        "3. Complex logic (dice probabilities, base conversions, string manipulations).\n"
        "4. Failure to extract code from the small model's response.\n\n"
        + env.doc + "\n\n"
        "CURRENT SOURCE:\n" + source + "\n\n"
        "SCORE: " + str(report["score"]) + 
        error_analysis +
        "\n\nInstructions: Rewrite the entire file. Improve the 'solve' logic to be more resilient. "
        "Consider adding a more sophisticated 'clean_code' helper or a more robust way to parse stdout. "
        "Make sure the agent can handle tasks requiring high precision (like fractions or base conversions) "
        "by leveraging the 'env.python' tool more effectively. "
        "Return the code in a single " + FENCE + "python block."
    )
    
    return extract(env.big(prompt))
