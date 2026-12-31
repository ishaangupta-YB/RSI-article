
"""Version 3. Stronger code-forcing, hybrid strategy for logic tasks, better extraction."""

FENCE = "`" * 3


def extract_code(reply):
    """Extract Python code from a reply, trying multiple strategies."""
    # Try ```python blocks
    if "```python" in reply:
        parts = reply.split("```python")
        for p in parts[1:]:
            block = p.split("```")[0].strip()
            try:
                compile(block, "code", "exec")
                return block
            except (SyntaxError, ValueError):
                continue
    # Try ``` blocks
    if "```" in reply:
        parts = reply.split("```")
        for i in range(1, len(parts), 2):
            block = parts[i].strip()
            try:
                compile(block, "code", "exec")
                return block
            except (SyntaxError, ValueError):
                continue
    # If no code blocks, check if the whole reply looks like code
    stripped = reply.strip()
    if any(kw in stripped for kw in ["print(", "def ", "import ", "for ", "while ", " = ", "#"]):
        try:
            compile(stripped, "code", "exec")
            return stripped
        except (SyntaxError, ValueError):
            pass
    return None


def looks_like_code(text):
    """Check if text looks like a Python program."""
    t = text.strip()
    if not t:
        return False
    indicators = ["print(", "def ", "import ", "for ", "while ", " = ", "if ", "return"]
    count = sum(1 for kw in indicators if kw in t)
    return count >= 2


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    
    # Strategy: have the small model write a Python program to solve the task,
    # then run it and return the output.
    
    prompt = (
        "Write a Python program that computes the answer to the task below.\n"
        "The program MUST:\n"
        "- print() ONLY the final answer, nothing else\n"
        "- hardcode all values from the task\n"
        "- use exact arithmetic (fractions for probabilities)\n"
        "- be a complete, runnable Python script\n"
        "- NOT print any explanation or text other than the answer\n\n"
        "Task: " + task + "\n\n"
        "Python program:"
    )
    
    reply = env.small(prompt, temperature=0.0, max_tokens=350)
    
    code = extract_code(reply)
    
    if code:
        try:
            result = env.python(code)
            stdout = result.get("stdout", "").strip()
            stderr = result.get("stderr", "").strip()
            if stdout and not stderr:
                return stdout
            if stdout:
                # There's stderr but also stdout; check if stdout looks like a valid answer
                return stdout
        except Exception:
            pass
    
    # Second attempt with a different prompt style
    prompt2 = (
        "Solve this by writing a short Python script. The script must print ONLY the answer.\n"
        "Do not print any other text. No comments about the solution. Just the code.\n\n"
        "Task: " + task + "\n\n"
        "Code:"
    )
    
    reply2 = env.small(prompt2, temperature=0.0, max_tokens=350)
    code2 = extract_code(reply2)
    
    if code2:
        try:
            result = env.python(code2)
            stdout = result.get("stdout", "").strip()
            if stdout:
                return stdout
        except Exception:
            pass
    
    # Third attempt: even more direct
    prompt3 = (
        "You are a Python programmer. Write ONLY Python code (no explanation) that prints the answer.\n"
        "The code should be 5-20 lines max. Use print() to output just the answer.\n\n"
        "Task: " + task + "\n\n"
        "Code:"
    )
    reply3 = env.small(prompt3, temperature=0.0, max_tokens=350)
    code3 = extract_code(reply3)
    
    if code3:
        try:
            result = env.python(code3)
            stdout = result.get("stdout", "").strip()
            if stdout:
                return stdout
        except Exception:
            pass
    
    # Fallback: ask directly but with strong instruction
    direct_prompt = (
        task + "\n\n"
        "Reply with ONLY the final answer. No explanation, no extra words. Just the answer."
    )
    direct_reply = env.small(direct_prompt, temperature=0.0, max_tokens=100)
    return direct_reply.strip()


def extract(source_reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = source_reply.split(FENCE + "python")[1:]
    if not parts:
        # Try without the 'python' tag
        parts = source_reply.split(FENCE)[1:]
    if not parts:
        raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]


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
        "The next version of you will be tested on kinds of tasks you have not seen, "
        "so improve the general method.\n"
        "You may also change improve(), which writes the version after that. "
        "Keep both functions and their arguments.\n\n"
        "Key insight: The small model is weak at arithmetic and reasoning but decent at "
        "writing Python code. So solve() should have the small model write a Python "
        "program to compute the answer, then run that program with env.python() and "
        "return the output.\n\n"
        "Additional tips:\n"
        "- Use the fractions module for exact probability answers.\n"
        "- For combinatorics, use itertools or math.comb.\n"
        "- For ciphers, write a loop to shift characters.\n"
        "- For word problems, carefully parse the entities and their properties.\n"
        "- For simple string operations (reverse, count, etc.), the code is trivial.\n"
        "- For relationship/logic puzzles, the code approach may fail; consider direct answer.\n"
        "- Always verify the code compiles before running it.\n"
        "- If the first attempt fails, retry with a different prompt.\n"
        "- The small model often just answers directly instead of writing code; fight this.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
