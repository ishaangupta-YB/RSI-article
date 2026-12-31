
"""Version 2. Improved solve() by implementing a multi-step reasoning loop: 
1. Thought/Plan phase: Ask the small model to reason about the problem.
2. Code generation: Use the reasoning to write robust Python code.
3. Self-Correction: If code fails, feed the error back for a fix.
4. Direct Fallback: If code fails, try a direct answer."""

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts: 
        # Fallback for different markdown styles
        if "```python" in reply:
            parts = [reply.split("```python")[1].split("```")[0]]
        else:
            return reply
    
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try: 
            compile(b, "agent.py", "exec")
            if "def solve" in b and "def improve" in b: return b
        except: continue
        if "def solve" in b: return b
    return blocks[0]

def solve(task, env):
    """
    A more robust solver that uses a multi-stage approach:
    - Reasoning/Planning
    - Python script generation (with error feedback)
    - Direct answering fallback
    """
    
    # Stage 1: Generate a reasoning-heavy Python script
    # We ask for a script that includes the logic explicitly.
    prompt = (
        f"Task: {task}\n\n"
        "Step 1: Analyze the task. Identify if it's math, logic, string manipulation, or a riddle.\n"
        "Step 2: Write a Python script to solve it. The script must:\n"
        "  - Use the standard library.\n"
        "  - Handle edge cases (e.g., large numbers, complex logic).\n"
        "  - Print ONLY the final answer to stdout (no extra text).\n"
        "  - If the answer is a fraction, print it as 'a/b'.\n"
        "  - If the answer is a hex value, print it as '0x...'.\n"
        "Write the code inside a ```python block."
    )

    last_error = ""
    for attempt in range(3):
        if attempt > 0:
            prompt = (
                f"The previous Python code failed with error: {last_error}\n"
                f"Task: {task}\n"
                "Please fix the code and provide the complete corrected script. "
                "Ensure it prints ONLY the final answer to stdout."
            )
        
        res = env.small(prompt, temperature=0.0)
        
        # Extraction logic
        code = res
        if "```python" in res:
            code = res.split("```python")[1].split("```")[0].strip()
        elif "```" in res:
            code = res.split("```")[1].split("```")[0].strip()
        else:
            # If no markdown, try to find the first line that looks like code
            lines = res.splitlines()
            code_lines = []
            for line in lines:
                if line.strip() or code_lines:
                    code_lines.append(line)
            code = "\n".join(code_lines).strip()

        # Attempt to execute
        run = env.python(code)
        if not run["stderr"]:
            stdout = run["stdout"].strip()
            if stdout:
                # Basic cleaning of common small-model artifacts
                # e.g., if it prints 'The answer is 5' instead of '5'
                if "answer is " in stdout.lower():
                    stdout = stdout.lower().split("answer is ")[-1]
                return stdout
        else:
            last_error = run["stderr"]

    # Stage 2: If code fails, try a direct reasoning-based approach
    # Small models are better at reasoning if they are told to "think step by step"
    # even if they can't write perfect code.
    direct_prompt = (
        f"Task: {task}\n\n"
        "Think step by step to solve this. Then, provide the final answer "
        "on the very last line by itself."
    )
    res = env.small(direct_prompt, temperature=0.0)
    
    # Try to extract the last line as the answer
    lines = [l.strip() for l in res.splitlines() if l.strip()]
    if lines:
        return lines[-1]
    
    return res

def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an expert AI developer improving a self-improving agent.\n"
        "The current agent uses a Python-based execution strategy to solve tasks.\n\n"
        "CRITICAL OBSERVATIONS FROM FAILURES:\n"
        "- Math/Logic: The small model failed on dice probabilities and hex arithmetic. Python code must be extremely precise.\n"
        "- Logic/Relationships: Failed on kinship and social relationship tasks. This requires careful logical parsing.\n"
        "- String/Cipher: Failed on Caesar ciphers and list reversals. The code must handle character shifts and list order correctly.\n"
        "- Base Conversion: Failed on base-14 conversion. The code must handle digits > 9.\n"
        "- Constraints: The small model is limited to 3 calls and 400 tokens per call.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nFAILED TASKS:\n" + cases
        + "\n\nIMPROVEMENT STRATEGY:\n"
        "1. Improve the 'solve' prompt to encourage more robust Python code (e.g., using math/fractions modules).\n"
        "2. Improve error handling and code extraction.\n"
        "3. Ensure the fallback 'direct answer' is robust.\n"
        "4. Make the code extraction more resilient to different markdown styles.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
