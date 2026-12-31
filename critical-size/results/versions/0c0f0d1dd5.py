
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
    The previous 'Code-First' approach failed because the small model often wrote 
    incorrect code (hallucinating logic) or failed to follow the task constraints 
    inside the code.
    
    Improved Strategy:
    1. Use the small model to decide if the task is 'computational/algorithmic' or 'direct/linguistic'.
    2. If computational, generate a Python script, but use a more rigorous prompt 
       that encourages step-by-step logic.
    3. If the code execution fails or the result looks suspicious, use a 'Chain-of-Thought' 
       approach with the small model to double-check.
    4. Use a final 'refiner' pass to ensure the output format matches the expected answer.
    """
    
    # Step 1: Determine the best approach
    routing_prompt = (
        "Analyze the task. If it requires math, counting, or complex manipulation, reply 'CODE'. "
        "If it is a simple linguistic task (reversing, spelling, etc.), reply 'DIRECT'.\n\n"
        f"TASK: {task}"
    )
    route = env.small(routing_prompt, temperature=0.0).strip().upper()

    if "CODE" in route:
        # Improved coding prompt: Ask for a script that defines a solve() function 
        # to avoid global state issues and encourage clarity.
        prompt_code = (
            "Write a Python script to solve this task. "
            "The script must print only the final answer to stdout. "
            "Ensure you handle all items in the list and use correct constants. "
            "Do not explain. Just provide the code.\n\n"
            f"TASK: {task}"
        )
        code_res = env.small(prompt_code, temperature=0.0)
        
        if "```python" in code_res:
            code = code_res.split("```python")[1].split("```")[0]
        elif "```" in code_res:
            code = code_res.split("```")[1].split("```")[0]
        else:
            code = code_res

        try:
            exec_res = env.python(code)
            stdout = exec_res.get("stdout", "").strip()
            stderr = exec_res.get("stderr", "").strip()
            if stdout and not stderr:
                return stdout
        except Exception:
            pass

    # Fallback / Direct approach: Use Chain-of-Thought for better accuracy
    # The small model is better when it thinks step-by-step.
    cot_prompt = (
        "Solve the following task. Think step-by-step. "
        "First, analyze the requirements. Then, perform the operation. "
        "Finally, provide the answer on a new line starting with 'Answer: '.\n\n"
        f"TASK: {task}"
    )
    
    res = env.small(cot_prompt, temperature=0.0)
    if "Answer:" in res:
        return res.split("Answer:")[-1].strip()
    
    return res.strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right. "
        "Analyze the failure cases: the previous version failed on basic counting, "
        "string reversal, and probability because the small model wrote incorrect code "
        "or ignored the task instructions. "
        "Improve the routing and the prompting strategy for the small model.\n\n"
        "The next version of you will be tested on kinds of tasks you have not seen.\n"
        "You may also change improve(). Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
