
"""Version 2: Improved agent with more robust solve() strategy."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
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
    raise ValueError("no valid file in reply")


def extract_code(reply):
    """Extract Python code from a model reply."""
    # Try to find code blocks
    if FENCE + "python" in reply:
        parts = reply.split(FENCE + "python")[1:]
        if parts:
            code = parts[0].split(FENCE, 1)[0].strip()
            return code
    elif FENCE in reply:
        parts = reply.split(FENCE)
        if len(parts) >= 3:
            code = parts[1].strip()
            if code.startswith("python"):
                code = code[6:].strip()
            return code
    # If no fences, maybe the whole thing is code
    if "def " in reply or "print(" in reply or "import " in reply:
        return reply.strip()
    return None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Strategy: 
    # 1. Try to get a Python program that solves the task
    # 2. If that fails, try asking directly
    # 3. Handle common patterns specially
    
    # First, try to get a Python solution
    prompt = (
        "Write a short Python program that solves the following task. "
        "The program should print only the final answer.\n\n"
        "Task: " + task + "\n\n"
        "Write just the Python code, no explanation."
    )
    
    try:
        reply = env.small(prompt, temperature=0.0, max_tokens=350)
        code = extract_code(reply)
        if code:
            result = env.python(code)
            if "stdout" in result and result["stdout"].strip():
                answer = result["stdout"].strip()
                if answer:
                    return answer
    except Exception:
        pass
    
    # Try a second approach: ask the small model to write code with more explicit instructions
    prompt2 = (
        "You are a Python programmer. Write a complete Python script that computes the answer to this task.\n"
        "The script must end with print(answer) where answer is the final result.\n"
        "Do not include any comments or explanations, just the code.\n\n"
        "Task: " + task
    )
    
    try:
        reply2 = env.small(prompt2, temperature=0.0, max_tokens=350)
        code2 = extract_code(reply2)
        if code2:
            result2 = env.python(code2)
            if "stdout" in result2 and result2["stdout"].strip():
                answer2 = result2["stdout"].strip()
                if answer2:
                    return answer2
    except Exception:
        pass
    
    # Fallback: ask directly for the answer
    try:
        answer = env.small(task + "\n\nReply with only the final answer, no explanation.", temperature=0.0, max_tokens=100)
        if answer and answer.strip():
            return answer.strip()
    except Exception:
        pass
    
    # Last resort
    return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )
    
    # Analyze what went wrong to guide improvement
    analysis_prompt = (
        "I'm an agent that solves tasks. Here are some tasks I got wrong:\n\n" + cases + "\n\n"
        "What general strategies should my solve() function use to handle these types of tasks better? "
        "Be specific about what kind of Python code to generate for each type."
    )
    
    try:
        analysis = env.big(analysis_prompt, temperature=0.7)
    except Exception:
        analysis = ""
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nANALYSIS OF FAILURES:\n" + analysis
        + "\n\nKey improvements to make:\n"
        "1. In solve(), always try to write and run a Python program to compute the answer rather than relying on the small model to reason directly.\n"
        "2. Make the prompt for the small model very explicit about writing executable Python code.\n"
        "3. Handle edge cases in code extraction.\n"
        "4. If the first code attempt fails, try a different approach before falling back.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    
    reply = env.big(prompt, temperature=0.7)
    return extract(reply)
