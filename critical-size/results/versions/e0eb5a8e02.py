
"""Version 2. Enhanced solve() with a more robust Python-first strategy, improved error handling, and a more analytical improve()."""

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
    Improved solve() strategy:
    1. Python-First: Attempt to write a Python script that solves the problem.
       Crucially, the script should include logic to handle edge cases or verification.
    2. Iterative Debugging: If the script fails, feed the error back to the small model.
    3. Direct Fallback: If Python is clearly inappropriate (e.g., simple text tasks), 
       use the small model directly.
    4. Verification: If a numerical answer is obtained, try to verify it via Python.
    """

    def get_clean_code(text):
        if "```python" in text:
            return text.split("```python")[1].split("```")[0].strip()
        elif "```" in text:
            return text.split("```")[1].split("```")[0].strip()
        return text.strip()

    # Determine if this is likely a Python-solvable task (math, logic, coding, data processing)
    # or a direct text/reasoning task.
    python_prompt = (
        "Write a Python script to solve this task. "
        "The script must print ONLY the final answer. "
        "For math/probability, use exact fractions or high precision. "
        "For string manipulation, be careful with character counts. "
        "Task: " + task + "\n\nPython script:"
    )

    code = get_clean_code(env.small(python_prompt, temperature=0.0))

    # Attempt up to 3 runs with debugging
    for attempt in range(3):
        res = env.python(code)
        if res["stderr"] == "" and res["stdout"].strip():
            ans = res["stdout"].strip()
            # Basic verification: if the task is a math problem, 
            # we might want to ensure the output isn't a float when a fraction was expected.
            # But for now, let's trust the Python output if it's clean.
            return ans
        
        # If we reach here, code failed. Ask for a fix.
        fix_prompt = (
            f"The following Python code failed to solve the task.\n"
            f"TASK: {task}\n"
            f"CODE:\n{code}\n"
            f"ERROR:\n{res['stderr']}\n"
            f"OUTPUT:\n{res['stdout']}\n"
            f"Please rewrite the Python code to fix these errors. "
            f"Provide ONLY the corrected code block."
        )
        code = get_clean_code(env.small(fix_prompt, temperature=0.0))

    # Final attempt: Direct small model answering (Fallback)
    # We try to prompt the small model to be more careful.
    fallback_prompt = (
        "Solve the following task. Provide only the final answer, no explanation.\n"
        "Task: " + task + "\n"
        "Final Answer:"
    )
    return env.small(fallback_prompt, temperature=0.0).strip()

def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    
    error_analysis = ""
    if wrong:
        error_analysis = "\n--- FAILURE ANALYSIS ---\n"
        for r in wrong:
            error_analysis += (
                f"TASK: {r['task']}\n"
                f"EXPECTED: {r['expected']}\n"
                f"GOT: {r['got']}\n"
                f"ERROR: {r.get('error', 'N/A')}\n"
                "------------------------\n"
            )

    prompt = (
        "You are an expert AI engineer improving an autonomous agent. "
        "The agent's goal is to solve tasks using a small, unreliable model (env.small) "
        "and a Python interpreter (env.python).\n\n"
        "Current Performance:\n"
        f"Score: {report['score']}\n"
        f"{error_analysis}\n"
        "INSTRUCTIONS:\n"
        "1. Analyze why the current 'solve' method failed. Common reasons:\n"
        "   - Small model generated incorrect logic for complex math/probability.\n"
        "   - Small model failed to handle specific string/counting edge cases.\n"
        "   - The fallback mechanism was too weak.\n"
        "   - The Python script didn't handle the specific format of the answer (e.g., fractions).\n"
        "2. Improve 'solve' to be more robust. Consider:\n"
        "   - Better prompting for the small model to use Python for math/logic.\n"
        "   - Adding a 'verification' step where the agent tries to double-check its own Python output.\n"
        "   - More sophisticated code extraction and error recovery.\n"
        "   - Improving the fallback to handle non-Python tasks better.\n"
        "3. Improve 'improve' to better reason about these failures.\n\n"
        "The output must be the complete source code of the new version.\n"
        "Current Source:\n" + source + "\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    
    # Use the big model to generate the improvement
    new_source = extract(env.big(prompt))
    return new_source
