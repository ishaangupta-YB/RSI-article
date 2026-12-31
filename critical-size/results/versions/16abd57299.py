
"""Version 3, improved for robust code generation, extraction, and logical reasoning."""

FENCE = "`" * 3

def extract(reply):
    """Find the Python code block in a reply. Handles various markdown styles."""
    # Normalize fences to handle variations
    normalized = reply.replace("```", FENCE)
    
    parts = normalized.split(FENCE + "python")
    if len(parts) < 2:
        parts = normalized.split(FENCE)
        # If split by fence alone, the first part is preamble, subsequent are code blocks
        # We need to look for 'python' inside or just assume the first non-empty code block
        # Let's try to find a block that looks like python code
    
    # Reconstruct candidates
    candidates = []
    
    if len(parts) >= 2:
        # Format: preamble + python + code + ...
        # parts[1] starts with the code
        main_part = parts[1]
        # Split by the closing fence if it exists in the remaining string
        if FENCE in main_part:
            code = main_part.split(FENCE)[0]
            candidates.append(code)
        else:
            candidates.append(main_part)
            
    # Fallback: try to find any block that starts with 'def' or is clearly code
    if not candidates:
        # Split by fence again to find any block
        all_parts = normalized.split(FENCE)
        for i, p in enumerate(all_parts):
            if p.strip():
                # Check if it looks like code
                if 'def ' in p or 'print(' in p or 'import' in p:
                    # Clean up the block
                    code = p.strip()
                    candidates.append(code)
    
    # Filter candidates: must contain 'def solve' or be a valid script
    # We prioritize the one that has 'def solve' and 'def improve' as per the original logic,
    # but for solve(), we just need a script that runs.
    # However, the prompt asks for a full file with both functions? 
    # The original file had both. The small model might return just the solve logic or the whole file.
    # Let's try to compile each candidate.
    
    valid_blocks = []
    for b in candidates:
        try:
            compile(b, "agent.py", "exec")
            if "def solve" in b or "print" in b: # Must do something
                valid_blocks.append(b)
        except (SyntaxError, ValueError):
            continue
            
    if not valid_blocks:
        # Last resort: return the first non-empty part that looks like code
        if candidates:
            return candidates[0]
        raise ValueError("No valid code block found")
        
    # Prefer the block that has the full structure if available, otherwise the first valid one
    # The original logic preferred the one with both defs.
    for b in valid_blocks:
        if "def solve" in b and "def improve" in b:
            return b
            
    return valid_blocks[0]


def solve(task, env):
    """Answer one task. Return the answer as a string.
    Strategy: Use the small model to generate a complete Python script that solves the problem.
    The script must print ONLY the final answer.
    """
    
    # Construct a prompt that forces the model to write a script that does the calculation.
    # We emphasize "Think step by step in comments, but only print the result".
    prompt = f"""You are a Python coding assistant.
Your goal is to solve the following problem by writing a complete Python script.
The script must:
1. Define a function solve() that contains the logic.
2. Call solve() at the end.
3. Print ONLY the final answer to stdout. No extra text, no explanations, no code output.
4. Use only standard library.
5. Do all arithmetic in Python.

Problem:
{task}

Write the complete Python code now. Include the shebang if needed, but ensure it prints only the answer.
"""
    
    try:
        # Generate code
        code = env.small(prompt, temperature=0.0, max_tokens=350)
        
        # Extract code
        code = extract(code)
        
        # Execute code
        result = env.python(code, stdin="")
        
        # Handle output
        stdout = result["stdout"].strip()
        stderr = result["stderr"].strip()
        
        if stdout:
            return stdout
        
        if stderr:
            # If execution failed, try to return the error or a fallback
            # Since we can't retry easily without using the 3 calls, we return the error cleaned up
            # Or try to infer if it's a "No output" case
            if "No output" in stderr:
                return "Error: No output"
            return stderr
            
        return "Error: No output"
        
    except Exception as e:
        return "Error: " + str(e)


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
        "Common failures: Syntax errors, incorrect logic, printing extra text, failing to extract code.\n"
        "Fixes to implement:\n"
        "1. Make the prompt to the small model extremely strict about outputting ONLY the answer code.\n"
        "2. Improve the code extraction logic to handle various markdown styles and ensure it captures the full script.\n"
        "3. Ensure the generated code handles the problem logic correctly (e.g., counting legs, base conversion).\n"
        "4. Add robust error handling for the execution step.\n"
        "5. In the prompt, explicitly ask the model to 'print the result' and 'do not print anything else'.\n\n"
        "Reply with the complete new file in one ```python code block."
    )
    
    # We use the big model to generate the improved code
    response = env.big(prompt)
    return extract(response)
