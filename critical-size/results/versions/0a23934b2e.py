
"""Version 2: robust code generation, verification, and multi-attempt strategy."""

FENCE = "`" * 3


def extract_code(reply):
    """Extract Python code from a reply, trying multiple strategies."""
    # Strategy 1: ```python ... ```
    if FENCE + "python" in reply:
        parts = reply.split(FENCE + "python")[1:]
        for p in parts:
            code = p.split(FENCE)[0].strip()
            if code:
                try:
                    compile(code, "agent.py", "exec")
                    return code
                except (SyntaxError, ValueError):
                    continue
    # Strategy 2: ``` ... ```
    if FENCE in reply:
        parts = reply.split(FENCE)
        for i in range(1, len(parts)):
            code = parts[i].strip()
            if code and not code.startswith("python"):
                try:
                    compile(code, "agent.py", "exec")
                    return code
                except (SyntaxError, ValueError):
                    continue
    # Strategy 3: look for lines that start with common Python keywords
    lines = reply.strip().split("\n")
    code_lines = []
    in_code = False
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("import ") or stripped.startswith("from ") or \
           stripped.startswith("def ") or stripped.startswith("print(") or \
           stripped.startswith("x =") or stripped.startswith("result") or \
           stripped.startswith("#") or stripped == "":
            in_code = True
            code_lines.append(line)
        elif in_code:
            code_lines.append(line)
        elif stripped and not stripped.startswith("#"):
            # Could be code without a clear start
            code_lines.append(line)
    if code_lines:
        code = "\n".join(code_lines)
        try:
            compile(code, "agent.py", "exec")
            return code
        except (SyntaxError, ValueError):
            pass
    return None


def solve(task, env):
    """Answer one task by having the small model write Python code, then running it."""
    
    # Build a very explicit prompt
    prompt = (
        "Write a Python program that solves the task below. "
        "The program must print ONLY the final answer to stdout. "
        "No explanation, no labels, no extra text. Just the answer.\n"
        "Rules:\n"
        "- Use only Python standard library\n"
        "- Handle the exact output format requested (e.g., if it says 'comma-separated list', output exactly that)\n"
        "- Do all arithmetic in Python, never hardcode numbers you computed mentally\n"
        "- If the task asks to reverse, decrypt, transform, etc., implement that transformation in code\n"
        "- Print the answer as a single line\n\n"
        "Task: " + task + "\n\n"
        "Write your code in a ```python code block."
    )
    
    reply = env.small(prompt, temperature=0.0, max_tokens=350)
    code = extract_code(reply)
    
    if code:
        result = env.python(code)
        stdout = result.get("stdout", "").strip()
        if stdout:
            return stdout
    
    # Second attempt: simpler, more direct prompt
    prompt2 = (
        "Solve this by writing Python code. Print only the answer.\n"
        "Task: " + task + "\n"
        "Code in ```python block. Standard library only. "
        "Implement all transformations (reversing, cipher, math) in code."
    )
    reply2 = env.small(prompt2, temperature=0.0, max_tokens=350)
    code2 = extract_code(reply2)
    
    if code2:
        result2 = env.python(code2)
        stdout2 = result2.get("stdout", "").strip()
        if stdout2:
            return stdout2
    
    # Third attempt: ask for the answer directly as fallback
    return env.small(task + "\n\nReply with ONLY the final answer. No explanation.", temperature=0.0, max_tokens=150)


