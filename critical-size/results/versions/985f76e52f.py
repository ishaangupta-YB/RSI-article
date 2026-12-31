
"""Version 1. Improved solve() using a Python-based verification and reasoning loop."""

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
    """Answer one task using a multi-step approach: reasoning via Python code."""
    
    # Step 1: Attempt to generate a Python script to solve the problem.
    # We ask the small model to write a script that calculates the answer and prints it.
    prompt = (
        "Solve the following task by writing a Python script. "
        "The script should perform all necessary calculations (math, counting, bitwise ops, etc.) "
        "and print ONLY the final answer as its standard output.\n\n"
        "TASK: " + task + "\n\n"
        "Python script:"
    )
    
    # We use a loop to try and self-correct using the Python interpreter.
    for _ in range(3):
        reply = env.small(prompt, temperature=0.0)
        
        # Try to extract code from the small model's response
        code = ""
        if "```python" in reply:
            code = reply.split("```python")[1].split("```")[0].strip()
        elif "```" in reply:
            code = reply.split("```")[1].strip()
        else:
            code = reply.strip()

        # If the model just gave the answer directly without code, try to wrap it
        if not any(keyword in code.lower() for keyword in ["def", "import", "print", "=", "+", "-", "*", "/"]):
             # It might be a direct answer. Let's try to see if it's valid.
             # But the prompt asks for a script, so we prioritize code.
             pass

        # Execute the code
        res = env.python(code)
        
        if res["stderr"] == "":
            # Success! Extract the answer from stdout
            answer = res["stdout"].strip()
            if answer:
                return answer
        
        # If it failed, refine the prompt with the error
        prompt = (
            "Your previous Python script failed. Fix it. "
            "The error was: " + res["stderr"] + "\n"
            "The code was:\n" + code + "\n\n"
            "Provide the corrected Python script that prints only the final answer."
        )

    # Final fallback: If code generation fails, try a direct question.
    return env.small(task + "\n\nReply with only the final answer.", temperature=0.0)


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    
    # Analyze why it failed
    cases = ""
    if wrong:
        cases = "\n".join([f"TASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}" for r in wrong])

    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "The current version of solve() uses a Python-execution loop to solve tasks, but it might be failing "
        "due to poor prompt engineering, bad error handling, or inability to handle certain task types.\n\n"
        "RULES:\n"
        "- solve(task, env) must return the answer as a string.\n"
        "- env.small is weak at math/logic but decent at writing Python.\n"
        "- env.python is your strongest tool. Use it for EVERYTHING involving math, counting, or logic.\n"
        "- You have at most 3 calls to env.small per task and 6 runs of env.python.\n\n"
        "Improve the solve() function to be more robust. Consider:\n"
        "1. Better prompting to force the small model to write executable code.\n"
        "2. Better parsing of the small model's output.\n"
        "3. A more sophisticated retry/correction loop.\n"
        "4. Handling cases where the small model provides a direct answer instead of code.\n\n"
        "CURRENT SOURCE:\n" + source + "\n\n"
        "FAILURE CASES:\n" + cases + "\n\n"
        "Return the complete new file in one ```python code block."
    )
    
    return extract(env.big(prompt))
