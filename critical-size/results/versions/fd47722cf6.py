
"""Version 2. Improved solve() with robust code generation, error-driven self-correction, and better parsing."""

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    if FENCE + "python" in reply:
        parts = reply.split(FENCE + "python")[1:]
        # Try to find the block that contains both solve and improve
        for p in parts:
            content = p.split(FENCE, 1)[0]
            if "def solve" in content and "def improve" in content:
                return content
        # Fallback to the first block
        return parts[0].split(FENCE, 1)[0]
    return reply

def solve(task, env):
    """
    Answer one task using a code-first approach with a retry loop.
    The small model is prone to errors in logic and arithmetic, 
    so we force it to write Python code and use the execution environment 
    to verify/correct itself.
    """
    
    # Strategy 1: Code Generation with Error Correction
    # We use up to 3 calls to env.small.
    
    # Attempt 1: Generate code
    prompt = (
        f"Solve the following task by writing a Python script. "
        f"The script must print ONLY the final answer (no extra text, no explanation). "
        f"Use the standard library. For probabilities, if a fraction is requested, "
        f"print it in the form 'numerator/denominator'.\n\n"
        f"TASK: {task}\n\n"
        f"Reply with the code inside a {FENCE}python block."
    )
    
    current_code = ""
    for attempt in range(3):
        try:
            reply = env.small(prompt)
            current_code = extract(reply)
            
            # Run the code
            result = env.python(current_code)
            
            if result["stderr"] == "":
                stdout = result["stdout"].strip()
                if stdout:
                    # Basic validation: if it's a math problem and the output is 
                    # just a number that looks like a count (e.g., 6 instead of 0.375),
                    # it might be an error. But we'll take the first valid stdout.
                    return stdout
            
            # If we reach here, code failed or had stderr. 
            # Prepare a correction prompt for the next attempt.
            prompt = (
                f"Your previous Python code failed or produced incorrect output.\n"
                f"TASK: {task}\n"
                f"PREVIOUS CODE:\n{current_code}\n"
                f"ERROR/OUTPUT:\n{result['stderr'] if result['stderr'] else result['stdout']}\n\n"
                f"Please rewrite the Python script to fix this. "
                f"Ensure it prints ONLY the final answer.\n"
                f"Reply with the code inside a {FENCE}python block."
            )
        except Exception as e:
            prompt = f"Error occurred: {str(e)}. Please try again with a new Python script for: {task}"

    # Strategy 2: Direct Answer Fallback
    # If code generation fails after 3 attempts, try a direct reasoning approach.
    fallback_prompt = (
        f"Solve this task. Provide only the final answer. "
        f"If it's a math problem, calculate carefully. "
        f"If it's a fraction, provide it as 'a/b'.\n\n"
        f"TASK: {task}\n\n"
        f"Final Answer:"
    )
    return env.small(fallback_prompt).strip()


def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    
    error_analysis = ""
    if wrong:
        error_analysis = "\nDetailed Error Analysis:\n"
        for r in wrong:
            error_analysis += f"- TASK: {r['task']}\n  EXPECTED: {r['expected']}\n  GOT: {r['got']}\n"

    prompt = (
        "You are an expert AI developer improving a self-improving agent. "
        "The agent's `solve` function uses a small, weak model to write Python code to solve tasks. "
        "The current version failed several tasks. "
        "Common failure modes observed:\n"
        "1. The small model writes code that prints intermediate steps instead of just the answer.\n"
        "2. The small model fails at base conversion or complex probability logic.\n"
        "3. The small model outputs text explanations instead of the raw answer.\n\n"
        "Goal: Improve `solve` to be more resilient. "
        "Suggestions:\n"
        "- Improve the prompt to strictly enforce 'print only the answer'.\n"
        "- Implement a better retry mechanism that feeds the error back to the small model.\n"
        "- Add logic to handle specific task types (like base conversion or probability) more robustly.\n"
        "- Ensure the `extract` function is very robust.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n" + error_analysis
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    
    # Use the big model to generate the new version
    return extract(env.big(prompt))
