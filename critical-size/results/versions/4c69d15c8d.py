
"""Version 1. Improved solve() to use Python code execution for reasoning and math."""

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
    Answer one task. Uses a multi-step approach:
    1. Ask the small model to write a Python script to solve the problem.
    2. Execute the script.
    3. If it fails or doesn't produce a clear answer, try to refine.
    """
    
    # Strategy: Small model is decent at writing Python. 
    # We'll prompt it to write a script that prints the final answer.
    prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task. The script must print only the final answer "
        "to stdout. Use the standard library. If the task involves math, calculate it exactly. "
        "If it involves counting or logic, implement the logic in Python. "
        "Final answer should be just the result (e.g., '12', '1/60', or '0xcd898567').\n"
        "Write only the code inside a ```python block."
    )
    
    try:
        # Attempt 1: Generate and run code
        reply = env.small(prompt)
        code = extract(reply)
        result = env.python(code)
        
        if result["stderr"] == "":
            ans = result["stdout"].strip()
            if ans:
                return ans
        
        # Attempt 2: If code failed, try a direct answer (fallback)
        # This handles cases where the small model is better at direct answering than coding.
        fallback_prompt = f"{task}\n\nReply with only the final answer."
        return env.small(fallback_prompt).strip()

    except Exception:
        # Final fallback: direct question
        return env.small(task + "\n\nReply with only the final answer.").strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:5]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nImprove the solve() function. The current version uses Python execution to handle complex math/logic. "
        "Enhance the prompting or the error handling to make it more robust. "
        "For example, ensure it handles different formats or provides better instructions to the small model. "
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