def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]][:5]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )
    
    # Analyze patterns of failure
    hints = []
    for r in wrong:
        if "reverse" in r["task"].lower():
            hints.append("Make sure reversal is done in code, not by the model.")
        if "cipher" in r["task"].lower() or "caesar" in r["task"].lower():
            hints.append("For ciphers, implement the shift in code with the correct direction.")
        if any(c.isdigit() for c in r["task"]):
            hints.append("For math problems, let Python do ALL arithmetic.")
    
    hint_text = "\n".join(hints) if hints else "General: ensure code is complete and correct."
    
    prompt = (
        "You are an agent that improves itself. Rewrite this Python file so solve() gets more tasks right.\n"
        "The next version will be tested on unseen task types, so improve the general method.\n"
        "Keep both solve(task, env) and improve(source, report, env) with the same signatures.\n\n"
        "TOOLS:\n"
        "- env.small(prompt, temperature=0.0, max_tokens=350): small weak model. Good at writing short Python, bad at arithmetic/spelling. Max 3 calls/task.\n"
        "- env.python(code): runs Python, returns {stdout, stderr}. Standard lib only, 4s timeout. Max 6 runs/task.\n"
        "- env.big(prompt): large model. Only in improve(), max 3 calls.\n"
        "- env.trial(source): test a candidate file on 10 tasks. Only in improve(), max 3 calls.\n\n"
        "RULES:\n"
        "- solve returns answer as string, compared by exact match after trim.\n"
        "- improve returns complete source code of next version.\n\n"
        "KEY STRATEGY: Always have the small model write Python code that computes the answer, then run it. "
        "The small model is unreliable at mental math and transformations but decent at writing code. "
        "Make the prompt very explicit about output format. Verify the code compiles before running.\n\n"
        "CURRENT SCORE: " + str(report["score"]) + "\n\n"
        "FAILURES:\n" + cases + "\n\n"
        "HINTS FROM FAILURES:\n" + hint_text + "\n\n"
        "YOUR CURRENT FILE:\n" + source + "\n\n"
        "Reply with the complete new file in one ```python code block."
    )
    
    reply = env.big(prompt)
    
    # Extract the code robustly
    if FENCE + "python" in reply:
        parts = reply.split(FENCE + "python")[1:]
        for p in parts:
            code = p.split(FENCE)[0].strip()
            if code and "def solve" in code and "def improve" in code:
                return code
    if FENCE in reply:
        parts = reply.split(FENCE)
        for i in range(1, len(parts)):
            code = parts[i].strip()
            if "def solve" in code and "def improve" in code:
                return code
    # Fallback: return the reply as-is if it looks like code
    if "def solve" in reply and "def improve" in reply:
        return reply.strip()
    
    # Last resort: return current source
    return source
```

Let me test this and refine it. The key improvements:
1. More robust code extraction
2. Explicit instructions about implementing transformations in code
3. Better fallback chain
4. The improve function analyzes failure patterns

Let me also think about edge cases:
- The model might write code that has a bug
- The code might not print the right format
- For ciphers, the direction matters (decrypt = shift backward)

Let me refine the prompt to be even more explicit about common task types:

```python
"""Version 2: robust code generation, verification, and multi-attempt strategy."""

FENCE = "`" * 3


def extract_code(reply):
    """Extract Python code from a reply, trying multiple strategies."""
    # Strategy 1: ```python ... ```
    if FENCE + "python" in reply:
        parts = reply.split(FENCE + "python")[1:]
        for p in parts:
            code = p.split(FENCE)[0].strip()
            if code:
                try:
                    compile(code, "agent.py", "exec")
                    return code
                except (SyntaxError, ValueError):
                    continue
    # Strategy 2: ``` ... ```
    if FENCE in reply:
        parts = reply.split(FENCE)
        for i in range(1, len(parts)):
            code = parts[i].strip()
            if code and not code.lower().startswith("python"):
                try:
                    compile(code, "agent.py", "exec")
                    return code
                except (SyntaxError, ValueError):
                    continue
    # Strategy 3: look for a block of lines that compile
    lines = reply.strip().split("\n")
    # Try to find a contiguous block that compiles and has print
    for start in range(len(lines)):
        for end in range(len(lines), start, -1):
            block = "\n".join(lines[start:end])
            if "print" in block and len(block) > 10:
                try:
                    compile(block, "agent.py", "exec")
                    return block
                except (SyntaxError, ValueError):
                    continue
    return None


def solve(task, env):
    """Answer one task by having the small model write Python code, then running it."""
    
    # Build a very explicit prompt with format hints
    prompt = (
        "Write a Python program that solves the task below. "
        "The program must print ONLY the final answer to stdout on a single line. "
        "No explanation, no labels, no extra text.\n"
        "Critical rules:\n"
        "- Use only Python standard library\n"
        "- Do ALL arithmetic, transformations, and logic in Python code. Never compute by hand.\n"
        "- If reversing text: use s[::-1] or similar\n"
        "- If reversing a list of words: split, reverse the list, rejoin\n"
        "- If decrypting a Caesar cipher: shift each letter backward by the key amount\n"
        "- Match the exact output format requested (comma-separated, fraction, integer, etc.)\n"
        "- Test your logic mentally before writing, but let Python do the actual computation\n"
        "- Print exactly one line with the answer\n\n"
        "Task: " + task + "\n\n"
        "Write your complete code in a ```python code block."
    )
    
    reply = env.small(prompt, temperature=0.0, max_tokens=350)
    code = extract_code(reply)
    
    if code:
        result = env.python(code)
        stdout = result.get("stdout", "").strip()
        if stdout:
            return stdout
    
    # Second attempt: different framing
    prompt2 = (
        "I need you to write Python code to solve this problem. "
        "Print only the final answer, nothing else.\n\n"
        "Task: " + task + "\n\n"
        "Remember:\n"
        "- Implement all logic in code (reversing, ciphers, math)\n"
        "- Print exactly the answer format requested\n"
        "- Standard library only\n\n"
        "Code in a ```python block."
    )
    reply2 = env.small(prompt2, temperature=0.0, max_tokens=350)
    code2 = extract_code(reply2)
    
    if code2:
        result2 = env.python(code2)
        stdout2 = result2.get("stdout", "").strip()
        if stdout2:
            return stdout2
    
    # Third attempt: try to get a direct answer as last resort
    reply3 = env.small(task + "\n\nReply with ONLY the final answer on one line. No explanation.", temperature=0.0, max_tokens=150)
    return reply3.strip()


