
"""Version 3, improved for robust code generation, extraction, and logical reasoning."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    # Normalize fences to handle variations (triple backticks or triple quotes)
    # Replace standard triple backticks with our normalized fence
    normalized = reply.replace("```", FENCE)
    
    parts = normalized.split(FENCE + "python")
    if not parts:
        # Try without 'python' tag
        parts = normalized.split(FENCE)
        
    if not parts:
        raise ValueError("no file in the reply")
    
    # Reconstruct the main block (everything between the first fence pair)
    # parts[0] is text before the first fence, parts[1] is the content after the first tag
    # We want to join parts[1:] to get the full code block content if split occurred
    # But if split by 'python', parts[1] starts the code.
    # If split by just fence, parts[1] starts the code.
    
    # Let's try to get the content between the first opening fence and the first closing fence
    # Since we replaced ``` with FENCE, we look for FENCE + tag
    # If we split by FENCE + "python", parts[1] is the code (up to next FENCE)
    
    code_candidates = []
    
    if len(parts) > 1:
        # If we found a python block
        # The first part is the code
        first_code = parts[1]
        # If there are more parts, they might be extra blocks or text
        # We assume the first valid block is the one we want, but let's collect all potential blocks
        # to try them.
        
        # Reconstruct the first block: take content until the next FENCE
        # Since we split by FENCE, the next FENCE would be the start of the next split part?
        # No, split removes the delimiter.
        # If the text is `FENCE python` `code` `FENCE`, split gives ['', 'code'] (if no more text)
        # If text is `FENCE python` `code` `FENCE` `more` `FENCE`, split gives ['', 'code ', 'more']
        # So parts[1] is 'code ' (and potentially more if the next fence wasn't there).
        # We need to find the first FENCE in the remaining string to truncate.
        
        # Actually, let's just try to compile the raw parts first.
        # But parts[1] might contain trailing text if the closing fence wasn't perfect.
        # Let's try to split parts[1] by FENCE to isolate the code.
        sub_parts = parts[1].split(FENCE)
        code_candidates.append(sub_parts[0])
        
        # If there were multiple blocks in the original response
        if len(parts) > 2:
            # parts[2] is after the first closing fence (or start of next block if no closing)
            # Let's assume the structure is FENCE code FENCE FENCE code FENCE
            # If we split by FENCE+python, we lost the closing fence info.
            # Let's just iterate through the original normalized string to find code blocks.
            pass

    # Fallback: Simple regex-like approach to find code blocks
    # Find all occurrences of FENCE + tag + ... + FENCE
    import re
    # Pattern: FENCE followed by optional tag, then code, then FENCE
    # We need to handle the case where the tag might be missing or different
    # Let's try to extract anything between FENCE and FENCE that looks like Python
    # But simpler: Just try to find the first block that looks like Python
    
    # Let's try a different approach: Find the first FENCE, skip the tag, find the next FENCE
    start_idx = normalized.find(FENCE)
    if start_idx != -1:
        # Skip the first FENCE
        rest = normalized[start_idx + len(FENCE):]
        # Check for tag
        tag_end = rest.find(FENCE)
        if tag_end == -1:
            # No closing fence found? Take everything
            code_candidates.append(rest)
        else:
            # Found closing fence? Wait, the first FENCE was the opening.
            # If the text is FENCE python code FENCE
            # rest is "python code FENCE..."
            # We need to find the closing FENCE.
            # But the tag is at the start of rest.
            # Let's find the next FENCE after the tag.
            
            # If the first FENCE was the opening, we need to find the closing one.
            # The closing one is the next occurrence of FENCE.
            # But wait, the split logic earlier was better if we handle the tag.
            pass

    # Let's revert to a robust extraction:
    # 1. Find the first occurrence of FENCE.
    # 2. Read until the next FENCE.
    # 3. If the content after the first FENCE starts with "python", "py", or is empty, it's a code block.
    # 4. If not, it's a comment or text, skip to next FENCE.
    
    candidates = []
    idx = 0
    n = len(normalized)
    while idx < n:
        if normalized[idx:idx+len(FENCE)] == FENCE:
            # Start of a block
            block_start = idx + len(FENCE)
            # Find end of block
            block_end = normalized.find(FENCE, block_start)
            if block_end == -1:
                block_end = n
            block_content = normalized[block_start:block_end]
            
            # Check if it's a python block
            # Strip leading whitespace and check for 'python' or 'py'
            stripped = block_content.strip()
            if stripped.startswith("python") or stripped.startswith("py") or (not stripped.startswith("python") and not stripped.startswith("py") and "def " in stripped):
                # It's a code block
                # Clean up the content (remove the tag if present)
                if stripped.startswith("python"):
                    block_content = block_content[len("python"):].strip()
                elif stripped.startswith("py"):
                    block_content = block_content[len("py"):].strip()
                candidates.append(block_content)
            
            idx = block_end + len(FENCE)
        else:
            idx += 1
            
    if not candidates:
        # Fallback: try to find any block that compiles
        # This is unlikely to happen if the previous logic works, but just in case
        # Try the whole reply as a last resort (unlikely to work)
        candidates.append(normalized)

    for b in candidates:
        try: 
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError): 
            continue
        if "def solve" in b and "def improve" in b: 
            return b
            
    # If no valid file found, return the first candidate that looks like code (even if it fails syntax)
    # or the first candidate if nothing else works.
    if candidates:
        return candidates[0]
        
    raise ValueError("no file in the reply")


def solve(task, env):
    """Answer one task. Return the answer as a string.
    Strategy: Use the small model to generate Python code that solves the problem.
    The prompt will be very explicit about the format and logic to minimize errors.
    """
    # Construct a highly structured prompt
    # We explicitly tell the model to use standard library, handle edge cases, and print ONLY the result.
    # We also ask it to use integer arithmetic where possible to avoid float issues.
    
    prompt = f"""You are a Python coding assistant.
Your goal is to solve the following problem by writing a Python script.
The script must print ONLY the final answer to stdout.
Do not print anything else (no explanations, no debug info, no code).
The answer should be a number, a string, or a simple fraction.

Problem:
{task}

Requirements:
1. Use only standard library.
2. Ensure all arithmetic is done by Python, not by you.
3. If the answer is a number, print it as an integer or float.
4. If the answer is text, print the exact text.
5. Wrap the code in a standard Python format.

Write the complete Python code now:
"""
    
    try:
        # Generate code
        # Use low temperature for determinism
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
            # For robustness, let's try to fix the prompt slightly and retry once?
            # Given constraints (3 calls to small), retrying might be risky if it fails again.
            # Let's return the stderr if stdout is empty, but try to clean it.
            return stderr
            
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
        "Common failures: Syntax errors in generated code, incorrect logic, printing extra text.\n"
        "Fixes to implement:\n"
        "1. Make the prompt to the small model extremely strict about outputting ONLY the answer code.\n"
        "2. Improve the code extraction logic to handle various markdown styles.\n"
        "3. Ensure the generated code handles the problem logic correctly (e.g., counting legs, base conversion).\n"
        "4. Add error handling for the execution step.\n"
        "5. Specifically for base conversion tasks, ensure the code handles letters correctly (e.g., 'a' in base 11).\n"
        "6. For logic puzzles, ensure the code correctly interprets relationships and counts.\n"
        "7. For swap problems, ensure the logic for impossible cases is correct.\n\n"
        "Reply with the complete new file in one ```python code block."
    )
    
    # We use the big model to generate the improved code
    response = env.big(prompt)
    return extract(response)
