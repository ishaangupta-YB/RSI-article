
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
    # Step 1: Check if the task is a math or logic problem suitable for Python execution.
    # If it looks like code execution is needed (numbers, operations, probability, counting), attempt it.
    # Otherwise, fall back to the small model for text generation if it's not code/math.
    
    # Heuristic: If the task contains numbers, operators, 'dice', 'bits', 'base', 'fraction', or 'convert', try execution.
    if any(k in task.lower() for k in ['solve', 'calculate', 'compute', 'math', 'number', 'bits', 'base', 'dice', 'probability', 'fraction', 'convert', 'hex', 'integer', 'sign']):
        # Attempt to parse and solve using Python
        try:
            answer = solve_with_python(task, env)
            return answer
        except:
            # If Python strategy fails, fallback to small model
            pass

    # Fallback to small model for non-computational tasks
    return env.small(task + "\n\nReply with only the final answer.")


def solve_with_python(task, env):
    """Try to solve a task using Python execution."""
    # Heuristic to determine if the answer should be printed directly or derived from input
    # Most tasks are: "Here is a task, solve it." -> We need to extract the math/logic and run it.
    
    # Strategy: Pass the task to the small model to generate Python code that solves it, 
    # then execute that code. Since the small model is bad at arithmetic but decent at code, 
    # we ask it to write the code, and then we run the code.
    
    prompt = f"""You are a code generator. Given the following task, write a complete, standalone Python script that solves it and prints the final answer to stdout.
    
    Task:
    {task}
    
    Requirements:
    1. The script must be self-contained. Do not rely on input() unless the task explicitly provides input. If the task gives numbers, hardcode them.
    2. Use the standard library only.
    3. If the task involves arithmetic, fractions, or logic, implement it correctly.
    4. Print ONLY the final answer. Do not print explanations, debug info, or prompts.
    5. If the answer is a fraction, print as "numerator/denominator".
    6. If the answer is a hex number, print as "0x...".
    7. If the answer is negative, include the minus sign.
    8. If the answer is a sequence of digits, print them as is.
    
    Write the Python code now. Do not output anything else."""

    # Call small model to generate the solver script
    code = env.small(prompt, temperature=0.0)
    
    # Execute the generated code
    result = env.python(code)
    
    # Extract stdout
    stdout = result.get("stdout", "")
    stderr = result.get("stderr", "")
    
    if stderr:
        # If there was an error in the generated code, try to fix or fallback
        # For now, just return empty or fallback
        return env.small(task + "\n\nReply with only the final answer.")
    
    if not stdout.strip():
        return env.small(task + "\n\nReply with only the final answer.")
    
    return stdout.strip()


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
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
