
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
    Answer one task.
    The small model is weak at arithmetic and logic but decent at Python.
    We use a 'Code-Interpreter' approach: ask the model to write a Python script
    to solve the problem, run it, and return the result.
    """
    # Prompt the small model to generate a Python script that prints the final answer.
    prompt = (
        "Solve the following task by writing a Python program. "
        "The program should print the final answer to stdout. "
        "Ensure the output is only the final answer.\n\n"
        f"TASK: {task}\n\n"
        "Python code:"
    )
    
    # Try to get code from the small model.
    response = env.small(prompt, temperature=0.0)
    
    # Extract code block if present, otherwise use the whole response.
    if "```python" in response:
        code = response.split("```python")[1].split("```")[0]
    elif "```" in response:
        code = response.split("```")[1].split("```")[0]
    else:
        code = response

    # Run the generated code.
    result = env.python(code)
    stdout = result.get("stdout", "").strip()
    
    if stdout:
        return stdout

    # Fallback 1: If code failed or produced no output, try a direct answer request.
    fallback_prompt = task + "\n\nProvide the final answer as a short string. Do not explain."
    return env.small(fallback_prompt, temperature=0.0).strip()

def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "The current strategy uses the small model to generate Python code which is then executed. "
        "Analyze if this is the best approach or if it needs refinement (e.g., better prompting, verification, or multi-step reasoning).\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
