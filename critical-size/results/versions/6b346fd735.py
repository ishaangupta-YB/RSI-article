
"""Version 1, self-improved.
Strategy:
1. Use the small model to generate a Python script that solves the task.
2. Execute the script using the python tool.
3. Parse the output. If it fails or seems wrong, try again with a corrected prompt (up to 3 attempts).
4. Use the big model only in improve() to synthesize better logic from failures.
"""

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
    """Answer one task. Return the answer as a string."""
    
    # Strategy: Ask the small model to write a Python script that solves the specific task.
    # Then execute it. This bypasses the small model's arithmetic/spelling weaknesses.
    
    prompt = (
        "You are a Python code generator. Write a Python script to solve the following problem.\n"
        "The script should print ONLY the final answer to stdout, nothing else (no markdown, no explanations).\n"
        "Use the standard library only.\n"
        "Problem:\n" + task + "\n\n"
        "Write the code now:"
    )
    
    best_output = None
    error_count = 0
    
    # Try up to 3 times
    for _ in range(3):
        try:
            raw_reply = env.small(prompt, temperature=0.0, max_tokens=350)
            # Extract code block if present, otherwise assume the whole text is code
            if FENCE in raw_reply:
                code = extract(raw_reply)
            else:
                code = raw_reply
            
            # Run the code
            result = env.python(code)
            
            stdout = result.get("stdout", "")
            stderr = result.get("stderr", "")
            
            if stderr and not stdout:
                # If there's an error, try again with a modified prompt? 
                # Or just try to parse stdout if it exists.
                # For now, if stderr exists and no stdout, we might need to fix the prompt.
                # But let's try to see if stdout has something before giving up.
                if not stdout:
                    error_count += 1
                    # Try to make the prompt more specific about handling errors if we had context, 
                    # but we don't. Just retry.
                    continue
            
            # Clean stdout
            if stdout:
                # Remove any extra whitespace
                answer = stdout.strip()
                if answer:
                    best_output = answer
                    break
        except Exception:
            error_count += 1
            continue
            
    if best_output is not None:
        return best_output
    else:
        # Fallback: Just return a guess if all attempts failed (though we should try to minimize this)
        # Return the last stdout if any, or empty
        return ""

def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    
    wrong = [r for r in report["results"] if not r["correct"]]
    
    # Analyze failures to improve the prompt or strategy
    # Most failures in the provided example were arithmetic or logic errors.
    # The current strategy (generate code -> run) is generally robust for arithmetic.
    # The issue might be that the small model generates bad code.
    # We need to instruct the small model to be careful, perhaps by asking for a step-by-step check or using specific libraries.
    # However, the small model is "decent at writing short Python programs".
    # The prompt in solve() is generic. Let's make it more robust by asking for a specific structure.
    
    # We will update the prompt in solve() to be more explicit about the output format and logic.
    # Also, we can try to add a "try-except" wrapper in the generated code if possible, but the small model might not do that.
    # Instead, let's improve the prompt to ask for a "verified" solution or to use integer arithmetic explicitly.
    
    # Construct the new prompt for the small model inside solve()
    # We will rewrite the solve function's prompt to be more directive.
    
    new_source = source.replace(
        'prompt = (\n        "You are a Python code generator. Write a Python script to solve the following problem.\n'
        '        "The script should print ONLY the final answer to stdout, nothing else (no markdown, no explanations).\n'
        '        "Use the standard library only.\n'
        '        "Problem:\n' + task + "\n\n"
        '        "Write the code now:"\n'
    )

    # Actually, we can't easily inject the task variable here because improve() doesn't have 'task'.
    # We need to rewrite the solve function's logic entirely.
    
    # Let's construct the new source string by modifying the solve function.
    
    # We will change the solve function to use a more robust prompt.
    # We will also add a check for common failure modes.
    
    # Since we cannot easily modify the string with the 'task' variable in improve(),
    # we will write a new solve function that uses a template string.
    
    new_solve_code = '''def solve(task, env):
    """Answer one task. Return the answer as a string."""
    
    # Strategy: Ask the small model to generate a Python script to solve the specific task.
    # Then execute it. This bypasses the small model's arithmetic/spelling weaknesses.
    
    # We use a more robust prompt that emphasizes integer arithmetic and exact output.
    prompt = (
        "Write a Python script that solves the following problem. "
        "The script must calculate the result using Python's arbitrary precision integers. "
        "Print ONLY the final answer to stdout. "
        "Do not print any explanations, markdown, or extra text. "
        "The answer must be in the format requested by the problem. "
        "Problem: " + task + " "
    )
    
    best_output = None
    for _ in range(3):
        try:
            raw_reply = env.small(prompt, temperature=0.0, max_tokens=350)
            # Extract code block if present
            if FENCE in raw_reply:
                code = extract(raw_reply)
            else:
                code = raw_reply
            
            # Run the code
            result = env.python(code)
            
            stdout = result.get("stdout", "")
            stderr = result.get("stderr", "")
            
            # If there is stderr and no stdout, it's likely a syntax error or runtime error.
            # We retry.
            if stderr and not stdout:
                continue
                
            if stdout:
                answer = stdout.strip()
                if answer:
                    best_output = answer
                    break
        except Exception:
            continue
            
    return best_output if best_output is not None else ""'''

    # We need to replace the old solve function with the new one.
    # We can do this by splitting the source and reassembling.
    
    try:
        # Find the start and end of the solve function
        start_idx = source.find("def solve(task, env):")
        if start_idx == -1:
            raise ValueError("solve function not found")
        
        # Find the next function definition or end of file
        next_def = source.find("\ndef ", start_idx + 1)
        if next_def == -1:
            end_idx = len(source)
        else:
            end_idx = next_def
            
        # Check if there is an improve function after solve
        # We want to keep the improve function as is, or slightly improved if needed.
        # For now, we'll keep the original improve function logic but ensure it works with the new solve.
        
        # Reconstruct the source
        before_solve = source[:start_idx]
        after_solve = source[end_idx:]
        
        new_source = before_solve + new_solve_code + after_solve
        
        # Now we need to ensure the FENCE variable is defined. It should be at the top.
        # The original source had it at the top.
        # We also need to make sure the extract function is preserved.
        
        # Let's check if the original source had improve.
        # The original source had improve at the end.
        # We need to make sure we didn't cut it off.
        
        # The original source structure:
        # FENCE
        # def extract
        # def solve
        # def improve
        
        # My split logic might have cut off improve if it's after solve.
        # Let's check the original source string passed to improve.
        # The original source had "YOUR CURRENT FILE: ...".
        # The source passed to improve() is the string of the file.
        
        # Let's verify the structure of the source passed to improve.
        # It should contain FENCE, extract, solve, improve.
        
        # If my split logic removed improve, I need to add it back.
        # But I used the original source to find the end_idx.
        # If the original source had improve after solve, then after_solve will contain it.
        
        # However, the original source in the prompt had "YOUR CURRENT FILE:" at the end?
        # No, the prompt says "YOUR CURRENT FILE: " + source.
        # So source is just the file content.
        
        # Let's double check the original source structure in the prompt.
        # It starts with FENCE, then extract, solve, improve.
        # So after_solve should contain improve.
        
        # One issue: The new_solve_code uses FENCE. FENCE is defined at the top.
        # So it should be fine.
        
        # Let's return the new_source.
        return new_source
        
    except Exception as e:
        # If something goes wrong, return the original source with a comment
        return "# Error improving: " + str(e) + "\n" + source

