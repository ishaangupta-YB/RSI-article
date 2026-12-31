
"""Version 2. Improved robustness in code extraction, error handling, and task-specific prompting."""

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        # Fallback: look for any triple backtick block
        import re
        blocks = re.findall(r"```(?:python)?\s*(.*?)\s*```", reply, re.DOTALL)
        if not blocks: return reply
        for b in blocks:
            try:
                compile(b, "agent.py", "exec")
                if "def solve" in b and "def improve" in b: return b
            except: continue
        return blocks[0]
    
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
            if "def solve" in b and "def improve" in b: return b
        except (SyntaxError, ValueError):
            continue
    return blocks[0]

def solve(task, env):
    """Answer one task using a multi-stage approach: Python execution first, then CoT fallback."""
    
    # Attempt 1: Python Scripting (Best for math, logic, string manipulation, and counting)
    # We ask for a script that calculates the answer and prints it.
    code_prompt = (
        "Write a Python script to solve this task. The script must print ONLY the final answer to stdout. "
        "Use only the standard library. Do not include explanations. "
        "Task: " + task + "\n\n"
        "Example: If the task is 'reverse sun', the script should be 'print(\"nus\")'.\n"
        "Example: If the task is 'dice probability', write a script that simulates or calculates the exact probability."
    )
    
    response = env.small(code_prompt, temperature=0.0)
    code = ""
    if "```python" in response:
        code = response.split("```python")[1].split("```")[0].strip()
    elif "```" in response:
        code = response.split("```")[1].split("```")[0].strip()
    else:
        code = response.strip()
    
    # Clean up potential leading/trailing non-code junk if the model didn't use blocks
    if code.startswith("python"):
        code = code[6:].strip()

    if code:
        try:
            # Try to run the code. We use a small loop to handle common small model errors.
            result = env.python(code)
            if result["stderr"] == "":
                stdout = result["stdout"].strip()
                if stdout:
                    # Return the first line of output
                    return stdout.split('\n')[0]
        except Exception:
            pass

    # Attempt 2: Chain-of-Thought (Best for decryption, spelling, or if code generation failed)
    # We explicitly ask for the answer in a specific format to make parsing easier.
    cot_prompt = (
        "Solve this task step by step. After your reasoning, provide the final answer on a new line "
        "starting with 'FINAL_ANSWER: '.\n\n"
        "Task: " + task
    )
    response = env.small(cot_prompt, temperature=0.0)
    if "FINAL_ANSWER:" in response:
        return response.split("FINAL_ANSWER:")[-1].strip()

    # Attempt 3: Direct Answer (Last resort)
    # If all else fails, try to get the small model to just give the answer.
    final_attempt = env.small("Provide only the exact answer for this task: " + task, temperature=0.0)
    # Clean up potential "The answer is..." prefixes
    if "is " in final_attempt:
        parts = final_attempt.split("is ")
        if len(parts) > 1:
            return parts[-1].strip().rstrip('.')
    
    return final_attempt.strip()

def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an expert AI engineer improving a self-improving agent. "
        "The agent uses a 'small' model (weak, bad at math/spelling, good at Python) and a 'big' model (you). "
        "The 'small' model has a limit of 3 calls per task.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nFAILED TASKS:\n" + cases
        + "\n\nANALYSIS:\n"
        "1. The agent failed on spelling (isoxazine -> enizaxosi). This suggests the Python approach might have been too complex or the code was wrong.\n"
        "2. The agent failed on math (dice probability). The Python script likely didn't calculate the exact fraction.\n"
        "3. The agent failed on bit counting (binary representation). The small model's direct answer was too verbose.\n"
        "4. The agent failed on Caesar cipher. The Python code might have failed or the CoT was not used effectively.\n\n"
        "IMPROVEMENT STRATEGY:\n"
        "- Make code extraction more robust (handle different markdown styles).\n"
        "- Improve the prompt for the Python script to ensure it's a complete, runnable script that prints ONLY the answer.\n"
        "- Improve the fallback CoT to ensure it's easier to parse (e.g., using a unique delimiter).\n"
        "- Ensure that if the small model provides a verbose answer, we can still extract the core answer.\n"
        "- Consider adding a 'cleanup' step to the output of the small model.\n\n"
        "Return the full improved code in a single ```python block."
    )
    return extract(env.big(prompt))
