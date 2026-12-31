
"""Version 2. Improved solve() with a robust code-generation loop and a more intelligent fallback mechanism."""

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts: 
        # Fallback for different markdown styles
        if "```" in reply:
            parts = reply.split("```")[1:]
        else:
            raise ValueError("no file in the reply")
            
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try: 
            compile(b, "agent.py", "exec")
            if "def solve" in b and "def improve" in b: return b
        except (SyntaxError, ValueError): continue
    return blocks[0]

def solve(task, env):
    """
    Answer one task using a prioritized strategy:
    1. Python-first: Attempt to write a script that computes the answer.
    2. Reflection: If Python fails, analyze the error and try again.
    3. Small-model-first: If Python seems inappropriate (e.g., simple text manipulation), 
       ask the small model to reason first.
    4. Final fallback: Direct answer.
    """
    
    # Helper to clean code from model responses
    def clean_code(text):
        if "```python" in text:
            return text.split("```python")[1].split("```")[0].strip()
        elif "```" in text:
            return text.split("```")[1].split("```")[0].strip()
        return text.strip()

    # --- STRATEGY 1: Python Code Execution ---
    # We attempt to solve via Python. We include a "thought" step in the prompt 
    # to encourage the small model to reason before writing code.
    
    code = ""
    # Initial attempt
    prompt = (
        "Solve this task by writing a Python script. "
        "The script must calculate the answer and print ONLY the final answer to stdout.\n"
        "TASK: " + task + "\n\n"
        "Python script:"
    )
    code = clean_code(env.small(prompt, temperature=0.0))

    for attempt in range(3):
        try:
            res = env.python(code)
            if res["stderr"] == "":
                ans = res["stdout"].strip()
                if ans:
                    # Basic check: if the output is empty, it failed to print
                    return ans
            
            # If we are here, Python failed or output was empty.
            # Try to fix it using the error message.
            error_msg = res["stderr"] if res["stderr"] else "The script produced no output."
            fix_prompt = (
                "The following Python code failed to solve the task.\n"
                "TASK: " + task + "\n"
                "CODE:\n" + code + "\n"
                "ERROR/OUTPUT:\n" + error_msg + "\n"
                "Please provide the corrected Python code that prints ONLY the final answer."
            )
            code = clean_code(env.small(fix_prompt, temperature=0.0))
        except Exception as e:
            error_msg = str(e)
            fix_prompt = f"Fix this code error: {error_msg}\nCode:\n{code}\nTask: {task}"
            code = clean_code(env.small(fix_prompt, temperature=0.0))

    # --- STRATEGY 2: Direct Reasoning (for text/logic tasks where Python is overkill) ---
    # If Python failed, the task might be a linguistic or logic puzzle where 
    # the small model's reasoning is better than a script.
    
    # We use a "Chain of Thought" style prompt for the small model.
    # Since we only have 3 calls total, we use one here.
    reasoning_prompt = (
        "Task: " + task + "\n\n"
        "Think step by step, then provide the final answer on a new line "
        "starting with 'ANSWER: '."
    )
    thought_res = env.small(reasoning_prompt, temperature=0.0)
    
    if "ANSWER:" in thought_res:
        return thought_res.split("ANSWER:")[-1].strip()
    
    # Final fallback: just the raw response
    return thought_res.strip()

def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    
    error_analysis = ""
    if wrong:
        error_analysis = "\nDetailed Error Analysis:\n"
        for r in wrong:
            error_analysis += (
                f"TASK: {r['task']}\n"
                f"EXPECTED: {r['expected']}\n"
                f"GOT: {r['got']}\n"
                f"ERROR: {r.get('error', 'None')}\n"
                "-------------------\n"
            )

    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file.\n"
        "The goal is to maximize the score in 'solve()'.\n"
        "Current Score: " + str(report["score"]) + "\n"
        + env.doc + "\n\n"
        "YOUR CURRENT FILE:\n" + source + "\n\n"
        "FAILURES:\n" + error_analysis + "\n"
        "Improve the logic. Focus on: \n"
        "1. Better error handling in the Python loop.\n"
        "2. Better fallback for non-mathematical tasks (logic/relationships).\n"
        "3. Ensuring the small model's output is correctly parsed.\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    
    return extract(env.big(prompt))
