
"""Version 2: Robust Python-code generation with pattern detection and validation."""

FENCE = "`" * 3


def extract_code(reply):
    """Extract Python code from a reply. Return the best candidate that compiles."""
    # Try fenced blocks first
    candidates = []
    if FENCE in reply:
        parts = reply.split(FENCE)
        for i, part in enumerate(parts):
            stripped = part.strip()
            if stripped.lower().startswith("python"):
                candidates.append(stripped[6:].strip())
            elif stripped and any(kw in stripped for kw in ["import ", "def ", "print("]):
                candidates.append(stripped)
        # Also try the standard ```python ... ``` pattern
        import re
        for m in re.finditer(r'```(?:python)?\s*\n(.*?)```', reply, re.DOTALL):
            candidates.append(m.group(1).strip())
    
    # If no fenced blocks, try to find code-like lines
    if not candidates:
        lines = reply.strip().split("\n")
        code_lines = []
        in_code = False
        for line in lines:
            s = line.strip()
            if not s or s.startswith("#"):
                continue
            if any(kw in s for kw in ["import ", "def ", "print(", "for ", "while ", "if ", "return "]):
                in_code = True
            if in_code or s[0].isdigit() or "=" in s:
                code_lines.append(line)
        if code_lines:
            candidates.append("\n".join(code_lines))
    
    if not candidates:
        return None
    
    # Return the first candidate that compiles and has print
    for c in candidates:
        try:
            compile(c, "agent", "exec")
            if "print" in c:
                return c
        except (SyntaxError, ValueError, IndentationError):
            continue
    # Fallback: first compilable
    for c in candidates:
        try:
            compile(c, "agent", "exec")
            return c
        except (SyntaxError, ValueError, IndentationError):
            continue
    return None


def try_direct_python(task, env):
    """Try to solve the task with a direct Python approach by asking small model for code."""
    prompt = (
        "Write a short Python program that solves the following task and prints ONLY the final answer to stdout. "
        "Use only the standard library. Do not print anything else.\n\n"
        "Task: " + task + "\n\n"
        "Python program:"
    )
    try:
        reply = env.small(prompt, temperature=0.0, max_tokens=350)
        code = extract_code(reply)
        if code:
            result = env.python(code)
            stdout = result.get("stdout", "").strip()
            if stdout and result.get("stderr", "") == "":
                return stdout
            if stdout:
                return stdout
    except Exception:
        pass
    return None


def try_direct_answer(task, env):
    """Ask the small model for a direct answer."""
    prompt = (
        "Answer the following task. Reply with ONLY the final answer, nothing else. "
        "No explanations, no extra text.\n\n"
        "Task: " + task + "\n\n"
        "Answer:"
    )
    try:
        reply = env.small(prompt, temperature=0.0, max_tokens=100)
        # Clean up the reply
        answer = reply.strip()
        # Remove common prefixes
        for prefix in ["Answer:", "Answer is", "The answer is", "Answer:"]:
            if answer.lower().startswith(prefix.lower()):
                answer = answer[len(prefix):].strip()
        return answer
    except Exception:
        return ""


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Strategy:
    # 1. Ask small model to write Python code, run it
    # 2. If that fails, ask for a direct answer
    # 3. If that fails, try a second code attempt with different prompt
    
    # Attempt 1: Python code generation
    result = try_direct_python(task, env)
    if result is not None:
        return result
    
    # Attempt 2: Direct answer
    result = try_direct_answer(task, env)
    if result:
        return result
    
    # Attempt 3: Try code again with a slightly different prompt
    prompt = (
        "Solve this by writing Python code. The code must print exactly one line: the answer.\n"
        "Task: " + task + "\n"
        "Code:"
    )
    try:
        reply = env.small(prompt, temperature=0.0, max_tokens=350)
        code = extract_code(reply)
        if code:
            result = env.python(code)
            stdout = result.get("stdout", "").strip()
            if stdout:
                return stdout
    except Exception:
        pass
    
    # Last resort: direct answer
    return try_direct_answer(task, env)


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + repr(r["got"])
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(). Keep both solve() and improve() with their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nKey observations: The small model is bad at arithmetic, spelling, and multi-step logic. "
          "It is decent at writing short Python programs. Always prefer having it write Python code that computes the answer, "
          "then run that code. For tasks involving string manipulation, arithmetic, bit operations, or logic puzzles, "
          "the Python code approach is much more reliable.\n\n"
          "Reply with the complete new file in one " + FENCE + "python code block."
    )
    reply = env.big(prompt)
    # Extract code
    code = extract_code(reply)
    if code and "def solve" in code and "def improve" in code:
        return code
    # Fallback: return current source
    return source
```

Wait, I need to double-check: the `extract_code` function in `improve` is used to extract the new agent file, but the new agent file has `def solve` and `def improve`. Let me make sure the extraction works for that case too. The current `extract_code` looks for `print` in the code, which won't be in the agent file. Let me fix that.

Actually, looking more carefully, in `improve()` I'm using `extract_code` which requires `print` in the code. But the agent file won't have a top-level `print`. Let me create a separate extraction for the agent file, or make `extract_code` more flexible.

Let me revise: I'll have `extract_code` not require `print`, and just return the first compilable block. Then in `solve`, I'll check for `print` separately.

Actually, let me simplify. For `improve`, I'll just use a simple regex to extract the code block. For `solve`, I'll use the more robust extraction.

```python
"""Version 2: Robust Python-code generation with validation."""

