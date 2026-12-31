
"""Version 2. Improved robustness in code extraction, error recovery, and multi-strategy solving."""

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        # Try fallback if the user didn't use the specific fence
        if "```python" in reply:
            parts = [reply.split("```python")[1].split("```")[0]]
        elif "```" in reply:
            parts = [reply.split("```")[1].split("```")[0]]
        else:
            return reply # Assume the whole thing is the code
    
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
            return b
        except:
            continue
    return blocks[0]

def solve(task, env):
    """Answer one task using a tiered strategy: Python script, then CoT, then direct."""
    
    def run_python_attempt(prompt):
        """Tries to get a Python script from the small model and run it."""
        response = env.small(prompt, temperature=0.0)
        code = ""
        if "```python" in response:
            code = response.split("```python")[1].split("```")[0].strip()
        elif "```" in response:
            code = response.split("```")[1].split("```")[0].strip()
        else:
            code = response.strip()
        
        # Clean up common issues like leading/trailing text in code blocks
        if "def " not in code and "import " not in code:
            # If no obvious code, it might be just a snippet. Try to wrap it.
            if not code.endswith(''):
                code += "" 

        try:
            res = env.python(code)
            if res["stderr"] == "":
                out = res["stdout"].strip()
                if out:
                    # Return the first non-empty line
                    lines = [l for l in out.split('\n') if l.strip()]
                    return lines[0] if lines else None
            return None
        except:
            return None

    # Strategy 1: Python Script (Best for math, logic, and string manipulation)
    # We ask for a script that handles the task and prints the result.
    py_prompt = (
        "Write a Python script to solve this task. The script must print the exact final answer to stdout. "
        "Use only the standard library. Do not include any explanations, only the code block.\n"
        "Task: " + task
    )
    ans = run_python_attempt(py_prompt)
    if ans: return ans

    # Strategy 2: Chain of Thought (Best for reasoning/relationships)
    # If Python failed, the task might be too linguistic for a script or the script was malformed.
    cot_prompt = (
        "Solve the following task. Think step by step. "
        "At the very end, provide your final answer on a new line starting with 'FINAL_ANSWER: '.\n"
        "Task: " + task
    )
    response = env.small(cot_prompt, temperature=0.0)
    if "FINAL_ANSWER:" in response:
        return response.split("FINAL_ANSWER:")[-1].strip()

    # Strategy 3: Direct/Refined (Last ditch effort)
    # If we still have a call left, try to force a very specific format.
    direct_prompt = (
        "Provide only the direct answer to this task, nothing else. No explanation, no preamble.\n"
        "Task: " + task
    )
    return env.small(direct_prompt, temperature=0.0).strip()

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
        + "\n\nANALYSIS OF FAILURES:\n"
        "1. Math/Hex: The small model might struggle with large hex math or signedness in Python. "
        "The script should explicitly handle bit-depth and signedness if requested.\n"
        "2. Caesar Cipher: The model failed to decrypt. A Python script is much better at this.\n"
        "3. Spelling/String: The model failed 'backward' tasks. Python's [::-1] is perfect.\n"
        "4. Logic/Relationships: The model provided a sentence instead of a single word. "
        "We need to emphasize 'Return ONLY the word' in the prompt.\n\n"
        "IMPROVEMENT STRATEGY:\n"
        "- Improve code extraction to be extremely resilient.\n"
        "- In the Python prompt, explicitly tell the model to handle complex edge cases (like signed hex).\n"
        "- In the CoT prompt, ensure the separator 'FINAL_ANSWER:' is used clearly.\n"
        "- In the direct prompt, reinforce the 'ONLY the answer' constraint.\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
