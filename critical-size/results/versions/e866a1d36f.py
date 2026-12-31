
"""Version 2: Improved solve() with better prompts, retry logic, and fallback strategies."""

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


def _clean_code(code):
    """Remove markdown fences and whitespace from code."""
    code = code.strip()
    # Remove leading fences
    while code.startswith("```python"):
        code = code[len("```python"):].strip()
    while code.startswith("```"):
        code = code[len("```"):].strip()
    # Remove trailing fences
    while code.endswith("```"):
        code = code[:-3].strip()
    return code


def _run_python(env, code):
    """Run Python code and return stdout if successful, None otherwise."""
    try:
        result = env.python(code)
        stdout = result.get("stdout", "").strip()
        stderr = result.get("stderr", "")
        if stdout and not stderr:
            return stdout
        elif stdout:
            # Has stdout but also stderr - might still be valid
            # Check if stderr is just a warning
            if "Warning" not in stderr and "Traceback" not in stderr:
                return stdout
    except Exception:
        pass
    return None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    
    # Strategy 1: Ask small model to write a Python program
    prompt1 = f"""Write a short Python program that computes the answer to this task.
The program must use Python to do all calculations (no hardcoding the answer).
Print ONLY the final answer as a single line, no extra text.
Use only standard library. No input().

Task: {task}

Write only Python code:"""
    
    code1 = env.small(prompt1, temperature=0.0, max_tokens=350)
    code1 = _clean_code(code1)
    
    answer = _run_python(env, code1)
    if answer:
        return answer
    
    # Strategy 2: Retry with a more explicit prompt emphasizing step-by-step
    prompt2 = f"""I need you to write a Python script that solves this problem step by step.
IMPORTANT: You MUST write actual Python code that performs the computation.
Do NOT just print a number. Write variables and operations.

Task: {task}

Example of what I want (for a different problem):
x = 5 * 6
y = x + 3
print(y)

Write only the Python code for this task:"""
    
    code2 = env.small(prompt2, temperature=0.0, max_tokens=350)
    code2 = _clean_code(code2)
    
    answer = _run_python(env, code2)
    if answer:
        return answer
    
    # Strategy 3: Ask small model to describe the computation, then I write the code
    prompt3 = f"""Look at this task. Tell me exactly what mathematical or logical operations need to be performed to get the answer. List each step with the numbers involved. Be very specific.

Task: {task}

Respond with just the list of steps:"""
    
    steps = env.small(prompt3, temperature=0.0, max_tokens=350)
    
    # Now ask the small model to write code based on those steps
    prompt4 = f"""Based on these computation steps, write a Python program that executes them and prints only the final answer:

Steps:
{steps}

Task context: {task}

Write only Python code:"""
    
    code4 = env.small(prompt4, temperature=0.0, max_tokens=350)
    code4 = _clean_code(code4)
    
    answer = _run_python(env, code4)
    if answer:
        return answer
    
    # Final fallback: ask small model directly
    fallback = env.small(task + "\n\nWhat is the final answer? Reply with ONLY the answer, no explanation.", temperature=0.0)
    return fallback.strip()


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
        "3. If the program fails, retry with a clearer prompt that shows an example of the expected code format.\n"
        "4. As a second fallback, ask the small model to list the computation steps, then ask it to write code for those steps.\n"
        "5. Final fallback: ask the small model directly for the answer.\n"
        "6. Be careful: the small model sometimes just echoes the task or prints a wrong number instead of writing code. Detect this and retry.\n"
        "\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
