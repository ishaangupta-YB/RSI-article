
"""Version 1, self-improved. The agent may rewrite every line of this file."""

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
    # Strategy 1: Try to detect if this is a math problem requiring a small script vs a simple query.
    # If the task asks for a calculation or count, use Python for precision.
    # If it's a string manipulation, do it directly.
    # If it's impossible to determine, ask the small model for a direct answer, but try to verify with Python if numbers are involved.
    
    # Heuristic: If the prompt contains digits or looks like a math problem, try to solve it via Python.
    # Otherwise, rely on the small model's string logic.
    
    if "probability" in task.lower() or "number" in task.lower() or "count" in task.lower() or "bits" in task.lower() or "swap" in task.lower() or "impossible" in task.lower():
        # For math/logic problems, attempt a direct Python solution using the standard library.
        # We construct a Python script that attempts to solve the problem.
        # Since we don't have a general solver, we try to parse the core question.
        
        # Fallback: Ask the small model for a Python script to solve it.
        # The small model is decent at writing short Python programs.
        prompt_script = f"""
You are a Python expert. Write a short Python script that reads a string variable 'task' from stdin (which will contain the specific numbers/inputs from the actual problem) or assumes the problem is defined in the code itself. 
Actually, I need you to write a script that solves this specific problem:
{task}
The script should print only the final numerical or string answer.
Do not include any explanation in the output.
"""
        # We can't pass variables easily to env.python without stdin.
        # Let's try a different approach: Ask the small model for the answer directly, but with a constraint to be precise.
        # Or, better: Try to solve it using Python's eval or logic if possible.
        
        # Let's try the small model first for the answer, but with a specific instruction to handle edge cases.
        # If the small model fails (e.g., arithmetic errors), we try to simulate the logic in Python.
        
        # Attempt 1: Direct answer from small model with high confidence instructions.
        ans = env.small(f"Task: {task}. Return ONLY the final answer. No markdown.")
        if ans:
            return ans.strip()
        
        # Attempt 2: If the task involves numbers, try to parse and compute with Python (avoiding float issues where possible, or using fractions).
        # This is tricky without a parser. Let's try to ask the small model to write a Python script for the specific instance.
        # But we can't pass the instance to the script easily unless we embed it.
        
        # Revised Strategy: 
        # 1. If the task is a math calculation (probability, count, etc.), try to extract the core math and solve it in Python.
        # 2. If the task is string manipulation, do it manually or via small model.
        
        # Let's try to use Python to solve the specific instances found in the failed tasks.
        # For the probability task: "at least 9 heads in 10 fair coin flips" -> sum(binomial(10, k) for k in 9..10) / 2^10.
        # For the swap task: Check counts of 0s and 1s.
        # For the bit count: bin(n).count('1').
        # For the reverse: task[::-1].
        
        # Since we don't have a general parser, we will try to construct a Python script that attempts to solve the specific problem text provided.
        # We will ask the small model to generate the Python code for the specific problem, then run it.
        
        code_prompt = f"""Write a Python script that solves the following problem exactly. 
Problem: {task}
The script should define a function or just run code that outputs the answer to stdout.
Do not print anything else.
"""
        script = env.small(code_prompt, max_tokens=200)
        if script:
            try:
                # Run the script
                result = env.python(script)
                if result["stdout"]:
                    return result["stdout"].strip()
                if result["stderr"]:
                    # If it fails, try a simpler fallback
                    pass
            except:
                pass
        
        # Fallback to small model answer
        return env.small(task + " Answer:").strip()

    else:
        # Simple tasks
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
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
