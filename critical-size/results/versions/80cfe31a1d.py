
"""Version 2: Better prompt engineering, retry logic, and task-type detection."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        # Try without 'python' tag
        parts = reply.split(FENCE)[1:]
        if not parts:
            raise ValueError("no code block in the reply")
        blocks = [p.split(FENCE, 1)[0] for p in parts]
    else:
        blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        b = b.strip()
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    # Return first compilable block or first block
    for b in blocks:
        b = b.strip()
        try:
            compile(b, "agent.py", "exec")
            return b
        except:
            continue
    return blocks[0]


def clean_code(code):
    """Remove markdown fences and extra whitespace from code."""
    code = code.strip()
    # Remove leading ```python or ```
    if code.startswith("```python"):
        code = code[len("```python"):]
    elif code.startswith("```"):
        code = code[len("```"):]
    # Remove trailing ```
    if code.endswith("```"):
        code = code[:-3]
    return code.strip()


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Strategy: Ask the small model to write Python code that computes the answer.
    # Try up to 2 different prompts if the first fails.
    
    prompts = [
        f"""Write a complete Python program that solves this task. The program must print ONLY the final answer on a single line, with no extra text, no labels, no explanations.

TASK:
{task}

Requirements:
- Use only Python standard library
- Do not use input()
- Print exactly one line: the answer
- For math/computation, compute it in Python, don't hardcode
- For text transformations, actually transform the text in code

Write only the Python code:""",
        
        f"""You are a Python programmer. Given this task, write a short Python script that computes and prints ONLY the answer.

TASK:
{task}

Rules:
1. The script prints exactly one line containing only the answer.
2. No comments, no explanations, just code.
3. Compute everything in Python - do not guess or hardcode results.
4. If the answer is a single word, print just that word.
5. If the answer is a number, print just the number.
6. If the answer is a list, print items separated as specified.

Code:"""
    ]
    
    for i, prompt in enumerate(prompts):
        try:
            code = env.small(prompt, temperature=0.0, max_tokens=350)
            code = clean_code(code)
            
            if not code:
                continue
            
            result = env.python(code)
            stdout = result.get("stdout", "").strip()
            stderr = result.get("stderr", "")
            
            if stdout and not stderr:
                return stdout
            elif stdout:
                # Has output but also errors - might still be valid
                return stdout
            elif stderr:
                # No output, had error - try next prompt
                continue
        except Exception:
            continue
    
    # Final fallback: ask the small model directly with a very direct prompt
    try:
        answer = env.small(
            task + "\n\nReply with ONLY the final answer. No explanation, no preamble, no quotes. Just the answer.",
            temperature=0.0
        )
        answer = answer.strip()
        if answer:
            return answer
    except Exception:
        pass
    
    return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version will be tested on NEW kinds of tasks, so improve the GENERAL method.\n"
        "Keep both solve() and improve() with their same arguments.\n"
        "\n"
        "KEY INSIGHT: The small model (env.small) is bad at mental arithmetic and reasoning, "
        "but decent at writing short Python programs. So solve() should ask the small model to "
        "write a Python program that computes the answer, then run that program with env.python(). "
        "This way, the actual computation is done by Python, not by the small model's flawed reasoning.\n"
        "\n"
        "Best practices for solve():\n"
        "1. Ask the small model to write a complete Python program that prints ONLY the final answer.\n"
        "2. Run that program with env.python() and return its stdout.\n"
        "3. If the program fails or produces empty output, try a second prompt.\n"
        "4. As a last resort, ask the small model directly for the answer.\n"
        "5. Make prompts very explicit: 'print ONLY the final answer, no extra text'.\n"
        "6. For text tasks (reversing, transforming), make sure the code actually does the transformation.\n"
        "7. For math tasks, make sure the code computes rather than guessing.\n"
        "\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
