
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
    # Strategy: Use the small model to generate Python code that solves the problem.
    # We explicitly prompt for a script that prints the answer, and we handle markdown extraction.
    # We also add a fallback mechanism to try a direct answer if code generation fails, 
    # though the primary focus is code generation for complex logic.
    
    prompt = (
        "You are a Python coding assistant. Write a complete Python script that solves the following problem.\n"
        "The script must print ONLY the final answer to stdout. Do not print any explanations, markdown, or extra text.\n"
        "Do not use any external libraries. Use only standard library.\n"
        "Problem:\n" + task + "\n\n"
        "Write the code now:"
    )
    
    # Generate code
    code_reply = env.small(prompt, temperature=0.0, max_tokens=350)
    
    # Extract code: try to find a python block, otherwise use the whole text
    code = code_reply
    if FENCE + "python" in code_reply:
        try:
            # Extract content between fences
            start = code_reply.find(FENCE + "python")
            # Find the closing fence
            end_start = code_reply.find(FENCE, start + len(FENCE + "python"))
            if end_start != -1:
                code = code_reply[start + len(FENCE + "python"):end_start].strip()
            else:
                code = code_reply[start + len(FENCE + "python"):].strip()
        except:
            pass
            
    # Try to run the code
    try:
        result = env.python(code, stdin="")
        if result["stderr"]:
            # If there's a stderr, check if there's stdout
            if result["stdout"]:
                return result["stdout"].strip()
            # If no stdout and there is stderr, try a simpler prompt or fallback
            # Fallback: Ask small model for direct answer (risky but sometimes necessary for simple tasks)
            # But given the constraints, we might just return an empty string or try to fix the prompt.
            # Let's try a simpler prompt for direct answer if code fails
            return env.small(task + "\n\nAnswer only:", temperature=0.0, max_tokens=50).strip()
        return result["stdout"].strip()
    except Exception as e:
        # If execution fails completely (e.g. timeout, though 4s is generous for simple scripts)
        # Or if the code is invalid and python() throws
        # Fallback to direct answer
        return env.small(task + "\n\nAnswer only:", temperature=0.0, max_tokens=50).strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    # Improve the prompt to be more robust and explicit about code generation
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nINSTRUCTIONS FOR REWRITE:\n"
        "1. The solve() function should use the small model to generate Python code that solves the specific task.\n"
        "2. The generated code should be robust and handle the task logic correctly.\n"
        "3. Use env.python() to run the generated code and return the output.\n"
        "4. Ensure the small model is prompted to output ONLY the code, or handle markdown extraction gracefully.\n"
        "5. Add a fallback mechanism: if code execution fails, try to get a direct answer from the small model, but prioritize code.\n"
        "6. The improve() function should continue to use the big model to generate the next version.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
