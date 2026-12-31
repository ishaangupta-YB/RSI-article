
"""Version 2. Improved solve() with a multi-step reasoning loop, better error recovery, and more robust code execution."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]


def solve(task, env):
    """
    Answer one task. Uses a loop to attempt solving via Python code generation,
    with fallback to direct reasoning if code fails.
    """

    def run_code(code):
        """Helper to run code and return stdout."""
        res = env.python(code)
        if res["stderr"]:
            return None, res["stderr"]
        return res["stdout"].strip(), None

    # Strategy 1: Code Generation (Best for Math, Logic, Counting, Bitwise)
    # We prompt the small model to write a script that handles the task.
    # We include a loop to retry with error messages if the first attempt fails.
    
    code_prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task. "
        "The script must print ONLY the final answer to stdout. "
        "If the task involves complex logic or math, use Python's capabilities. "
        "For example, for probability, calculate the exact fraction. "
        "For counting, iterate through lists. For bitwise, use the operators. "
        "Do not include any explanations, only the code. "
        "Use only the standard library."
    )

    last_error = ""
    for attempt in range(2):  # Try up to 2 code attempts
        if attempt > 0:
            code_prompt += f"\n\nYour previous code failed with error: {last_error}. Please fix it."

        code_reply = env.small(code_prompt, temperature=0.0)
        
        # Extract code
        code = ""
        if "```python" in code_reply:
            code = code_reply.split("```python")[1].split("```")[0].strip()
        elif "```" in code_reply:
            code = code_reply.split("```")[1].split("```")[0].strip()
        else:
            code = code_reply.strip()

        # Clean up common markdown artifacts
        if code.startswith("python"):
            code = code[6:].strip()

        if code:
            stdout, stderr = run_code(code)
            if stderr is None and stdout:
                return stdout
            else:
                last_error = stderr if stderr else "No output produced."
        else:
            last_error = "No code found in response."

    # Strategy 2: Direct Answer (Fallback for NLP/Decryption/Simple questions)
    # If code fails, we try to get a direct answer. 
    # We ask the model to be very careful about formatting.
    
    direct_prompt = (
        f"Task: {task}\n\n"
        "Provide the final answer only. Do not include any preamble, explanation, or extra text. "
        "If the task asks for a list, format it exactly as requested. "
        "If it asks for a fraction, provide it as a/b. "
        "If it asks for hex, provide it as 0x... "
        "Answer:"
    )
    
    ans = env.small(direct_prompt, temperature=0.0)
    return ans.strip()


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
        + "\n\nANALYSIS OF FAILURES:\n"
        "1. Math/Probability: The agent failed to provide exact fractions or handle complex arithmetic.\n"
        "2. Logic/Counting: The agent failed on relationship logic and counting animal legs.\n"
        "3. Formatting: The agent failed on hex output and list reversal.\n"
        "4. NLP: The agent failed on Caesar cipher and relationship identification.\n\n"
        "IMPROVEMENT STRATEGY:\n"
        "- Improve the code generation prompt to be more explicit about handling fractions, hex, and lists.\n"
        "- Implement a retry loop in solve() that feeds stderr back into the small model to fix code bugs.\n"
        "- For non-code tasks (like Caesar cipher or relationship logic), ensure the fallback is clean.\n"
        "- Ensure the code extraction logic is robust against different markdown styles.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
