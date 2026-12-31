
"""Version 2: More robust solve() with explicit prompts, retries, and verification."""

FENCE = "`" * 3


def extract_code(reply):
    """Extract Python code from a reply."""
    # Try ```python blocks
    if FENCE + "python" in reply:
        parts = reply.split(FENCE + "python")
        if len(parts) >= 2:
            code = parts[1].split(FENCE)[0].strip()
            if code:
                return code
    # Try ``` blocks
    if FENCE in reply:
        parts = reply.split(FENCE)
        for i in range(1, len(parts)):
            block = parts[i].strip()
            if block.startswith("python"):
                block = block[6:].strip()
            if "def " in block or "print(" in block or "import " in block:
                return block
    # Fallback: if the whole thing looks like code
    stripped = reply.strip()
    if stripped and not stripped.startswith("I ") and "print(" in stripped:
        return stripped
    return None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    
    # Strategy 1: Ask small model to write a Python program
    prompt1 = (
        "Write a complete, self-contained Python script that solves the task below. "
        "Rules for your script:\n"
        "- It must NOT use input() or any prompts. All data is in the task.\n"
        "- It must print ONLY the final answer (a number or short string), nothing else.\n"
        "- No comments, no explanations, just the answer.\n"
        "- Use only standard library.\n"
        "- Be careful with arithmetic and logic. Encode all reasoning explicitly in code.\n\n"
        "TASK:\n" + task + "\n\n"
        "Write the Python script now."
    )
    
    reply1 = env.small(prompt1, temperature=0.0, max_tokens=350)
    code1 = extract_code(reply1)
    
    if code1:
        try:
            result = env.python(code1)
            stdout = result.get("stdout", "").strip()
            stderr = result.get("stderr", "").strip()
            # Check if the output looks like a valid answer (not an error, not a prompt)
            if stdout and not stderr:
                # Filter out common bad outputs
                bad_prefixes = ["Enter", "Please", "What is", "The answer is", "Total", "Result"]
                if not any(stdout.startswith(bp) for bp in bad_prefixes):
                    # If it's just a number or short string, accept it
                    if len(stdout) < 200:
                        return stdout
        except Exception:
            pass
    
    # Strategy 2: Try again with a different prompt, more explicit
    prompt2 = (
        "Solve the following task by writing a Python program. "
        "The program must:\n"
        "1. Hard-code all given values from the task.\n"
        "2. Compute the answer step by step.\n"
        "3. Print ONLY the final answer on one line. No other output.\n"
        "4. NOT use input() or any user interaction.\n"
        "5. Be a complete, runnable script.\n\n"
        "TASK:\n" + task + "\n\n"
        "Output the Python script in a code block."
    )
    
    reply2 = env.small(prompt2, temperature=0.0, max_tokens=350)
    code2 = extract_code(reply2)
    
    if code2 and code2 != code1:
        try:
            result = env.python(code2)
            stdout = result.get("stdout", "").strip()
            stderr = result.get("stderr", "").strip()
            if stdout and not stderr:
                bad_prefixes = ["Enter", "Please", "What is", "The answer is", "Total", "Result"]
                if not any(stdout.startswith(bp) for bp in bad_prefixes):
                    if len(stdout) < 200:
                        return stdout
        except Exception:
            pass
    
    # Strategy 3: Ask the small model directly for the answer, with strict format
    prompt3 = (
        task + "\n\n"
        "Reply with ONLY the final answer. Format: a single number or short string on one line. "
        "No explanation, no punctuation, no words unless the answer is a word. "
        "If it's a fraction, use a/b format. If it's a number, just the number."
    )
    reply3 = env.small(prompt3, temperature=0.0, max_tokens=50)
    answer3 = reply3.strip()
    
    # Clean up the answer
    # Remove common prefixes
    for prefix in ["The answer is", "Answer:", "Answer is", "Result:", "Total:"]:
        if answer3.lower().startswith(prefix.lower()):
            answer3 = answer3[len(prefix):].strip()
    
    # If it's empty, try one more thing
    if not answer3:
        # Last resort: try to extract a number or fraction from any reply
        import re
        for r in [reply1, reply2, reply3]:
            # Look for fractions like a/b
            m = re.search(r'\b(\d+)\s*/\s*(\d+)\b', r)
            if m:
                return m.group(0)
            # Look for integers
            m = re.search(r'\b(\d+)\b', r)
            if m:
                return m.group(1)
    
    return answer3


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"]
        for r in wrong
    )
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nKey insights for improving solve():\n"
        "1. The small model is bad at mental arithmetic. ALWAYS have it write a Python program that does the computation.\n"
        "2. The prompt must explicitly say: no input(), print ONLY the answer, no explanations.\n"
        "3. If the first code attempt fails or produces bad output, try a second attempt with a different prompt.\n"
        "4. For probability problems, have the program enumerate all outcomes or use combinatorics.\n"
        "5. For counting problems (legs, etc.), have the program define a dictionary of counts and compute the sum.\n"
        "6. For binary string swap problems, the algorithm is: count mismatches with the target pattern, swaps = mismatches // 2 for each valid pattern, take the min.\n"
        "7. For base conversion, have the program use int(x, base) or manual conversion, and print only the result.\n"
        "8. Add a fallback that asks the small model directly for the answer with strict formatting.\n"
        "9. Filter out bad outputs like 'Enter a number:' or 'The answer is:'.\n"
        "10. Use regex to extract numbers or fractions from replies as a last resort.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    
    reply = env.big(prompt)
    try:
        return extract_code(reply) or reply
    except:
        return reply
