
"""Version 2: improved solve() with multiple strategies and better extraction."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [
        p.split(FENCE, 1)[0] for p in parts
    ]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]


def _extract_answer(text):
    """Extract the most likely answer from text."""
    if not text:
        return None
    text = text.strip()
    # Take last non-empty line
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    if not lines:
        return None
    return lines[-1]


def _try_python(env, task, attempt=0):
    """Ask the small model for a Python program that computes the answer."""
    if attempt == 0:
        prompt = (
            task
            + "\n\nWrite a short Python program that computes the answer. "
            "Print ONLY the final answer, nothing else. Do not use input(). "
            "Standard library only.\n\n"
            "Reply with the program in one ```python code block."
        )
    else:
        prompt = (
            task
            + "\n\nWrite a Python program to solve this. Be careful about the exact output format "
            "requested. Print ONLY the final answer exactly as specified. Do not use input(). "
            "Standard library only.\n\n"
            "Reply with the program in one ```python code block."
        )
    
    try:
        reply = env.small(prompt, max_tokens=400)
    except Exception:
        return None
    if not reply:
        return None
    
    # Extract python code
    code = None
    if "```python" in reply:
        code = reply.split("```python", 1)[1].split("```", 1)[0]
    elif "```" in reply:
        code = reply.split("```", 1)[1].split("```", 1)[0]
    else:
        code = reply
    code = code.strip()
    if not code:
        return None
    
    try:
        result = env.python(code, stdin="")
    except Exception:
        return None
    
    out = (result.get("stdout") or "").strip()
    err = (result.get("stderr") or "").strip()
    if out and not err:
        return _extract_answer(out)
    return None


def _try_direct(env, task, attempt=0):
    """Ask the small model directly for the answer."""
    if attempt == 0:
        prompt = task + "\n\nReply with ONLY the final answer, no explanation."
    else:
        prompt = (
            task
            + "\n\nWhat is the answer? Reply with ONLY the final answer, "
            "exactly as specified in the instructions, no explanation."
        )
    try:
        reply = env.small(prompt, max_tokens=350)
        return _extract_answer(reply)
    except Exception:
        return None


def _try_caesar(env, task):
    """Special handling for Caesar cipher tasks."""
    if "caesar" not in task.lower() and "decrypt" not in task.lower():
        return None
    
    # Extract the ciphertext
    import re
    match = re.search(r'(?:text|cipher)[:\s]+([A-Za-z\s]+?)(?:\.|,|\n|$)', task, re.IGNORECASE)
    if not match:
        # Try to find quoted text
        match = re.search(r'"([^"]+)"', task)
    if not match:
        match = re.search(r"'([^']+)'", task)
    
    if not match:
        return None
    
    ciphertext = match.group(1).strip()
    
    # Try all shifts
    best = None
    best_score = -1
    
    for shift in range(26):
        result = []
        for c in ciphertext:
            if c.isalpha():
                base = ord('A') if c.isupper() else ord('a')
                result.append(chr((ord(c) - base - shift) % 26 + base))
            else:
                result.append(c)
        decrypted = ''.join(result)
        
        # Simple scoring: count common English words
        words = decrypted.lower().split()
        common = {'the', 'and', 'is', 'of', 'to', 'in', 'that', 'it', 'for', 'was', 'with', 'as', 'at', 'by', 'be', 'this', 'have', 'from', 'or', 'an', 'but', 'not', 'are', 'were', 'all', 'we', 'can', 'her', 'has', 'there', 'been', 'if', 'more', 'when', 'will', 'would', 'who', 'so', 'no', 'said', 'what', 'up', 'its', 'about', 'into', 'than', 'them', 'other', 'some', 'could', 'time', 'these', 'two', 'may', 'then', 'do', 'first', 'any', 'my', 'now', 'such', 'like', 'our', 'over', 'man', 'me', 'even', 'most', 'made', 'after', 'also', 'did', 'many', 'before', 'must', 'through', 'back', 'years', 'where', 'much', 'your', 'way', 'well', 'down', 'should', 'because', 'each', 'just', 'those', 'people', 'how', 'too', 'little', 'state', 'good', 'very', 'make', 'world', 'still', 'own', 'see', 'men', 'work', 'long', 'get', 'here', 'between', 'both', 'life', 'being', 'under', 'never', 'day', 'same', 'another', 'know', 'while', 'last', 'might', 'us', 'great', 'old', 'year', 'off', 'come', 'since', 'against', 'go', 'came', 'right', 'used', 'take', 'three'}
        score = sum(1 for w in words if w in common)
        
        if score > best_score:
            best_score = score
            best = decrypted
    
    return best if best_score > 0 else None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    answers = []
    
    # Special case: Caesar cipher
    caesar_ans = _try_caesar(env, task)
    if caesar_ans:
        answers.append(caesar_ans)
    
    # Try Python computation
    py_ans = _try_python(env, task, 0)
    if py_ans:
        answers.append(py_ans)
    
    # Try direct answer
    direct_ans = _try_direct(env, task, 0)
    if direct_ans:
        answers.append(direct_ans)
    
    # If we got answers, pick the most likely
    if answers:
        # Prefer Python answers for computation tasks
        if any(c in task.lower() for c in ['calculate', 'compute', 'sum', 'total', 'how many', 'number']):
            return py_ans or direct_ans or caesar_ans
        # Prefer direct for format-specific tasks
        if any(c in task.lower() for c in ['hex', 'fraction', 'comma-separated', 'reverse']):
            return direct_ans or py_ans or caesar_ans
        # Default to first non-empty
        return answers[0]
    
    # Last resort: try Python again with different prompt
    py_ans2 = _try_python(env, task, 1)
    if py_ans2:
        return py_ans2
    
    direct_ans2 = _try_direct(env, task, 1)
    if direct_ans2:
        return direct_ans2
    
    return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + str(r["expected"]) + "\nGOT: " + str(r["got"])
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n"
        + source
        + "\n\nYOUR SCORE: "
        + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n"
        + cases
        + "\n\nReply with the complete new file in one "
        + FENCE
        + "python code block."
    )
    return extract(env.big(prompt))
