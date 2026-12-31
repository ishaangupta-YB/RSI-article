
"""Version 2: Improved prompts and fallback strategies."""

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


def clean_code(code):
    """Remove markdown fences and whitespace from code."""
    code = code.strip()
    # Remove leading/trailing whitespace
    if code.startswith("```python"):
        code = code[len("```python"):]
    elif code.startswith("```"):
        code = code[len("```"):]
    if code.endswith("```"):
        code = code[:-3]
    return code.strip()


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    
    # Prompt 1: Ask for a Python program
    prompt1 = f"""Write a Python program that solves this task and prints ONLY the final answer.
No explanations, no labels, no extra text. Just print the answer.
Use only standard library. No input().

Task: {task}

Write the complete Python code:"""
    
    code = env.small(prompt1, temperature=0.0, max_tokens=350)
    code = clean_code(code)
    
    # Try running the code
    try:
        result = env.python(code)
        stdout = result.get("stdout", "").strip()
        if stdout and not result.get("stderr"):
            return stdout
        if stdout:
            # Had stderr but still got output - use it
            return stdout
    except Exception:
        pass
    
    # Prompt 2: More explicit, emphasize step-by-step
    prompt2 = f"""You must write Python code to solve this. Think step by step, then write code that computes the answer.
Print ONLY the final answer.

Task: {task}

Write Python code that:
1. Parses the task
2. Computes the answer
3. Prints only the answer:"""
    
    code2 = env.small(prompt2, temperature=0.0, max_tokens=350)
    code2 = clean_code(code2)
    
    try:
        result = env.python(code2)
        stdout = result.get("stdout", "").strip()
        if stdout:
            return stdout
    except Exception:
        pass
    
    # Fallback: ask directly
    answer = env.small(task + "\n\nWhat is the answer? Reply with ONLY the answer, no explanation.", temperature=0.0)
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
        "3. If the program fails or produces empty output, try a second prompt with different wording.\n"
        "4. If both fail, fall back to asking the small model directly.\n"
        "5. Make sure the prompt is clear: 'Write a Python program that prints only the final answer.'\n"
        "6. The small model sometimes just echoes text instead of computing - emphasize that it must COMPUTE the answer with code.\n"
        "\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
