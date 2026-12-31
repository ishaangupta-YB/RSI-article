
FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts: 
        # Fallback if no fence found, try to extract the whole thing if it looks like code
        if "def solve" in reply and "def improve" in reply:
            return reply
        raise ValueError("no file in the reply")
    
    # Combine all parts to handle potential split issues, then try to parse
    full_text = (FENCE + "python").join(parts)
    
    # Strategy 1: Try the whole combined text if it looks like a complete file
    try:
        compile(full_text, "agent.py", "exec")
        if "def solve" in full_text and "def improve" in full_text:
            return full_text
    except:
        pass

    # Strategy 2: Try individual blocks
    blocks = [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
            except (SyntaxError, ValueError): continue
            if "def solve" in b and "def improve" in b: return b
            
    # If nothing works, return the first non-empty block that contains the functions
    for b in blocks:
        if "def solve" in b and "def improve" in b:
            return b

    return blocks[0] if blocks else ""


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    
    # Strategy: Use the small model to write a Python script that solves the task,
    # then execute it. This leverages the small model's strength in code generation
    # and the python runner's strength in calculation and string manipulation.
    
    prompt = f"""You are a Python code generator. Write a script to solve the following problem.
The script should print ONLY the final answer.
Do not print explanations, prompts, or extra text.

Problem:
{task}

Write the Python code below.
"""

    # Call the small model to get the code
    code_response = env.small(prompt, temperature=0.0, max_tokens=350)
    
    # Extract the code block from the response
    # The small model might just return code or wrap it.
    # We'll try to find a block or just use the whole thing if it looks valid
    candidate_code = code_response.strip()
    
    # If it contains markdown fences, try to extract
    if FENCE in candidate_code:
        # Try to extract the python part
        parts = candidate_code.split(FENCE + "python")
        if len(parts) > 1:
            candidate_code = parts[1].split(FENCE)[0]
        else:
            parts = candidate_code.split("```python")
            if len(parts) > 1:
                candidate_code = parts[1].split("```")[0]
    
    # Clean up the code
    candidate_code = candidate_code.strip()
    
    # Run the code
    result = env.python(candidate_code, stdin="")
    
    if result["stderr"]:
        # If execution failed, try a simpler fallback or return error
        # Fallback: Just return the small model's direct answer if code failed
        # But the prompt asked for code, so let's try to parse the last line or similar
        # For now, return the stdout if available, else error
        if result["stdout"]:
            return result["stdout"].strip()
        return "Error: " + result["stderr"]
    
    return result["stdout"].strip()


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
        + "\n\nThe key failure mode is likely relying on the small model for direct answers (arithmetic, spelling, logic) instead of generating code to run. "
        "Improve solve() to ALWAYS generate Python code using env.small() and then execute it with env.python() if possible, unless the task is purely text-based generation that is too complex for the small model.\n"
        "Ensure the code generation prompt is very explicit to only output the answer.\n"
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    
    return extract(env.big(prompt))
