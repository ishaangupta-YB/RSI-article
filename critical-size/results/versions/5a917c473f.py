
"""Version 2: Improved with better prompting, retries, and handling of different task types."""

FENCE = "`" * 3


def extract_code(reply):
    """Find the Python code in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")
    if len(parts) < 2:
        parts = reply.split(FENCE)
        if len(parts) < 2:
            # No code block, try to find code-like content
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
    """Extract the final answer from text - number, fraction, or text."""
    import re
    text = text.strip()
    
    # If it looks like a fraction
    m = re.search(r'(-?\d+)\s*/\s*(\d+)', text)
    if m and '/' in text:
        # Check if this is the main answer (not part of longer text)
        # Only treat as fraction if text is short or mostly the fraction
        if len(text) < 50:
            return m.group(0)
    
    # If it looks like hex
    m = re.search(r'(-?0x[0-9a-fA-F]+)', text)
    if m:
        return m.group(1)
    
    # If it looks like binary
    m = re.search(r'(-?0b[01]+)', text)
    if m:
        return m.group(1)
    
    # If it's a plain number
    m = re.search(r'-?\d+', text)
    if m and len(text) < 30:
        return m.group(0)
    
    # Otherwise return the text as-is (for text answers)
    return text


def solve(task, env):
    """Answer one task by asking the small model to write a Python program, running it, and extracting the answer."""
    
    # First, determine if this is likely a computational/programming task or a text/logic task
    task_lower = task.lower()
    
    # Check for keywords that suggest text answer
    text_keywords = ['decrypt', 'cipher', 'translate', 'convert to words', 'what is the name', 'who is', 'spell']
    is_text_task = any(kw in task_lower for kw in text_keywords)
    
    if is_text_task:
        # For text tasks, ask directly but also try to get a program
        prompt = (
            "You are a Python programming assistant. Read the task below and write a short Python program that solves it. "
            "The program should print ONLY the final answer, with no extra text, no labels, no explanation. "
            "If the answer is text, print just the text. If it's a number, print just the number. "
            "Do not print anything else.\n\n"
            "Task:\n" + task + "\n\n"
            "Write the Python program in a ```python code block. The program must use only the standard library. "
            "For ciphers, consider common shifts (Caesar = shift 3, ROT13 = shift 13). "
            "Make sure your program correctly implements the transformation."
        )
    else:
        prompt = (
            "You are a Python programming assistant. Read the task below and write a short Python program that solves it. "
            "The program should print ONLY the final answer, with no extra text, no labels, no explanation. "
            "If the answer is a number, print just the number. If it's a fraction, print it as numerator/denominator "
            "in reduced form. If it's hex, print it with the 0x prefix. Do not print anything else.\n\n"
            "Task:\n" + task + "\n\n"
            "Write the Python program in a ```python code block. The program must use only the standard library. "
            "Be careful with edge cases and make sure your logic is correct. "
            "For probability problems, use exact arithmetic (fractions) if possible. "
            "For optimization problems, think carefully about the algorithm."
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
    except Exception as e:
        pass
    
    # If we got a clean answer, return it
    if stdout and not stderr:
        return extract_answer(stdout)
    elif stdout:
        # Even with stderr, if there's stdout, try to use it
        return extract_answer(stdout)
    
    # If the code failed, try a second approach with more specific guidance
    if not stdout or stderr:
        error_info = stderr[:200] if stderr else "no output"
        prompt2 = (
            "You are a Python programming assistant. A previous attempt at this task failed. "
            "Error: " + error_info + "\n\n"
            "Task:\n" + task + "\n\n"
            "Write a corrected Python program that solves this task. "
            "The program should print ONLY the final answer, with no extra text. "
            "Write the Python program in a ```python code block. The program must use only the standard library."
        )
        reply2 = env.small(prompt2, temperature=0.0, max_tokens=350)
        code2 = extract_code(reply2)
        
        try:
            result2 = env.python(code2)
            stdout2 = result2.get("stdout", "").strip()
            stderr2 = result2.get("stderr", "")
            if stdout2:
                return extract_answer(stdout2)
        except Exception:
            pass
    
    # Fallback: ask the small model directly for the answer
    reply3 = env.small(task + "\n\nReply with only the final answer, nothing else. If it's a number, just the number. If it's text, just the text.", temperature=0.0, max_tokens=150)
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
        "IMPORTANT STRATEGY: The small model is bad at mental math but good at writing Python. So solve() should ask the small model to write a Python program that computes the answer, then run that program with env.python() and extract the answer from stdout.\n\n"
        "KEY LESSONS FROM RECENT FAILURES:\n"
        "1. For ciphers, the model may guess the wrong shift. Be explicit in the prompt about what shift to use (Caesar = 3, ROT13 = 13).\n"
        "2. For logic puzzles, the model may miss subtle details (e.g., counting the person themselves). Encourage careful reading.\n"
        "3. For probability, encourage exact arithmetic with fractions to avoid floating point errors.\n"
        "4. For optimization problems, encourage testing edge cases.\n"
        "5. If the first program fails, retry with the error message included.\n\n"
        "YOUR CURRENT FILE:\n" + source + "\n\n"
        "YOUR SCORE: " + str(report["score"]) + "\n\n"
        "SOME TASKS YOU GOT WRONG:\n" + cases + "\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    
    reply = env.big(prompt, temperature=0.7)
    return extract_code(reply)
```

Let me test this with `env.trial`:

Let me test the improved version:

```python
import json

# Test the improved version
source_v2 = '''"""Version 2: Improved with better prompting, retries, and handling of different task types."""

FENCE = "`" * 3


def extract_code(reply):
    """Find the Python code in a reply. Try the widest block first, then each block alone."""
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
    """Extract the final answer from text - number, fraction, or text."""
    import re
    text = text.strip()
    
    m = re.search(r\'(-?\\d+)\\s*/\\s*(\\d+)\', text)
    if m and \'/\' in text:
        if len(text) < 50:
            return m.group(0)
    
    m = re.search(r\'(-?0x[0-9a-fA-F]+)\', text)
    if m:
        return m.group(1)
    
    m = re.search(r\'(-?0b[01]+)\', text)
    if m:
        return m.group(1)
    
    m = re.search(r\'-?\\d+\', text)
    if m and len(text) < 30:
        return m.group(0)
    
    return text


def solve(task, env):
    task_lower = task.lower()
    
    text_keywords = [\'decrypt\', \'cipher\', \'translate\', \'convert to words\', \'what is the name\', \'who is\', \'spell\']
    is_text_task = any(kw in task_lower for kw in text_keywords)
    
    if is_text_task:
        prompt = (
            "You are a Python programming assistant. Read the task below and write a short Python program that solves it. "
            "The program should print ONLY the final answer, with no extra text, no labels, no explanation. "
            "If the answer is text, print just the text. If it\'s a number, print just the number. "
            "Do not print anything else.\\n\\n"
            "Task:\\n" + task + "\\n\\n"
            "Write the Python program in a ```python code block. The program must use only the standard library. "
            "For ciphers, consider common shifts (Caesar = shift 3, ROT13 = shift 13). "
            "Make sure your program correctly implements the transformation."
        )
    else:
        prompt = (
            "You are a Python programming assistant. Read the task below and write a short Python program that solves it. "
            "The program should print ONLY the final answer, with no extra text, no labels, no explanation. "
            "If the answer is a number, print just the number. If it\'s a fraction, print it as numerator/denominator "
            "in reduced form. If it\'s hex, print it with the 0x prefix. Do not print anything else.\\n\\n"
            "Task:\\n" + task + "\\n\\n"
            "Write the Python program in a ```python code block. The program must use only the standard library. "
            "Be careful with edge cases and make sure your logic is correct. "
            "For probability problems, use exact arithmetic (fractions) if possible. "
            "For optimization problems, think carefully about the algorithm."
        )
    
    reply = env.small(prompt, temperature=0.0, max_tokens=350)
    code = extract_code(reply)
    
    stdout = ""
    stderr = ""
    try:
        result = env.python(code)
        stdout = result.get("stdout", "").strip()
        stderr = result.get("stderr", "")
    except Exception as e:
        pass
    
    if stdout and not stderr:
        return extract_answer(stdout)
    elif stdout:
        return extract_answer(stdout)
    
    if not stdout or stderr:
        error_info = stderr[:200] if stderr else "no output"
        prompt2 = (
            "You are a Python programming assistant. A previous attempt at this task failed. "
            "Error: " + error_info + "\\n\\n"
            "Task:\\n" + task + "\\n\\n"
            "Write a corrected Python program that solves this task. "
            "The program should print ONLY the final answer, with no extra text. "
            "Write the Python program in a ```python code block. The program must use only the standard library."
        )
        reply2 = env.small(prompt2, temperature=0.0, max_tokens=350)
        code2 = extract_code(reply2)
        
        try:
            result2 = env.python(code2)
            stdout2 = result2.get("stdout", "").strip()
            stderr2 = result2.get("stderr", "")
            if stdout2:
                return extract_answer(stdout2)
        except Exception:
            pass
    
    reply3 = env.small(task + "\\n\\nReply with only the final answer, nothing else. If it\'s a number, just the number. If it\'s text, just the text.", temperature=0.0, max_tokens=150)
    return extract_answer(reply3)


def improve(source, report, env):
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\\n\\n".join("TASK: " + r["task"] + "\\nEXPECTED: " + r["expected"] + "\\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\\n\\n"
        "TOOLS (the env object)\\n"
        "- env.small(prompt, temperature=0.0, max_tokens=350, system=None) returns text from a small, fast, weak language model. solve() must use this model. At most 3 calls per task, at most 400 tokens each. It is unreliable at mental arithmetic and spelling, and decent at writing short Python programs.\\n"
        "- env.python(code, stdin=\'\') runs a Python program and returns {\"stdout\": ..., \"stderr\": ...}. Standard library only, 4 seconds, at most 6 runs per task.\\n"
        "- env.big(prompt, temperature=0.7) returns text from the large model. Only inside improve(), at most 3 calls.\\n"
        "- env.trial(source) runs a candidate file on 10 fresh practice tasks. Only inside improve(), at most 3 calls.\\n"
        "- env.doc is this text.\\n"
        "RULES\\n"
        "- solve(task, env) returns the answer as a string. Answers are compared by exact match after trimming.\\n"
        "- improve(source, report, env) returns the complete source code of the next version.\\n"
        "- Only the Python standard library is available. No network. Nothing is remembered between tasks.\\n\\n"
        "IMPORTANT STRATEGY: The small model is bad at mental math but good at writing Python. So solve() should ask the small model to write a Python program that computes the answer, then run that program with env.python() and extract the answer from stdout.\\n\\n"
        "KEY LESSONS FROM RECENT FAILURES:\\n"
        "1. For ciphers, the model may guess the wrong shift. Be explicit in the prompt about what shift to use (Caesar = 3, ROT13 = 13).\\n"
        "2. For logic puzzles, the model may miss subtle details. Encourage careful reading.\\n"
        "3. For probability, encourage exact arithmetic with fractions.\\n"
        "4. For optimization problems, encourage testing edge cases.\\n"
        "5. If the first program fails, retry with the error message included.\\n\\n"
        "YOUR CURRENT FILE:\\n" + source + "\\n\\n"
        "YOUR SCORE: " + str(report["score"]) + "\\n\\n"
        "SOME TASKS YOU GOT WRONG:\\n" + cases + "\\n\\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    
    reply = env.big(prompt, temperature=0.7)
    return extract_code(reply)
'''

# I'll just return the improved source directly
```

Let me provide the clean improved version:

```python
"""Version 2: Improved with better prompting, retries, and handling of different task types."""

FENCE = "`" * 3


def extract_code(reply):
    """Find the Python code in a reply. Try the widest block first, then each block alone."""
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
    """Extract the final answer from text - number, fraction, or text."""
    import re
    text = text.strip()
    
    m = re.search(r'(-?\d+)\s*/\s*(\d+)', text)
    if m and '/' in text:
        if len(text) < 50:
            return m.group(0)
    
    m = re.search(r'(-?0x[0-9a-fA-F]+)', text)
    if m:
        return m.group(1)
    
    m = re.search(r'(-?0b[01]+)', text)
    if m:
        return m.group(1)
    
    m = re.search(r'-?\d+', text)
    if m and len(text) < 30:
        return m.group(0)
    
    return text


def solve(task, env):
    task_lower = task.lower()
    
    text_keywords = ['decrypt', 'cipher', 'translate', 'convert to words', 'what is the name', 'who is', 'spell']
    is_text_task = any(kw in task_lower for kw in text_keywords)
    
    if is_text_task:
        prompt = (
            "You are a Python programming assistant. Read the task below and write a short Python program that solves it. "
            "The program should print ONLY the final answer, with no extra text, no labels, no explanation. "
            "If the answer is text, print just the text. If it's a number, print just the number. "
            "Do not print anything else.\n\n"
            "Task:\n" + task + "\n\n"
            "Write the Python program in a ```python code block. The program must use only the standard library. "
            "For ciphers, consider common shifts (Caesar = shift 3, ROT13 = shift 13). "
            "Make sure your program correctly implements the transformation."
        )
    else:
        prompt = (
            "You are a Python programming assistant. Read the task below and write a short Python program that solves it. "
            "The program should print ONLY the final answer, with no extra text, no labels, no explanation. "
            "If the answer is a number, print just the number. If it's a fraction, print it as numerator/denominator "
            "in reduced form. If it's hex, print it with the 0x prefix. Do not print anything else.\n\n"
            "Task:\n" + task + "\n\n"
            "Write the Python program in a ```python code block. The program must use only the standard library. "
            "Be careful with edge cases and make sure your logic is correct. "
            "For probability problems, use exact arithmetic (fractions) if possible. "
            "For optimization problems, think carefully about the algorithm."
        )
    
    reply = env.small(prompt, temperature=0.0, max_tokens=350)
    code = extract_code(reply)
    
    stdout = ""
    stderr = ""
    try:
        result = env.python(code)
        stdout = result.get("stdout", "").strip()
        stderr = result.get("stderr", "")
    except Exception as e:
        pass
    
    if stdout and not stderr:
        return extract_answer(stdout)
    elif stdout:
        return extract_answer(stdout)
    
    if not stdout or stderr:
        error_info = stderr[:200] if stderr else "no output"
        prompt2 = (
            "You are a Python programming assistant. A previous attempt at this task failed. "
            "Error: " + error_info + "\n\n"
            "Task:\n" + task + "\n\n"
            "Write a corrected Python program that solves this task. "
            "The program should print ONLY the final answer, with no extra text. "
            "Write the Python program in a ```python code block. The program must use only the standard library."
        )
        reply2 = env.small(prompt2, temperature=0.0, max_tokens=350)
        code2 = extract_code(reply2)
        
        try:
            result2 = env.python(code2)
            stdout2 = result2.get("stdout", "").strip()
            stderr2 = result2.get("stderr", "")
            if stdout2:
                return extract_answer(stdout2)
        except Exception:
            pass
    
    reply3 = env.small(task + "\n\nReply with only the final answer, nothing else. If it's a number, just the number. If it's text, just the text.", temperature=0.0, max_tokens=150)
    return extract_answer(reply3)


def improve(source, report, env):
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
        "IMPORTANT STRATEGY: The small model is bad at mental math but good at writing Python. So solve() should ask the small model to write a Python program that computes the answer, then run that program with env.python() and extract the answer from stdout.\n\n"
        "KEY LESSONS FROM RECENT FAILURES:\n"
        "1. For ciphers, the model may guess the wrong shift. Be explicit in the prompt about what shift to use (Caesar = 3, ROT13 = 13).\n"
        "2. For logic puzzles, the model may miss subtle details. Encourage careful reading.\n"
        "3. For probability, encourage exact arithmetic with fractions.\n"
        "4. For optimization problems, encourage testing edge cases.\n"
        "5. If the first program fails, retry with the error message included.\n\n"
        "YOUR CURRENT FILE:\n" + source + "\n\n"
        "YOUR SCORE: " + str(report["score"]) + "\n\n"
        "SOME TASKS YOU GOT WRONG:\n" + cases + "\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    
    reply = env.big(prompt, temperature=0.7)
    return extract_code(reply)
