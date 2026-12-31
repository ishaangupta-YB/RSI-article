"""Version 3. Improved solve() with Chain-of-Thought prompting, robust code extraction, and multi-stage verification."""

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    if FENCE + "python" in reply:
        parts = reply.split(FENCE + "python")[1:]
        # Try to find a block that contains 'def solve'
        for part in parts:
            code = part.split(FENCE)[0].strip()
            if "def solve" in code:
                return code
        # Fallback to the first block if no 'def solve' found
        return parts[0].split(FENCE)[0].strip()
    elif "```" in reply:
        parts = reply.split("```")
        for i in range(1, len(parts), 2):
            code = parts[i].strip()
            if "def solve" in code:
                return code
        return parts[1].strip()
    return reply.strip()

def solve(task, env):
    """
    Answer one task using a multi-stage approach:
    1. Attempt to solve via Python code with a Chain-of-Thought prompting.
    2. If code fails, retry with error feedback.
    3. If code fails repeatedly, use a direct answer approach with a strict format prompt.
    4. Final fallback: a very simple prompt.
    """

    def run_code(code_str):
        # Clean markdown
        if "```python" in code_str:
            code_str = code_str.split("```python")[1].split("```")[0].strip()
        elif "```" in code_str:
            code_str = code_str.split("```")[1].split("```")[0].strip()
        
        # Remove any leading/trailing non-code text that might have slipped in
        code_str = code_str.strip()
        
        try:
            res = env.python(code_str)
            if res["stderr"] and len(res["stderr"].strip()) > 0:
                # Some stderr is okay (warnings), but if it's substantial, it's an error
                return None, res["stderr"]
            return res["stdout"].strip(), None
        except Exception as e:
            return None, str(e)

    # Stage 1: Python with CoT
    # We ask the model to think first, then write code. 
    # This helps with logic, base conversion, and math.
    prompt_code = (
        f"Task: {task}\n\n"
        "Follow these steps:\n"
        "1. Think step-by-step about the logic required to solve the task.\n"
        "2. Write a Python script that implements this logic.\n"
        "   - Use the 'math' or 'fractions' module if necessary for precision.\n"
        "   - For base conversions, use int(val, base) and custom logic for bases > 10.\n"
        "   - The script MUST print ONLY the final answer as its last output.\n"
        "3. Provide the Python code inside a ```python block.\n"
    )
    
    code_resp = env.small(prompt_code, temperature=0.0)
    output, error = run_code(code_resp)
    
    if output:
        return output

    # Stage 2: Self-Correction Loop
    if error:
        prompt_retry = (
            f"The previous Python code failed.\n"
            f"Task: {task}\n"
            f"Code attempted:\n{code_resp}\n"
            f"Error: {error}\n\n"
            "Please fix the code. Ensure it handles all edge cases and prints ONLY the result.\n"
            "Provide the fixed code in a ```python block."
        )
        code_resp = env.small(prompt_retry, temperature=0.0)
        output, error = run_code(code_resp)
        if output:
            return output

    # Stage 3: Direct Answer with strict formatting
    # If code generation is failing (e.g., for simple string reversal or logic), 
    # try asking for the answer directly but with a hint to be brief.
    fallback_prompt = (
        f"Task: {task}\n\n"
        "Provide only the final answer. No explanation, no preamble, no extra words. "
        "Just the answer itself."
    )
    direct_answer = env.small(fallback_prompt, temperature=0.0).strip()
    
    # Check if the direct answer is actually just a repeat of the task or something useless
    if len(direct_answer) < len(task) / 2 or "Task:" in direct_answer:
        # Final attempt: very stripped down
        return env.small(f"Answer this: {task}", temperature=0.0).strip()
    
    return direct_answer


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
        + "\n\nAnalyze the failures. Some tasks require exact math (fractions), some require base conversion, "
        "some are logic puzzles, and some are simple string manipulations. "
        "Improve the robustness of the code extraction, the precision of the Python prompts, "
        "and the fallback mechanisms."
        "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))