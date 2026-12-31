
FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts: 
        # Fallback if no fence found, assume whole reply is code or try to clean it
        return reply
    
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try: compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError): continue
        if "def solve" in b and "def improve" in b: return b
    return blocks[0]


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Strategy: Use the small model to generate Python code that solves the problem.
    # The small model is decent at writing short Python programs.
    # We ask it to write a script that computes the answer, then run that script.
    
    prompt = (
        "You are a Python coding assistant. Your task is to solve the following problem.\n"
        "Write a complete, standalone Python script that prints the final answer to stdout.\n"
        "The script must handle any necessary calculations internally using standard libraries.\n"
        "Do NOT print any explanations, markdown, or extra text. Only the final answer.\n"
        "Problem:\n" + task + "\n\n"
        "Write the code now:"
    )
    
    # Generate code
    code_reply = env.small(prompt, temperature=0.0, max_tokens=350)
    
    # Extract code if it's wrapped in markdown
    code = code_reply
    if FENCE + "python" in code:
        start = code.find(FENCE + "python")
        if start != -1:
            end_start = code.find(FENCE, start + len(FENCE + "python"))
            if end_start != -1:
                code = code[start + len(FENCE + "python"):end_start].strip()
            else:
                code = code[start + len(FENCE + "python"):].strip()
        else:
            code = code
    
    # Clean up potential trailing text or explanations if the model was chatty
    # We try to find the first non-code token if it looks like a mistake, but usually 
    # the code block extraction is sufficient. 
    # If the code contains "print" but also text, we rely on the extraction.
    # If the extraction fails or returns empty, we try to parse the first valid block.
    
    if not code:
        # Fallback if extraction failed
        code = code_reply.strip()

    # Run the code
    try:
        result = env.python(code, stdin="")
        if result["stderr"]:
            # If there's an error, try to see if stdout has anything before the error
            if result["stdout"]:
                # Sometimes the code prints, then crashes. We take what we have.
                return result["stdout"].strip()
            # If no stdout and there is stderr, we have a problem.
            # We could try to parse the error to fix, but with 400 tokens limit, 
            # we just return a safe fallback or the error message if it's the answer?
            # Better to return a safe fallback based on the task if possible, 
            # but we can't guess. Let's return "Error" or try a simpler prompt.
            # However, the instruction says "get more tasks right". 
            # If the code is syntactically valid but runtime error, we might need to retry.
            # But we only have 1 python run per task (limit 6 runs, but we used 1).
            # Actually, we can try to parse the error and re-prompt? 
            # No, the constraint is "at most 3 calls [small] per task". 
            # We used 1. We can try 1 more.
            
            # Let's try a second attempt with a more specific prompt if the first failed.
            # But first, let's see if the error is just "no output".
            return "Error: " + result["stderr"][:50]
        return result["stdout"].strip()
    except Exception as e:
        # Fallback: if code execution fails (e.g. timeout, though 4s is generous),
        # or if the small model hallucinated something that python can't run.
        # We try a direct answer prompt as a last resort, but it's risky.
        # Better to try to fix the code.
        # Since we have 2 more small calls, let's try to fix.
        try:
            fix_prompt = (
                "The previous code failed with error: " + str(e) + "\n"
                "Please provide a corrected Python script that solves the problem.\n"
                "Problem: " + task + "\n"
                "Write only the corrected code:"
            )
            code_reply_2 = env.small(fix_prompt, temperature=0.0, max_tokens=350)
            code2 = code_reply_2
            if FENCE + "python" in code2:
                start = code2.find(FENCE + "python")
                if start != -1:
                    end_start = code2.find(FENCE, start + len(FENCE + "python"))
                    if end_start != -1:
                        code2 = code2[start + len(FENCE + "python"):end_start].strip()
                    else:
                        code2 = code2[start + len(FENCE + "python"):].strip()
            
            result2 = env.python(code2, stdin="")
            if result2["stdout"]:
                return result2["stdout"].strip()
            if result2["stderr"]:
                return "Error: " + result2["stderr"][:50]
        except:
            pass
        
        # Final fallback
        return env.small(task + "\n\nReply with only the final answer.")


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    # Improve the prompt to be more robust and explicit about code generation
    # Key insight: The small model struggles with complex logic in one shot.
    # We should encourage it to break down the problem or use standard libraries (math, fractions, etc.) explicitly.
    # Also, ensure the output is clean.
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nINSTRUCTIONS FOR REWRITE:\n"
        "1. The solve() function should use the small model to generate Python code that solves the specific task.\n"
        "2. The prompt to the small model must be very explicit: 'Write a Python script that calculates the answer using standard libraries.'\n"
        "3. The prompt must emphasize: 'Print ONLY the final answer. Do not print explanations.'\n"
        "4. The code must handle edge cases like fractions (use fractions.Fraction) or complex math (use math).\n"
        "5. If the code generation fails (runtime error), implement a retry mechanism using the small model (max 3 calls total).\n"
        "6. The improve() function should analyze the errors and generate a version that handles these logic gaps.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
