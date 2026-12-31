
"""Version 2: Improved solve with better code extraction, retry logic, and fallbacks."""

FENCE = "`" * 3


def extract_code(reply):
    """Extract Python code from a reply. Try multiple strategies."""
    # Strategy 1: Look for ```python blocks
    parts = reply.split(FENCE + "python")
    if len(parts) > 1:
        for p in parts[1:]:
            b = p.split(FENCE, 1)[0].strip()
            if b:
                try:
                    compile(b, "agent.py", "exec")
                    return b
                except (SyntaxError, ValueError):
                    continue
        # If no valid code found, return the first block anyway
        b = parts[1].split(FENCE, 1)[0].strip()
        if b:
            return b

    # Strategy 2: Look for any fenced blocks
    parts = reply.split(FENCE)
    if len(parts) >= 3:
        for i in range(1, len(parts), 2):
            b = parts[i].strip()
            if b:
                try:
                    compile(b, "agent.py", "exec")
                    return b
                except (SyntaxError, ValueError):
                    continue
        # Return first block
        b = parts[1].strip()
        if b:
            return b

    # Strategy 3: No fences, just use the whole thing if it looks like code
    stripped = reply.strip()
    if stripped and not stripped.startswith(("I", "The", "Here", "This", "Let")):
        try:
            compile(stripped, "agent.py", "exec")
            return stripped
        except (SyntaxError, ValueError):
            pass

    return None


def extract_answer_from_text(text):
    """Try to extract a clean answer from text."""
    text = text.strip()
    # Remove common prefixes
    for prefix in ["The answer is", "Answer:", "Answer is", "Final answer:", "Final answer is", "The final answer is"]:
        if text.lower().startswith(prefix.lower()):
            text = text[len(prefix):].strip()
    # Remove trailing period
    if text.endswith("."):
        text = text[:-1]
    return text.strip()


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Strategy 1: Ask small model to write Python code, run it
    prompt = (
        "Write a short Python program that solves this task and prints ONLY the final answer (no explanation, no extra text, no units).\n"
        "Use only the Python standard library. The program should print the answer and nothing else.\n"
        "Task: " + task + "\n\n"
        "Write just the Python code in a ```python block, no explanation."
    )
    try:
        code_reply = env.small(prompt, temperature=0.0, max_tokens=350)
        code = extract_code(code_reply)
        if code:
            result = env.python(code)
            stdout = result.get("stdout", "").strip()
            stderr = result.get("stderr", "")
            if stdout and not stderr:
                return stdout
            elif stdout:
                # There was an error but also some output
                # Check if the error is just a warning
                if "Warning" not in stderr and "warn" not in stderr.lower():
                    return stdout
    except Exception:
        pass

    # Strategy 2: Ask small model directly for the answer
    try:
        prompt2 = (
            "Solve this task. Reply with ONLY the final answer, no explanation, no units, no extra text.\n"
            "If the answer is a number, just give the number. If it's a fraction, give it as num/den.\n"
            "Task: " + task + "\n\n"
            "Final answer:"
        )
        answer = env.small(prompt2, temperature=0.0, max_tokens=100)
        answer = extract_answer_from_text(answer)
        if answer:
            return answer
    except Exception:
        pass

    # Strategy 3: Try again with a different prompt for code
    try:
        prompt3 = (
            "Write Python code to solve: " + task + "\n"
            "Print only the answer. Use standard library only.\n"
            "Code:"
        )
        code_reply = env.small(prompt3, temperature=0.0, max_tokens=350)
        code = extract_code(code_reply)
        if code:
            result = env.python(code)
            stdout = result.get("stdout", "").strip()
            if stdout:
                return stdout
    except Exception:
        pass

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
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    reply = env.big(prompt)
    code = extract_code(reply)
    if code and "def solve" in code and "def improve" in code:
        return code
    # Fallback: try to extract from fences
    parts = reply.split(FENCE + "python")
    if len(parts) > 1:
        for p in parts[1:]:
            b = p.split(FENCE, 1)[0].strip()
            if "def solve" in b and "def improve" in b:
                return b
    # Last resort: return the original source
    return source
