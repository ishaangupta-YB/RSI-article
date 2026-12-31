
"""Version 2: Better code extraction, more robust fallbacks, and targeted improvements."""

FENCE = "`" * 3


def extract_code(reply):
    """Extract Python code from a model reply."""
    if not reply:
        return None
    
    # Try to find code in a fence
    if FENCE in reply:
        # Split by the fence and look for code blocks
        parts = reply.split(FENCE)
        for i, part in enumerate(parts):
            part = part.strip()
            # Skip language tags
            if part.startswith("python"):
                part = part[6:].strip()
            if len(part) > 5 and ("print(" in part or "def " in part or "import " in part or "=" in part):
                return part
    
    # If no fence, check if the whole reply looks like Python
    if "print(" in reply or "def " in reply:
        return reply.strip()
    
    return None


def clean_answer(answer):
    """Clean up the answer string."""
    if answer is None:
        return ""
    return answer.strip()


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    
    # First attempt: Ask the small model to write a Python program
    prompt = (
        "Write a Python program that solves the following task. "
        "The program should print ONLY the final answer, with no labels, no explanations, no extra text.\n"
        "Use only the Python standard library.\n"
        "Be careful with edge cases and make sure the output format matches exactly what is asked.\n\n"
        "TASK:\n" + task + "\n\n"
        "Write the complete Python code that prints the answer:"
    )
    
    reply = env.small(prompt, temperature=0.0, max_tokens=350)
    
    code = extract_code(reply)
    
    if code:
        try:
            result = env.python(code)
            stdout = result.get("stdout", "").strip()
            stderr = result.get("stderr", "")
            if stdout:
                # Check if the output looks reasonable
                return clean_answer(stdout)
        except Exception:
            pass
    
    # Second attempt: Ask the small model directly for the answer
    direct_prompt = (
        "Answer the following question. Reply with ONLY the final answer, nothing else. "
        "No explanations, no labels, no extra text. Just the answer.\n\n"
        "TASK:\n" + task + "\n\n"
        "Answer:"
    )
    
    answer = env.small(direct_prompt, temperature=0.0, max_tokens=100)
    answer = clean_answer(answer)
    
    if answer:
        return answer
    
    # Third attempt: Try with a different prompt style
    try_prompt = (
        "Solve this problem step by step in your head, then give ONLY the final answer.\n"
        "Do not show your work. Just the answer.\n\n"
        "PROBLEM:\n" + task + "\n\n"
        "Final answer:"
    )
    
    answer = env.small(try_prompt, temperature=0.0, max_tokens=100)
    answer = clean_answer(answer)
    
    return answer


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )
    
    # Analyze what went wrong to guide improvement
    analysis_prompt = (
        "You are an expert at improving AI agents that solve tasks using a small language model and Python execution.\n"
        "The agent's solve() function asks the small model to write Python code, runs it, and falls back to direct answers.\n\n"
        "FAILURES:\n" + cases + "\n\n"
        "For each failure, identify the root cause (e.g., wrong algorithm, parsing issue, format mismatch, model didn't understand the task).\n"
        "Then give 3-5 specific, actionable improvements to the solve() function or the overall strategy.\n"
        "Be concise and specific."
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
    
    reply = env.big(prompt)
    
    # Extract the code from the reply
    if FENCE in reply:
        parts = reply.split(FENCE)
        for part in parts:
            part = part.strip()
            if part.startswith("python"):
                part = part[6:].strip()
            if "def solve" in part and "def improve" in part:
                return part
        # Fallback: return the first substantial block
        for part in parts:
            part = part.strip()
            if len(part) > 100:
                return part
    
    return reply
