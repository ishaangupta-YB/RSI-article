
"""Version 1. Improved solve() to use Python for reasoning and math. 
The agent now uses a 'Chain of Thought' approach via Python execution to solve complex tasks."""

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
    """Answer one task. Use Python to handle math, logic, and bitwise operations."""
    # Step 1: Ask the small model to generate a Python script that solves the task.
    # We instruct it to print the final answer as the only stdout.
    prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task. "
        "The script should perform all necessary calculations, logic, or counting. "
        "The very last line of your script must be `print(answer)`, where `answer` is the final result. "
        "Do not include any other print statements or text. "
        "If the task asks for a fraction, print it as 'numerator/denominator'. "
        "If it asks for hex, print it as '0x...'. "
        "Return ONLY the python code inside a code block."
    )
    
    code_reply = env.small(prompt, temperature=0.0)
    
    # Try to extract and run the code.
    try:
        # Basic extraction if small model doesn't use fences correctly
        if "```python" in code_reply:
            code = code_reply.split("```python")[1].split("```")[0].strip()
        elif "```" in code_reply:
            code = code_reply.split("```")[1].split("```")[0].strip()
        else:
            code = code_reply.strip()
            
        result = env.python(code)
        if result["stderr"]:
            # If code fails, fallback to a direct question
            return env.small(f"Task: {task}\n\nReply with only the final answer.", temperature=0.0)
        
        ans = result["stdout"].strip()
        if ans:
            return ans
    except Exception:
        pass

    # Step 2: Fallback to direct small model if code generation fails
    return env.small(task + "\n\nReply with only the final answer.", temperature=0.0)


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
        + "\n\nStrategy: The current version uses a Python-execution strategy. If it failed, it might be because: "
        "1. The small model failed to write valid Python. "
        "2. The small model's Python code didn't handle edge cases (like bit depth or specific formats). "
        "3. The extraction logic is fragile. "
        "Improve the prompt to the small model or the robustness of the execution loop.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
