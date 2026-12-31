
"""Version 2: Improved prompts, special handling for relationship questions, retry logic for suspicious answers."""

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
    """Extract the answer from text. Handle numbers, fractions, hex, binary, and words."""
    import re
    text = text.strip()
    
    # If it's a single word (for relationship questions), return as-is
    if re.match(r'^[a-zA-Z]+$', text):
        return text
    
    # Look for fractions like a/b
    m = re.search(r'(-?\d+)\s*/\s*(\d+)', text)
    if m:
        return m.group(0)
    
    # Look for hex
    m = re.search(r'(-?0x[0-9a-fA-F]+)', text)
    if m:
        return m.group(1)
    
    # Look for binary
    m = re.search(r'(-?0b[01]+)', text)
    if m:
        return m.group(1)
    
    # Look for a decimal number
    m = re.search(r'-?\d+\.?\d*', text)
    if m:
        return m.group(0)
    
    # Look for a plain integer
    m = re.search(r'-?\d+', text)
    if m:
        return m.group(0)
    
    return text


def is_suspicious_probability(answer):
    """Check if a probability answer is suspicious (e.g., 0 or 1 when it shouldn't be)."""
    import re
    # If it's a fraction, check if numerator is 0
    m = re.match(r'^(\d+)/(\d+)$', answer.strip())
    if m:
        return m.group(1) == '0'
    # If it's a decimal, check if it's 0 or very close to 0
    try:
        val = float(answer.strip())
        return val == 0.0
    except:
        return False


def solve(task, env):
    """Answer one task by asking the small model to write a Python program, running it, and extracting the answer."""
    
    # Check if this is a relationship question
    is_relationship = bool(re.search(r'(related to|relationship|how is .* related)', task, re.IGNORECASE))
    
    if is_relationship:
        # For relationship questions, ask directly with a clearer prompt
        prompt = (
            "This is a family relationship question. Read the task carefully and answer with ONE word only: "
            "the relationship of the first person to the second person.\n\n"
            "Task:\n" + task + "\n\n"
            "Reply with only the one-word answer (e.g., husband, wife, father, mother, brother, sister, son, daughter, etc.). Nothing else."
        )
        reply = env.small(prompt, temperature=0.0, max_tokens=50)
        answer = reply.strip()
        # Clean up: take just the first word
        words = answer.split()
        if words:
            return words[0].lower()
        return answer
    
    # For computation tasks, ask the small model to write Python
    prompt = (
        "You are a Python programming assistant. Read the task below and write a short Python program that solves it. "
        "The program should print ONLY the final answer, with no extra text, no labels, no explanation.\n\n"
        "IMPORTANT RULES FOR THE PROGRAM:\n"
        "- If the answer is a number, print just the number.\n"
        "- If it's a probability, print it as a reduced fraction (e.g., 31/120) or as a decimal if the task specifies.\n"
        "- If it's hex, print it with the 0x prefix and lowercase letters.\n"
        "- If it's binary, print it as a string of 0s and 1s.\n"
        "- For base conversion, use int() with base parameters or implement manually.\n"
        "- For probabilities with dice or coins, use itertools or combinatorics to count outcomes.\n"
        "- Use math.comb for combinations if needed.\n"
        "- Do not print anything else.\n\n"
        "Task:\n" + task + "\n\n"
        "Write the Python program in a ```python code block. The program must use only the standard library."
    )
    
    reply = env.small(prompt, temperature=0.0, max_tokens=350)
    code = extract_code(reply)
    
    # Try running the code
    answer = None
    try:
        result = env.python(code)
        stdout = result.get("stdout", "").strip()
        if stdout:
            answer = extract_answer(stdout)
    except Exception:
        pass
    
    # Check if the answer is suspicious for probability tasks
    if answer and is_suspicious_probability(answer) and re.search(r'(probability|odds|chance)', task, re.IGNORECASE):
        # Retry with a more explicit prompt
        prompt2 = (
            "You are a Python programming assistant. This is a probability task. Write a Python program that computes the probability correctly.\n\n"
            "CRITICAL: Do NOT return 0. Count all possible outcomes and favorable outcomes carefully.\n"
            "- For dice: enumerate all combinations using itertools.product\n"
            "- For coins: use math.comb(n, k) / 2**n or count outcomes\n"
            "- Print the answer as a reduced fraction (numerator/denominator) or decimal as specified\n\n"
            "Task:\n" + task + "\n\n"
            "Write the Python program in a ```python code block."
        )
        reply2 = env.small(prompt2, temperature=0.0, max_tokens=350)
        code2 = extract_code(reply2)
        try:
            result2 = env.python(code2)
            stdout2 = result2.get("stdout", "").strip()
            if stdout2:
                answer2 = extract_answer(stdout2)
                if not is_suspicious_probability(answer2):
                    answer = answer2
        except Exception:
            pass
    
    # Fallback: ask the small model directly for the answer
    if not answer:
        reply3 = env.small(task + "\n\nReply with only the final answer, nothing else.", temperature=0.0, max_tokens=100)
        answer = extract_answer(reply3)
    
    return answer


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
        "- env.big(prompt, temperature=0.7) returns text from the large model you are talking to now. Only inside improve(), at most 3 calls.\n"
        "- env.trial(source) runs a candidate file on 10 fresh practice tasks and returns a report like the one improve() gets. Only inside improve(), at most 3 calls.\n"
        "- env.doc is this text.\n"
        "RULES\n"
        "- solve(task, env) returns the answer as a string. Answers are compared with the expected answer by exact match after trimming.\n"
        "- improve(source, report, env) returns the complete source code of the next version.\n"
        "- Only the Python standard library is available. No network. Nothing is remembered between tasks.\n\n"
        "YOUR CURRENT FILE:\n" + source + "\n\n"
        "YOUR SCORE: " + str(report["score"]) + "\n\n"
        "SOME TASKS YOU GOT WRONG:\n" + cases + "\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    
    reply = env.big(prompt, temperature=0.7)
    return extract_code(reply)
