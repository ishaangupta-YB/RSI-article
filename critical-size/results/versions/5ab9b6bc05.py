
def improve(source, report, env):
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join(
        f"TASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}"
        for r in wrong[:5]
    )
    
    prompt = f"""You are improving a self-improving agent. The agent's solve() function must answer tasks using env.small (a weak LLM that writes Python code) and env.python (runs code).

Key problems from recent failures:
{cases}

The small model is bad at:
- Mental arithmetic (use Python for all math)
- Spelling/reversing words (use Python string ops)
- Interpreting word problems correctly (needs explicit hints)
- Base conversion with letters (needs explicit digit mapping)
- Probability enumeration (needs careful brute force)

Strategy for the new solve():
1. Ask the small model to write a Python program, but include task-type-specific hints in the prompt.
2. If the first code fails or gives a suspicious answer, try a second prompt with more explicit instructions.
3. For word problems: hint "multiply" when you see "X the amount of time".
4. For base conversion: hint to use int(s, base) and a custom to_base function.
5. For probability: hint to use itertools.product or nested loops to enumerate all outcomes.
6. For string reversal: hint to use s[::-1].
7. Always verify: if the answer is a number and the task involves multiplication, do a quick sanity check.

Write the complete new file. Keep solve(task, env) and improve(source, report, env). Use at most 3 env.small calls and 6 env.python runs per task.

Reply with the complete file in one ```python code block."""
    
    reply = env.big(prompt, temperature=0.7)
    return extract_code(reply)


def extract_code(reply):
    FENCE = "```"
    parts = reply.split(FENCE + "python")
    if len(parts) < 2:
        parts = reply.split(FENCE)
        if len(parts) < 2:
            return reply.strip()
    blocks = []
    for p in parts[1:]:
        if FENCE in p:
            blocks.append(p.split(FENCE, 1)[0])
        else:
            blocks.append(p)
    for b in blocks:
        b = b.strip()
        try:
            compile(b, "code.py", "exec")
            return b
        except (SyntaxError, ValueError):
            continue
    return blocks[0].strip() if blocks else reply.strip()


def extract_answer(text):
    import re
    text = text.strip()
    if not text:
        return ""
    # Check for fraction
    m = re.search(r'(-?\d+)\s*/\s*(\d+)', text)
    if m:
        return m.group(0)
    # Check for hex
    m = re.search(r'(-?0x[0-9a-fA-F]+)', text)
    if m:
        return m.group(1)
    # Check for binary
    m = re.search(r'(-?0b[0-1]+)', text)
    if m:
        return m.group(1)
    # Check for a plain number (integer or float)
    m = re.search(r'-?\d+\.?\d*', text)
    if m:
        return m.group(0)
    # Otherwise return the whole text (for word answers, etc.)
    return text


def solve(task, env):
    # Detect task type and add hints
    task_lower = task.lower()
    
    hints = []
    if "reverse" in task_lower or "backward" in task_lower or "spell" in task_lower:
        hints.append("Use s[::-1] to reverse the string. Print only the reversed string.")
    if "base" in task_lower or "convert" in task_lower and ("hex" in task_lower or "oct" in task_lower or "bin" in task_lower):
        hints.append("Use int(number_string, base) to convert from a base, and a custom function to convert to another base. For digits above 9, use lowercase a-z.")
    if "odds" in task_lower or "probability" in task_lower or "chance" in task_lower:
        hints.append("Use itertools.product to enumerate all possible outcomes. Count favorable outcomes and total outcomes. Reduce the fraction using math.gcd.")
    if "minutes" in task_lower or "hours" in task_lower or "amount" in task_lower:
        hints.append("Carefully parse the word problem. 'X the amount of time' means multiply by X. Show your work in comments but print only the final numeric answer.")
    if "how many" in task_lower or "how much" in task_lower:
        hints.append("Print only the final numeric answer, no units, no labels.")
    
    hint_text = "\n".join(hints) if hints else ""
    
    prompt = (
        "You are a Python programming assistant. Read the task and write a short Python program that solves it.\n"
        "The program must print ONLY the final answer. No extra text, no labels, no explanation.\n"
        "- If the answer is a number, print just the number (no units).\n"
        "- If it's a fraction, print it as numerator/denominator (reduced).\n"
        "- If it's a string, print just the string.\n"
        + (f"\nHints: {hint_text}\n" if hint_text else "") +
        f"\nTask:\n{task}\n\n"
        "Write the Python program in a ```python code block. Standard library only."
    )
    
    reply = env.small(prompt, temperature=0.0, max_tokens=350)
    code = extract_code(reply)
    
    # Try running the code
    try:
        result = env.python(code)
        stdout = result.get("stdout", "").strip()
        if stdout:
            answer = extract_answer(stdout)
            if answer:
                return answer
    except Exception:
        pass
    
    # Second attempt with a more direct prompt
    prompt2 = (
        "Write a Python program that solves this task. Print ONLY the final answer.\n"
        + (f"Hints: {hint_text}\n" if hint_text else "") +
        f"\nTask:\n{task}\n\n"
        "Put the code in a ```python block."
    )
    reply2 = env.small(prompt2, temperature=0.0, max_tokens=350)
    code2 = extract_code(reply2)
    
    try:
        result2 = env.python(code2)
        stdout2 = result2.get("stdout", "").strip()
        if stdout2:
            answer2 = extract_answer(stdout2)
            if answer2:
                return answer2
    except Exception:
        pass
    
    # Fallback: ask directly
    reply3 = env.small(task + "\n\nReply with ONLY the final answer.", temperature=0.0, max_tokens=100)
    return extract_answer(reply3)
