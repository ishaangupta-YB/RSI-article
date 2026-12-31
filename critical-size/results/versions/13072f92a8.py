
"""Version 2. Improved solve() with multi-stage reasoning, self-correction, and robust Python execution."""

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
    Answer one task. Uses a multi-step approach:
    1. Attempt to write a Python script to solve the problem (best for math/logic).
    2. If code fails, attempt to solve via step-by-step reasoning in a scratchpad.
    3. Use a loop to retry/debug if the first attempt fails.
    """

    def run_python_attempt(prompt_code):
        """Helper to try running generated code."""
        code_reply = env.small(prompt_code, temperature=0.0)
        # Robust extraction
        code = ""
        if "```python" in code_reply:
            code = code_reply.split("```python")[1].split("```")[0].strip()
        elif "```" in code_reply:
            code = code_reply.split("```")[1].split("```")[0].strip()
        else:
            code = code_reply.strip()
        
        # Remove common markdown artifacts if any
        lines = code.splitlines()
        if lines and lines[0].startswith("#"): # Skip some comments if they look like noise
            pass 

        try:
            res = env.python(code)
            if res["stderr"] == "":
                return res["stdout"].strip()
            return None
        except:
            return None

    # STRATEGY 1: Python Scripting (Primary for Math/Logic/Counting/Data)
    # We ask for a script that is self-contained and prints ONLY the answer.
    python_prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task. "
        "The script must print ONLY the final answer to stdout. "
        "Do not include any explanations, markdown, or extra text. "
        "If the task is a math problem, use variables to represent numbers. "
        "If it's a logic problem, simulate the scenario. "
        "Use only the standard library."
    )
    
    # Try up to 2 times to write/run code
    for attempt in range(2):
        ans = run_python_attempt(python_prompt)
        if ans:
            # Check if the answer is just a copy of the task (failure mode)
            if len(ans) < len(task) or ans.lower() not in task.lower():
                return ans

    # STRATEGY 2: Step-by-Step Reasoning (Fallback for NLP/Cipher/Relationship tasks)
    # If Python fails, the task might be more linguistic. 
    # We use the small model to reason, then extract the final answer.
    reasoning_prompt = (
        f"Task: {task}\n\n"
        "Solve the task step-by-step. "
        "After your reasoning, conclude with 'FINAL ANSWER: <answer>'. "
        "The final answer must be exactly what the task asks for (e.g., a number, a word, or a string)."
    )
    
    reasoning_reply = env.small(reasoning_prompt, temperature=0.0)
    if "FINAL ANSWER:" in reasoning_reply:
        return reasoning_reply.split("FINAL ANSWER:")[-1].strip()
    
    # If reasoning prompt didn't follow format, try a very direct prompt
    direct_prompt = f"{task}\n\nProvide only the final answer."
    return env.small(direct_prompt, temperature=0.0).strip()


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
        + "\n\nANALYSIS:\n"
        "1. Math/Bitwise: The agent failed on bitwise and probability. Ensure Python code generation is robust.\n"
        "2. Logic/Counting: The agent failed on counting legs and social relationships. Python simulation is better.\n"
        "3. NLP/Formatting: The agent failed on reversing lists and Caesar ciphers. The 'FINAL ANSWER:' extraction is key.\n"
        "4. Precision: The agent failed on ratio problems. Python's float/int handling is safer.\n\n"
        "Improve the solve() logic. Implement a more robust 'retry' loop for code, and a more reliable 'reasoning' extraction for non-code tasks.\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
