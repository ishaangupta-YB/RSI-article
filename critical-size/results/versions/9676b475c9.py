
"""Version 1. Improved solve() using a Chain-of-Thought and Python verification loop."""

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
    Answer one task using a multi-step reasoning process.
    1. Use small model to generate a Python script to solve the task.
    2. Run the script.
    3. If it fails or looks wrong, try to fix it.
    4. If it's a logic/riddle task, use a CoT prompt.
    """
    
    # Strategy 1: Try to solve via Python code (best for math, counting, and algorithmic tasks)
    code_prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task. "
        "The script should print the final answer as its only output. "
        "Use only standard library. Ensure the logic is robust."
    )
    
    # We have 3 calls to small. We use 1 for code generation, 1 for execution/fix.
    # But we also need to handle non-code tasks.
    
    # Attempt 1: Generate and run code
    code_res = env.small(code_prompt)
    try:
        # Try to extract code from small's response if it wrapped it
        if "```python" in code_res:
            code_res = code_res.split("```python")[1].split("```")[0].strip()
        elif "```" in code_res:
            code_res = code_res.split("```")[1].split("```")[0].strip()
            
        run = env.python(code_res)
        if run["stderr"] == "" and run["stdout"].strip():
            ans = run["stdout"].strip().split('\n')[0]
            # Basic verification: if it's a number, check if it's plausible (not useful here, but placeholder)
            return ans
    except:
        pass

    # Attempt 2: If code failed or wasn't appropriate, use Chain-of-Thought
    # We use the remaining calls to perform reasoning.
    cot_prompt = (
        f"Task: {task}\n\n"
        "Step-by-step reasoning:\n"
        "1. Analyze the question carefully.\n"
        "2. Break it down into components.\n"
        "3. Perform calculations or logical deductions.\n"
        "4. Provide the final answer in the very last line, preceded by 'Final Answer: '."
    )
    
    cot_res = env.small(cot_prompt)
    if "Final Answer:" in cot_res:
        return cot_res.split("Final Answer:")[-1].strip().strip('.\n ')
    
    # Fallback: Simple direct answer
    return env.small(task + "\n\nReply with only the final answer.")


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nImprove the 'solve' function. Current strategy is to try Python code first, then CoT. "
        "Consider how to better handle: 1. Extraction of code from the small model. "
        "2. Handling cases where the small model fails to output code or output is messy. "
        "3. Distinguishing between math/logic tasks and linguistic tasks. "
        "4. Improving the robustness of the 'Final Answer' extraction.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
