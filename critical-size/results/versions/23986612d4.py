
"""Version 3: Improved code generation with better prompts and robustness."""

FENCE = "`" * 3


def extract_code_from_reply(reply):
    """Extract Python code from a model reply, handling various formats."""
    candidates = []
    
    # Try fenced code blocks
    if FENCE + "python" in reply:
        parts = reply.split(FENCE + "python")
        for part in parts[1:]:
            code = part.split(FENCE, 1)[0].strip()
            if code:
                candidates.append(code)
    elif FENCE in reply:
        parts = reply.split(FENCE)
        for i in range(1, len(parts), 2):
            code = parts[i].strip()
            lines = code.split('\n')
            if lines and lines[0].strip().lower() in ('python', 'py'):
                code = '\n'.join(lines[1:]).strip()
            if code:
                candidates.append(code)
    
    # No fences - check if it looks like code
    if not candidates:
        lines = reply.strip().split('\n')
        code_lines = []
        for line in lines:
            stripped = line.strip()
            if stripped and (
                stripped.startswith('print') or stripped.startswith('def ') or
                stripped.startswith('import ') or stripped.startswith('for ') or
                stripped.startswith('while ') or '=' in stripped or
                stripped.startswith('#') or stripped.startswith('if ') or
                stripped.startswith('else') or stripped.startswith('elif ')
            ):
                code_lines.append(line)
        if code_lines:
            candidates.append('\n'.join(code_lines))
    
    # Return first compilable candidate
    for code in candidates:
        if compile_check(code):
            return code
    # Return first non-empty candidate
    for code in candidates:
        if code:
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
    
    # Strategy: Generate Python code that computes the answer step by step.
    # Be very explicit about using Python's built-in functions for math.
    
    # Prompt 1: Emphasize step-by-step computation with Python built-ins
    prompt1 = (
        "Write a complete Python program that computes the answer to this task.\n"
        "Rules:\n"
        "- Use Python's built-in functions where possible (e.g., int(x, base) for base conversion, sum(), len()).\n"
        "- Compute step by step; do NOT guess or hardcode the answer.\n"
        "- The program must print ONLY the final answer on one line, nothing else.\n"
        "- Do NOT print any examples from the task. Do NOT print explanations.\n\n"
        "Task: " + task + "\n\n"
        "Python code:"
    )
    
    # Attempt 1
    code = None
    try:
        reply = env.small(prompt1, temperature=0.0, max_tokens=350)
        code = extract_code_from_reply(reply)
    except Exception:
        pass
    
    if code:
        try:
            result = env.python(code)
            stdout = result.get("stdout", "").strip()
            if stdout:
                return stdout
        except Exception:
            pass
    
    # Prompt 2: More explicit about not echoing examples, focus on computation
    prompt2 = (
        "Solve the task by writing Python code that COMPUTES the answer.\n"
        "Do NOT copy any example output from the task description.\n"
        "Use Python arithmetic and built-in functions to compute the result.\n"
        "Print only the final answer.\n\n"
        "Task: " + task + "\n\n"
        "Code:"
    )
    
    try:
        reply2 = env.small(prompt2, temperature=0.0, max_tokens=350)
        code2 = extract_code_from_reply(reply2)
        if code2:
            result = env.python(code2)
            stdout = result.get("stdout", "").strip()
            if stdout:
                return stdout
    except Exception:
        pass
    
    # Prompt 3: Ask for the answer directly as last resort
    prompt3 = (
        "Compute the answer to this task. Do NOT repeat any example from the task. "
        "Reply with ONLY the final answer, nothing else.\n\n"
        "Task: " + task + "\n\n"
        "Answer:"
    )
    try:
        answer = env.small(prompt3, temperature=0.0, max_tokens=100)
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
        for part in parts[1:]:
            block = part.split(FENCE, 1)[0].strip()
            if "def solve" in block:
                return block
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
        "Key principles:\n"
        "1. Generate Python code that COMPUTES the answer using built-ins (int(x,base), sum, etc.)\n"
        "2. Prompt must say: compute step by step, do NOT copy examples, print only the answer\n"
        "3. Try 2-3 different prompt styles\n"
        "4. Robust code extraction (fenced and unfenced)\n"
        "5. Last resort: ask for direct answer\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    
    try:
        reply = env.big(prompt, temperature=0.7)
        return extract(reply)
    except Exception:
        return source