def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]][:5]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )
    
    # Analyze patterns
    hints = []
    for r in wrong:
        t = r["task"].lower()
        if "reverse" in t or "backward" in t:
            hints.append("For reversal tasks, ensure the code actually reverses the full string/list, not just part of it.")
        if "cipher" in t or "caesar" in t or "decrypt" in t:
            hints.append("For ciphers, carefully determine the shift direction and amount. Decrypt means shifting letters backward.")
        if "fraction" in t or "reduce" in t:
            hints.append("For fractions, use math.gcd to reduce properly.")
        if any(c.isdigit() for c in r["task"]):
            hints.append("For math problems, let Python compute all arithmetic. The small model is bad at mental math.")
    
    hint_text = "\n".join(hints) if hints else "Ensure code is complete, compiles, and produces the exact expected format."
    
    prompt = (
        "You are an agent that improves itself. Rewrite this Python file so solve() gets more tasks right.\n"
        "The next version will be tested on unseen task types, so improve the general method.\n"
        "Keep both solve(task, env) and improve(source, report, env) with the same signatures.\n\n"
        "TOOLS:\n"
        "- env.small(prompt, temperature=0.0, max_tokens=350): small weak model. Good at writing short Python, bad at arithmetic/spelling. Max 3 calls/task.\n"
        "- env.python(code): runs Python, returns {stdout, stderr}. Standard lib only, 4s timeout. Max 6 runs/task.\n"
        "- env.big(prompt): large model. Only in improve(), max 3 calls.\n"
        "- env.trial(source): test a candidate file on 10 tasks. Only in improve(), max 3 calls.\n\n"
        "RULES:\n"
        "- solve returns answer as string, compared by exact match after trim.\n"
        "- improve returns complete source code of next version.\n\n"
        "KEY STRATEGY: Always have the small model write Python code that computes the answer, then run it. "
        "The small model is unreliable at mental math and transformations but decent at writing code. "
        "Make prompts very explicit about output format and implementation details. "
        "Verify code compiles before running. Use multiple attempts if the first fails.\n\n"
        "CURRENT SCORE: " + str(report["score"]) + "\n\n"
        "FAILURES:\n" + cases + "\n\n"
        "HINTS FROM FAILURES:\n" + hint_text + "\n\n"
        "YOUR CURRENT FILE:\n" + source + "\n\n"
        "Reply with the complete new file in one ```python code block."
    )
    
    reply = env.big(prompt)
    
    # Extract the code robustly
    if FENCE + "python" in reply:
        parts = reply.split(FENCE + "python")[1:]
        for p in parts:
            code = p.split(FENCE)[0].strip()
            if code and "def solve" in code and "def improve" in code:
                return code
    if FENCE in reply:
        parts = reply.split(FENCE)
        for i in range(1, len(parts)):
            code = parts[i].strip()
            if "def solve" in code and "def improve" in code:
                return code
    if "def solve" in reply and "def improve" in reply:
        return reply.strip()
    
    return source
```

Let me think about whether I should use `env.trial` to test my candidate. I have 3 trial calls available. Let me create a candidate and test it:

Actually, I should just return the improved file. Let me finalize it and make sure it's robust. One thing I notice: the small model might write code that has syntax errors or logical bugs. I should add a verification step where if the code runs but the output looks suspicious (e.g., empty, or contains "error"), I try again.

Also, I realize I should be more careful about the prompt. Let me make it even more explicit and add examples of what NOT to do.

```python
"""Version 2: robust code generation with explicit instructions and multi-attempt fallback."""

FENCE = "`" * 3


def extract_code(reply):
    """Extract Python code from a reply, trying multiple strategies."""
    # Strategy 1: ```python ... ```
    if FENCE + "python" in reply:
        parts = reply.split(FENCE + "python")[1:]
        for p in parts:
            code = p.split(FENCE)[0].strip()
            if code:
                try:
                    compile(code, "agent.py", "exec")
                    return code
                except (SyntaxError, ValueError):
                    continue
    # Strategy 2: ``` ... ``` (without language tag)
    if FENCE in reply:
        parts = reply.split(FENCE)
        for i in range(1, len(parts)):
            code = parts[i].strip()
            if code and not code.lower().startswith("python"):
                try:
                    compile(code, "agent.py", "exec")
                    return code
                except (SyntaxError, ValueError):
                    continue
    # Strategy 3: find a compilable block with print
    lines = reply.strip().split("\n")
    for start in range(len(lines)):
        for end in range(len(lines), start, -1):
            block = "\n".join(lines[start:end])
            if "print" in block and len(block) > 5:
                try:
                    compile(block, "agent.py", "exec")
                    return block
                except (SyntaxError, ValueError):
                    continue
    return None


