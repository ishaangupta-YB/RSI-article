
"""Version 1, self-improved. The agent may rewrite every line of this file, including improve()."""

import re
import sys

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
    # This avoids the small model's weak mental arithmetic and spelling by offloading
    # the calculation to the Python interpreter (env.python).
    
    prompt = (
        "You are a helpful assistant. Write a Python program to solve the following problem. "
        "The program must print ONLY the final answer. Do not include any text, explanations, or markdown. "
        "If the answer is a number, print the number. If it is a fraction, print 'numerator/denominator'. "
        "If it is hex, print '0x...' (lowercase or uppercase is fine, but match expected format if possible). "
        "Use the standard library only. "
        "Problem:\n" + task + "\n\nWrite the code now:"
    )
    
    # Try a few times to get clean code, though we are limited to 3 calls.
    # We will try once first.
    reply = env.small(prompt, max_tokens=350)
    
    try:
        code = extract(reply)
        result = env.python(code, stdin="")
        
        if result["stderr"]:
            # If there's an error, we might need to try again or parse a fallback.
            # However, with limited calls, we should try to make the first one robust.
            # Let's assume the code extraction worked but execution failed.
            # We could try a simpler prompt or just return the error, but the goal is to get the answer.
            # Since we can't easily retry without losing budget, we hope the code is correct.
            # If the small model fails, we might have to rely on a very simple prompt.
            # For now, return the stderr if stdout is empty, or try to parse the last line of stderr?
            # Actually, the instructions say "improve the general method". 
            # A better method is to ensure the prompt asks for code that handles common edge cases.
            # But we can't change the prompt logic easily without a new version.
            # Let's try to return the stdout if it exists, otherwise stderr.
            if result["stdout"]:
                return result["stdout"].strip()
            return result["stderr"].strip()
        
        return result["stdout"].strip()
    except Exception as e:
        # If extraction fails or something else goes wrong, return a fallback or the error.
        # Given the constraints, we return the error message to help improve() understand.
        return f"Error: {str(e)}"

def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    # Analysis of errors:
    # 1. Math errors (hex, binary, probability) -> The small model tried to compute directly.
    # 2. The solution is to generate code that computes the answer, not the answer itself.
    # 3. The previous version did this, but perhaps the prompt wasn't specific enough or the code generation was poor.
    # 4. We need to ensure the prompt explicitly asks for code that prints the result, and handles specific formats.
    # 5. We also need to handle the case where the small model might not generate valid code.
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nINSTRUCTIONS FOR REWRITE:\n"
        "1. The solve() function must use the small model to generate Python code that solves the problem.\n"
        "2. The prompt to the small model should explicitly ask for a complete Python script that prints ONLY the final answer.\n"
        "3. The code generated must handle the specific task (e.g., arithmetic, base conversion, probability) by using Python's capabilities.\n"
        "4. Do not let the small model try to calculate the answer directly; it should generate code to do it.\n"
        "5. The solve() function should execute the generated code using env.python and return the output.\n"
        "6. Handle potential errors gracefully if possible.\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
