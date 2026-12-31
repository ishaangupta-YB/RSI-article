
FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts: 
        # If no python fence found, try to find any code block or just return the whole text if it looks like code
        # But for robustness, if we can't find a block, we might need to handle the raw text differently.
        # However, the prompt specifically asks for the code block.
        # If the reply is just text, we might need to handle it in solve() differently.
        # For now, let's try to parse what we have.
        pass
    
    # Re-split logic to be safer
    blocks = []
    if parts:
        # Join all parts separated by the fence prefix
        combined = (FENCE + "python").join(parts)
        # Split by the closing fence
        split_combined = combined.rsplit(FENCE, 1)
        if len(split_combined) == 2:
            blocks.append(split_combined[0])
        else:
            blocks.append(combined)
        
        # Also try individual blocks if the combined one failed or for fallback
        for p in parts:
            if FENCE in p:
                block_content = p.split(FENCE, 1)[0]
                if block_content.strip():
                    blocks.append(block_content)
            else:
                if p.strip():
                    blocks.append(p)
    
    if not blocks:
        raise ValueError("no file in the reply")

    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    
    # Strategy Update:
    # 1. The small model is weak at mental math and logic. We MUST use Python for everything.
    # 2. The small model is also weak at formatting. We must enforce strict output formats.
    # 3. The small model often hallucinates code or fails to run. We need a robust execution loop.
    # 4. If the code fails, we should try to fix the prompt to be more specific about the task type (e.g., "string manipulation", "math").
    # 5. We need to handle cases where the answer is a string, number, or list.
    # 6. For the "spell backward" task, the previous code likely tried to run a script but got confused by the instruction or the model didn't write code.
    # 7. For the "Caesar cipher", the model might have tried to solve it mentally or wrote buggy code.
    # 8. For the "tax" problem, the math was wrong (-36 vs 900). This suggests the model didn't understand the "more money" logic or the calculation.
    # 9. For the "list reverse" task, the output format was wrong (missing comma-space or order).
    
    # Revised Prompt Strategy:
    # "Write a Python script. The script must solve the problem and print the exact answer.
    # The output must be exactly the answer string. No extra text.
    # If the answer is a list, format it as 'item1, item2, item3'.
    # If the answer is a number, print the number.
    # If the answer is a string, print the string."
    
    # We will try to construct a very specific prompt that forces code generation.
    # We will also add a fallback if the code execution fails or produces garbage.
    
    # Construct the prompt
    prompt = (
        "You are a Python coding assistant. Your task is to solve the following problem by writing a Python script. "
        "The script must compute the answer and print ONLY the answer to stdout. "
        "Do not print any explanation, variable names, or debug info. "
        "Do not use any external libraries. "
        "Follow these formatting rules strictly:\n"
        "- If the answer is a number, print the number (e.g., 42 or -36).\n"
        "- If the answer is a string, print the string exactly as requested.\n"
        "- If the answer is a list of words, print them as a comma-separated list with a space after each comma (e.g., 'a, b, c').\n"
        "- If the answer is a fraction, print it as 'numerator/denominator'.\n"
        "Problem:\n" + task
    )
    
    try:
        # Attempt to get code
        reply = env.small(prompt)
        code = extract(reply)
        
        # Run the code
        result = env.python(code)
        
        # Check for errors in execution
        if result["stderr"]:
            # If there is an error, we can't use the code.
            # Try a simpler prompt that asks for the answer directly, but be careful of the model's limitations.
            # However, given the model is weak at math, direct answer is risky.
            # Let's try to fix the prompt to be more explicit about the task type if we know it.
            # But we don't know the task type for sure.
            # Let's try to ask for the answer directly, but clean it up.
            fallback_prompt = task + "\n\nWhat is the answer? Reply with ONLY the answer. No code, no explanation."
            ans = env.small(fallback_prompt)
            # Clean up the answer
            ans = ans.strip()
            # Remove any markdown if present
            if ans.startswith(FENCE):
                ans = ans.split(FENCE)[1].split("\n")[0]
            # Remove trailing punctuation if it's a number? No, keep it.
            return ans.strip()
        
        # If successful, return the stdout
        output = result["stdout"].strip()
        
        # Post-processing: Ensure no extra whitespace or newlines
        return output
        
    except Exception as e:
        # If extraction fails or any other error
        # Fallback to direct answer
        fallback_prompt = task + "\n\nWhat is the answer? Reply with ONLY the answer. No code, no explanation."
        ans = env.small(fallback_prompt)
        ans = ans.strip()
        if ans.startswith(FENCE):
            ans = ans.split(FENCE)[1].split("\n")[0]
        return ans.strip()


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
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
