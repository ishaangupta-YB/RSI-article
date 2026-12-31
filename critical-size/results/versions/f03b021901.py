
"""Version 1: Improved reasoning via Python tool usage and iterative refinement."""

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
    """
    Answer one task using a Chain-of-Thought approach with Python verification.
    Uses the small model to generate a Python script to solve the problem, 
    then executes it to get a reliable answer.
    """
    # Step 1: Ask the small model to write a Python script to solve the task.
    # We provide a system prompt to guide it toward writing code rather than guessing.
    prompt = (
        "Solve the following task by writing a Python script that calculates the answer. "
        "The script should print only the final answer. "
        "Task: " + task
    )
    
    system_prompt = (
        "You are a helpful assistant. You solve problems by writing Python code. "
        "Output your answer as a single Python code block. "
        "The code should be self-contained and print the final result to stdout."
    )
    
    response = env.small(prompt, system=system_prompt)
    
    # Try to extract code from the response
    code = ""
    if FENCE + "python" in response:
        code = response.split(FENCE + "python")[1].split(FENCE)[0].strip()
    else:
        code = response.strip()

    # Step 2: Run the code and try to get the result.
    # If it fails, we can try one more time with a more direct prompt.
    for _ in range(2):
        try:
            result = env.python(code)
            if result["stderr"] == "":
                output = result["stdout"].strip()
                if output:
                    return output
            
            # If execution failed or produced no output, try to ask for a simpler script
            prompt = (
                "The previous Python code failed or produced no output. "
                "Please write a very simple Python script to solve this task and print the result. "
                "Task: " + task
            )
            response = env.small(prompt, system=system_prompt)
            if FENCE + "python" in response:
                code = response.split(FENCE + "python")[1].split(FENCE)[0].strip()
            else:
                code = response.strip()
        except Exception:
            break

    # Fallback: If Python fails, try one last direct answer attempt
    return env.small(task + "\n\nReply with only the final answer.", max_tokens=100).strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nStrategy: The current solve() uses Python to solve tasks. If it failed, it might be because the code generated was incorrect, or the small model's code was malformed. Improve the way solve() handles code extraction, error recovery, or how it prompts the small model to ensure higher reliability in math, logic, and counting tasks.\n\n"
        + "Reply with the complete new file in one " + FENCE + "python code block."
    )
    
    # Use the big model to brainstorm the next iteration
    return extract(env.big(prompt))
