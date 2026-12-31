
"""Version 2: More robust solve() with better code generation and extraction."""

FENCE = "`" * 3


def extract_code_from_reply(reply):
    """Extract Python code from a model reply, handling various formats."""
    # Try fenced code blocks first
    if FENCE + "python" in reply:
        parts = reply.split(FENCE + "python")
        for part in parts[1:]:
            code = part.split(FENCE, 1)[0].strip()
            if code and compile_check(code):
                return code
        # Even if compile fails, return the first block
        first = parts[1].split(FENCE, 1)[0].strip()
        if first:
            return first
    elif FENCE in reply:
        parts = reply.split(FENCE)
        for i in range(1, len(parts), 2):
            code = parts[i].strip()
            # Remove language tag
            lines = code.split('\n')
            if lines and lines[0].strip().lower() in ('python', 'py'):
                code = '\n'.join(lines[1:]).strip()
            if code and compile_check(code):
                return code
        # Return first non-empty block
        for i in range(1, len(parts), 2):
            code = parts[i].strip()
            if code:
                lines = code.split('\n')
                if lines and lines[0].strip().lower() in ('python', 'py'):
                    code = '\n'.join(lines[1:]).strip()
                if code:
                    return code
    # No fences - check if it looks like code
    if any(kw in reply for kw in ['print(', 'def ', 'import ', '= ', 'for ', 'while ']):
        # Remove any surrounding text that isn't code
        lines = reply.strip().split('\n')
        code_lines = []
        in_code = False
        for line in lines:
            stripped = line.strip()
            if stripped and not stripped.startswith('#') and not stripped.startswith('"') and not stripped.startswith("'"):
                code_lines.append(line)
            elif stripped.startswith('#') and code_lines:
                code_lines.append(line)
        if code_lines:
            code = '\n'.join(code_lines)
            if compile_check(code):
                return code
    return None


def compile_check(code):
    """Check if code can be compiled."""
    try:
        compile(code, "<string>", "exec")
        return True
    except (SyntaxError, ValueError):
        return False


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    
    # Strategy: Generate a Python program that solves the task, run it.
    # Key: Be very explicit that the model should WRITE CODE, not answer directly.
    
    # Prompt for code generation - emphasize writing executable code
    prompt = (
        "Write a Python program that computes the answer to this task. "
        "The program MUST print ONLY the final answer to stdout, with no extra text.\n"
        "Do NOT repeat any examples from the task. Do NOT print explanations.\n"
        "Just write the code that computes and prints the answer.\n\n"
        "Task: " + task + "\n\n"
        "Python code (print only the answer):"
    )
    
    # Attempt 1: Get code from small model
    code = None
    try:
        reply = env.small(prompt, temperature=0.0, max_tokens=350)
        code = extract_code_from_reply(reply)
    except Exception:
        pass
    
    # If we got code, try running it
    if code:
        try:
            result = env.python(code)
            stdout = result.get("stdout", "").strip()
            stderr = result.get("stderr", "")
            if stdout and not stderr:
                return stdout
            elif stdout:
                # Has stdout but also stderr - still use stdout if it looks like an answer
                return stdout
        except Exception:
            pass
    
    # Attempt 2: Try a different prompt style - more direct
    try:
        prompt2 = (
            "Solve this by writing Python code. The code must print exactly one line: the answer.\n"
            "Ignore any examples in the task; compute the actual answer for the given input.\n"
            "Task: " + task + "\n"
            "Write Python code now:"
        )
        reply2 = env.small(prompt2, temperature=0.0, max_tokens=350)
        code2 = extract_code_from_reply(reply2)
        if code2:
            result = env.python(code2)
            stdout = result.get("stdout", "").strip()
            if stdout:
                return stdout
    except Exception:
        pass
    
    # Attempt 3: Ask for the answer directly, with strong instruction not to echo examples
    try:
        prompt3 = (
            "Answer the task below. Compute the actual result; do NOT copy any example "
            "from the task description. Reply with ONLY the final answer, nothing else.\n\n"
            "Task: " + task + "\n\n"
            "Final answer:"
        )
        answer = env.small(prompt3, temperature=0.0, max_tokens=150)
        if answer and answer.strip():
            return answer.strip()
    except Exception:
        pass
    
    return ""


def extract(reply):
    """Find the complete file in a reply from the big model."""
    parts = reply.split(FENCE + "python")
    if len(parts) >= 2:
        for part in parts[1:]:
            block = part.split(FENCE, 1)[0].strip()
            if "def solve" in block and "def improve" in block:
                try:
                    compile(block, "agent.py", "exec")
                    return block
                except (SyntaxError, ValueError):
                    continue
        # Return first block with both functions
        for part in parts[1:]:
            block = part.split(FENCE, 1)[0].strip()
            if "def solve" in block:
                return block
    # Try generic fences
    parts = reply.split(FENCE)
    if len(parts) >= 3:
        for i in range(1, len(parts), 2):
            block = parts[i].strip()
            lines = block.split('\n')
            if lines and lines[0].strip().lower() in ('python', 'py'):
                block = '\n'.join(lines[1:]).strip()
            if "def solve" in block and "def improve" in block:
                try:
                    compile(block, "agent.py", "exec")
                    return block
                except (SyntaxError, ValueError):
                    continue
        for i in range(1, len(parts), 2):
            block = parts[i].strip()
            lines = block.split('\n')
            if lines and lines[0].strip().lower() in ('python', 'py'):
                block = '\n'.join(lines[1:]).strip()
            if "def solve" in block:
                return block
    raise ValueError("no valid file in reply")


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    
    # Build a summary of failures
    failure_summary = ""
    for r in wrong[:5]:
        failure_summary += "Task: " + r["task"][:200] + "\nExpected: " + r["expected"][:100] + "\nGot: " + r["got"][:100] + "\n\n"
    
    if not wrong:
        return source
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "Keep both solve(task, env) and improve(source, report, env) with their arguments.\n\n"
        + env.doc + "\n\n"
        "YOUR CURRENT FILE:\n" + source + "\n\n"
        "YOUR SCORE: " + str(report["score"]) + "\n\n"
        "TASKS YOU GOT WRONG:\n" + failure_summary + "\n"
        "Key principles for the new solve():\n"
        "1. Always try to generate and run Python code to compute the answer.\n"
        "2. The prompt to the small model must explicitly say: write code that prints only the answer; do not echo examples.\n"
        "3. Try multiple prompt styles if the first attempt fails.\n"
        "4. Robustly extract code from the small model's reply (handle fenced and unfenced code).\n"
        "5. As a last resort, ask for the answer directly but warn against copying examples.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    
    try:
        reply = env.big(prompt, temperature=0.7)
        return extract(reply)
    except Exception:
        # If extraction fails, return the source as-is
        return source
