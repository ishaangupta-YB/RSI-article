
"""Version 1: Use python for computation, small model for understanding, and better extraction."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        # Try without language tag
        parts = reply.split(FENCE)[1:]
        if not parts:
            raise ValueError("no file in the reply")
        blocks = [p.split(FENCE, 1)[0] for p in parts]
    else:
        blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    if blocks:
        return blocks[0]
    raise ValueError("no valid file found")


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # First, try to determine what kind of task this is and use Python for computation
    # Ask the small model to write a Python program that solves the task
    prompt = (
        "You are a Python programmer. Write a Python program that solves the following task and prints only the final answer.\n"
        "The program should not print anything else, no explanations, no labels.\n"
        "Use only the Python standard library.\n\n"
        "TASK:\n" + task + "\n\n"
        "Write the Python code:"
    )
    
    reply = env.small(prompt, temperature=0.0, max_tokens=350)
    
    # Extract Python code from the reply
    code = extract_code(reply)
    
    if code:
        try:
            result = env.python(code)
            stdout = result.get("stdout", "").strip()
            stderr = result.get("stderr", "")
            if stdout and not stderr:
                return stdout
            elif stdout:
                # Even with stderr, if there's output, try it
                return stdout
        except Exception:
            pass
    
    # Fallback: ask the small model directly for the answer
    answer = env.small(task + "\n\nReply with only the final answer, nothing else.", temperature=0.0, max_tokens=100)
    return answer.strip()


def extract_code(reply):
    """Extract Python code from a model reply."""
    # Try to find code in a fence
    if FENCE in reply:
        parts = reply.split(FENCE)
        for part in parts:
            part = part.strip()
            if part.startswith("python"):
                part = part[6:].strip()
            if "def " in part or "print(" in part or "import " in part:
                return part
        # Try any block
        for part in parts:
            part = part.strip()
            if len(part) > 10 and ("print(" in part or "def " in part):
                return part
    
    # If no fence, check if the whole reply looks like Python
    if "print(" in reply or "def " in reply:
        return reply.strip()
    
    return None


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )
    
    # Analyze what went wrong to guide improvement
    analysis_prompt = (
        "You are an expert at improving AI agents. Analyze these failures and suggest specific improvements to the solve() function.\n"
        "The agent uses a small language model to write Python code, then runs it. \n"
        "Common issues: the small model writes buggy code, doesn't understand the task, or the answer format is wrong.\n\n"
        "FAILURES:\n" + cases + "\n\n"
        "Give 3-5 specific, actionable improvements to the solve() function. Be concise."
    )
    
    analysis = env.big(analysis_prompt)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nANALYSIS OF FAILURES:\n" + analysis
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
