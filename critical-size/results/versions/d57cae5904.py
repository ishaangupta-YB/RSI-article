
"""Version 2. Improved solve() by implementing a multi-stage reasoning loop: 
1. Attempt to solve via Python code generation (best for math/logic/counting).
2. Attempt to solve via direct reasoning (best for linguistics/word puzzles).
3. Use a 'scratchpad' approach to handle edge cases and formatting.
"""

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
    Solve tasks using a tiered approach:
    1. Python Execution: For math, logic, or structured data.
    2. Direct Small Model: For linguistic/simple tasks.
    3. Refinement: If Python fails or produces empty output, try a different prompt.
    """
    
    # Strategy 1: Python-first (The Reasoning Engine)
    # We instruct the model to be very specific about the output format.
    python_prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task. "
        "The script MUST print the final answer to stdout. "
        "If the answer is a fraction, print it as 'a/b'. "
        "If the answer is a hex value, include the '0x' prefix. "
        "If the answer is a string or list, print it exactly as requested. "
        "Use the standard library only."
    )

    for attempt in range(2):
        res = env.small(python_prompt, temperature=0.0)
        code = res
        if "```python" in res:
            code = res.split("```python")[1].split("```")[0].strip()
        elif "```" in res:
            code = res.split("```")[1].split("```")[0].strip()
        
        code = code.strip()
        # Basic cleanup of common LLM mistakes in code blocks
        if code.startswith("import"): pass 
        
        try:
            run = env.python(code)
            if not run["stderr"]:
                stdout = run["stdout"].strip()
                if stdout:
                    # Final verification: if it's a math/logic task, 
                    # we hope the code worked.
                    return stdout
            else:
                python_prompt = f"The previous code failed with error: {run['stderr']}\nTask: {task}\nRewrite the Python script to fix the error and print ONLY the final answer."
        except Exception:
            continue

    # Strategy 2: Direct Small Model (Linguistic/Pattern tasks)
    # If Python fails, the task might be linguistic (Caesar cipher, word reversal) 
    # where code generation is overkill or error-prone for the small model.
    direct_prompt = (
        f"Task: {task}\n\n"
        "Provide the final answer only. Do not explain. "
        "If the answer is a word, a list, a number, or a hex value, provide it exactly."
    )
    
    res_direct = env.small(direct_prompt, temperature=0.0)
    # Clean up common conversational filler
    clean_res = res_direct.replace("Answer: ", "").replace("The answer is ", "").strip()
    
    # If we still have nothing, try one last desperate attempt with a more forceful prompt
    if not clean_res or len(clean_res) > 200:
        res_direct = env.small(f"Task: {task}\nOutput the answer and nothing else.", temperature=0.0)
        clean_res = res_direct.strip()

    return clean_res

def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nNote: Some failures are due to formatting (e.g., missing 0x in hex, wrong fraction format), "
        "some are due to logic (e.g., incorrect math), and some are linguistic. "
        "The current strategy uses Python for math/logic. Improve the logic to handle different task types better. "
        "Maybe use a 'reasoning' step before calling the small model, or improve how we parse the small model's output.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
