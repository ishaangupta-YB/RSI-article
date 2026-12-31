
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
    The strategy is to use the small model to write a Python script, 
    execute it, and if it fails or looks wrong, try a second attempt.
    We use a more robust prompt to ensure the small model focuses on accuracy.
    """
    
    def get_code(prompt):
        reply = env.small(prompt, temperature=0.0)
        if "```python" in reply:
            return reply.split("```python")[1].split("```")[0]
        if "```" in reply:
            return reply.split("```")[1].split("```")[0]
        return reply

    # Prompt for a precise Python script.
    # We explicitly tell it to avoid common pitfalls (like off-by-one errors or base conversion mistakes).
    system_prompt = (
        "You are a precise Python programmer. Solve the task by writing a script that prints the exact answer. "
        "Ensure the logic is robust and handles edge cases. Print ONLY the result."
    )
    
    prompt = f"Task: {task}\n\nWrite a Python script to solve this. Print only the final answer."
    
    code = get_code(env.small(prompt, system=system_prompt))
    
    try:
        res = env.python(code)
        if res["stderr"]:
            # Attempt to fix the code based on the error
            fix_prompt = f"The code failed with error: {res['stderr']}\nOriginal code:\n{code}\n\nFix the code and print only the result."
            code = get_code(env.small(fix_prompt, system=system_prompt))
            res = env.python(code)
        
        if res["stdout"]:
            return res["stdout"].strip()
    except Exception:
        pass

    # Final fallback: If code fails, ask the small model for a direct answer.
    return env.small(f"{task}\n\nProvide only the final answer.", temperature=0.0).strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:5]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right. "
        "The core strategy is to use env.small to generate Python code, as the small model is better at coding than arithmetic.\n"
        "Improve the prompting of the small model, the error recovery, or the fallback logic.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
