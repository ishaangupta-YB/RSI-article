
"""Version 1: Use Python execution for computation-heavy tasks."""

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
    # Try to detect task type and handle appropriately
    
    # Caesar cipher
    if "caesar" in task.lower() or "decrypt" in task.lower():
        return solve_caesar(task, env)
    
    # List reversal
    if "reverse" in task.lower() and "list" in task.lower():
        return solve_reverse(task, env)
    
    # Math word problems - use Python to compute
    if any(word in task.lower() for word in ["calculate", "total", "number", "how many", "after"]):
        return solve_math(task, env)
    
    # Default: ask the model
    return env.small(task + "\n\nReply with only the final answer.")


def solve_caesar(task, env):
    """Handle Caesar cipher decryption."""
    # Extract ciphertext - look for quoted text or text after colon
    import re
    
    # Try to find the ciphertext
    # Pattern: text after "text:" or in quotes
    match = re.search(r'["\']([A-Za-z\s]+)["\']', task)
    if match:
        ciphertext = match.group(1)
    else:
        # Try after colon
        match = re.search(r':\s*([A-Z][A-Z\s]+[A-Z])', task)
        if match:
            ciphertext = match.group(1)
        else:
            # Ask model to extract
            ciphertext = env.small("Extract only the ciphertext from this task:\n" + task + "\n\nCiphertext:")
    
    # Try all 26 shifts using Python
    code = f'''
ciphertext = {repr(ciphertext)}
results = []
for shift in range(26):
    decrypted = ""
    for c in ciphertext:
        if c.isupper():
            decrypted += chr((ord(c) - ord('A') - shift) % 26 + ord('A'))
        elif c.islower():
            decrypted += chr((ord(c) - ord('a') - shift) % 26 + ord('a'))
        else:
            decrypted += c
    results.append((shift, decrypted))
    
# Print all shifts
for shift, text in results:
    print(f"{{shift}}: {{text}}")
'''
    result = env.python(code)
    
    # Ask model which shift looks correct
    prompt = f"""Here are all 26 possible Caesar cipher decryptions:
{result['stdout']}

Which one is the correct English plaintext? Reply with only the shift number."""
    shift = env.small(prompt).strip()
    
    try:
        shift = int(shift)
        return results[shift][1] if shift < 26 else ""
    except:
        # Fallback
        return env.small(task + "\n\nReply with only the decrypted text.")


def solve_reverse(task, env):
    """Handle list reversal."""
    import re
    
    # Extract the list - look for comma-separated words
    match = re.search(r'Reverse this list[^:]*:\s*(.+?)(?:\.|$)', task, re.IGNORECASE)
    if match:
        items_str = match.group(1).strip()
    else:
        # Try after colon
        match = re.search(r':\s*([A-Za-z,\s]+)', task)
        if match:
            items_str = match.group(1).strip()
        else:
            return env.small(task + "\n\nReply with only the final answer.")
    
    # Parse and reverse
    items = [x.strip() for x in items_str.split(',')]
    items.reverse()
    return ', '.join(items)


def solve_math(task, env):
    """Handle math word problems by extracting numbers and computing."""
    import re
    
    # Extract all numbers
    numbers = re.findall(r'\d+(?:\.\d+)?', task)
    
    # Ask model to write a Python solution
    code_prompt = f"""Write a Python expression or program that solves this math problem.
The problem is: {task}

Numbers found: {numbers}

Reply with ONLY a Python expression that evaluates to the answer (a number)."""
    
    code = env.small(code_prompt, max_tokens=200)
    
    # Clean up the code
    code = code.strip()
    if code.startswith('```python'):
        code = code.split('```')[1]
    elif code.startswith('```'):
        code = code.split('```')[1]
    code = code.strip()
    
    # Try to evaluate it
    try:
        result = env.python(f"print({code})")
        return result['stdout'].strip()
    except:
        # Fallback
        return env.small(task + "\n\nReply with only the final answer.")


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + str(r["got"]) + 
        ("\nERROR: " + str(r.get("error", "")) if r.get("error") else "")
        for r in wrong
    )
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