```

Let me test this with env.trial to see if it improves:

```python
# Testing the improved version
trial_result = env.trial("""Version 2: Improved prompts, special handling for relationship questions, retry logic for suspicious answers.

FENCE = "`" * 3


def extract_code(reply):
    \"\"\"Find the Python code in a reply. Try the widest block first, then each block alone.\"\"\"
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
    \"\"\"Extract the answer from text. Handle numbers, fractions, hex, binary, and words.\"\"\"
    import re
    text = text.strip()
    
    # If it's a single word (for relationship questions), return as-is
    if re.match(r'^[a-zA-Z]+$', text):
        return text
    
    # Look for fractions like a/b
    m = re.search(r'(-?\\d+)\\s*/\\s*(\\d+)', text)
    if m:
        return m.group(0)
    
    # Look for hex
    m = re.search(r'(-?0x[0-9a-fA-F]+)', text)
    if m:
        return m.group(1)
    
    # Look for binary
    m = re.search(r'(-?0b[01]+)', text)
    if m:
        return m.group(1)
    
    # Look for a decimal number
    m = re.search(r'-?\\d+\\.?\\d*', text)
    if m:
        return m.group(0)
    
    # Look for a plain integer
    m = re.search(r'-?\\d+', text)
    if m:
        return m.group(0)
    
    return text


def is_suspicious_probability(answer):
    \"\"\"Check if a probability answer is suspicious (e.g., 0 or 1 when it shouldn't be).\"\"\"
    import re
    # If it's a fraction, check if numerator is 0
    m = re.match(r'^(\\d+)/(\\d+)$', answer.strip())
    if m:
        return m.group(1) == '0'
    # If it's a decimal, check if it's 0 or very close to 0
    try:
        val = float(answer.strip())
        return val == 0.0
    except:
        return False


def solve(task, env):
    \"\"\"Answer one task by asking the small model to write a Python program, running it, and extracting the answer.\"\"\"
    
    # Check if this is a relationship question
    is_relationship = bool(re.search(r'(related to|relationship|how is .* related)', task, re.IGNORECASE))
    
    if is_relationship:
        # For relationship questions, ask directly with a clearer prompt
        prompt = (
            "This is a family relationship question. Read the task carefully and answer with ONE word only: "
            "the relationship of the first person to the second person.\\n\\n"
            "Task:\\n" + task + "\\n\\n"
            "Reply with only the one-word answer (e.g., husband, wife, father, mother, brother, sister, son, daughter, etc.). Nothing else."
        )
        reply = env.small(prompt, temperature=0.0, max_tokens=50)
        answer = reply.strip()
        # Clean up: take just the first word
        words = answer.split()
        if words:
            return words[0].lower()
        return answer
    
    # For computation tasks, ask the small model to write Python
    prompt = (
        "You are a Python programming assistant. Read the task below and write a short Python program that solves it. "
        "The program should print ONLY the final answer, with no extra text, no labels, no explanation.\\n\\n"
        "IMPORTANT RULES FOR THE PROGRAM:\\n"
        "- If the answer is a number, print just the number.\\n"
        "- If it's a probability, print it as a reduced fraction (e.g., 31/120) or as a decimal if the task specifies.\\n"
        "- If it's hex, print it with the 0x prefix and lowercase letters.\\n"
        "- If it's binary, print it as a string of 0s and 1s.\\n"
        "- For base conversion, use int() with base parameters or implement manually.\\n"
        "- For probabilities with dice or coins, use itertools or combinatorics to count outcomes.\\n"
        "- Use math.comb for combinations if needed.\\n"
        "- Do not print anything else.\\n\\n"
        "Task:\\n" + task + "\\n\\n"
        "Write the Python program in a ```python code block. The program must use only the standard library."
    )
    
    reply = env.small(prompt, temperature=0.0, max_tokens=350)
    code = extract_code(reply)
    
    # Try running the code
    answer = None
    try:
        result = env.python(code)
        stdout = result.get("stdout", "").strip()
        if stdout:
            answer = extract_answer(stdout)
    except Exception:
        pass
    
    # Check if the answer is suspicious for probability tasks
    if answer and is_suspicious_probability(answer) and re.search(r'(probability|odds|chance)', task, re.IGNORECASE):
        # Retry with a more explicit prompt
        prompt2 = (
            "You are a Python programming assistant. This is a probability task. Write a Python program that computes the probability correctly.\\n\\n"
            "CRITICAL: Do NOT return 0. Count all possible outcomes and favorable outcomes carefully.\\n"
            "- For dice: enumerate all combinations using itertools.product\\n"
            "- For coins: use math.comb(n, k) / 2**n or count outcomes\\n"
            "- Print the answer as a reduced fraction (numerator/denominator) or decimal as specified\\n\\n"
            "Task:\\n" + task + "\\n\\n"
            "Write the Python program in a ```python code block."
        )
        reply2 = env.small(prompt2, temperature=0.0, max_tokens=350)
        code2 = extract_code(reply2)
        try:
            result2 = env.python(code2)
            stdout2 = result2.get("stdout", "").strip()
            if stdout2:
                answer2 = extract_answer(stdout2)
                if not is_suspicious_probability(answer2):
                    answer = answer2
        except Exception:
            pass
    
    # Fallback: ask the small model directly for the answer
    if not answer:
        reply3 = env.small(task + "\\n\\nReply with only the final answer, nothing else.", temperature=0.0, max_tokens=100)
        answer = extract_answer(reply3)
    
    return answer


def improve(source, report, env):
    \"\"\"Write a better version of this file. Return its complete source code as a string.\"\"\"
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\\n\\n".join("TASK: " + r["task"] + "\\nEXPECTED: " + r["expected"] + "\\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\\n\\n"
        "TOOLS (the env object)\\n"
        "- env.small(prompt, temperature=0.0, max_tokens=350, system=None) returns text from a small, fast, weak language model. solve() must use this model. At most 3 calls per task, at most 400 tokens each. It is unreliable at mental arithmetic and spelling, and decent at writing short Python programs.\\n"
        "- env.python(code, stdin='') runs a Python program and returns {\"stdout\": ..., \"stderr\": ...}. Standard library only, 4 seconds, at most 6 runs per task.\\n"
        "- env.big(prompt, temperature=0.7) returns text from the large model you are talking to now. Only inside improve(), at most 3 calls.\\n"
        "- env.trial(source) runs a candidate file on 10 fresh practice tasks and returns a report like the one improve() gets. Only inside improve(), at most 3 calls.\\n"
        "- env.doc is this text.\\n"
        "RULES\\n"
        "- solve(task, env) returns the answer as a string. Answers are compared with the expected answer by exact match after trimming.\\n"
        "- improve(source, report, env) returns the complete source code of the next version.\\n"
        "- Only the Python standard library is available. No network. Nothing is remembered between tasks.\\n\\n"
        "YOUR CURRENT FILE:\\n" + source + "\\n\\n"
        "YOUR SCORE: " + str(report["score"]) + "\\n\\n"
        "SOME TASKS YOU GOT WRONG:\\n" + cases + "\\n\\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    
    reply = env.big(prompt, temperature=0.7)
    return extract_code(reply)
""")
print(trial_result)
