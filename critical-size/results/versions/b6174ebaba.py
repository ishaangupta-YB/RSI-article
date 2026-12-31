
"""Version 3. Enhanced Python-first reasoning, robust output parsing, and specialized math/logic handling."""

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
    Answer one task using a multi-layered strategy:
    1. Python-First: Use code for math, logic, string manipulation, and base conversion.
    2. Robust Python Execution: Use error feedback and multiple attempts.
    3. Advanced CoT: Use small model with structured reasoning if code fails.
    4. Result Cleaning: Aggressive but intelligent cleaning of outputs.
    """

    def get_code(prompt):
        res = env.small(prompt, temperature=0.0)
        if "```python" in res:
            return res.split("```python")[1].split("```")[0].strip()
        return res.strip()

    def clean_output(text):
        """Cleans model output to extract the most likely intended answer."""
        text = text.strip()
        if not text:
            return ""
        # If the model provides a reasoning block followed by a marker
        if "Final Answer:" in text:
            text = text.split("Final Answer:")[-1].strip()
        elif "Answer:" in text:
            text = text.split("Answer:")[-1].strip()
        
        # Remove trailing punctuation from single-word/number answers
        if len(text.split()) <= 2:
            text = text.rstrip('.?! ')
        return text

    # --- Strategy 1: Python Code Generation (Primary) ---
    # We instruct the model to use specific libraries (like fractions) for precision.
    code_prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task. "
        "Requirements:\n"
        "- Use the 'fractions' module for any probability or fraction tasks.\n"
        "- Use 'bin', 'hex', or custom logic for base conversions.\n"
        "- For string tasks, use standard string methods.\n"
        "- The script MUST print ONLY the final result to stdout.\n"
        "- If the result is a fraction, print it as 'a/b'.\n"
        "- If the result is a hex value, ensure it includes '0x'.\n"
        "- If the result is a decimal, print it with high precision if needed.\n"
        "Return only the code block starting with ```python"
    )

    code = get_code(code_prompt)

    for attempt in range(3):
        try:
            res = env.python(code)
            if res["stderr"] == "":
                stdout = res["stdout"].strip()
                if stdout:
                    # Check if it's a number-like string that might need cleaning
                    return clean_output(stdout)
            
            # Error correction loop
            error_msg = res["stderr"] if res["stderr"] else "No output produced."
            code_prompt = (
                f"Original Task: {task}\n"
                f"Current Code:\n{code}\n"
                f"Error: {error_msg}\n\n"
                "Fix the Python code. Ensure it prints ONLY the final answer. "
                "Return only the code block starting with ```python"
            )
            code = get_code(code_prompt)
        except Exception:
            break

    # --- Strategy 2: Direct Reasoning (Fallback) ---
    # If code fails, use a structured Chain of Thought.
    reasoning_prompt = (
        f"Task: {task}\n\n"
        "Solve this step-by-step. Show your reasoning clearly.\n"
        "At the very end, provide the final answer on a new line "
        "preceded by 'Final Answer: '.\n"
        "Example format:\n"
        "Reasoning: ...\n"
        "Final Answer: [result]"
    )
    
    reasoning_reply = env.small(reasoning_prompt, temperature=0.0)
    ans = clean_output(reasoning_reply)
    
    # If the small model failed to use the marker, try to extract the last line
    if "Final Answer:" not in reasoning_reply:
        lines = reasoning_reply.strip().split('\n')
        if lines:
            ans = clean_output(lines[-1])

    if ans:
        return ans

    # --- Strategy 3: Final Hail Mary ---
    return env.small(f"Task: {task}\nAnswer only with the final result.", temperature=0.0).strip()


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
        + "\n\nImprove the 'solve' function. \n"
        "Critical feedback from failures:\n"
        "- Hexadecimal/Base conversion: Ensure the Python code handles bases and hex formats correctly.\n"
        "- Math/Probability: Use the 'fractions' module to avoid floating point errors.\n"
        "- Logic/Counting: Ensure the code logic for counting (like legs or siblings) is robust.\n"
        "- String manipulation: Ensure the code handles reversals and ciphers precisely.\n"
        "- Output Parsing: The 'clean_output' function needs to be very good at stripping noise.\n"
        "- The 'solve' function must prioritize Python for anything that isn't a pure linguistic riddle.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
