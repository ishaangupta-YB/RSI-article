
"""Version 2: Robust multi-strategy solver with automated Python verification and fallback reasoning."""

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
    Improved solve() strategy:
    1. Code-First: Attempt to solve via Python for math, logic, string manipulation, or complex counting.
    2. Small-Model Reasoning: If code fails, use the small model with a strict 'thinking' format.
    3. Verification: If a code result is obtained, we trust it if it's non-empty. 
       If reasoning is used, we attempt to extract a clean answer.
    """

    # Strategy 1: Python Scripting (High success for math, counting, bitwise, base conversion, string reversal)
    # We prompt the model to write a script that handles the task.
    python_prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this. "
        "The script must print ONLY the final answer on the last line. "
        "For math, use decimal or high precision. For hex, use hex(). "
        "For probabilities, use fractions or decimals as requested. "
        "For strings, perform the operations exactly. "
        "Use only the standard library."
    )
    
    # We have 3 calls total. We'll use up to 2 for Python attempts.
    for attempt in range(2):
        script_reply = env.small(python_prompt, temperature=0.0)
        # Extract code block
        code = ""
        if "```python" in script_reply:
            code = script_reply.split("```python")[1].split("```")[0].strip()
        elif "```" in script_reply:
            code = script_reply.split("```")[1].split("```")[0].strip()
        else:
            code = script_reply.strip()
        
        # Basic cleanup of common LLM artifacts
        if not code: continue
        
        try:
            res = env.python(code)
            if res["stderr"] == "" and res["stdout"].strip():
                # Take the last non-empty line
                lines = [l.strip() for l in res["stdout"].splitlines() if l.strip()]
                if lines:
                    return lines[-1]
        except Exception:
            continue

    # Strategy 2: Reasoning (Fallback for riddles, relationships, or if Python fails)
    # We use the last available call for a structured reasoning prompt.
    reasoning_prompt = (
        f"Task: {task}\n\n"
        "Provide a brief step-by-step reasoning, then provide the final answer "
        "on the very last line, preceded by 'Final Answer: '."
    )
    reasoning_reply = env.small(reasoning_prompt, temperature=0.0)
    
    if "Final Answer:" in reasoning_reply:
        return reasoning_reply.split("Final Answer:")[-1].strip().split('\n')[0].strip()
    
    # Final fallback: try to extract anything that looks like an answer from the reasoning_reply
    # or just return the raw response if it's short.
    lines = [l.strip() for l in reasoning_reply.splitlines() if l.strip()]
    if lines:
        return lines[-1]
        
    return reasoning_reply.strip()

def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an expert AI programmer. You are improving a self-improving agent.\n"
        "The current agent failed several types of tasks: math, string manipulation, logic, and counting.\n\n"
        "CRITICAL OBSERVATIONS FROM FAILURES:\n"
        "- Base conversion (66 base 8 to base 5) failed.\n"
        "- Counting 'n' in a string failed.\n"
        "- Bitwise operations and large hex math failed.\n"
        "- String reversal failed.\n"
        "- Relationship logic (David to Aria) failed.\n"
        "- Probability/Dice math failed.\n"
        "- List reversal failed.\n"
        "- Counting legs (animals) failed.\n\n"
        "IMPROVEMENT GOAL:\n"
        "The 'solve' function must be more aggressive in using Python for ANY task that involves "
        "numbers, strings, or counting. The current 'extract' logic might be failing to get the code. "
        "Make the code extraction more robust. Ensure the Python script is specifically designed "
        "to print the exact expected format.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nFAILURES:\n" + cases
        + "\n\nReturn the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
