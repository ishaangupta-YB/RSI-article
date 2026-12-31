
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
    1. Try to write a Python script to solve the problem.
    2. If the script fails or is too complex, fall back to direct reasoning.
    3. Use env.small for the execution/reasoning.
    """
    # Strategy 1: Attempt to solve via Python code generation
    # This is much more robust for math, logic, and string manipulation.
    prompt = (
        f"Solve this task by writing a Python script that prints the final answer. "
        f"The script should be self-contained and use only the standard library.\n"
        f"TASK: {task}\n\n"
        f"Provide your response in this format:\n"
        f"```python\n"
        f"# your code here\n"
        f"print(result)\n"
        f"```"
    )
    
    response = env.small(prompt)
    
    try:
        # Try to extract code from the response
        if "```python" in response:
            code = response.split("```python")[1].split("```")[0].strip()
        else:
            code = response.strip()
        
        # Run the code
        res = env.python(code)
        if res["stderr"] == "":
            # If stdout is non-empty, return it
            if res["stdout"].strip():
                return res["stdout"].strip()
    except Exception:
        pass

    # Strategy 2: Fallback to direct reasoning if code fails
    # We ask the small model to be more careful or provide a direct answer.
    fallback_prompt = (
        f"Solve this task. If it involves math, logic, or spelling, be extremely precise. "
        f"Provide ONLY the final answer, nothing else.\n"
        f"TASK: {task}"
    )
    return env.small(fallback_prompt).strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    
    # Build a detailed analysis of failures
    cases = ""
    for r in wrong:
        cases += f"\n- TASK: {r['task']}\n  EXPECTED: {r['expected']}\n  GOT: {r['got']}\n"

    prompt = (
        "You are an expert AI engineer improving a self-improving agent. "
        "The agent's goal is to solve tasks using a 'small' model (weak, fast) and a 'python' tool.\n\n"
        "CURRENT STRATEGY:\n"
        "The current solve() tries to generate Python code to solve tasks. If that fails, it asks for a direct answer.\n\n"
        "CRITICAL IMPROVEMENT AREAS:\n"
        "1. The agent failed on math (counting bits), probability, and string manipulation (spelling).\n"
        "2. The agent failed on logic (binary string swaps).\n"
        "3. The 'small' model is unreliable at mental math and spelling; the Python tool is the key.\n"
        "4. You must improve the prompt engineering inside solve() to ensure the small model writes *better* Python code.\n"
        "5. You should improve the error handling: if the Python code fails, try to fix it or use a different approach.\n\n"
        "RULES:\n"
        "- solve(task, env) must return the answer as a string.\n"
        "- improve(source, report, env) must return the complete new source code.\n"
        "- Use only the standard library.\n\n"
        "DOCS:\n" + env.doc + "\n\n"
        "CURRENT SOURCE:\n" + source + "\n\n"
        "FAILURE REPORT:\n" + cases + "\n"
        "SCORE: " + str(report["score"]) + "\n\n"
        "Please rewrite the entire file to maximize the score on unseen tasks. "
        "Focus on making the Python-generation loop more robust and the fallback more reliable."
    )
    
    # Use the big model to rethink the architecture
    new_source = env.big(prompt)
    return extract(new_source)
