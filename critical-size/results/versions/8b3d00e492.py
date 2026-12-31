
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
    The small model is bad at math and spelling, but good at Python.
    Strategy: Ask the small model to write a Python script to solve the task, 
    then execute it. If it fails or doesn't provide code, fallback to direct answer.
    """
    system_prompt = (
        "You are a helpful assistant that solves tasks by writing Python code. "
        "If the task requires calculation, logic, or string manipulation, write a Python script. "
        "The script must print the final answer to stdout. "
        "Wrap the code in ```python blocks. If you cannot write code, just provide the answer."
    )
    
    # Attempt 1: Generate a Python solution
    response = env.small(task, system=system_prompt)
    
    if "```python" in response:
        try:
            code = response.split("```python")[1].split("```")[0].strip()
            res = env.python(code)
            if res["stdout"]:
                return res["stdout"].strip()
        except Exception:
            pass
    
    # Attempt 2: If code failed or wasn't provided, try to refine the prompt for a direct answer
    # but since we have 3 calls, let's try to ask for a "thought process" then answer.
    response2 = env.small(f"Solve this task step by step and provide the final answer at the end: {task}")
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
        "Consider adding error handling, multi-step reasoning, or better prompt engineering "
        "for the small model. Ensure the agent remains robust to unseen task types.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
