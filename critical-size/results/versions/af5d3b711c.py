
"""Version 2. Improved solve() using a self-correction loop and robust code execution."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts: 
        # Fallback for cases where the model might not use the fence correctly
        if "def solve" in reply and "def improve" in reply:
            return reply.strip()
        raise ValueError("no file in the reply")
    
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try: 
            compile(b, "agent.py", "exec")
            if "def solve" in b and "def improve" in b: 
                return b
        except (SyntaxError, ValueError): 
            continue
    return blocks[0]


def solve(task, env):
    """
    Answer one task using a multi-stage verification approach.
    1. Attempt to generate a Python script (best for math/logic/counting).
    2. If code fails or produces nonsense, try to debug the code with the error.
    3. If code generation is fundamentally unsuitable, use a direct reasoning prompt.
    """
    
    # Stage 1: Python Script Generation
    # We instruct the model to be extremely careful and output ONLY the result.
    code_prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task. "
        "The script must print the final answer and nothing else. "
        "If the answer is a number, print the number. If it is a string, print the string. "
        "Use only the standard library. Ensure your logic is robust for edge cases.\n\n"
        f"Reply with ONLY the Python code inside a {FENCE}python block."
    )
    
    code_attempt = None
    for attempt in range(2):  # Try up to 2 code attempts (leaving 1 small call for fallback)
        try:
            reply = env.small(code_prompt)
            code = extract(reply)
            result = env.python(code)
            
            if result["stderr"] == "":
                stdout = result["stdout"].strip()
                if stdout:
                    # Basic verification: if the result looks like a weird hallucination 
                    # (like "The answer is 5"), we might need to try again or fallback.
                    # For now, we return the stdout.
                    return stdout
            else:
                # Stage 2: Debugging (if we have calls left)
                if attempt == 0:
                    code_prompt = (
                        f"The previous Python code failed with error:\n{result['stderr']}\n"
                        f"Original Task: {task}\n"
                        "Please fix the code and provide the corrected version. "
                        f"Reply with ONLY the corrected Python code inside a {FENCE}python block."
                    )
                    continue
        except Exception:
            pass

    # Stage 3: Direct Reasoning (Fallback)
    # Used if code fails or if the task is purely linguistic/common sense.
    fallback_prompt = (
        f"Task: {task}\n\n"
        "Solve the task above carefully. "
        "If it involves counting, count every single character/item. "
        "If it involves math, perform the calculation step by step. "
        "Provide only the final answer, nothing else."
    )
    
    return env.small(fallback_prompt).strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    
    error_analysis = ""
    if wrong:
        error_analysis = "\nDetailed Error Analysis:\n"
        for r in wrong:
            error_analysis += f"- TASK: {r['task']}\n  EXPECTED: {r['expected']}\n  GOT: {r['got']}\n"

    prompt = (
        "You are an expert AI engineer improving a self-improving agent. "
        "The agent's goal is to solve tasks using a small, unreliable model (`env.small`) "
        "and a Python interpreter (`env.python`).\n\n"
        "CONSTRAINTS:\n"
        "- `solve` has max 3 calls to `env.small` and 6 calls to `env.python`.\n"
        "- The small model is bad at math, spelling, and logic but okay at writing code.\n"
        "- The `solve` function must return the exact string answer.\n\n"
        "CURRENT PERFORMANCE:\n"
        f"Score: {report['score']}\n"
        error_analysis + "\n"
        "STRATEGY IMPROVEMENT GUIDELINES:\n"
        "1. The agent failed on counting (e.g., 'e' in a string) and logic (friendship problems).\n"
        "2. The agent failed on math (probability).\n"
        "3. The agent failed on list reversal.\n"
        "4. Improve the 'solve' function by: \n"
        "   - Making the Python script generation more robust.\n"
        "   - Adding a 'self-correction' loop where the agent sees the Python stderr and tries to fix it.\n"
        "   - Refining the fallback prompt to be more explicit about 'counting' and 'logic'.\n"
        "   - Ensuring the output of the Python script is cleaned (e.g., stripping extra text).\n\n"
        "YOUR CURRENT FILE:\n" + source + "\n\n"
        "Return the full improved code in a single " + FENCE + "python block."
    )
    
    # Use the big model to generate the new version
    response = env.big(prompt)
    return extract(response)
