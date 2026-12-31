
"""Version 2. Improved solve() by implementing a multi-stage reasoning process: 
1. Chain-of-thought prompting for the small model.
2. A robust Python execution loop that handles code extraction and error feedback.
3. A fallback to direct answering if code fails.
4. Improved handling of math/logic via explicit Python simulation."""

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts: 
        # Fallback for simple code blocks
        if "```python" in reply:
            return reply.split("```python")[1].split("```")[0].strip()
        return reply.strip()
    
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try: 
            compile(b, "agent.py", "exec")
            if "def solve" in b and "def improve" in b: return b
        except: continue
    return blocks[0]

def solve(task, env):
    """
    Answer one task using a robust Python-centric approach.
    The strategy is to force the small model to think step-by-step and then 
    convert that thinking into a verifiable Python script.
    """
    
    # Strategy 1: Generate a Python script.
    # We ask for a script that simulates the logic or performs the calculation.
    prompt = (
        f"Task: {task}\n\n"
        "To solve this, write a Python script. "
        "The script should: \n"
        "1. Define the logic or variables mentioned in the task.\n"
        "2. Perform the necessary calculations or transformations.\n"
        "3. Print ONLY the final answer to stdout.\n"
        "If the answer is a fraction, print it as 'a/b'. "
        "If the answer is a hex value, print it as '0x...'. "
        "If the answer is a word, print just the word.\n"
        "Use the standard library."
    )

    last_error = ""
    for attempt in range(3):
        if attempt > 0:
            prompt = (
                f"The previous Python code failed.\n"
                f"Error: {last_error}\n"
                f"Task: {task}\n"
                "Please rewrite the Python script to fix the error. "
                "Ensure it prints ONLY the final answer to stdout."
            )
        
        res = env.small(prompt, temperature=0.0)
        
        # Robust code extraction
        code = res
        if "```python" in res:
            code = res.split("```python")[1].split("```")[0].strip()
        elif "```" in res:
            code = res.split("```")[1].split("```")[0].strip()
        
        # Clean up common issues (indents, etc)
        code = code.strip()
        
        # Run the code
        run = env.python(code)
        
        if not run["stderr"]:
            stdout = run["stdout"].strip()
            if stdout:
                # Basic validation: if it's a very long string, it might be the whole thought process.
                # But usually, the model follows instructions.
                return stdout
        else:
            last_error = run["stderr"]

    # Strategy 2: If code fails, try a "Chain of Thought" direct answer.
    # We ask the small model to think through the problem step by step and then give the answer.
    cot_prompt = (
        f"Task: {task}\n\n"
        "Think step by step about this task. "
        "After your reasoning, provide the final answer on a new line "
        "starting with 'Final Answer: '."
    )
    res = env.small(cot_prompt, temperature=0.0)
    if "Final Answer:" in res:
        return res.split("Final Answer:")[-1].strip()
    
    # Final Fallback: Just return the small model's raw response (cleaned)
    return res.strip()

def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file.\n"
        "The small model is weak at reasoning, math, and following complex instructions, "
        "but it can write Python. The current version uses Python to solve tasks.\n\n"
        "Improve the `solve` function to be more resilient. Consider:\n"
        "1. Better prompt engineering for the small model (e.g., requesting specific output formats).\n"
        "2. More robust code extraction and error handling.\n"
        "3. A better fallback mechanism when code execution fails.\n"
        "4. Handling edge cases like fractions, hex, or specific string formats.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
