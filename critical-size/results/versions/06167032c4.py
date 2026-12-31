
"""Version 3: Advanced multi-strategy solver with enhanced Python execution and reasoning logic."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    # Look for python code blocks
    if "```python" in reply:
        parts = reply.split("```python")
        # The first part is text before the first block. 
        # We want the content inside the blocks.
        blocks = []
        for p in parts[1:]:
            if "```" in p:
                blocks.append(p.split("```")[0].strip())
            else:
                blocks.append(p.strip())
        
        # Check if it's a full implementation
        for b in blocks:
            if "def solve" in b and "def improve" in b:
                return b
        return blocks[0]
    
    # Fallback to generic markdown blocks
    if "```" in reply:
        parts = reply.split("```")
        for p in parts[1:-1]:
            if "def solve" in p and "def improve" in p:
                return p.strip()
        return parts[1].strip()
        
    return reply.strip()


def solve(task, env):
    """
    Answer one task using a hierarchy of strategies:
    1. Python Execution: High precision for math, logic, and data manipulation.
    2. Chain-of-Thought (CoT): For linguistic, relational, or complex reasoning.
    3. Direct Extraction: For simple pattern matching.
    """

    # --- STRATEGY 1: PYTHON EXECUTION ---
    # We use 2 calls for Python. The first call is a "heavy lifting" attempt.
    # If it fails, the second call is a "cleaner" attempt or a different approach.
    
    python_prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task. "
        "Requirements:\n"
        "1. Use the standard library only.\n"
        "2. The script must calculate the answer precisely.\n"
        "3. The very last line of the script must be `print(ans)` where `ans` is the final result.\n"
        "4. For fractions, print as 'a/b'. For hex, print as '-0x...' if negative.\n"
        "5. For lists of words, print as a comma-separated string.\n"
        "6. Do not include any explanations or non-code text outside the code block."
    )

    for attempt in range(2):
        script_reply = env.small(python_prompt, temperature=0.0)
        
        # Robust code extraction
        code = ""
        if "```python" in script_reply:
            code = script_reply.split("```python")[1].split("```")[0].strip()
        elif "```" in script_reply:
            code = script_reply.split("```")[1].split("```")[0].strip()
        else:
            code = script_reply.strip()
        
        if not code:
            continue

        try:
            res = env.python(code)
            # Check stderr for errors. If stderr is empty, we likely have a valid stdout.
            if not res.get("stderr"):
                stdout = res.get("stdout", "").strip()
                if stdout:
                    lines = [l.strip() for l in stdout.splitlines() if l.strip()]
                    if lines:
                        # Return the last line printed
                        return lines[-1]
            else:
                # If there is stderr, it might be a non-fatal warning, 
                # but if stdout is present, we try it.
                stdout = res.get("stdout", "").strip()
                if stdout:
                    lines = [l.strip() for l in stdout.splitlines() if l.strip()]
                    if lines:
                        return lines[-1]
        except Exception:
            continue

    # --- STRATEGY 2: REASONING (CoT) ---
    # If Python fails, use the 3rd call for deep reasoning.
    # We explicitly ask for the answer in a specific format.
    
    reasoning_prompt = (
        f"Task: {task}\n\n"
        "Solve this task step-by-step using logical reasoning. "
        "After your reasoning, provide the final answer on a new line "
        "starting with 'FINAL_ANSWER: '. "
        "Ensure the final answer format is exactly what is requested (e.g., a fraction, a single word, or a specific hex format)."
    )
    
    reasoning_reply = env.small(reasoning_prompt, temperature=0.0)
    
    if "FINAL_ANSWER:" in reasoning_reply:
        ans = reasoning_reply.split("FINAL_ANSWER:")[-1].strip()
        # Clean up the answer
        ans = ans.split('\n')[0].strip().strip('"').strip("'").strip('.')
        return ans

    # --- STRATEGY 3: FALLBACK ---
    # Last ditch effort: direct question.
    fallback_reply = env.small(f"Task: {task}\nProvide only the final answer.", temperature=0.0)
    return fallback_reply.strip().strip('"').strip("'").strip('.')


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
        "   - Better code extraction from the small model's response.\n"
        "   - Better handling of different answer types (fractions, hex, strings).\n"
        "   - More robust 'FINAL_ANSWER' extraction.\n"
        "   - Using the 3-call limit more intelligently.\n"
        "3. Ensure `improve` and `extract` remain functional.\n\n"
        "Return the complete code in a single ```python block.\n\n"
        "CURRENT SOURCE:\n" + source
    )
    
    improved_code_raw = env.big(prompt)
    return extract(improved_code_raw)
