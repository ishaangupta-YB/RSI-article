
"""Version 1, improved by an agent. The agent may rewrite every line of this file, including improve()."""

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts: 
        # Fallback: try to find any python block even if split failed or format is weird
        import re
        match = re.search(r'```python(.*?)```', reply, re.DOTALL)
        if match: return match.group(1)
        raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try: compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError): continue
        if "def solve" in b and "def improve" in b: return b
    return blocks[0]

def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Strategy: Use the small model to generate a Python script that solves the task logic.
    # This offloads arithmetic, logic, and string manipulation to the interpreter,
    # avoiding the model's weaknesses in math and spelling.
    
    # First, try to detect the task type and generate a solver script.
    # We construct a prompt that asks the model to write code to solve the specific task instance.
    
    attempt_count = 0
    max_attempts = 3
    
    while attempt_count < max_attempts:
        prompt = f"""
You are a code generator. I will give you a task description and a specific input.
Your job is to write a complete, runnable Python script that prints the answer to the task.
Do not print any explanations, just the final answer on stdout.
Use only the standard library.

Task: {task}

Input/Instance: {task}
(Note: The task description contains the specific numbers/strings to solve for).

Write the Python code now. Wrap the code in ```python ... ``` blocks.
"""
        reply = env.small(prompt, max_tokens=350)
        
        # Try to extract and run the code
        blocks = reply.split(FENCE + "python")[1:]
        code = None
        if blocks:
            # Join all parts to get the full block if split across lines weirdly
            full_block = (FENCE + "python").join(blocks)
            # Clean up: remove the opening fence if it's at the start of a block logic, 
            # but our split logic above handles the delimiter. 
            # Let's just take the first valid part that looks like code.
            candidate = full_block.rsplit(FENCE, 1)[0]
            try:
                compile(candidate, "<string>", "exec")
                # Check if it has solve or just runs directly? 
                # The prompt asked for a script that prints. It might not define solve.
                # We need to adapt: if the generated code has a main block, we might need to run it.
                # But the environment expects solve() to return the answer.
                # Let's assume the generated code might define a function or just run.
                # To be safe, let's store the code and see if we can run it via env.python.
                # However, we need the answer as a string for the return value of solve().
                # Strategy: Generate code that calculates the answer, then run it via env.python.
                code = candidate
            except:
                candidate = blocks[0] if blocks else ""
                try: compile(candidate, "<string>", "exec")
                except: pass
            
        if code:
            # Run the generated code via the interpreter to get the answer
            # We wrap it to ensure it prints to stdout and capture output
            # Since the model might output "print(result)" or just "result", we parse.
            # Better: Ask the model to output ONLY the print statement or the value.
            # Let's refine the generation request to be safer.
            pass
            
        # Refined approach: Ask model for code that defines a function `get_answer()` 
        # and calls it, OR just prints. Then we run it.
        
        # Actually, simpler approach given constraints:
        # Ask model to write code that solves it. Then run that code with env.python.
        # Capture stdout.
        
        # Re-prompt to be more explicit about code structure
        safe_prompt = f"""
Write a Python script that solves the following problem. 
The script should print the final answer to stdout and exit.
Problem: {task}
Language: Python (standard library only)
Format: Return ONLY the code inside ```python ... ``` blocks.
"""
        reply = env.small(safe_prompt, max_tokens=350)
        
        # Extract code
        import re
        match = re.search(r'```python\s*(.*?)```', reply, re.DOTALL)
        if match:
            code = match.group(1)
            # Clean up common issues
            code = code.strip()
            # Remove trailing comments
            if '\n' in code:
                code = code.split('\n')[0] if '\n' in code else code # simplistic
            # Re-extract just in case split logic was messy
            try:
                # Compile to check syntax
                compile(code, "<gen>", "exec")
                # Run it
                result = env.python(code)
                output = result.get("stdout", "")
                err = result.get("stderr", "")
                if output:
                    # Extract the last non-empty line
                    lines = [l.strip() for l in output.split('\n') if l.strip()]
                    if lines:
                        final_ans = lines[-1]
                        # Validate: is it a number? string?
                        return final_ans
            
            except:
                pass
            
            # If extraction failed, try fallback parsing on the raw reply
            # Just in case regex didn't catch the fences correctly
            parts = reply.split(FENCE + "python")[1:]
            if parts:
                candidate = (FENCE + "python").join(parts).rsplit(FENCE, 1)[0]
                try: compile(candidate, "<gen>", "exec")
                except: pass

    # Fallback: If code generation fails, try to reason directly with small model (less reliable)
    # But given the prompt failed, we return empty or try simple heuristics?
    # No, let's try one last direct reasoning attempt if code failed
    return env.small(task + "\n\nUse Python code to solve this mentally if possible, otherwise reason step-by-step.")

def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file.\n"
        "Your goal is to make solve() more robust by using code generation with the interpreter.\n"
        "The small model is bad at math and spelling but good at generating code.\n"
        "The interpreter is perfect at math and spelling if given correct code.\n"
        "Rewrite solve() to: 1) Ask the small model to write a Python script for the task. 2) Run that script with env.python. 3) Return the stdout.\n"
        "Handle errors gracefully (try 3 times).\n\n"
        "Rules: Keep def solve and def improve signatures. Use only stdlib.\n\n"
        "YOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
