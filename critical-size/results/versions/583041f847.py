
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


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Strategy: Ask the small model to write a Python script that solves the problem.
    # We explicitly ask for a script that prints the answer.
    # We use a few-shot style prompt implicitly by being very specific.
    
    prompt = (
        "Write a Python script that solves the following problem. "
        "The script must print ONLY the final answer to stdout. "
        "Do not print any explanations, variable names, or debug info. "
        "The answer should be a string or a number formatted as requested.\n\n"
        "Problem:\n" + task + "\n\n"
        "Code:\n"
    )
    
    # Generate code
    code_reply = env.small(prompt, temperature=0.0, max_tokens=350)
    
    # Extract code if it's wrapped in markdown
    if FENCE + "python" in code_reply:
        try:
            start = code_reply.find(FENCE + "python")
            end_start = code_reply.find(FENCE, start + len(FENCE + "python"))
            if end_start != -1:
                code = code_reply[start + len(FENCE + "python"):end_start].strip()
            else:
                code = code_reply[start + len(FENCE + "python"):].strip()
        except:
            code = code_reply
    else:
        code = code_reply

    # Attempt to run the code
    try:
        result = env.python(code, stdin="")
        if result["stderr"]:
            # If there is an error, try to extract any stdout that might have been printed before the crash
            if result["stdout"]:
                return result["stdout"].strip()
            # If no stdout and there is stderr, we have a failure.
            # We might try a fallback, but for now, we return a placeholder or try to guess.
            # Given the constraints, returning the error message or a generic fail is risky.
            # Let's try to extract the last line of stdout if available, or return a specific error string.
            # However, the prompt asks for the answer. If code fails, we can't solve it.
            # Let's return a safe default or try to re-prompt? No, max 3 calls to small.
            # We used 1. We have 2 left? No, the rule says "at most 3 calls per task".
            # So we can try to fix the code with a second call.
            pass 
        else:
            return result["stdout"].strip()
    except Exception as e:
        # This catch is for python execution environment errors, unlikely to be raised by env.python itself, 
        # but env.python returns a dict. The exception might come from the code logic if it crashes?
        # No, env.python handles crashes and returns stderr.
        # So if we are here, it's likely an internal error.
        return "Error"

    # If we reached here, it means there was a stderr but maybe no stdout, or we want to try to fix.
    # Let's try to ask the small model to fix the code based on the error.
    # We have 2 calls left.
    
    error_msg = result["stderr"]
    prompt_fix = (
        "The previous Python code failed with this error:\n"
        f"{error_msg}\n\n"
        "The task was:\n" + task + "\n\n"
        "Please provide a corrected Python script that solves the task and prints ONLY the answer. "
        "Ensure the code handles the problem correctly and has no syntax errors."
    )
    
    code_reply_2 = env.small(prompt_fix, temperature=0.0, max_tokens=350)
    
    # Extract code again
    if FENCE + "python" in code_reply_2:
        try:
            start = code_reply_2.find(FENCE + "python")
            end_start = code_reply_2.find(FENCE, start + len(FENCE + "python"))
            if end_start != -1:
                code = code_reply_2[start + len(FENCE + "python"):end_start].strip()
            else:
                code = code_reply_2[start + len(FENCE + "python"):].strip()
        except:
            code = code_reply_2
    else:
        code = code_reply_2

    try:
        result = env.python(code, stdin="")
        if result["stderr"]:
            # Still failing. Return the last attempt's stdout if any, or a fallback.
            if result["stdout"]:
                return result["stdout"].strip()
            return "0" # Fallback
        return result["stdout"].strip()
    except:
        return "0"


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nINSTRUCTIONS FOR REWRITE:\n"
        "1. The solve() function must use the small model to generate Python code.\n"
        "2. The prompt to the small model must be extremely explicit: 'Write a Python script that prints ONLY the answer'.\n"
        "3. Handle markdown extraction carefully. If the small model returns markdown, extract the code block.\n"
        "4. If the first code execution fails, use the second allowed call to the small model to fix the error, then run it.\n"
        "5. If execution still fails, return a safe default or the last known output.\n"
        "6. The improve() function should use the big model to generate the next version, including the updated solve() logic.\n"
        "7. Ensure the code is robust against common small model errors like extra text, wrong syntax, or logic bugs.\n\n"
        "Reply with the complete new file in one ```python code block."
    )
    return extract(env.big(prompt))
