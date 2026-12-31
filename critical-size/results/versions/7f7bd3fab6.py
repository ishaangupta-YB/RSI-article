
"""Version 2. Improved solve() with multi-stage reasoning, better error handling, and strict output formatting."""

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
    Solve the task using a multi-step approach:
    1. Attempt to write a Python script that calculates the answer directly.
    2. If that fails, use the small model to perform reasoning/parsing.
    3. Use the Python interpreter to clean or verify the small model's text output.
    """

    def run_python_script(code):
        """Helper to run code and return stdout/stderr."""
        # Clean markdown
        if "```python" in code:
            code = code.split("```python")[1].split("```")[0].strip()
        elif "```" in code:
            code = code.split("```")[1].split("```")[0].strip()
        
        res = env.python(code)
        return res["stdout"].strip(), res["stderr"].strip()

    # --- Strategy 1: Direct Python Calculation ---
    # This is best for math, logic, and programming tasks.
    prompt_code = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task. The script must:\n"
        "1. Calculate the exact answer.\n"
        "2. Print ONLY the final answer and nothing else. No explanations.\n"
        "3. For probabilities, use fractions if requested, or decimals.\n"
        "4. For hex, include '0x' if the task implies it.\n"
        "Use only the standard library."
    )
    
    script_resp = env.small(prompt_code, temperature=0.0)
    stdout, stderr = run_python_script(script_resp)
    
    if not stderr and stdout:
        # Double check if the output is just a single value or contains extra text
        # We try to extract something that looks like a single answer
        return stdout

    # --- Strategy 2: Small Model Reasoning + Python Verification ---
    # If Strategy 1 failed (likely due to complex text or reasoning), 
    # ask the small model for a step-by-step thought process and the final answer.
    prompt_reasoning = (
        f"Task: {task}\n\n"
        "Solve this task step by step. At the very end, provide the final answer "
        "on a new line starting with 'ANSWER: '. "
        "Ensure the answer format matches the task requirements (e.g., '1/2', '0x123', 'husband')."
    )
    
    reasoning_resp = env.small(prompt_reasoning, temperature=0.0)
    
    # Try to extract the answer after 'ANSWER: '
    if "ANSWER:" in reasoning_resp:
        answer = reasoning_resp.split("ANSWER:")[-1].strip()
        # Clean up trailing punctuation or quotes
        answer = answer.rstrip('.').strip('"').strip("'")
        return answer

    # --- Strategy 3: Final Fallback (Direct Small Model) ---
    # Just ask for the answer directly with strict formatting instructions.
    fallback_prompt = (
        f"Task: {task}\n\n"
        "Provide only the final answer. Do not include any text, explanations, or labels."
    )
    final_resp = env.small(fallback_prompt, temperature=0.0)
    return final_resp.strip().rstrip('.').strip('"').strip("'")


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
        + "\n\nAnalyze the failures. Common failure modes:\n"
        "1. The small model outputted extra text (e.g., 'The answer is 5' instead of '5').\n"
        "2. The small model failed at math/logic (Python script needed).\n"
        "3. The small model failed at formatting (e.g., hex without 0x, or comma-separated lists missing spaces).\n"
        "4. The small model hallucinated when asked for reasoning.\n\n"
        "Improve the 'solve' logic to be more robust. Consider using Python to parse the small model's response "
        "or to clean up the output. Ensure the final return is as clean as possible."
        "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
