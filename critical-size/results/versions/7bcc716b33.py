
"""Version 2. Improved solve() to handle complex reasoning, math, and extraction more robustly."""

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    if "```python" in reply:
        parts = reply.split("```python")
        # The first part is text before the code, subsequent parts are code + closing fences
        blocks = []
        for p in parts[1:]:
            code_part = p.split("```")[0].strip()
            blocks.append(code_part)
        
        # Try to find the block that contains both solve and improve
        for b in blocks:
            if "def solve" in b and "def improve" in b:
                return b
        return blocks[0]
    return reply.strip()

def solve(task, env):
    """
    Answer one task using a multi-step reasoning process.
    1. Attempt to solve via Python script (best for math/logic).
    2. If that fails, attempt a 'Chain of Thought' reasoning approach.
    3. If that fails, try a direct answer.
    """
    
    # Strategy 1: Python Scripting (Primary for math, logic, and complex transformations)
    # We explicitly ask for a 'FINAL_ANSWER' marker to make extraction reliable.
    python_prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task. "
        "For math, probability, or logic, use code to ensure accuracy. "
        "At the end of your script, print the result in the exact format requested. "
        "Crucially, print the result preceded by 'FINAL_ANSWER: ' (e.g., print(f'FINAL_ANSWER: {result}')).\n"
        "Use only standard libraries."
    )
    
    script_reply = env.small(python_prompt, temperature=0.0)
    
    try:
        # Extract code
        if "```python" in script_reply:
            code = script_reply.split("```python")[1].split("```")[0].strip()
        else:
            code = script_reply.strip()
            
        # Clean up common markdown artifacts if any
        if code.startswith("python"):
            code = code[6:].strip()

        result = env.python(code)
        
        if result["stdout"]:
            stdout = result["stdout"].strip()
            # Look for the FINAL_ANSWER marker
            if "FINAL_ANSWER:" in stdout:
                # Extract everything after the marker
                return stdout.split("FINAL_ANSWER:")[-1].strip()
            return stdout
        
        if result["stderr"]:
            # If error, we don't give up yet, but we log it internally
            pass
            
    except Exception:
        pass

    # Strategy 2: Chain of Thought (If Python fails or is not suitable)
    # This helps with linguistic tasks or when the model struggles to write code.
    cot_prompt = (
        f"Task: {task}\n\n"
        "Solve this task step-by-step. Think carefully about the logic, math, or rules. "
        "After your reasoning, provide the final answer on a new line starting with 'FINAL_ANSWER: '."
    )
    cot_reply = env.small(cot_prompt, temperature=0.0)
    if "FINAL_ANSWER:" in cot_reply:
        return cot_reply.split("FINAL_ANSWER:")[-1].strip()

    # Strategy 3: Direct Answer (Last resort)
    direct_prompt = f"{task}\n\nProvide only the final answer as requested."
    return env.small(direct_prompt, temperature=0.0).strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an expert AI agent developer. You are improving a self-improving agent.\n"
        "The current version is failing on several types of tasks: math/probability, string manipulation, "
        "complex logic/riddles, and formatting requirements.\n\n"
        "Your goal: Improve the `solve` function to be more robust.\n"
        "1. Use a 'FINAL_ANSWER:' marker in Python scripts to separate the answer from other print statements.\n"
        "2. Implement a 'Chain of Thought' fallback if the Python script fails.\n"
        "3. Ensure the extraction logic is extremely robust to markdown and extra text.\n"
        "4. For math tasks, ensure the model knows it MUST use Python to avoid calculation errors.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
