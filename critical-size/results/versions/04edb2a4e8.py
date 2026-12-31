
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
    Strategy: 
    1. Prompt the small model to think step-by-step and write a Python script.
    2. Execute the script.
    3. If it fails or seems wrong, try a refined prompt.
    """
    
    # System prompt to guide the small model to be a precise coder.
    system_prompt = (
        "You are a precise Python programmer. Solve the task by writing a script "
        "that computes the answer and prints ONLY the final result to stdout. "
        "Avoid explanations. Use math and itertools for probability/combinatorics."
    )
    
    prompt = (
        f"Task: {task}\n\n"
        "Write a Python program to solve this. The program must print the final answer."
        "\n\nPython code:"
    )
    
    # First Attempt: Code generation
    response = env.small(prompt, temperature=0.0, system=system_prompt)
    
    code = ""
    if "```python" in response:
        code = response.split("```python")[1].split("```")[0]
    elif "```" in response:
        code = response.split("```")[1].split("```")[0]
    else:
        code = response

    # Execute the generated code
    result = env.python(code)
    stdout = result.get("stdout", "").strip()
    stderr = result.get("stderr", "").strip()
    
    if stdout and not stderr:
        return stdout

    # Second Attempt: If it failed or produced no output, try a 'reasoning' approach
    # where we ask the model to think before coding.
    reasoning_prompt = (
        f"Task: {task}\n\n"
        "First, reason about the solution step-by-step. "
        "Then, provide a Python script that calculates the final answer and prints it. "
        "Format: \nReasoning: <your reasoning>\nCode:\n```python\n<code>\n```"
    )
    
    response2 = env.small(reasoning_prompt, temperature=0.0, system=system_prompt)
    
    if "```python" in response2:
        code2 = response2.split("```python")[1].split("```")[0]
    elif "```" in response2:
        code2 = response2.split("```")[1].split("```")[0]
    else:
        code2 = response2
        
    result2 = env.python(code2)
    stdout2 = result2.get("stdout", "").strip()
    
    if stdout2:
        return stdout2

    # Fallback: Direct answer request
    fallback_prompt = f"Task: {task}\n\nProvide only the final answer as a short string. No explanation."
    return env.small(fallback_prompt, temperature=0.0).strip()

def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "The current strategy uses a small model to generate Python code. "
        "Analysis of failures: The small model sometimes ignores the task (e.g., reversing a list) or makes logic errors. "
        "Refine the prompting to ensure the small model actually solves the task in code and doesn't just hallucinate a result.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
