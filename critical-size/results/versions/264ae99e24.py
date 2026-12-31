
"""Version 3: Enhanced multi-strategy solver with robust Python execution and pattern-based extraction."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    if "```python" in reply:
        parts = reply.split("```python")[1:]
        # Try to find the most complete block that contains the required functions
        blocks = [p.split("```")[0].strip() for p in parts]
        for b in blocks:
            if "def solve" in b and "def improve" in b:
                return b
        return blocks[0]
    elif "```" in reply:
        parts = reply.split("```")[1:-1]
        for p in parts:
            if "def solve" in p and "def improve" in p:
                return p.strip()
        return parts[0].strip() if parts else reply.strip()
    return reply.strip()


def solve(task, env):
    """
    Answer one task using a hierarchy of strategies:
    1. Python Execution (Heavy lifting: math, logic, complex transformations).
    2. Chain-of-Thought (Relational logic, linguistic nuances).
    3. Direct Extraction (Fallback).
    """

    # --- STRATEGY 1: PYTHON EXECUTION ---
    # We use two calls for Python if necessary. 
    # The first call is a high-quality attempt. 
    # If it fails, the second call is a "debug" attempt.
    
    python_prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task. "
        "The script must perform all necessary calculations or logic. "
        "The script MUST print the final answer as the very last line of output. "
        "Do not print intermediate steps, explanations, or extra text. "
        "Follow these formatting rules for the output:\n"
        "- Fractions: 'a/b'\n"
        "- Hexadecimal: exactly as requested (e.g., -0x44194274 or 0x123)\n"
        "- Lists: comma-separated values (e.g., 'a, b, c')\n"
        "- Boolean/Binary: 'True'/'False' or '0'/'1' as appropriate\n"
        "Use only the standard library."
    )

    for attempt in range(2):
        script_reply = env.small(python_prompt, temperature=0.0)
        
        # Robust Code Extraction
        code = ""
        if "```python" in script_reply:
            code = script_reply.split("```python")[1].split("```")[0].strip()
        elif "```" in script_reply:
            code = script_reply.split("```")[1].split("```")[0].strip()
        else:
            code = script_reply.strip()

        if not code or "def solve" in code: # If it just redefined solve, it failed to provide a script
            # Attempt to extract code if the model wrapped the script in a function
            import re
            code_match = re.search(r"```python\s*(.*?)\s*```", script_reply, re.DOTALL)
            if code_match:
                code = code_match.group(1).strip()
            else:
                code = code

        if not code:
            continue

        try:
            # Execute the code
            res = env.python(code)
            if res["stderr"] == "":
                stdout = res["stdout"].strip()
                if stdout:
                    lines = [line.strip() for line in stdout.splitlines() if line.strip()]
                    if lines:
                        return lines[-1]
            else:
                # If stderr exists, we might want to try one more time with a different prompt
                # but for now, we proceed to CoT
                pass
        except Exception:
            continue

    # --- STRATEGY 2: REASONING (CoT) ---
    # Use for logic/relation tasks where Python might be overkill or too rigid.
    reasoning_prompt = (
        f"Task: {task}\n\n"
        "Solve this task carefully, step by step. "
        "Think through the logic (e.g., counting, relationships, or transformations). "
        "At the very end, provide your final answer on a new line "
        "starting with 'FINAL_ANSWER: '. "
        "Ensure the final answer format matches the task's requirements exactly."
    )
    
    reasoning_reply = env.small(reasoning_prompt, temperature=0.0)
    
    # Improved Extraction for CoT
    if "FINAL_ANSWER:" in reasoning_reply:
        ans_part = reasoning_reply.split("FINAL_ANSWER:")[-1].strip()
        # Take only the first line in case the model added more text after the answer
        ans = ans_part.split('\n')[0].strip()
        # Remove surrounding quotes often added by LLMs
        return ans.strip('"').strip("'")

    # --- STRATEGY 3: FALLBACK ---
    # If everything fails, ask for the direct answer.
    fallback_reply = env.small(f"Task: {task}\nProvide only the final answer.", temperature=0.0)
    return fallback_reply.strip().strip('"').strip("'")


def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join(
        f"TASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}" 
        for r in wrong
    )
    
    prompt = (
        "You are an expert AI agent developer. You are improving a self-improving agent.\n"
        "The current version has a score of " + str(report["score"]) + ".\n\n"
        "ANALYSIS OF FAILURES:\n" + cases + "\n\n"
        "INSTRUCTIONS:\n"
        "1. Analyze why the current solve() failed. Common reasons:\n"
        "   - Python script generation failed (syntax, logic, or bad extraction).\n"
        "   - The small model's reasoning was incorrect or formatted poorly.\n"
        "   - The answer extraction logic missed the target.\n"
        "   - The small model was asked to do something it couldn't (like math) without Python.\n"
        "2. Improve the `solve` function. Focus on:\n"
        "   - Better code extraction (use regex or more robust splitting).\n"
        "   - Better handling of different answer types (fractions, hex, strings, lists).\n"
        "   - Better 'FINAL_ANSWER' extraction (handling trailing quotes/newlines).\n"
        "   - Using the 3-call limit more intelligently (e.g., using Python for math-heavy tasks).\n"
        "3. Ensure `improve` and `extract` remain functional.\n\n"
        "Return the complete code in a single ```python block.\n\n"
        "CURRENT SOURCE:\n" + source
    )
    
    improved_code_raw = env.big(prompt)
    return extract(improved_code_raw)
