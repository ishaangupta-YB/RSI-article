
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
    Solve the task by generating a Python script. 
    Uses a multi-step approach: 
    1. Ask the small model to write a script that solves the problem.
    2. Execute the script.
    3. If it fails or looks wrong, try to refine it.
    """
    
    def clean_code(text):
        if "```python" in text:
            return text.split("```python")[1].split("```")[0]
        if "```" in text:
            return text.split("```")[1].split("```")[0]
        return text

    # Prompt for code generation. Emphasize thinking and precision.
    prompt = (
        f"Solve this task by writing a Python script:\n{task}\n\n"
        "Requirements:\n"
        "1. The script must print ONLY the final answer to stdout.\n"
        "2. Use the fractions module for probability/fraction tasks to ensure exact reduced fractions.\n"
        "3. For hex/bit manipulation, ensure the output format matches the request.\n"
        "4. Use only the standard library.\n"
        "5. Think step-by-step inside the code comments if needed."
    )
    
    code = clean_code(env.small(prompt, temperature=0.0))
    
    # Attempt 1
    res = env.python(code)
    
    # If the code failed or produced no output, try to fix it once
    if res["stderr"] or not res["stdout"].strip():
        fix_prompt = (
            f"The following Python code was intended to solve the task: {task}\n"
            f"Code:\n{code}\n"
            f"Error/Issue: {res['stderr'] if res['stderr'] else 'No output produced'}\n"
            "Please provide the corrected Python code. Print only the final answer."
        )
        code = clean_code(env.small(fix_prompt, temperature=0.0))
        res = env.python(code)

    if res["stdout"].strip():
        return res["stdout"].strip()

    # Final Fallback: Direct answer
    return env.small(task + "\n\nReply with only the final answer.", temperature=0.0).strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:5]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "Current strategy: Use the small model to generate Python code to handle logic, math, and formatting.\n"
        "Common failures: Precision errors (use fractions), logic errors in simple riddles, and formatting (hex).\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
