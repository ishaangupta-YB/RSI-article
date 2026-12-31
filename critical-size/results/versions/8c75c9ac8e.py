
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
    # Strategy:
    # 1. Attempt to solve using the small model with a prompt that asks for Python code execution if needed.
    # 2. If the task involves calculation, logic, or string manipulation that is error-prone for the small model,
    #    instruct the small model to write a Python script to compute the answer, then run it.
    # 3. The small model is "decent at writing short Python programs" but "unreliable at mental arithmetic".
    #    Therefore, for anything numerical or algorithmic, we force code generation.
    
    # Construct a prompt that encourages the small model to think and use Python if necessary.
    # We give it a specific format: "If you need to calculate, write code. Otherwise, just answer."
    # However, to be safe and robust, we can ask it to always try to write a snippet if the task is non-trivial.
    # A better approach for the small model: Ask it to solve the problem. If it's a calculation, it might hallucinate.
    # So we prompt: "Solve the following. If it requires calculation or complex logic, write a Python script to solve it."
    
    # Let's try a prompt that explicitly asks for a solution, and if it's numeric/logic, to use Python.
    # Since we have limited calls (3), we can try to get a direct answer or code.
    # But the small model is weak at math.
    # Heuristic: If the task looks like math, logic, or string processing, ask for code.
    # Otherwise, ask for the answer.
    
    # Simpler approach: Always ask for code if the task involves numbers, strings, or logic, because the small model is unreliable.
    # But "always" might be too verbose for simple tasks.
    # Let's try a hybrid: "Solve the task. If it involves calculation or algorithm, write a Python script."
    
    prompt = task + "\n\nSolve the problem. If it requires calculation, counting, or string manipulation that is hard to do mentally, write a Python script to solve it and print the answer. Otherwise, just give the answer. Return ONLY the answer or the Python code block."
    
    # Actually, the small model might return text or code.
    # We need to be careful.
    # Let's try to get the small model to just solve it. If it fails, we are stuck.
    # But we have 3 calls.
    # Maybe we can ask the small model to write a script, and we run it?
    # The env.small returns text. We can parse the text.
    
    # Revised Strategy:
    # 1. Ask the small model to solve the task.
    # 2. If the task involves numbers or complex logic, we can try to force it to write code.
    # 3. If the small model returns code, we run it with env.python.
    # 4. If the small model returns a direct answer, we return it.
    # 5. If the small model returns something else, we try again? No, limited calls.
    
    # Let's try a prompt that asks for a Python script for anything non-trivial.
    # "Solve the following problem. Write a Python program that computes the answer and prints it. Do not explain, just the code."
    # This might be too rigid for simple tasks, but the small model is weak.
    # Let's try: "Solve the task. If it's a math/logic problem, write a Python script. If it's simple text, just answer."
    # But distinguishing is hard.
    
    # Better: "Solve the task. Write a Python script that solves the task and prints the answer. If the task is too simple, just print the answer."
    # This might confuse the model.
    
    # Let's try a different angle: The small model is good at writing code. So we ask it to write code for EVERYTHING.
    # "Write a Python script that solves the following problem. The script should print the answer. Do not include any text outside the code."
    # Then we run the code.
    
    # But what if the task is "Hello world"? The code would be `print("Hello world")`.
    # This is safe.
    
    # Let's try this:
    prompt = "Write a Python script that solves the following problem. The script must print the answer to stdout. Do not include any explanation, only the code. If the problem is simple, still write the code.\n\nProblem:\n" + task
    
    try:
        reply = env.small(prompt)
        code = extract(reply)
        result = env.python(code)
        if result["stderr"]:
            # If there's an error, maybe the code was wrong.
            # Try to get a direct answer?
            # Or try a different prompt.
            # But we have limited calls.
            # Let's try a fallback: ask for a direct answer.
            prompt2 = task + "\n\nSolve the problem and return ONLY the answer. Do not explain."
            return env.small(prompt2)
        else:
            return result["stdout"].strip()
    except Exception as e:
        # Fallback to direct answer
        prompt2 = task + "\n\nSolve the problem and return ONLY the answer. Do not explain."
        return env.small(prompt2)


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
