
"""Version 2. Improved robustness, code extraction, and multi-stage reasoning."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    if FENCE + "python" in reply:
        parts = reply.split(FENCE + "python")[1:]
        # Try to find the block that contains both required functions
        for p in parts:
            code = p.split(FENCE, 1)[0].strip()
            if "def solve" in code and "def improve" in code:
                return code
        # Fallback to the first block
        return parts[0].split(FENCE, 1)[0].strip()
    return reply.strip()


def solve(task, env):
    """
    Answer one task using a tiered approach:
    1. Attempt to write and run a Python script (best for math/logic/strings).
    2. If that fails, attempt a CoT reasoning step with the small model.
    3. Final fallback to direct answer.
    """

    def run_code(code):
        """Helper to clean and run code."""
        # Basic cleanup of markdown-style snippets
        code = code.strip()
        if code.startswith("```python"):
            code = code[9:]
        if code.endswith("```"):
            code = code[:-3]
        code = code.strip()
        
        try:
            result = env.python(code)
            if result["stderr"] == "":
                # Return the last line of stdout or the first non-empty line
                output = result["stdout"].strip()
                if output:
                    return output.split('\n')[-1].strip()
        except Exception:
            pass
        return None

    # --- STAGE 1: Python Code Generation ---
    # We explicitly ask for a script that prints the answer.
    # We use a very strict prompt to minimize non-code text.
    code_prompt = (
        "Write a Python script to solve this task. The script MUST print the final answer "
        "to stdout and nothing else. Use only the standard library.\n"
        "Task: " + task + "\n\n"
        "Python code:"
    )
    
    # Attempt 1: Code generation
    resp = env.small(code_prompt, temperature=0.0)
    ans = run_code(resp)
    if ans:
        return ans

    # Attempt 2: If first code failed, try a more descriptive prompt for the code
    # Sometimes the small model needs to be told to 'think' inside the code.
    code_prompt_v2 = (
        "Write a Python script to solve the following task. "
        "Include logic to handle all edge cases. The very last line of output must be the answer.\n"
        "Task: " + task + "\n\n"
        "Python code:"
    )
    resp = env.small(code_prompt_v2, temperature=0.0)
    ans = run_code(resp)
    if ans:
        return ans

    # --- STAGE 2: Chain-of-Thought (Text-based) ---
    # If code fails, the task might be linguistic or logic-based that is hard to script.
    # We ask for CoT and look for a specific delimiter.
    cot_prompt = (
        "Solve the following task step by step. "
        "After your reasoning, write 'FINAL ANSWER: ' followed by the answer.\n\n"
        "Task: " + task
    )
    resp = env.small(cot_prompt, temperature=0.0)
    if "FINAL ANSWER:" in resp:
        return resp.split("FINAL ANSWER:")[-1].strip()
    if "ANSWER:" in resp:
        return resp.split("ANSWER:")[-1].strip()

    # --- STAGE 3: Direct/Fallback ---
    # If all else fails, just try to get the answer directly.
    return env.small(task + "\n\nProvide only the final answer.", temperature=0.0)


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
        + "\n\nImprove the 'solve' function. "
        "Common failure modes: \n"
        "1. Code extraction: The small model often wraps code in markdown or adds text. Make extraction more robust.\n"
        "2. Math/Logic: If code fails, the model might need a better CoT prompt.\n"
        "3. Formatting: Ensure the final output matches the expected format (e.g., comma-separated, fractions, etc.).\n"
        "4. Complexity: For probability or large numbers, the Python script is much more reliable than direct text.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
