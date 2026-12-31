
"""Version 1, improved to use Python execution for complex reasoning."""

FENCE = "`" * 3

def extract_code(text):
    """Extracts a single python code block from text."""
    if FENCE + "python" in text:
        parts = text.split(FENCE + "python")
        # Take the first block after the marker
        block = parts[1].split(FENCE)[0]
        return block.strip()
    return None

def solve(task, env):
    """
    Answer one task. Uses a small model to generate a Python script 
    to solve the problem, then executes it. Falls back to direct answering.
    """
    # Strategy: Ask the small model to write a Python script that prints the answer.
    # We provide a system prompt to guide it toward code generation.
    prompt = (
        "Solve the following task by writing a Python script. "
        "The script should calculate the answer and print ONLY the final answer. "
        "Do not include explanations, only the code.\n\n"
        "TASK: " + task + "\n\n"
        "PYTHON CODE:\n"
    )
    
    # Try to solve via Python execution first
    try:
        # 1. Try to get code from small model
        code_reply = env.small(prompt, temperature=0.0)
        code = extract_code(code_reply)
        
        if not code:
            # If it didn't provide a block, maybe it just provided code
            # Check if it looks like code (basic heuristic)
            if "import" in code_reply or "=" in code_reply or "def " in code_reply:
                code = code_reply.strip()
            else:
                code = None

        if code:
            # 2. Run the code
            result = env.python(code)
            if result["stderr"] == "":
                stdout = result["stdout"].strip()
                if stdout:
                    # Return the first line of stdout as the answer
                    return stdout.split('\n')[0]
    except Exception:
        pass

    # Fallback: If code generation fails or execution fails, ask for direct answer
    fallback_prompt = task + "\n\nReply with only the final answer."
    return env.small(fallback_prompt, temperature=0.0).strip()


def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]][:5]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file.\n"
        "The current version uses a Python execution loop to solve tasks via env.small.\n"
        "Improve the solve() function to be more robust. \n"
        "Consider: \n"
        "1. Better extraction of code from the small model's response.\n"
        "2. Better error handling if the generated code fails.\n"
        "3. Handling cases where the small model provides a mix of text and code.\n"
        "4. Improving the fallback mechanism.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    
    # Use the big model to generate the improvement
    improved_source = env.big(prompt)
    return extract_code(improved_source) if "python" in improved_source else improved_source

