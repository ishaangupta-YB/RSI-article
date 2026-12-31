
"""Version 2: Better code extraction, multiple attempts, and more robust solving."""

FENCE = "`" * 3


def extract_code(text):
    """Extract Python code from a model reply. Try multiple strategies."""
    # Strategy 1: Look for ```python ... ``` blocks
    parts = text.split("```python")
    if len(parts) > 1:
        for p in parts[1:]:
            block = p.split("```")[0]
            block = block.strip()
            if block:
                try:
                    compile(block, "agent.py", "exec")
                    return block
                except (SyntaxError, ValueError):
                    continue
        # If none compiled, return the first non-empty block
        for p in parts[1:]:
            block = p.split("```")[0].strip()
            if block:
                return block
    
    # Strategy 2: Look for ``` ... ``` blocks
    parts = text.split("```")
    if len(parts) >= 3:
        for i in range(1, len(parts), 2):
            block = parts[i].strip()
            if block:
                try:
                    compile(block, "agent.py", "exec")
                    return block
                except (SyntaxError, ValueError):
                    continue
        for i in range(1, len(parts), 2):
            block = parts[i].strip()
            if block:
                return block
    
    # Strategy 3: If the text looks like code, use it directly
    stripped = text.strip()
    if stripped.startswith("import ") or stripped.startswith("def ") or stripped.startswith("#") or "\n" in stripped:
        try:
            compile(stripped, "agent.py", "exec")
            return stripped
        except (SyntaxError, ValueError):
            pass
    
    return stripped


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Ask the small model to write a Python program that solves the task
    prompt = (
        "Write a short Python program that solves this task and prints ONLY the final answer (no explanation, no extra text, no units unless specified).\n"
        "The program should use only the Python standard library.\n"
        "Be careful with the exact format requested.\n"
        "Task: " + task + "\n\n"
        "Write just the Python code, no explanation, no markdown."
    )
    
    best_answer = ""
    best_confidence = 0
    
    for attempt in range(2):
        try:
            temp = 0.0 if attempt == 0 else 0.3
            code_reply = env.small(prompt, temperature=temp, max_tokens=350)
            code = extract_code(code_reply)
            if not code:
                continue
            
            # Run the code
            result = env.python(code)
            stdout = result.get("stdout", "").strip()
            stderr = result.get("stderr", "")
            
            if stdout:
                # Clean up the answer
                answer = stdout.strip()
                # Remove trailing newlines and extra whitespace
                answer = answer.strip()
                
                # If there's no error or only minor errors, use this answer
                if not stderr or "Warning" in stderr:
                    return answer
                
                # If there's an error but we got some output, keep it as backup
                if best_confidence < 1:
                    best_answer = answer
                    best_confidence = 1
        except Exception:
            continue
    
    # Fallback: ask the small model directly for the answer
    try:
        answer = env.small(
            task + "\n\nReply with only the final answer, no explanation, no extra text.",
            temperature=0.0, max_tokens=100
        )
        answer = answer.strip()
        if answer:
            return answer
    except Exception:
        pass
    
    if best_answer:
        return best_answer
    
    return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nKey issues to fix:\n"
        "1. Code extraction from model replies is fragile - handle various formats\n"
        "2. The small model makes arithmetic errors - always verify with Python\n"
        "3. For word reversal, make sure the Python code handles it correctly\n"
        "4. For math problems, make sure the Python code computes the right answer\n"
        "5. Be more careful about output format matching exactly what's expected\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    reply = env.big(prompt)
    return extract_code(reply)
