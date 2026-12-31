
"""Version 2, improved for robust code generation and error handling."""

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
    """Answer one task. Return the answer as a string.
    Strategy: Construct a precise prompt for the small model to generate a robust Python script.
    The script must handle the specific logic, print the result in a standard format,
    and handle potential errors gracefully.
    """
    # Construct a prompt that emphasizes writing a complete, standalone script.
    # We explicitly tell it to handle the specific input type and output format.
    prompt = f"""
You are a Python coding assistant. Write a complete, runnable Python script that solves the following problem.
Rules:
1. Use only the Python standard library.
2. The script must read the problem logic directly (no external input needed).
3. The script must print ONLY the final answer to stdout.
4. Format the answer clearly:
   - If it's a number, print it as is.
   - If it's a word/phrase, print it as is.
   - If it's a fraction, print it as "numerator/denominator" (reduced).
   - If it's a list, print comma-separated values with spaces after commas.
5. Do not include any markdown, explanations, or debug prints in the final output.
6. Ensure the code is syntactically correct and handles the logic fully.

Problem:
{task}

Write the complete Python code now:
"""
    
    try:
        # Generate the code using the small model
        code = env.small(prompt, temperature=0.0, max_tokens=350)
        
        # Extract the code block if the model wrapped it
        if FENCE + "python" in code:
            code = extract(code)
        elif FENCE in code:
            # Try to extract just the code part if it's not formatted with the specific fence
            parts = code.split(FENCE)
            if len(parts) > 1:
                code = parts[1].split(FENCE)[0]
        
        # Execute the generated code
        result = env.python(code, stdin="")
        
        if result["stderr"]:
            # If there is an error, we might need to try to parse stdout or return a safe fallback
            # But since we want the answer, let's see if stdout has anything useful
            if result["stdout"]:
                return result["stdout"].strip()
            else:
                # If only stderr, return a string representation of the error or a heuristic guess
                # For this version, we return the error message to indicate failure, 
                # but ideally we'd want the model to have fixed it.
                # Let's try to clean up the error message for the user, though it counts as wrong.
                return "Error: " + result["stderr"].strip().split("\n")[-1]
        
        # Clean up the output
        answer = result["stdout"].strip()
        return answer
        
    except Exception as e:
        # Fallback: If code extraction or execution fails completely, try a direct answer
        # This is a last resort as the small model is weak at direct reasoning for complex tasks.
        return env.small("Answer this directly: " + task + "\nReply with only the answer.", temperature=0.0)


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nThe small model is weak at mental arithmetic and spelling but decent at writing short Python programs.\n"
        "The best strategy is to have solve() generate a Python script using env.small() and then execute it with env.python().\n"
        "This avoids the small model making calculation errors.\n"
        "Key improvements needed:\n"
        "1. Ensure the prompt to the small model is very explicit about output formatting (e.g., 'print numerator/denominator').\n"
        "2. Ensure the small model writes robust code that doesn't crash on simple logic errors.\n"
        "3. Handle edge cases like lists, fractions, and relationships correctly in the generated code.\n"
        "4. Make sure the code extraction logic is robust against extra text or markdown.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    
    # We use the big model to generate the improved code
    response = env.big(prompt)
    return extract(response)