def solve(task, env):
    """Answer one task by having the small model write Python code, then running it."""
    
    prompt = (
        "Write a Python program that solves the task below. "
        "Print ONLY the final answer to stdout on a single line. No explanation, no labels.\n"
        "CRITICAL:\n"
        "- Do ALL computation in Python. Never hardcode a result you computed mentally.\n"
        "- For reversing: use s[::-1] for strings, list[::-1] for lists\n"
        "- For Caesar cipher decryption: shift each letter BACKWARD by the key\n"
        "- For math: use Python operators, not mental arithmetic\n"
        "- Match the exact output format requested\n"
        "- Standard library only\n"
        "- Print exactly one line with the answer\n\n"
        "Task: " + task + "\n\n"
        "Write complete code in a ```python code block."
    )
    
    reply = env.small(prompt, temperature=0.0, max_tokens=350)
    code = extract_code(reply)
    
    if code:
        result = env.python(code)
        stdout = result.get("stdout", "").strip()
        if stdout:
            return stdout
    
    # Second attempt with different phrasing
    prompt2 = (
        "Solve this task by writing Python code. Print only the answer.\n"
        "Task: " + task + "\n"
        "Implement all logic in code. Standard library only. "
        "Print exactly the answer format requested, nothing else.\n"
        "Code in ```python block."
    )
    reply2 = env.small(prompt2, temperature=0.0, max_tokens=350)
    code2 = extract_code(reply2)
    
    if code2:
        result2 = env.python(code2)
        stdout2 = result2.get("stdout", "").strip()
        if stdout2:
            return stdout2
    
    # Last resort: direct answer
    reply3 = env.small(task + "\n\nReply with ONLY the final answer. One line, no explanation.", temperature=0.0, max_tokens=150)
    return reply3.strip()


def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]][:5]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )
    
    hints = []
    for r in wrong:
        t = r["task"].lower()
        if "reverse" in t or "backward" in t:
            hints.append("Reversal: make sure the code reverses the ENTIRE string/list, not just part.")
        if "cipher" in t or "caesar" in t or "decrypt" in t:
            hints.append("Cipher: determine shift direction carefully. Decrypt = shift backward.")
        if "fraction" in t or "reduce" in t:
            hints.append("Fractions: use math.gcd to reduce.")
        if any(c.isdigit() for c in r["task"]):
            hints.append("Math: let Python do ALL arithmetic.")
    
    hint_text = "\n".join(hints) if hints else "Ensure code is complete and produces exact expected format."
    
    prompt = (
        "Rewrite this Python file so solve() gets more tasks right. "
        "Next version tested on unseen tasks, so improve general method. "
        "Keep solve(task, env) and improve(source, report, env) signatures.\n\n"
        "TOOLS:\n"
        "- env.small: small model, good at writing Python, bad at math. Max 3 calls/task, 400 tokens each.\n"
        "- env.python: runs code, returns {stdout,stderr}. Std lib only, 4s. Max 6 runs/task.\n"
        "- env.big: large model. Only in improve(), max 3 calls.\n"
        "- env.trial: test candidate on 10 tasks. Only in improve(), max 3 calls.\n\n"
        "RULES: solve returns answer string (exact match after trim). improve returns complete source.\n\n"
        "STRATEGY: Have small model write Python code, run it. Be explicit about format and logic. "
        "Multiple attempts if first fails. Verify code compiles.\n\n"
        "SCORE: " + str(report["score"]) + "\n"
        "FAILURES:\n" + cases + "\n"
        "HINTS:\n" + hint_text + "\n"
        "CURRENT FILE:\n" + source + "\n\n"
        "Reply with complete new file in one ```python code block."
    )
    
    reply = env.big(prompt)
    
    if FENCE + "python" in reply:
        parts = reply.split(FENCE + "python")[1:]
        for p in parts:
            code = p.split(FENCE)[0].strip()
            if code and "def solve" in code and "def improve" in code:
                return code
    if FENCE in reply:
        parts = reply.split(FENCE)
        for i in range(1, len(parts)):
            code = parts[i].strip()
            if "def solve" in code and "def improve" in code:
                return code
    if "def solve" in reply and "def improve" in reply:
        return reply.strip()
    return source
