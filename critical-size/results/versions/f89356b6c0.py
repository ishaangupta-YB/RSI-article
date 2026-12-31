
"""Version 1, rewritten by the agent to improve general reasoning and task solving capabilities."""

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
    """Answer one task. Return the answer as a string.
    Strategy: Use the small model to generate Python code that solves the problem,
    then execute it with env.python to get the reliable result. This leverages the small model's
    ability to write code and the Python environment's reliability for computation.
    """
    # Construct a prompt that asks the small model to write a Python script to solve the specific task.
    # We ask it to print the final answer directly.
    prompt = f"""
Write a Python script that solves the following problem.
Do not use any external libraries. Use only the standard library.
The script should print ONLY the final answer (a number, string, or fraction) to stdout.
Do not include explanations or debug prints.

Problem:
{task}

Write the code now:
"""
    
    try:
        # Generate the code using the small model
        code = env.small(prompt, temperature=0.0, max_tokens=300)
        
        # Extract the code block if the model wrapped it
        if FENCE + "python" in code:
            code = extract(code)
        elif FENCE in code:
            # Try to extract just the code part if it's not formatted with the specific fence
            parts = code.split(FENCE)
            if len(parts) > 1:
                code = parts[1].split(FENCE)[0]
        
        # Execute the generated code
        result = env.python(code, stdin="")
        
        if result["stderr"]:
            # If there's an error, try to parse the output anyway or return error message
            # But usually we want to try to be robust. Let's return stderr if stdout is empty
            if not result["stdout"]:
                return result["stderr"]
            # If there is stdout but also stderr, maybe the answer is there?
            # For now, let's prioritize stdout if it looks like an answer, else stderr.
        
        # Clean up the output
        answer = result["stdout"].strip()
        return answer
        
    except Exception as e:
        # Fallback: Try to answer directly if code execution fails completely
        return env.small(task + "\n\nReply with only the final answer.")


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
        + "\n\nThe small model is weak at mental arithmetic and spelling but decent at writing short Python programs.\n"
        "The best strategy is to have solve() generate a Python script using env.small() and then execute it with env.python().\n"
        "This avoids the small model making calculation errors.\n"
        "Fix the logic to ensure code generation and execution is robust.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    
    # We use the big model to generate the improved code
    response = env.big(prompt)
    return extract(response)
