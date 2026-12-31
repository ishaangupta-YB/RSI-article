
"""Version 2: Better task classification, answer extraction, and verification."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts: raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try: compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError): continue
        if "def solve" in b and "def improve" in b: return b
    return blocks[0]


def looks_computational(task):
    """Heuristic: does this task look like it needs computation?"""
    t = task.lower()
    math_words = ['calculate', 'compute', 'sum', 'product', 'divide', 'multiply', 
                  'probability', 'odds', 'fraction', 'equation', 'solve for',
                  'how many', 'how much', 'number of', 'total', 'average',
                  'dice', 'die', 'roll', 'permutation', 'combination']
    if any(w in t for w in math_words):
        return True
    # Check for math expressions
    import re
    if re.search(r'\d+\s*[\+\-\*/]\s*\d+', task):
        return True
    return False


def extract_answer_from_reply(reply):
    """Extract a clean final answer from model reply."""
    if not reply:
        return None
    lines = [l.strip() for l in reply.splitlines() if l.strip()]
    if not lines:
        return None
    
    # Look for common answer patterns
    for line in reversed(lines):
        # Skip lines that are clearly explanations
        if line.startswith('-') or line.startswith('*') or line.startswith('The '):
            continue
        if len(line) > 200:
            continue
        # If it looks like a final answer
        return line
    
    # Fallback: last non-empty line
    return lines[-1]


def try_python_answer(task, env):
    """Try to solve via generating and running Python code."""
    prompt = (
        "Write a Python program that solves this task and prints ONLY the final answer.\n"
        "No explanations, no extra text - just the answer printed.\n\n"
        "TASK:\n" + task + "\n\n"
        "Reply with just the Python code in a ```python block."
    )
    try:
        reply = env.small(prompt, max_tokens=400)
        parts = reply.split(FENCE + "python")[1:]
        if parts:
            code = parts[0].split(FENCE, 1)[0]
            result = env.python(code)
            out = result.get("stdout", "").strip()
            if out:
                lines = [l for l in out.splitlines() if l.strip()]
                if lines:
                    # Take last non-empty line, truncate if very long
                    ans = lines[-1].strip()
                    if len(ans) > 300:
                        # Maybe it's a list - try to get just relevant part
                        return ans[:300]
                    return ans
    except Exception:
        pass
    return None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Strategy 1: Python for computational tasks
    if looks_computational(task):
        py_answer = try_python_answer(task, env)
        if py_answer and len(py_answer) < 500:
            return py_answer
    
    # Strategy 2: Direct answer with clear instructions
    prompt = (
        task + "\n\n"
        "Give ONLY the final answer on the last line. "
        "No explanation, no reasoning, just the answer itself."
    )
    reply = env.small(prompt, max_tokens=350)
    answer = extract_answer_from_reply(reply)
    if answer:
        return answer
    
    # Strategy 3: If first attempt failed and not computational, try Python anyway
    if not looks_computational(task):
        py_answer = try_python_answer(task, env)
        if py_answer and len(py_answer) < 500:
            return py_answer
    
    return reply.strip() if reply else ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:5]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + str(r["got"])
        + ("\nERROR: " + str(r.get("error", "")) if r.get("error") else "")
        for r in wrong
    )
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, "
        "so improve the general method.\n"
        "You may also change improve(), which writes the version after that. "
        "Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"])
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