FENCE = "`" * 3


def extract_code_blocks(reply):
    """Extract all code blocks from a reply."""
    import re
    candidates = []
    # Standard fenced blocks
    for m in re.finditer(r'```(?:python)?\s*\n(.*?)```', reply, re.DOTALL):
        candidates.append(m.group(1).strip())
    # Also try without newline after tag
    for m in re.finditer(r'```(?:python)?\s*(.*?)```', reply, re.DOTALL):
        c = m.group(1).strip()
        if c and c not in candidates:
            candidates.append(c)
    return candidates


def extract_agent_code(reply):
    """Extract the agent file (with solve and improve) from a reply."""
    candidates = extract_code_blocks(reply)
    for c in candidates:
        try:
            compile(c, "agent", "exec")
            if "def solve" in c and "def improve" in c:
                return c
        except (SyntaxError, ValueError, IndentationError):
            continue
    # Fallback: any compilable block with solve
    for c in candidates:
        try:
            compile(c, "agent", "exec")
            if "def solve" in c:
                return c
        except (SyntaxError, ValueError, IndentationError):
            continue
    return None


def extract_solution_code(reply):
    """Extract Python code that solves a task (should have print)."""
    candidates = extract_code_blocks(reply)
    # If no fenced blocks, try to find code-like lines
    if not candidates:
        lines = reply.strip().split("\n")
        code_lines = []
        for line in lines:
            s = line.strip()
            if not s or s.startswith("#") or s.startswith("Task") or s.startswith("Answer"):
                continue
            if any(kw in s for kw in ["import ", "def ", "print(", "for ", "while ", "if ", "return "]) or (s and s[0].isdigit()):
                code_lines.append(line)
        if code_lines:
            candidates.append("\n".join(code_lines))
    
    for c in candidates:
        try:
            compile(c, "agent", "exec")
            if "print" in c:
                return c
        except (SyntaxError, ValueError, IndentationError):
            continue
    for c in candidates:
        try:
            compile(c, "agent", "exec")
            return c
        except (SyntaxError, ValueError, IndentationError):
            continue
    return None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Strategy:
    # 1. Ask small model to write Python code, run it
    # 2. If that fails, ask for a direct answer
    # 3. If that fails, try code again with different prompt
    
    prompt1 = (
        "Write a short Python program that solves the following task and prints ONLY the final answer to stdout. "
        "Use only the standard library. Do not print anything else.\n\n"
        "Task: " + task + "\n\n"
        "Python program:"
    )
    try:
        reply = env.small(prompt1, temperature=0.0, max_tokens=350)
        code = extract_solution_code(reply)
        if code:
            result = env.python(code)
            stdout = result.get("stdout", "").strip()
            if stdout:
                return stdout
    except Exception:
        pass
    
    # Attempt 2: Direct answer
    prompt2 = (
        "Answer the following task. Reply with ONLY the final answer, nothing else. "
        "No explanations, no extra text, no code.\n\n"
        "Task: " + task + "\n\n"
        "Answer:"
    )
    try:
        reply = env.small(prompt2, temperature=0.0, max_tokens=100)
        answer = reply.strip()
        # Clean up common prefixes
        for prefix in ["Answer:", "Answer is", "The answer is", "Answer: "]:
            if answer.lower().startswith(prefix.lower()):
                answer = answer[len(prefix):].strip()
        if answer:
            return answer
    except Exception:
        pass
    
    # Attempt 3: Try code again with different prompt
    prompt3 = (
        "Solve this by writing Python code. The code must print exactly one line: the answer. "
        "Do not print anything else.\n"
        "Task: " + task + "\n"
        "Code:"
    )
    try:
        reply = env.small(prompt3, temperature=0.0, max_tokens=350)
        code = extract_solution_code(reply)
        if code:
            result = env.python(code)
            stdout = result.get("stdout", "").strip()
            if stdout:
                return stdout
    except Exception:
        pass
    
    # Last resort
    try:
        reply = env.small(task + "\n\nReply with only the final answer.", temperature=0.0, max_tokens=100)
        return reply.strip()
    except Exception:
        return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + repr(r["got"])
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(). Keep both solve() and improve() with their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nKey observations: The small model is bad at arithmetic, spelling, and multi-step logic. "
          "It is decent at writing short Python programs. Always prefer having it write Python code that computes the answer, "
          "then run that code. For tasks involving string manipulation, arithmetic, bit operations, or logic puzzles, "
          "the Python code approach is much more reliable. Make sure the code extraction is robust.\n\n"
          "Reply with the complete new file in one " + FENCE + "python code block."
    )
    reply = env.big(prompt)
    code = extract_agent_code(reply)
    if code:
        return code
    return source
