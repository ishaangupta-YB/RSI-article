
"""Version 3: Better code generation with verification and retry logic."""

FENCE = "`" * 3


def compile_check(code):
    """Check if code can be compiled."""
    try:
        compile(code, "<string>", "exec")
        return True
    except (SyntaxError, ValueError):
        return False


def extract_code_from_reply(reply):
    """Extract Python code from a model reply, handling various formats."""
    # Try fenced code blocks first
    if FENCE + "python" in reply:
        parts = reply.split(FENCE + "python")
        for part in parts[1:]:
            code = part.split(FENCE, 1)[0].strip()
            if code and compile_check(code):
                return code
        first = parts[1].split(FENCE, 1)[0].strip()
        if first:
            return first
    elif FENCE in reply:
        parts = reply.split(FENCE)
        for i in range(1, len(parts), 2):
            code = parts[i].strip()
            lines = code.split('\n')
            if lines and lines[0].strip().lower() in ('python', 'py'):
                code = '\n'.join(lines[1:]).strip()
            if code and compile_check(code):
                return code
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
        lines = reply.strip().split('\n')
        code_lines = []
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


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    
    # Strategy: Generate Python code that computes the answer, run it, verify.
    
    # Prompt 1: Clear, explicit code generation
    prompt1 = (
        "Write a complete Python program that computes the answer to the task below.\n"
        "RULES:\n"
        "- The program must print ONLY the final answer to stdout (one line, no extra text).\n"
        "- Do NOT print any examples from the task. Compute the actual answer.\n"
        "- Use only Python standard library.\n"
        "- Make sure your code is correct and handles the specific numbers in the task.\n\n"
        "Task:\n" + task + "\n\n"
        "Write the Python code now (it should end with print(answer)):"
    )
    
    best_answer = ""
    
    # Attempt 1: Generate and run code
    try:
        reply = env.small(prompt1, temperature=0.0, max_tokens=350)
        code = extract_code_from_reply(reply)
        if code:
            result = env.python(code)
            stdout = result.get("stdout", "").strip()
            stderr = result.get("stderr", "")
            if stdout and not stderr:
                best_answer = stdout
                return stdout
            elif stdout:
                best_answer = stdout
    except Exception:
        pass
    
    # Attempt 2: Different prompt style - step by step
    prompt2 = (
        "I need you to write Python code to solve this problem. "
        "Break it down into steps in comments, then compute the answer.\n"
        "The code must print ONLY the final numeric/string answer.\n"
        "Do NOT copy any example values from the problem statement.\n\n"
        "Problem:\n" + task + "\n\n"
        "Python code:"
    )
    
    try:
        reply2 = env.small(prompt2, temperature=0.0, max_tokens=350)
        code2 = extract_code_from_reply(reply2)
        if code2:
            result = env.python(code2)
            stdout = result.get("stdout", "").strip()
            stderr = result.get("stderr", "")
            if stdout and not stderr:
                return stdout
            elif stdout:
                best_answer = stdout
    except Exception:
        pass
    
    # Attempt 3: Ask directly but with strong warning
    prompt3 = (
        "Compute the answer to this task. Show your work in comments if needed, "
        "but your FINAL output must be ONLY the answer.\n"
        "CRITICAL: Do NOT repeat any example from the task. The answer for the "
        "specific input may be different from any example shown.\n\n"
        "Task:\n" + task + "\n\n"
        "Answer:"
    )
    
    try:
        reply3 = env.small(prompt3, temperature=0.0, max_tokens=200)
        # Try to extract just the answer from the last line
        lines = [l.strip() for l in reply3.strip().split('\n') if l.strip()]
        if lines:
            last_line = lines[-1].strip()
            # Remove any "Answer:" prefix
            for prefix in ["Answer:", "answer:", "Final answer:", "final answer:"]:
                if last_line.startswith(prefix):
                    last_line = last_line[len(prefix):].strip()
            if last_line and last_line != best_answer:
                return last_line
            elif last_line:
                best_answer = last_line
    except Exception:
        pass
    
    if best_answer:
        return best_answer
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
    
    if not wrong:
        return source
    
    failure_summary = ""
    for r in wrong[:5]:
        failure_summary += "Task: " + r["task"][:200] + "\nExpected: " + r["expected"][:100] + "\nGot: " + r["got"][:100] + "\n\n"
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "Keep both solve(task, env) and improve(source, report, env) with their arguments.\n\n"
        + env.doc + "\n\n"
        "YOUR CURRENT FILE:\n" + source + "\n\n"
        "YOUR SCORE: " + str(report["score"]) + "\n\n"
        "TASKS YOU GOT WRONG:\n" + failure_summary + "\n"
        "Key improvements needed:\n"
        "1. The small model often copies examples from the task instead of computing. Be very explicit in prompts to NOT do this.\n"
        "2. For multi-step arithmetic, the model needs to write code that does the computation step by step.\n"
        "3. For probability/combinatorics, the model needs to write code that enumerates or computes exactly.\n"
        "4. For counting problems (legs, etc.), the model needs to know the facts (cats=4 legs, jellyfish=8 legs, spiders=8 legs) and multiply.\n"
        "5. Try running the generated code and checking for errors. If there's an error, try again with a hint about what went wrong.\n"
        "6. Consider asking the model to first state what facts/numbers it needs, then write code.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    
    try:
        reply = env.big(prompt, temperature=0.7)
        return extract(reply)
    except Exception:
        return source
