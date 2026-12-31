
import re
import sys

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts: raise ValueError("no file in the reply")
    # Reconstruct the full block from the first split
    full_block = (FENCE + "python").join(parts).rsplit(FENCE, 1)[0]
    # Also try individual blocks if the full one fails
    blocks = [full_block] + [p.split(FENCE, 1)[0] for p in parts]
    
    for b in blocks:
        try: compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError): continue
        if "def solve" in b and "def improve" in b: return b
    # If no valid file found with both functions, return the first syntactically valid block
    # or the full block if it's the only one that looks like code, even if it misses functions (unlikely)
    return full_block

def solve(task, env):
    """Answer one task. Return the answer as a string."""
    
    # Strategy:
    # 1. Construct a prompt that asks the small model to write a Python script.
    # 2. The script must solve the specific task provided in the prompt.
    # 3. The script must print ONLY the final answer.
    # 4. The prompt should explicitly warn against markdown formatting in the output of the script,
    #    and ask for the script to be enclosed in a code block for extraction, but the script itself
    #    must not print markdown.
    # 5. We handle extraction carefully.
    
    prompt = (
        "Write a Python program to solve the following problem. "
        "The program must print ONLY the final answer to stdout. "
        "Do not print any text, explanations, markdown, or code blocks. "
        "If the answer is a number, print the number. If it is a fraction, print 'numerator/denominator'. "
        "If it is a string, print the string. "
        "Use the standard library only. "
        "Problem:\n" + task + "\n\nWrite the code now:"
    )
    
    # Call the small model
    reply = env.small(prompt, max_tokens=350)
    
    try:
        code = extract(reply)
        result = env.python(code, stdin="")
        
        if result["stdout"]:
            return result["stdout"].strip()
        
        # If stdout is empty, check stderr for errors to understand what went wrong
        if result["stderr"]:
            # If it's a syntax error or something, we might return the error or try to parse it.
            # However, the goal is to return the answer. If we can't run it, we return the error string
            # so the next version can learn. But ideally, we want to avoid this.
            return result["stderr"].strip()
            
        return "" # Should not happen if code runs
        
    except Exception as e:
        return f"Extraction Error: {str(e)}"

def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    
    # Identify failures
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(f"TASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}\n" for r in wrong)
    
    # Construct a prompt for the big model to rewrite the agent
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nANALYSIS:\n"
        "1. The small model often fails to generate valid Python code or includes markdown in the code block.\n"
        "2. The extraction logic needs to be robust against markdown and partial code.\n"
        "3. The prompt to the small model must be extremely clear: 'Print ONLY the answer', 'No markdown in output', 'Enclose code in ```python ... ```'.\n"
        "4. The extraction function should try to find the code block and extract it, then compile it.\n"
        "5. If the small model generates code that prints the answer correctly, the solve() function just runs it.\n"
        "6. Ensure the extracted code contains both 'def solve' and 'def improve' so it can be re-run as a program.\n"
        "7. If the code generation fails, the agent should try to generate a simpler, more robust prompt or code structure.\n\n"
        "INSTRUCTIONS FOR REWRITE:\n"
        "1. Update `solve()` to use a prompt that explicitly asks for a Python script enclosed in markdown code blocks.\n"
        "2. The prompt must instruct the model to print ONLY the final answer, with no extra text.\n"
        "3. Update `extract()` to be more robust: look for ```python ... ``` blocks, strip them, and try to compile.\n"
        "4. Ensure the extracted code is a valid full script with `def solve` and `def improve`.\n"
        "5. If the small model fails to generate code, `solve()` should return a clear error message.\n"
        "6. Update `improve()` to analyze the failures and guide the next generation.\n"
        "Reply with the complete new file in one ```python code block."
    )
    
    reply = env.big(prompt)
    return extract(reply)
