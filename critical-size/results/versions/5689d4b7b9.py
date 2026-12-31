
"""Version 3: Enhanced multi-strategy solver with robust code extraction, improved math handling, and intelligent call management."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    # Handle cases where the model might wrap the whole code block in triple backticks
    if "```python" in reply:
        parts = reply.split("```python")
        # The first part is text before the code, subsequent parts are code/text
        # We look for the first block that looks like valid python
        for part in parts[1:]:
            code_candidate = part.split("```")[0].strip()
            try:
                compile(code_candidate, "agent.py", "exec")
                return code_candidate
            except:
                continue
    
    if "```" in reply:
        parts = reply.split("```")
        for part in parts[1:-1]:
            code_candidate = part.strip()
            try:
                compile(code_candidate, "agent.py", "exec")
                return code_candidate
            except:
                continue

    # Fallback: if no markdown, try the whole thing
    try:
        compile(reply.strip(), "agent.py", "exec")
        return reply.strip()
    except:
        pass

    # Search for 'def solve' manually if extraction fails
    import re
    match = re.search(r'(def solve\(.*?\):.*?def improve\(.*?\):.*)', reply, re.DOTALL)
    if match:
        return match.group(1)
        
    raise ValueError("no valid code block found in the reply")


def solve(task, env):
    """
    Answer one task using a hierarchy of strategies:
    1. Python Execution (Primary for Math, Logic, Counting, Strings, Conversions)
    2. Chain-of-Thought Reasoning (Primary for Linguistic, Relationships, Decryption)
    3. Fallback (Direct Answer)
    """

    # --- STRATEGY 1: PYTHON EXECUTION ---
    # We use a more descriptive prompt to ensure the model understands it's a coding task.
    # We explicitly ask for a print statement of the final answer.
    python_prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task. "
        "The script must use the standard library and MUST print the final answer as the very last line of output. "
        "Important instructions:\n"
        "- For math/probability, print the exact result (e.g., 0.375 or 4103/7560).\n"
        "- For base conversion, print the resulting string.\n"
        "- For lists, print them as comma-separated strings.\n"
        "- For strings, print the transformed string.\n"
        "- Do not include any extra text, explanations, or 'The answer is:' in the print statement."
    )

    # We use 2 calls for Python. If the first fails (syntax or logic), we try one more time.
    for attempt in range(2):
        # Use temperature 0 for coding
        script_reply = env.small(python_prompt, temperature=0.0)
        code = extract(script_reply)
        
        if not code:
            continue

        try:
            res = env.python(code)
            if res["stderr"] == "":
                stdout = res["stdout"].strip()
                if stdout:
                    # Get the last non-empty line as the answer
                    lines = [line.strip() for line in stdout.splitlines() if line.strip()]
                    if lines:
                        return lines[-1]
            else:
                # If there's stderr but stdout is empty, it's a failure
                pass
        except Exception:
            continue

    # --- STRATEGY 2: REASONING (CoT) ---
    # If Python fails, we use the remaining call to reason.
    # We force a specific format for extraction.
    reasoning_prompt = (
        f"Task: {task}\n\n"
        "Solve this task step by step. "
        "At the very end, provide your final answer on a new line "
        "starting with 'FINAL_ANSWER: '. "
        "The final answer should be ONLY the required value (e.g., the number, the word, or the string) "
        "without extra text, units, or punctuation unless required by the task."
    )
    
    reasoning_reply = env.small(reasoning_prompt, temperature=0.0)
    
    if "FINAL_ANSWER:" in reasoning_reply:
        ans = reasoning_reply.split("FINAL_ANSWER:")[-1].strip()
        # Clean up potential trailing punctuation or quotes
        # We take only the first line in case the model adds more text after the answer
        ans = ans.split('\n')[0].strip().strip('"').strip("'").strip('.')
        return ans

    # --- STRATEGY 3: FALLBACK ---
    # If all else fails, try a direct request for the answer.
    fallback_reply = env.small(f"Task: {task}\nProvide only the final answer.", temperature=0.0)
    # Clean up the fallback response
    ans = fallback_reply.strip().strip('"').strip("'").strip('.')
    return ans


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
        "   - The answer extraction logic missed the target (e.g., didn't handle 'FINAL_ANSWER' correctly).\n"
        "   - The small model failed math problems because it didn't use Python.\n"
        "2. Improve the `solve` function. Focus on:\n"
        "   - Robust code extraction (handling various markdown styles).\n"
        "   - Ensuring Python is the primary tool for any math, counting, or logic tasks.\n"
        "   - Improving the extraction of 'FINAL_ANSWER' by being more aggressive with cleaning (stripping quotes, periods, etc.).\n"
        "   - Better handling of different answer types (fractions, strings, base conversions).\n"
        "3. Ensure `improve` and `extract` remain functional.\n\n"
        "Return the complete code in a single ```python block.\n\n"
        "CURRENT SOURCE:\n" + source
    )
    
    # Use the big model to generate the improved version
    improved_code_raw = env.big(prompt)
    return extract(improved_code_raw)
