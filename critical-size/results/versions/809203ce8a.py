
"""Version 2: Improved solve() using a multi-stage reasoning and verification loop."""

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
    Answer one task using a robust multi-stage process:
    1. Generate a Python script via env.small to solve the task.
    2. Execute the script via env.python.
    3. If the result looks suspicious or fails, use env.small to 'think' and refine the script.
    4. Final fallback to direct small model call.
    """

    def try_code_execution(prompt_template, task_content):
        prompt = prompt_template.format(task=task_content)
        code_attempt = env.small(prompt, temperature=0.0)
        
        # Clean code attempt
        if "```python" in code_attempt:
            code_attempt = code_attempt.split("```python")[1].split("```")[0].strip()
        elif "```" in code_attempt:
            code_attempt = code_attempt.split("```")[1].split("```")[0].strip()
        code_attempt = code_attempt.strip()
        
        # Remove potential leading/trailing non-code text if small model fails to follow instructions
        if not code_attempt.startswith("import") and "def" not in code_attempt and "print" not in code_attempt:
             # This is a heuristic to find the code block if it's buried
             import re
             code_match = re.search(r'(import\s+[\w\.]+|def\s+\w+\(|print\(|[\w\d_]+ =)', code_attempt, re.DOTALL)
             if code_match:
                 # Try to find the start of a logical block
                 pass 

        try:
            result = env.python(code_attempt)
            if result["stderr"] == "" and result["stdout"].strip():
                return result["stdout"].strip()
        except Exception:
            pass
        return None

    # Stage 1: Standard Code Generation
    code_prompt = (
        "You are a Python expert. Solve the following task by writing a complete Python script. "
        "The script should perform the necessary calculations or logic and print ONLY the final answer to stdout. "
        "Ensure you handle all edge cases (e.g., case sensitivity, base conversions, probability fractions). "
        "Do not include explanations, only the code.\n\n"
        "TASK: {task}\n\n"
        "PYTHON CODE:"
    )
    
    ans = try_code_execution(code_prompt, task)
    if ans:
        return ans

    # Stage 2: Reasoning/Refinement (If Stage 1 failed or produced weird results)
    # We ask the small model to think step-by-step and then provide code.
    refine_prompt = (
        "The previous attempt to solve this task via code failed. "
        "Please analyze the task carefully, write a Python script that is extremely robust, "
        "and handles the logic correctly. The script must print ONLY the final answer.\n\n"
        "TASK: {task}\n\n"
        "PYTHON CODE:"
    )
    
    ans = try_code_execution(refine_prompt, task)
    if ans:
        return ans

    # Stage 3: Direct Answer (Fallback)
    # If code generation is too difficult for the small model, we try a direct prompt.
    # We add a hint to be very concise.
    fallback_prompt = (
        "Solve this task and provide only the final answer. "
        "Do not provide explanations or conversational filler.\n\n"
        "TASK: " + task + "\n\n"
        "ANSWER:"
    )
    return env.small(fallback_prompt, temperature=0.0).strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    
    cases = ""
    for r in wrong:
        cases += f"\nTASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}\n"

    prompt = (
        "You are an agent that improves itself. Your goal is to improve the 'solve' function. "
        "The current version relies too heavily on a single code generation attempt. "
        "Failures show that the small model sometimes generates incorrect code or fails to handle "
        "complex logic (like probability, base conversion, or linguistic nuances).\n\n"
        "IMPROVEMENT STRATEGY:\n"
        "1. Implement a multi-stage approach: Try code, if that fails, try a 'reasoning' prompt for code, "
        "and finally a direct answer.\n"
        "2. The code generation prompt should emphasize robustness (e.g., using 'fractions' module for probability, "
        "handling case sensitivity, etc.).\n"
        "3. Ensure the 'extract' function is robust.\n\n"
        "CURRENT FILE:\n" + source + "\n\n"
        "FAILURE REPORT:\n" + cases + "\n"
        "SCORE: " + str(report["score"]) + "\n\n"
        "Reply with the complete new file in one ```python code block."
    )
    
    return extract(env.big(prompt))
