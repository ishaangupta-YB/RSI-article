"""Version 3. Improved solve() with multi-step reasoning, improved code extraction, and robust output parsing."""

FENCE = "`" * 3

def extract_code(text):
    """Robustly extract Python code from markdown blocks."""
    if "```python" in text:
        parts = text.split("```python")
        for part in parts[1:]:
            code = part.split("```")[0].strip()
            try:
                compile(code, "<string>", "exec")
                return code
            except:
                continue
    elif "```" in text:
        parts = text.split("```")
        for part in parts[1:-1]:
            code = part.strip()
            try:
                compile(code, "<string>", "exec")
                return code
            except:
                continue
    # Fallback: try to find a block containing 'def solve' or just try to compile the whole thing
    try:
        compile(text.strip(), "<string>", "exec")
        return text.strip()
    except:
        pass
    return None

def solve(task, env):
    """
    Solve tasks using a multi-stage strategy:
    1. Thought/Reasoning + Code Generation: Use the small model to think and write a script.
    2. Execution & Verification: Run the script and check for errors.
    3. Self-Correction: If code fails, feed error back.
    4. Final Direct Answer: If code is overkill or fails, ask for a direct answer.
    """

    def run_python(code):
        try:
            # Clean up code if it's wrapped in markdown
            res = env.python(code)
            if res["stderr"] and len(res["stderr"].strip()) > 0:
                # Some stderr is just warnings, but usually it's an error
                return None, res["stderr"]
            return res["stdout"].strip(), None
        except Exception as e:
            return None, str(e)

    # Stage 1: Attempt Code-Based Solution
    # We prompt the model to think step-by-step (Chain of Thought) before writing code.
    # This helps with math, logic, and complex transformations.
    prompt_code = (
        f"Task: {task}\n\n"
        "Solve this task by writing a Python script. "
        "Follow these rules:\n"
        "1. Think step-by-step about the logic (math, string manipulation, or counting).\n"
        "2. Write a Python script that performs the calculation/logic.\n"
        "3. The script MUST print ONLY the final answer as its last line of output.\n"
        "4. For probabilities, print the decimal or the fraction as requested.\n"
        "5. For hex, print the '0x...' format.\n\n"
        "Format your response like this:\n"
        "THOUGHT: <your reasoning>\n"
        "```python\n<your code>\n```"
    )
    
    resp = env.small(prompt_code, temperature=0.0)
    code = extract_code(resp)
    
    if code:
        output, error = run_python(code)
        if output:
            # Success!
            return output

        # Stage 2: Code Correction
        # If code failed, try to fix it once.
        if error:
            prompt_fix = (
                f"The Python code failed for the task: {task}\n"
                f"Code:\n{code}\n"
                f"Error: {error}\n\n"
                "Please fix the code. Provide ONLY the corrected Python code in a ```python block."
            )
            resp_fix = env.small(prompt_fix, temperature=0.0)
            code_fix = extract_code(resp_fix)
            if code_fix:
                output_fix, error_fix = run_python(code_fix)
                if output_fix:
                    return output_fix

    # Stage 3: Direct Answer (Fallback)
    # If code generation is too hard or fails, ask for the answer directly.
    # We use a very strict prompt to avoid "All test cases passed!" or other chatter.
    prompt_direct = (
        f"Task: {task}\n\n"
        "Provide only the final answer. No explanation, no preamble, no 'The answer is...'. "
        "Just the value itself."
    )
    direct_ans = env.small(prompt_direct, temperature=0.0).strip()
    
    # Clean common chatter from direct answers
    chatter = ["All test cases passed!", "The answer is", "Result:"]
    for c in chatter:
        if direct_ans.startswith(c):
            direct_ans = direct_ans[len(c):].strip(": ").strip()
    
    # If the small model output is too long, it might be explaining. 
    # Try to extract the last line if it looks like a single value.
    if len(direct_ans.split()) > 15:
        lines = direct_ans.splitlines()
        if lines:
            direct_ans = lines[-1].strip()

    return direct_ans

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
        "- Probability: Expected decimal or fraction, got string '1/14'.\n"
        "- List reversal: Got wrong order.\n"
        "- Reasoning: Got 'Uncle' instead of 'wife', or wrong count for animals/bacteria.\n"
        "- Formatting: Got 'All test cases passed!' or hex values with errors.\n"
        "- Logic: Binary string swaps and base conversion failed.\n\n"
        "IMPROVEMENT STRATEGY:\n"
        "1. Improve the Python code generation prompt to emphasize 'Chain of Thought' reasoning.\n"
        "2. Ensure the code output is extremely clean (only the answer).\n"
        "3. Improve the 'direct answer' fallback to be more aggressive in stripping chatter.\n"
        "4. Add a specific instruction to the code prompt to handle edge cases like hex, fractions, and large numbers.\n"
        "5. If the model produces a long response in the fallback, try to parse it better.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract_code(env.big(prompt))