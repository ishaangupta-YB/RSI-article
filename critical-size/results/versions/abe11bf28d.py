
FENCE = "`"
def extract(reply):
    """Find the python code block in the reply."""
    if not reply:
        raise ValueError("Empty reply")
    # Try to find a block starting with ```python or just ```
    idx = reply.find(FENCE + "python")
    if idx == -1:
        idx = reply.find(FENCE)
    
    if idx == -1:
        raise ValueError("No code block found")
    
    start = idx
    end = reply.find(FENCE, start)
    if end == -1:
        raise ValueError("No closing fence found")
    end += 3 # Include the closing backticks
    
    code = reply[start:end]
    try:
        compile(code, "agent.py", "exec")
    except SyntaxError:
        pass # Fallback to just returning the last part if syntax error
    return code

def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Check for simple arithmetic or counting tasks first using the small model's ability to write code
    # The small model is reliable at writing short Python programs.
    
    # Heuristic: If the task looks like a math/coding problem, try to solve it with Python.
    # If it looks like a text transformation, try to solve it with Python.
    # Only fall back to asking the model for the answer if Python parsing fails or is obviously not applicable.
    
    # Attempt 1: Use Python to solve logical/math puzzles.
    # We construct a Python script that attempts to solve the problem.
    # Since we don't know the exact logic, we use the small model to generate the logic, then execute it.
    
    # However, the small model is unreliable at mental arithmetic and spelling. 
    # But it is decent at writing short Python programs.
    # So the strategy is: Ask the small model to write a Python solution for the task, then run that code.
    
    # Construct a prompt for the small model to generate a solver.
    prompt_small = f"Write a short python script that solves the following problem and prints the answer. Do not output anything else. The problem is: {task}"
    
    # We are allowed 3 calls to small.
    # Let's try to generate code.
    try:
        code_gen = env.small(prompt_small)
        # Extract code from the response
        # The small model might not use the exact fence format, but usually just code or text.
        # We try to find lines starting with def or import.
        lines = code_gen.split('\n')
        solver_code = []
        for line in lines:
            stripped = line.strip()
            if stripped.startswith('def ') or stripped.startswith('import ') or stripped.startswith('from ') or stripped.startswith('print('):
                solver_code.append(line)
        
        if len(solver_code) > 0:
            # Join and execute
            full_code = '\n'.join(solver_code)
            # Add a check to ensure it prints
            if 'print' not in '\n'.join(solver_code):
                full_code = full_code + '\nprint("No solution found")'
            
            result = env.python(full_code)
            if "stdout" in result and result["stdout"]:
                # Clean up the output
                out = result["stdout"].strip()
                # If the model printed extra text, we might need to parse it.
                # But often it's just the number or string.
                # If it's a fraction, we need to handle it.
                # Let's return the stdout as is, assuming the code prints the final answer.
                return out
    
    except Exception:
        pass
    
    # Fallback: Ask the model directly.
    # This is risky for math/spelling, but necessary if code generation fails.
    prompt_direct = f"Answer the following task concisely: {task}"
    return env.small(prompt_direct)

def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    # Analyze the report to understand failures.
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    # The previous version had a very naive extract function and a simple solve that just asked the small model for the answer.
    # The failures were in math (dice, swaps) and text processing (Caesar, counting).
    # The small model is bad at math/spelling but good at writing code.
    # The new strategy in solve() is to ask the small model to WRITE A PYTHON SCRIPT to solve the task, then execute that script.
    # This leverages the small model's strength (writing code) and bypasses its weakness (doing the math/logic itself).
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file.\n"
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version will be tested on unseen tasks.\n"
        "You may change improve(). Keep both functions and their arguments.\n\n"
        "TOOLS:\n"
        "- env.small(prompt, ...): Returns text from a small, fast, weak LM. At most 3 calls per task, 400 tokens. Unreliable at math/spelling, decent at writing Python code.\n"
        "- env.python(code, ...): Runs Python code. Standard library only.\n"
        "- env.big(prompt, ...): Large model. Only use in improve().\n"
        "- env.trial(source): Runs a candidate file on 10 tasks.\n"
        "- env.doc: Available documentation.\n\n"
        "CURRENT STRATEGY ANALYSIS:\n"
        "The previous version simply asked the small model for the answer. This failed on math and text tasks because the small model is bad at those.\n"
        "New Strategy:\n"
        "1. In solve(), detect if the task can be solved by a program (most logic/math tasks).\n"
        "2. Ask the small model to write a Python script that solves the task.\n"
        "3. Execute that script using env.python() to get the answer.\n"
        "4. Only fall back to asking the model directly if code generation fails.\n\n"
        "YOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    
    return extract(env.big(prompt))
