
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
    Answer one task. 
    Strategy:
    1. Force the small model to write a Python script for almost everything.
    2. Use a strict system prompt to avoid conversational filler.
    3. If Python fails or is missing, try a direct answer with a 'thought' step.
    """
    system_prompt = (
        "You are a Python expert. Solve the user's task by writing a Python script. "
        "The script must calculate the answer and print ONLY the final result to stdout. "
        "Do not include explanations in the output. "
        "Wrap the code in ```python blocks. "
        "For probability tasks, use fractions. For hex tasks, use hex()."
    )
    
    # Attempt 1: Generate a Python solution
    response = env.small(task, system=system_prompt)
    
    if "```python" in response:
        try:
            # Extract code block
            code = response.split("```python")[1].split("```")[0].strip()
            res = env.python(code)
            stdout = res.get("stdout", "").strip()
            if stdout:
                # Handle cases where model might print "The answer is X"
                # Try to extract the last line or a number/fraction/hex
                lines = stdout.split('\n')
                return lines[-1].strip()
        except Exception:
            pass
    
    # Attempt 2: If code failed or wasn't provided, ask for a direct answer.
    # We use a prompt that encourages thinking but requests a clean final answer.
    prompt2 = (
        f"Solve the following task. Think step-by-step, then provide the final answer "
        f"on the very last line starting with 'Final Answer: '.\n\nTask: {task}"
    )
    response2 = env.small(prompt2)
    
    if "Final Answer:" in response2:
        return response2.split("Final Answer:")[-1].strip()
    
    return response2.strip().split('\n')[-1]

def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:5]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "The current version uses a 'Code-Execute' loop via env.python() because the small model "
        "is unreliable at mental arithmetic and spelling but decent at Python.\n\n"
        "Goal: Improve the general method in solve() to handle a wider variety of tasks. "
        "The small model often fails at simple logic (like the sister/brother riddle) or "
        "formatting. Ensure the prompt forces the small model to use Python for logic and math. "
        "Improve extraction of the final answer from stdout.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