```

Wait, I need to make sure the `improve` function is self-contained and the whole file is valid. Let me write the complete file properly.

```python
"""Version 2: Improved hints, retry logic, and better answer extraction."""

import re
import math


FENCE = "```"


def extract_code(reply):
    """Find the Python code in a reply."""
    parts = reply.split(FENCE + "python")
    if len(parts) < 2:
        parts = reply.split(FENCE)
        if len(parts) < 2:
            return reply.strip()
    blocks = []
    for p in parts[1:]:
        if FENCE in p:
            blocks.append(p.split(FENCE, 1)[0])
        else:
            blocks.append(p)
    for b in blocks:
        b = b.strip()
        try:
            compile(b, "code.py", "exec")
            return b
        except (SyntaxError, ValueError):
            continue
    return blocks[0].strip() if blocks else reply.strip()


def extract_answer(text):
    """Extract the answer from text."""
    text = text.strip()
    if not text:
        return ""
    # Check for fraction
    m = re.search(r'(-?\d+)\s*/\s*(\d+)', text)
    if m:
        return m.group(0)
    # Check for hex
    m = re.search(r'(-?0x[0-9a-fA-F]+)', text)
    if m:
        return m.group(1)
    # Check for binary
    m = re.search(r'(-?0b[0-1]+)', text)
    if m:
        return m.group(1)
    # Check for a plain number
    m = re.search(r'-?\d+\.?\d*', text)
    if m:
        return m.group(0)
    # Otherwise return the whole text
    return text


def solve(task, env):
    """Answer one task."""
    task_lower = task.lower()
    
    hints = []
    if "reverse" in task_lower or "backward" in task_lower or "spell" in task_lower:
        hints.append("Use s[::-1] to reverse the string. Print only the reversed string.")
    if "base" in task_lower or ("convert" in task_lower and any(x in task_lower for x in ["hex", "oct", "bin", "base"])):
        hints.append("Use int(s, base) to parse. To convert to another base, use a helper with digits '0123456789abcdef'.")
    if "odds" in task_lower or "probability" in task_lower or "chance" in task_lower:
        hints.append("Use itertools.product to enumerate all outcomes. Count favorable/total. Reduce with math.gcd. Print as a/b.")
    if "amount" in task_lower or "times" in task_lower or "multipl" in task_lower:
        hints.append("'X the amount' means multiply by X. Parse all numbers carefully.")
    if "how many" in task_lower or "how much" in task_lower:
        hints.append("Print only the final numeric answer, no units.")
    
    hint_text = "\n".join(hints) if hints else ""
    
    prompt = (
        "You are a Python programming assistant. Write a short Python program that solves the task.\n"
        "The program must print ONLY the final answer. No extra text.\n"
        "- Number: print just the number.\n"
        "- Fraction: print as num/den (reduced).\n"
        "- String: print just the string.\n"
        + (f"\nHints: {hint_text}\n" if hint_text else "") +
        f"\nTask:\n{task}\n\n"
        "Write the code in a ```python block. Standard library only."
    )
    
    reply = env.small(prompt, temperature=0.0, max_tokens=350)
    code = extract_code(reply)
    
    try:
        result = env.python(code)
        stdout = result.get("stdout", "").strip()
        if stdout:
            answer = extract_answer(stdout)
            if answer:
                return answer
    except Exception:
        pass
    
    # Second attempt
    prompt2 = (
        "Write Python code to solve this. Print ONLY the answer.\n"
        + (f"Hints: {hint_text}\n" if hint_text else "") +
        f"\nTask:\n{task}\n\n"
        "Code in a ```python block."
    )
    reply2 = env.small(prompt2, temperature=0.0, max_tokens=350)
    code2 = extract_code(reply2)
    
    try:
        result2 = env.python(code2)
        stdout2 = result2.get("stdout", "").strip()
        if stdout2:
            answer2 = extract_answer(stdout2)
            if answer2:
                return answer2
    except Exception:
        pass
    
    # Fallback
    reply3 = env.small(task + "\n\nReply with ONLY the final answer.", temperature=0.0, max_tokens=100)
    return extract_answer(reply3)


def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]][:5]
    cases = "\n\n".join(
        f"TASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}"
        for r in wrong
    )
    
    prompt = (
        "You are improving a self-improving agent. solve() uses env.small (weak LLM, writes Python) and env.python (runs code).\n\n"
        f"Recent failures:\n{cases}\n\n"
        "The small model is bad at mental math, spelling, and interpreting word problems. "
        "It's decent at writing Python. Always use Python for computation.\n\n"
        "Key improvements to consider:\n"
        "1. Better task-type detection and hints in the prompt.\n"
        "2. Retry with a different prompt if the first code fails.\n"
        "3. For word problems: explicitly tell it to identify all numbers and operations.\n"
        "4. For base conversion: provide a template for base conversion.\n"
        "5. For probability: provide a template using itertools.product.\n"
        "6. For string reversal: just use s[::-1].\n\n"
        "Write the complete new file with solve(task, env) and improve(source, report, env). "
        "Use at most 3 env.small calls and 6 env.python runs per task.\n\n"
        "Reply with the complete file in one ```python code block."
    )
    
    reply = env.big(prompt, temperature=0.7)
    return extract_code(reply)
