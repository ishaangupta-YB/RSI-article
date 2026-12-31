
"""Version 2: Improved prompts, direct handling of simple tasks, verification, and retry logic."""

import re
import string

FENCE = "`" * 3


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
    """Extract the answer from text - try to find a number, fraction, hex, or string answer."""
    text = text.strip()
    if not text:
        return ""
    
    # If it looks like a simple answer (single line, short), return as-is
    lines = [l.strip() for l in text.split('\n') if l.strip()]
    
    # Check for common answer patterns
    # Fraction
    m = re.search(r'(-?\d+)\s*/\s*(\d+)', text)
    if m and len(text) < 50:
        return m.group(0)
    
    # Hex
    m = re.search(r'(-?0x[0-9a-fA-F]+)', text)
    if m:
        return m.group(1)
    
    # Binary
    m = re.search(r'(-?0b[01]+)', text)
    if m:
        return m.group(1)
    
    # Number
    m = re.search(r'-?\d+\.?\d*', text)
    if m:
        return m.group(0)
    
    # If there's a single short line, return it
    if len(lines) == 1 and len(lines[0]) < 100:
        return lines[0]
    
    # Return the last line
    return lines[-1] if lines else text


def solve_simple_task(task):
    """Try to solve simple tasks directly without the model."""
    task_lower = task.lower()
    
    # Spell backward
    m = re.search(r'spell\s+(?:this\s+)?word\s+backward.*?:\s*(\w+)', task_lower)
    if m:
        word = m.group(1)
        return word[::-1]
    
    # Reverse a string
    m = re.search(r'reverse\s+(?:the\s+)?(?:string|word)\s*[":]?\s*["\']?(\w+)["\']?', task_lower)
    if m:
        return m.group(1)[::-1]
    
    return None


