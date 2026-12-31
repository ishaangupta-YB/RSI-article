
"""Version 2: Improved prompting and robustness for solve()."""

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
    """Answer one task. Return the answer as a string."""
    
    # Prompt designed to elicit a self-contained Python script
    prompt = f"""You are an expert programmer. Write a complete Python program that solves the following task.
The program should print only the final answer (no extra text, no labels, no units).
Use only the Python standard library.
Do not use input().
Calculate the answer programmatically; do not hardcode the result.
If the answer is a fraction, print it in the form 'numerator/denominator' reduced to lowest terms.
If the answer is an integer, print the integer.

TASK:
{task}

Write only the Python code, no explanations."""

    # Attempt 1
    code = env.small(prompt, temperature=0.0, max_tokens=350)
    code = code.strip()
    if code.startswith("```python"): code = code[len("```python"):]
    if code.startswith("```"): code = code[len("```"):]
    if code.endswith("```"): code = code[:-3]
    code = code.strip()

    try:
        result = env.python(code)
        stdout = result.get("stdout", "").strip()
        if stdout:
            return stdout
    except Exception:
        pass

    # Attempt 2: If the first one failed, try again with a slightly different nudge
    prompt2 = f"""The previous attempt failed. Write a correct Python program for this task.
Print ONLY the final answer.
TASK:
{task}

Code:"""
    
    code2 = env.small(prompt2, temperature=0.0, max_tokens=350)
    code2 = code2.strip()
    if code2.startswith("```python"): code2 = code2[len("```python"):]
    if code2.startswith("```"): code2 = code2[len("```"):]
    if code2.endswith("```"): code2 = code2[:-3]
    code2 = code2.strip()

    try:
        result2 = env.python(code2)
        stdout2 = result2.get("stdout", "").strip()
        if stdout2:
            return stdout2
    except Exception:
        pass

    # Fallback: Ask the model directly (last resort)
    answer = env.small(task + "\n\nReply with only the final answer, no explanation.", temperature=0.0)
    return answer.strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n"
        "\n"
        "KEY INSIGHT: The small model is bad at mental arithmetic and reasoning, but decent at writing short Python programs. "
        "So solve() should ALWAYS ask the small model to write a Python program that computes the answer, then run that program with env.python(). "
        "This way, the actual computation is done by Python, not by the small model's flawed reasoning.\n"
        "\n"
        "Best practices for solve():\n"
        "1. Ask the small model to write a complete Python program that prints only the answer.\n"
        "2. Run that program with env.python() and return its stdout.\n"
        "3. If the program fails, try asking again with a different prompt or fallback to direct answer.\n"
        "4. Make sure the prompt to the small model is clear: 'Write a Python program that prints only the final answer.'\n"
        "\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
