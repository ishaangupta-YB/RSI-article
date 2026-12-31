
"""Version 3, improved for robust code generation, extraction, and logical reasoning."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    # Normalize fences to handle variations
    normalized = reply.replace("```", FENCE)
    
    # Split by the specific python fence pattern
    parts = normalized.split(FENCE + "python")
    if not parts:
        # Try without 'python' tag
        parts = normalized.split(FENCE)
        
    if not parts:
        raise ValueError("no file in the reply")
    
    # The first part is usually preamble, so we start from index 1 if it exists
    # If the split didn't find 'python', parts[0] might be the code if it's just fenced
    # But if we split by 'python', parts[0] is before it.
    
    # Let's collect all potential code blocks
    blocks = []
    
    # If we split by "```python", the first element is the preamble, subsequent are code blocks
    if FENCE + "python" in normalized:
        raw_parts = normalized.split(FENCE + "python")
        # raw_parts[0] is preamble, raw_parts[1:] are code blocks
        for p in raw_parts[1:]:
            # p contains code followed by the closing fence or end of string
            if FENCE in p:
                code, _ = p.split(FENCE, 1)
            else:
                code = p
            blocks.append(code)
    else:
        # Fallback: try splitting by generic fence if no python tag found
        # This handles cases like ```text or just ```
        raw_parts = normalized.split(FENCE)
        # raw_parts[0] might be empty or preamble
        for i, p in enumerate(raw_parts):
            if i == 0:
                # Check if the first part is actually code (unlikely if split by fence)
                # But if the file starts with code without fence, this logic might fail.
                # Assuming standard markdown behavior: preamble, fence, code, fence, ...
                # If no fence found, we might have just raw text.
                continue
            # p is content between fences
            if p.strip():
                blocks.append(p)
    
    if not blocks:
        # If no blocks found, maybe the whole reply is code?
        if reply.strip():
            blocks.append(reply)
        else:
            raise ValueError("no file in the reply")

    # Filter and validate blocks
    valid_blocks = []
    for b in blocks:
        try: 
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError): 
            continue
        if "def solve" in b and "def improve" in b: 
            valid_blocks.append(b)
            
    # If we found valid blocks, return the first one (usually the most complete)
    if valid_blocks:
        return valid_blocks[0]
        
    # If no valid blocks found (maybe syntax errors in all, or missing functions), return the first non-empty block
    if blocks:
        return blocks[0]
        
    raise ValueError("no valid code block found")


def solve(task, env):
    """Answer one task. Return the answer as a string.
    Strategy: Use the small model to generate Python code that solves the problem.
    The prompt will be very explicit about the format and logic to minimize errors.
    """
    # Construct a highly structured prompt
    # Emphasize: Use Python for all math, no mental math, print only the result.
    prompt = f"""You are a Python coding assistant.
Your goal is to solve the following problem by writing a Python script.
The script must print ONLY the final answer to stdout.
Do not print anything else (no explanations, no debug info, no code).
The answer should be a number, a string, or a simple fraction.

Problem:
{task}

Requirements:
1. Use only standard library.
2. Perform ALL calculations inside the Python code. Do not do math in your head.
3. Print the final answer directly.
4. If the answer is text, print the exact text.
5. If the answer is a number, print it as a number.
6. Ensure the code is syntactically correct and runs without errors.

Write the complete Python code now:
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
            # If code failed, try to infer from stderr or return a safe default
            # Since we can't retry easily without consuming tokens, return stderr if clean, or a safe error
            # However, sometimes stderr contains the traceback but stdout is empty.
            # We should try to see if the error message helps, but the rule is "return the answer".
            # If execution fails, we might return the error string if it looks like an answer, or "Error".
            # Given the constraint "Answers are compared with the expected answer by exact match", 
            # returning an error string is usually wrong unless the task asks for an error.
            # But we have no other info. Let's return stderr if it's not a huge traceback, otherwise "Error".
            # Actually, let's try to be robust: if stdout is empty, and stderr has something, 
            # it's better to return the stderr content if it looks like a partial answer?
            # No, safer to return a generic error string if stdout is empty.
            # But wait, maybe the code printed something to stderr? Unlikely for this task type.
            # Let's return stderr if it's short and doesn't look like a trace, else "Error".
            if len(stderr) < 50 and "Traceback" not in stderr:
                return stderr
            return "Error"
            
        # Fallback if both empty
        return "Error: No output"
        
    except Exception as e:
        # If extraction or execution fails completely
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
        "Common failures: Syntax errors in generated code, incorrect logic, printing extra text, failing to extract code.\n"
        "Fixes to implement:\n"
        "1. Make the prompt to the small model extremely strict about outputting ONLY the answer code, with no markdown if possible, or handle markdown robustly.\n"
        "2. Improve the code extraction logic to handle various markdown styles and edge cases (e.g., missing fences, extra text).\n"
        "3. Ensure the generated code handles the problem logic correctly (e.g., counting legs, base conversion, probability) by explicitly doing math in code.\n"
        "4. Add error handling for the execution step to return meaningful errors if code fails.\n"
        "5. For relationship tasks, ensure the code parses the relationships correctly if possible, or just prints the answer if the problem is simple logic.\n"
        "6. For cipher tasks, ensure the code implements the decryption logic (e.g., shift cipher) correctly.\n\n"
        "Reply with the complete new file in one ```python code block."
    )
    
    # We use the big model to generate the improved code
    response = env.big(prompt)
    return extract(response)
