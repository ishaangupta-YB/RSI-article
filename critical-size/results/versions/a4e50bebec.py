
FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]


def solve(task, env):
    """
    Answer one task using a robust Code-Interpreter loop.
    The small model is weak at mental math and logic but good at Python.
    We encourage it to use a 'think-then-code' approach.
    """

    system_prompt = (
        "You are an expert Python programmer. Your goal is to solve the user's task "
        "by writing a script that prints the final answer to stdout. "
        "Follow these rules:\n"
        "1. Analyze the problem carefully. If it's a math or logic problem, use Python to simulate or calculate it.\n"
        "2. If the task is a cipher or text manipulation, write a script to solve it.\n"
        "3. Ensure the final answer is the ONLY thing printed to stdout.\n"
        "4. Do not explain your code in the output; just print the result."
    )

    # We use a loop to allow the model to fix its own code based on execution errors.
    current_prompt = f"Task: {task}\n\nWrite a Python script to solve this. Print only the final answer."
    
    for attempt in range(3):
        code_reply = env.small(current_prompt, system=system_prompt)
        
        # Extract code from markdown if present
        if FENCE + "python" in code_reply:
            code = code_reply.split(FENCE + "python")[1].split(FENCE)[0]
        elif FENCE in code_reply:
            code = code_reply.split(FENCE)[1].split(FENCE)[0]
        else:
            code = code_reply

        # Clean up potential leading/trailing whitespace or common LLM artifacts
        code = code.strip()
        if code.startswith("```"): # fallback cleanup
            code = code.strip("`").strip()

        try:
            result = env.python(code)
            stdout = result.get("stdout", "").strip()
            stderr = result.get("stderr", "").strip()
            
            if stdout and not stderr:
                return stdout
            
            # If there is an error or no output, feed it back to the model
            error_msg = stderr if stderr else "The code executed but produced no output."
            current_prompt = (
                f"The previous code failed:\n{code}\n\nError:\n{error_msg}\n\n"
                f"Please fix the code to solve the task: {task}\n"
                "Print only the final answer."
            )
        except Exception as e:
            current_prompt = f"An unexpected error occurred: {str(e)}\nFix the code for: {task}"

    # Final fallback: ask the model for a direct answer if code attempts fail
    return env.small(f"{task}\n\nProvide only the final answer as a string.", system="Answer the question concisely.")


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:5]
    cases = "\n\n".join(
        f"TASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}\nERROR: {r.get('error', 'None')}" 
        for r in wrong
    )
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "The current version uses a code-execution loop, but it may need better prompting, "
        "better extraction of code, or a more robust retry mechanism.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    
    return extract(env.big(prompt))
