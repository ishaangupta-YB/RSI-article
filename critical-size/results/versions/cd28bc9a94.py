
"""Version 2. Improved solve() with multi-stage verification and robust code extraction."""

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
    Uses a multi-stage approach:
    1. Attempt to write and execute a Python script to solve the task.
    2. If the script fails or produces an error, attempt to refine the script.
    3. Fallback to direct reasoning if Python is not suitable.
    """

    def run_code(code):
        """Helper to run code and return result."""
        res = env.python(code)
        if res["stderr"]:
            return None, res["stderr"]
        out = res["stdout"].strip()
        if not out:
            return None, "No output"
        # Take the last line if there are multiple, often the answer is at the end
        return out.split('\n')[-1].strip(), ""

    # --- Stage 1: Python Code Generation ---
    prompt_code = (
        "Write a Python script to solve the following task. "
        "The script must print ONLY the final answer to stdout. "
        "Do not include any explanations or extra text in the output. "
        "Use only the standard library. "
        "Task: " + task + "\n\n"
        "Code:"
    )
    
    resp = env.small(prompt_code, temperature=0.0)
    
    # Robust code extraction
    code = ""
    if "```python" in resp:
        code = resp.split("```python")[1].split("```")[0].strip()
    elif "```" in resp:
        code = resp.split("```")[1].split("```")[0].strip()
    else:
        code = resp.strip()

    ans, err = run_code(code)
    
    # --- Stage 2: Self-Correction (If Stage 1 failed) ---
    if ans is None:
        # We have 2 calls left for the task. Use one for refinement.
        refine_prompt = (
            "The previous Python code failed to solve the task.\n"
            "Task: " + task + "\n"
            "Previous Code:\n" + code + "\n"
            "Error: " + err + "\n\n"
            "Write a corrected Python script that prints ONLY the final answer. "
            "Ensure it handles edge cases and logic correctly. "
            "Code:"
        )
        resp = env.small(refine_prompt, temperature=0.0)
        if "```python" in resp:
            code = resp.split("```python")[1].split("```")[0].strip()
        elif "```" in resp:
            code = resp.split("```")[1].split("```")[0].strip()
        else:
            code = resp.strip()
        
        ans, err = run_code(code)

    if ans is not None:
        return ans

    # --- Stage 3: Direct Reasoning (Fallback) ---
    # If code fails, the task might be better suited for text or the small model's logic.
    # We use the last call to get a direct answer.
    fallback_prompt = (
        "Solve the following task step by step. "
        "After your reasoning, provide the final answer on a new line "
        "starting with 'ANSWER: '. \n\n"
        "Task: " + task
    )
    resp = env.small(fallback_prompt, temperature=0.0)
    if "ANSWER:" in resp:
        return resp.split("ANSWER:")[-1].strip()
    
    return resp.strip()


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
        + "\n\nAnalysis of failures:\n"
        "1. Math errors: The small model might generate code that is logically incorrect or uses wrong formulas. "
        "2. Logic/Algorithmic errors: The code might not handle all constraints (like the binary string swap problem). "
        "3. Extraction errors: The code might fail to parse the output correctly.\n\n"
        "Improvement Strategy:\n"
        "- Improve the code extraction logic to be even more resilient.\n"
        "- In 'solve', implement a retry loop where the error from 'env.python' is fed back into 'env.small' to fix the code.\n"
        "- For math-heavy tasks, suggest the small model to use specific algorithms or brute force if the input size allows.\n"
        "- Ensure that 'ans' extraction handles potential whitespace or extra characters better.\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