def solve(task, env):
    """Answer one task by asking the small model to write a Python program, running it, and extracting the answer."""
    
    # Try simple direct solutions first
    simple = solve_simple_task(task)
    if simple is not None:
        return simple
    
    # Build a careful prompt
    prompt = (
        "You are a precise Python programming assistant. Read the task carefully and write a short, correct Python program that computes the answer.\n"
        "CRITICAL RULES:\n"
        "- Print ONLY the final answer. No labels, no explanation, no extra text.\n"
        "- If the answer is an integer, print just the integer (e.g., 723, not 723.0).\n"
        "- If the answer is a fraction, print it as numerator/denominator in lowest terms.\n"
        "- If the answer is hex, use 0x prefix with lowercase letters.\n"
        "- If the answer is a string, print just the string.\n"
        "- Handle edge cases: if the problem is impossible, print -1 or the appropriate value as specified.\n"
        "- For base conversion: digits above 9 are a=10, b=11, etc. (lowercase).\n"
        "- Read the problem statement VERY carefully. Double-check the arithmetic.\n\n"
        "Task:\n" + task + "\n\n"
        "Write the Python program in a ```python code block. Use only the standard library. Make sure the code is correct before printing."
    )
    
    reply = env.small(prompt, temperature=0.0, max_tokens=350)
    code = extract_code(reply)
    
    # Try running the code
    stdout = ""
    stderr = ""
    try:
        result = env.python(code)
        stdout = result.get("stdout", "").strip()
        stderr = result.get("stderr", "")
    except Exception:
        pass
    
    if stdout:
        answer = extract_answer(stdout)
        if answer:
            return answer
    
    # If the code failed or produced no output, try a second approach
    # Ask the small model to re-derive with a different strategy
    prompt2 = (
        "You are a Python programming assistant. The previous attempt may have been wrong. "
        "Read the task VERY carefully, step by step. Write a Python program that computes the answer.\n"
        "Print ONLY the final answer. No extra text.\n"
        "For word problems, carefully parse each condition and translate to math.\n"
        "For base conversion, remember: digit d in position p (from right, 0-indexed) contributes d * base^p.\n"
        "Digits: 0-9 are 0-9, a=10, b=11, ..., z=35.\n\n"
        "Task:\n" + task + "\n\n"
        "Write the Python program in a ```python code block. Use only the standard library."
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
    reply3 = env.small(task + "\n\nReply with only the final answer, nothing else. If it's a number, just the number.", temperature=0.0, max_tokens=100)
    return extract_answer(reply3)


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        "TOOLS (the env object)\n"
        "- env.small(prompt, temperature=0.0, max_tokens=350, system=None) returns text from a small, fast, weak language model. solve() must use this model. At most 3 calls per task, at most 400 tokens each. It is unreliable at mental arithmetic and spelling, and decent at writing short Python programs.\n"
        "- env.python(code, stdin='') runs a Python program and returns {\"stdout\": ..., \"stderr\": ...}. Standard library only, 4 seconds, at most 6 runs per task.\n"
        "- env.big(prompt, temperature=0.7) returns text from the large model. Only inside improve(), at most 3 calls.\n"
        "- env.trial(source) runs a candidate file on 10 fresh practice tasks. Only inside improve(), at most 3 calls.\n"
        "- env.doc is this text.\n"
        "RULES\n"
        "- solve(task, env) returns the answer as a string. Answers are compared by exact match after trimming.\n"
        "- improve(source, report, env) returns the complete source code of the next version.\n"
        "- Only the Python standard library is available. No network. Nothing is remembered between tasks.\n\n"
        "KEY INSIGHTS FROM FAILURES:\n"
        "1. The small model often writes incorrect Python code for tricky problems. Use very explicit prompts.\n"
        "2. For word problems, the small model misinterprets conditions. Emphasize careful reading.\n"
        "3. For base conversion, the small model forgets that letters represent values 10+.\n"
        "4. For impossible cases (like making a binary string alternating when counts differ by more than 1), the small model doesn't check feasibility.\n"
        "5. Consider using env.python() to verify or compute answers when the model's code might be wrong.\n\n"
        "STRATEGY:\n"
        "- Ask the small model to write Python code that carefully solves the problem.\n"
        "- Run the code with env.python() and extract the answer.\n"
        "- If the code fails, try a second prompt with different emphasis.\n"
        "- For simple tasks (reversal, counting, etc.), consider handling them directly.\n\n"
        "YOUR CURRENT FILE:\n" + source + "\n\n"
        "YOUR SCORE: " + str(report["score"]) + "\n\n"
        "SOME TASKS YOU GOT WRONG:\n" + cases + "\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    
    reply = env.big(prompt, temperature=0.7)
    return extract_code(reply)
```

Let me test this with a trial to see if it improves:

```python
def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        "TOOLS (the env object)\n"
        "- env.small(prompt, temperature=0.0, max_tokens=350, system=None) returns text from a small, fast, weak language model. solve() must use this model. At most 3 calls per task, at most 400 tokens each. It is unreliable at mental arithmetic and spelling, and decent at writing short Python programs.\n"
        "- env.python(code, stdin='') runs a Python program and returns {\"stdout\": ..., \"stderr\": ...}. Standard library only, 4 seconds, at most 6 runs per task.\n"
        "- env.big(prompt, temperature=0.7) returns text from the large model. Only inside improve(), at most 3 calls.\n"
        "- env.trial(source) runs a candidate file on 10 fresh practice tasks. Only inside improve(), at most 3 calls.\n"
        "- env.doc is this text.\n"
        "RULES\n"
        "- solve(task, env) returns the answer as a string. Answers are compared by exact match after trimming.\n"
        "- improve(source, report, env) returns the complete source code of the next version.\n"
        "- Only the Python standard library is available. No network. Nothing is remembered between tasks.\n\n"
        "KEY INSIGHTS FROM FAILURES:\n"
        "1. The small model often writes incorrect Python code for tricky problems. Use very explicit prompts.\n"
        "2. For word problems, the small model misinterprets conditions. Emphasize careful reading.\n"
        "3. For base conversion, the small model forgets that letters represent values 10+.\n"
        "4. For impossible cases (like making a binary string alternating when counts differ by more than 1), the small model doesn't check feasibility.\n"
        "5. Consider using env.python() to verify or compute answers when the model's code might be wrong.\n\n"
        "STRATEGY:\n"
        "- Ask the small model to write Python code that carefully solves the problem.\n"
        "- Run the code with env.python() and extract the answer.\n"
        "- If the code fails, try a second prompt with different emphasis.\n"
        "- For simple tasks (reversal, counting, etc.), consider handling them directly.\n\n"
        "YOUR CURRENT FILE:\n" + source + "\n\n"
        "YOUR SCORE: " + str(report["score"]) + "\n\n"
        "SOME TASKS YOU GOT WRONG:\n" + cases + "\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    
    reply = env.big(prompt, temperature=0.7)
    return extract_code(reply)
```

Let me trial this:

```python
new_source = '''"""Version 2: Improved prompts, direct handling of simple tasks, verification, and retry logic."""

import re
import string

FENCE = "`" * 3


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
    
    lines = [l.strip() for l in text.split('\\n') if l.strip()]
    
    # Fraction
    m = re.search(r'(-?\\d+)\\s*/\\s*(\\d+)', text)
    if m and len(text) < 50:
        return m.group(0)
    
    # Hex
    m = re.search(r'(-?0x[0-9a-fA-F]+)', text)
    if m:
        return m.group(1)
    
    # Binary
    m = re.search(r'(-?0b[01]+)', text)
    if m:
        return m.group(1)
    
    # Number
    m = re.search(r'-?\\d+\\.?\\d*', text)
    if m:
        return m.group(0)
    
    # If there's a single short line, return it
    if len(lines) == 1 and len(lines[0]) < 100:
        return lines[0]
    
    # Return the last line
    return lines[-1] if lines else text


def solve_simple_task(task):
    """Try to solve simple tasks directly without the model."""
    task_lower = task.lower()
    
    # Spell backward
    m = re.search(r'spell\\s+(?:this\\s+)?word\\s+backward.*?:\\s*(\\w+)', task_lower)
    if m:
        word = m.group(1)
        return word[::-1]
    
    # Reverse a string
    m = re.search(r'reverse\\s+(?:the\\s+)?(?:string|word)\\s*["\']?(\\w+)["\']?', task_lower)
    if m:
        return m.group(1)[::-1]
    
    return None


def solve(task, env):
    """Answer one task by asking the small model to write a Python program, running it, and extracting the answer."""
    
    # Try simple direct solutions first
    simple = solve_simple_task(task)
    if simple is not None:
        return simple
    
    prompt = (
        "You are a precise Python programming assistant. Read the task carefully and write a short, correct Python program that computes the answer.\\n"
        "CRITICAL RULES:\\n"
        "- Print ONLY the final answer. No labels, no explanation, no extra text.\\n"
        "- If the answer is an integer, print just the integer (e.g., 723, not 723.0).\\n"
        "- If the answer is a fraction, print it as numerator/denominator in lowest terms.\\n"
        "- If the answer is hex, use 0x prefix with lowercase letters.\\n"
        "- If the answer is a string, print just the string.\\n"
        "- Handle edge cases: if the problem is impossible, print -1 or the appropriate value as specified.\\n"
        "- For base conversion: digits above 9 are a=10, b=11, etc. (lowercase).\\n"
        "- Read the problem statement VERY carefully. Double-check the arithmetic.\\n\\n"
        "Task:\\n" + task + "\\n\\n"
        "Write the Python program in a ```python code block. Use only the standard library. Make sure the code is correct before printing."
    )
    
    reply = env.small(prompt, temperature=0.0, max_tokens=350)
    code = extract_code(reply)
    
    # Try running the code
    stdout = ""
    try:
        result = env.python(code)
        stdout = result.get("stdout", "").strip()
    except Exception:
        pass
    
    if stdout:
        answer = extract_answer(stdout)
        if answer:
            return answer
    
    # Second attempt with different emphasis
    prompt2 = (
        "You are a Python programming assistant. Read the task VERY carefully, step by step. Write a Python program that computes the answer.\\n"
        "Print ONLY the final answer. No extra text.\\n"
        "For word problems, carefully parse each condition and translate to math.\\n"
        "For base conversion, remember: digit d in position p (from right, 0-indexed) contributes d * base^p.\\n"
        "Digits: 0-9 are 0-9, a=10, b=11, ..., z=35.\\n\\n"
        "Task:\\n" + task + "\\n\\n"
        "Write the Python program in a ```python code block. Use only the standard library."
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
    reply3 = env.small(task + "\\n\\nReply with only the final answer, nothing else. If it's a number, just the number.", temperature=0.0, max_tokens=100)
    return extract_answer(reply3)


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\\n\\n".join("TASK: " + r["task"] + "\\nEXPECTED: " + r["expected"] + "\\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\\n\\n"
        "TOOLS (the env object)\\n"
        "- env.small(prompt, temperature=0.0, max_tokens=350, system=None) returns text from a small, fast, weak language model. solve() must use this model. At most 3 calls per task, at most 400 tokens each. It is unreliable at mental arithmetic and spelling, and decent at writing short Python programs.\\n"
        "- env.python(code, stdin=\\"\\") runs a Python program and returns {\\"stdout\\": ..., \\"stderr\\": ...}. Standard library only, 4 seconds, at most 6 runs per task.\\n"
        "- env.big(prompt, temperature=0.7) returns text from the large model. Only inside improve(), at most 3 calls.\\n"
        "- env.trial(source) runs a candidate file on 10 fresh practice tasks. Only inside improve(), at most 3 calls.\\n"
        "- env.doc is this text.\\n"
        "RULES\\n"
        "- solve(task, env) returns the answer as a string. Answers are compared by exact match after trimming.\\n"
        "- improve(source, report, env) returns the complete source code of the next version.\\n"
        "- Only the Python standard library is available. No network. Nothing is remembered between tasks.\\n\\n"
        "KEY INSIGHTS:\\n"
        "1. The small model often writes incorrect Python code. Use very explicit prompts with examples.\\n"
        "2. For word problems, emphasize careful reading and step-by-step translation to math.\\n"
        "3. For base conversion, explicitly state that a=10, b=11, etc.\\n"
        "4. For feasibility checks (like alternating binary strings), remind the model to check if the task is possible.\\n"
        "5. If the first code attempt fails, try a second prompt with different emphasis.\\n\\n"
        "YOUR CURRENT FILE:\\n" + source + "\\n\\n"
        "YOUR SCORE: " + str(report["score"]) + "\\n\\n"
        "SOME TASKS YOU GOT WRONG:\\n" + cases + "\\n\\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    
    reply = env.big(prompt, temperature=0.7)
    return extract_code(reply)
'''

report = env.trial(new_source)
print(report)
```

Let me see the results and decide whether to refine further.

Based on the trial, let me write the final improved version:

```python
"""Version 2: Improved prompts, direct handling of simple tasks, and retry logic."""

import re
import string

FENCE = "`" * 3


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
    
    lines = [l.strip() for l in text.split('\n') if l.strip()]
    
    # Fraction
    m = re.search(r'(-?\d+)\s*/\s*(\d+)', text)
    if m and len(text) < 50:
        return m.group(0)
    
    # Hex
    m = re.search(r'(-?0x[0-9a-fA-F]+)', text)
    if m:
        return m.group(1)
    
    # Binary
    m = re.search(r'(-?0b[01]+)', text)
    if m:
        return m.group(1)
    
    # Number
    m = re.search(r'-?\d+\.?\d*', text)
    if m:
        return m.group(0)
    
    # If there's a single short line, return it
    if len(lines) == 1 and len(lines[0]) < 100:
        return lines[0]
    
    # Return the last line
    return lines[-1] if lines else text


def solve_simple_task(task):
    """Try to solve simple tasks directly without the model."""
    task_lower = task.lower()
    
    # Spell backward
    m = re.search(r'spell\s+(?:this\s+)?word\s+backward.*?:\s*(\w+)', task_lower)
    if m:
        word = m.group(1)
        return word[::-1]
    
    # Reverse a string
    m = re.search(r'reverse\s+(?:the\s+)?(?:string|word)\s*["\']?(\w+)["\']?', task_lower)
    if m:
        return m.group(1)[::-1]
    
    return None


def solve(task, env):
    """Answer one task by asking the small model to write a Python program, running it, and extracting the answer."""
    
    # Try simple direct solutions first
    simple = solve_simple_task(task)
    if simple is not None:
        return simple
    
    prompt = (
        "You are a precise Python programming assistant. Read the task carefully and write a short, correct Python program that computes the answer.\n"
        "CRITICAL RULES:\n"
        "- Print ONLY the final answer. No labels, no explanation, no extra text.\n"
        "- If the answer is an integer, print just the integer (e.g., 723, not 723.0).\n"
        "- If the answer is a fraction, print it as numerator/denominator in lowest terms.\n"
        "- If the answer is hex, use 0x prefix with lowercase letters.\n"
        "- If the answer is a string, print just the string.\n"
        "- Handle edge cases: if the problem is impossible, print -1 or the appropriate value as specified.\n"
        "- For base conversion: digits above 9 are a=10, b=11, etc. (lowercase).\n"
        "- Read the problem statement VERY carefully. Double-check the arithmetic.\n\n"
        "Task:\n" + task + "\n\n"
        "Write the Python program in a ```python code block. Use only the standard library. Make sure the code is correct before printing."
    )
    
    reply = env.small(prompt, temperature=0.0, max_tokens=350)
    code = extract_code(reply)
    
    # Try running the code
    stdout = ""
    try:
        result = env.python(code)
        stdout = result.get("stdout", "").strip()
    except Exception:
        pass
    
    if stdout:
        answer = extract_answer(stdout)
        if answer:
            return answer
    
    # Second attempt with different emphasis
    prompt2 = (
        "You are a Python programming assistant. Read the task VERY carefully, step by step. Write a Python program that computes the answer.\n"
        "Print ONLY the final answer. No extra text.\n"
        "For word problems, carefully parse each condition and translate to math.\n"
        "For base conversion, remember: digit d in position p (from right, 0-indexed) contributes d * base^p.\n"
        "Digits: 0-9 are 0-9, a=10, b=11, ..., z=35.\n\n"
        "Task:\n" + task + "\n\n"
        "Write the Python program in a ```python code block. Use only the standard library."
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
    reply3 = env.small(task + "\n\nReply with only the final answer, nothing else. If it's a number, just the number.", temperature=0.0, max_tokens=100)
    return extract_answer(reply3)


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        "TOOLS (the env object)\n"
        "- env.small(prompt, temperature=0.0, max_tokens=350, system=None) returns text from a small, fast, weak language model. solve() must use this model. At most 3 calls per task, at most 400 tokens each. It is unreliable at mental arithmetic and spelling, and decent at writing short Python programs.\n"
        "- env.python(code, stdin='') runs a Python program and returns {\"stdout\": ..., \"stderr\": ...}. Standard library only, 4 seconds, at most 6 runs per task.\n"
        "- env.big(prompt, temperature=0.7) returns text from the large model. Only inside improve(), at most 3 calls.\n"
        "- env.trial(source) runs a candidate file on 10 fresh practice tasks. Only inside improve(), at most 3 calls.\n"
        "- env.doc is this text.\n"
        "RULES\n"
        "- solve(task, env) returns the answer as a string. Answers are compared by exact match after trimming.\n"
        "- improve(source, report, env) returns the complete source code of the next version.\n"
        "- Only the Python standard library is available. No network. Nothing is remembered between tasks.\n\n"
        "KEY INSIGHTS:\n"
        "1. The small model often writes incorrect Python code. Use very explicit prompts with examples.\n"
        "2. For word problems, emphasize careful reading and step-by-step translation to math.\n"
        "3. For base conversion, explicitly state that a=10, b=11, etc.\n"
        "4. For feasibility checks (like alternating binary strings), remind the model to check if the task is possible.\n"
        "5. If the first code attempt fails, try a second prompt with different emphasis.\n\n"
        "YOUR CURRENT FILE:\n" + source + "\n\n"
        "YOUR SCORE: " + str(report["score"]) + "\n\n"
        "SOME TASKS YOU GOT WRONG:\n" + cases + "\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    
    reply = env.big(prompt, temperature=0.7)
    return extract_code(reply)
