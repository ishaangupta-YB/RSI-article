
"""Version 2. Improved solve() with a more robust reasoning loop and better fallback mechanisms."""

FENCE = "`" * 3

def extract_code(text):
    """Extracts the first python code block from a string."""
    if "```python" in text:
        return text.split("```python")[1].split("```")[0].strip()
    elif "```" in text:
        return text.split("```")[1].split("```")[0].strip()
    return text.strip()

def solve(task, env):
    """
    Answer one task using a prioritized strategy:
    1. Try to write and run a Python script (best for math, logic, and programming).
    2. If code fails, try to reason via a 'Chain of Thought' prompt using the small model.
    3. If all else fails, try a direct answer.
    """
    
    # Strategy 1: Python Code Generation
    # We provide a template to ensure the model knows how to output the result.
    code_prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task. "
        "The script must print ONLY the final answer to stdout. "
        "If the answer is a fraction, print it as 'numerator/denominator'. "
        "If it is a string, print it exactly. "
        "Use only the standard library. "
        "Return only the code block starting with ```python"
    )
    
    code_reply = env.small(code_prompt, temperature=0.0)
    code = extract_code(code_reply)

    # We have 6 python calls available. We use up to 3 for code attempts.
    for attempt in range(3):
        try:
            res = env.python(code)
            if res["stderr"] == "":
                stdout = res["stdout"].strip()
                if stdout:
                    # Check for common "chatter" in stdout
                    # If it's just one line and not massive, it's likely our answer
                    if len(stdout.splitlines()) == 1 and len(stdout) < 500:
                        return stdout
            
            # If we reach here, code failed or produced empty output.
            # Try to fix it using the error.
            error_msg = res["stderr"] if res["stderr"] else "The code produced no output."
            fix_prompt = (
                f"Original Task: {task}\n"
                f"Current Code:\n{code}\n"
                f"Error/Issue: {error_msg}\n\n"
                "Please fix the code. Return only the corrected code in a ```python block."
            )
            code_reply = env.small(fix_prompt, temperature=0.0)
            code = extract_code(code_reply)
        except Exception as e:
            # If the extraction or logic fails, try to fix the code with the exception
            code = f"# Error: {str(e)}\n{code}"

    # Strategy 2: Chain of Thought / Reasoning (Small Model)
    # If code fails, the task might be linguistic or require more "thinking" than a script.
    # We use one of our 3 small model calls for a reasoning-heavy prompt.
    cot_prompt = (
        f"Task: {task}\n\n"
        "Think step by step to find the answer. "
        "After your reasoning, provide the final answer on a new line starting with 'ANSWER: '."
    )
    cot_reply = env.small(cot_prompt, temperature=0.0)
    if "ANSWER:" in cot_reply:
        return cot_reply.split("ANSWER:")[-1].strip()

    # Strategy 3: Direct Answer (Final Fallback)
    # Use the last small model call to try a direct, concise response.
    return env.small(f"Task: {task}\nProvide only the final answer.", temperature=0.0).strip()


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
        + "\n\nImprove the 'solve' function. "
        "Observations from failures: "
        "1. Some tasks are linguistic (spelling, reversing) where Python code might be overkill or the model fails to write the code correctly. "
        "2. Some tasks are math/probability where code is essential but the model's code was wrong or produced float errors instead of fractions. "
        "3. Some tasks are logic/riddles. "
        "4. Some tasks require specific formatting (hex, fractions, comma-separated). "
        "Ensure the code generation handles these specific formatting requirements and improve the fallback logic."
        "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    
    # Use the big model to generate the improvement
    improvement_text = env.big(prompt)
    return extract_code(improvement_text)
