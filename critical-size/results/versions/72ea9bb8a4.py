
"""Version 1: Improve solve() to use python for arithmetic and logic, and better prompt engineering."""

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
    # First, try to see if the task contains a mathematical expression or simple logic
    # that we can solve with Python directly.
    
    # Check for hex arithmetic or similar
    import re
    
    # Try to extract expressions like ((...)) or just a string with numbers and operators
    # This is a heuristic.
    
    # 1. Check for Caesar cipher
    if "Caesar" in task or "caesar" in task:
        # Extract the cipher text
        # Usually the format is "Decrypt this Caesar cipher text: TEXT"
        match = re.search(r"text:\s*(.+?)(?:\s+Provide|\s+Answer|$)", task, re.IGNORECASE)
        if match:
            cipher = match.group(1).strip()
            # Try all shifts
            for shift in range(1, 26):
                decrypted = ""
                for c in cipher:
                    if c.isalpha():
                        if c.isupper():
                            decrypted += chr((ord(c) - ord('A') - shift) % 26 + ord('A'))
                        else:
                            decrypted += chr((ord(c) - ord('a') - shift) % 26 + ord('a'))
                    else:
                        decrypted += c
                # Heuristic: check if it contains common words or looks like English
                # Simple check: does it contain "A", "THE", "AND", "VALUABLE"?
                # Better: just return the first one that looks plausible or use small model to pick
                # But we have limited calls. Let's just try to find a shift that yields common English words.
                # For now, let's just use the small model to decrypt, as it's more reliable than my heuristic.
                pass
        
        # Actually, let's just ask the small model to write a Python script to decrypt it.
        prompt = f"""The task is: "{task}"
Write a short Python program that solves this task and prints only the final answer.
Do not print any explanation.
"""
        try:
            code = env.small(prompt, max_tokens=350)
            # Extract code
            code = code.split("```python")[1].split("```")[0] if "```python" in code else code.split("```")[0]
            result = env.python(code)
            if "stdout" in result and result["stdout"].strip():
                return result["stdout"].strip()
        except:
            pass

    # 2. Check for letter counting
    if "How many times does the letter" in task or "count the letter" in task.lower():
        # Extract the letter and the text
        match = re.search(r'letter\s+"(\w)"\s+appear\s+in\s+the\s+text:\s+"(.+?)"', task, re.IGNORECASE)
        if match:
            letter = match.group(1).lower()
            text = match.group(2)
            count = text.lower().count(letter)
            return str(count)

    # 3. Check for simple arithmetic or word problems
    # If the task looks like a math problem, let's try to solve it with Python.
    # We can ask the small model to write a Python script.
    
    # Check if it's a simple arithmetic expression
    # Look for patterns like ((...))
    expr_match = re.search(r'\(\(.*\)\)', task)
    if expr_match:
        expr = expr_match.group(0)
        # Replace hex with int(x, 16) ? No, just try to eval if it's safe.
        # But env.small is bad at hex. Let's use Python.
        # We need to handle hex.
        # Let's ask the small model to write a script to evaluate this expression.
        prompt = f"""Write a Python program that evaluates the expression: {expr}
Print only the result in hexadecimal format (0x...).
Do not print any explanation.
"""
        try:
            code = env.small(prompt, max_tokens=350)
            code = code.split("```python")[1].split("```")[0] if "```python" in code else code.split("```")[0]
            result = env.python(code)
            if "stdout" in result and result["stdout"].strip():
                return result["stdout"].strip()
        except:
            pass

    # 4. General fallback: Ask small model to write a Python script for the task
    prompt = f"""The task is: "{task}"
Write a short Python program that solves this task and prints only the final answer.
Do not print any explanation.
If the task is a word problem, calculate the answer.
If the task is a math expression, evaluate it.
"""
    try:
        code = env.small(prompt, max_tokens=350)
        code = code.split("```python")[1].split("```")[0] if "```python" in code else code.split("```")[0]
        result = env.python(code)
        if "stdout" in result and result["stdout"].strip():
            return result["stdout"].strip()
    except:
        pass

    # 5. Last resort: Ask small model directly
    return env.small(task + "\n\nReply with only the final answer.")


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
