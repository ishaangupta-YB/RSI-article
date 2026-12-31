
"""Version 2. Improved solve() with a robust verification loop and better error recovery."""

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        # Fallback if the model didn't use the fence correctly
        if "```python" in reply:
            return reply.split("```python")[1].split("```")[0].strip()
        return reply
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
            if "def solve" in b and "def improve" in b:
                return b
        except (SyntaxError, ValueError):
            continue
    return blocks[0]

def solve(task, env):
    """
    Answer one task using a multi-step reasoning loop.
    1. Attempt to generate and run a Python script to solve the problem.
    2. If the script fails or produces bad output, refine the prompt and retry.
    3. If coding fails, attempt a direct answer with a clean prompt.
    """
    
    def run_code(code_to_run):
        """Helper to clean and run code."""
        # Clean markdown if present
        if "```python" in code_to_run:
            code_to_run = code_to_run.split("```python")[1].split("```")[0]
        elif "```" in code_to_run:
            code_to_run = code_to_run.split("```")[1].split("```")[0]
        
        # Remove potential leading/trailing whitespace/text
        code_to_run = code_to_run.strip()
        
        # Basic check to see if it's even code
        if not code_to_run or "def solve" in code_to_run and "import" not in code_to_run:
            # If it looks like a function definition but nothing calls it, wrap it
            if "def solve" in code_to_run:
                code_to_run += "\nprint(solve_logic())" # This is a fallback logic
            else:
                pass 

        res = env.python(code_to_run)
        return res

    # Strategy 1: Python Scripting (High success for math, logic, and data manipulation)
    # We explicitly ask for a script that prints ONLY the answer.
    prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task. "
        "Use the standard library. "
        "The script must print ONLY the final answer and nothing else. "
        "No explanations, no 'The answer is...', just the raw value."
    )

    for attempt in range(2):
        script_reply = env.small(prompt, temperature=0.0)
        result = run_code(script_reply)
        
        if result["stderr"] == "":
            stdout = result["stdout"].strip()
            if stdout:
                # Basic validation: if it's a long sentence, it's probably not the answer
                # But we'll take it as the best effort.
                if len(stdout.split()) < 10:
                    return stdout
        
        # If we reach here, the script failed. Refine prompt for next attempt.
        prompt = (
            f"The previous Python script failed or produced wrong output. "
            f"Task: {task}\n\n"
            "Write a new, more robust Python script. "
            "Ensure you handle all edge cases (like base conversions or specific formatting). "
            "Print ONLY the final answer."
        )

    # Strategy 2: Direct Answer (Fallback for simple linguistic tasks)
    # We try to get the small model to be extremely concise.
    direct_prompt = (
        f"Task: {task}\n\n"
        "Provide the answer to the task above. "
        "Reply with ONLY the final answer. Do not include any introductory text or explanations."
    )
    
    fallback_reply = env.small(direct_prompt, temperature=0.0).strip()
    
    # If the fallback looks like a sentence, try to extract the "core" part
    # (e.g., "The answer is 42" -> "42")
    if len(fallback_reply.split()) > 1 and any(word in fallback_reply.lower() for word in ["is", "answer", "result"]):
        # Very naive extraction
        for marker in ["is ", "answer: ", "result: "]:
            if marker in fallback_reply.lower():
                return fallback_reply.lower().split(marker)[-1].strip()

    return fallback_reply

def improve(source, report, env):
    """Analyze failures and improve the reasoning/extraction logic."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join(f"TASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}" for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nANALYSIS OF FAILURES:\n"
        "1. Math/Base conversion: The model might be failing to write correct Python code or the code is printing extra text.\n"
        "2. Counting/Logic: The model might be miscounting or including conversational filler in the output.\n"
        "3. Formatting: The model might be returning 'The answer is X' instead of just 'X'.\n"
        "4. Complex math: The model might be failing to handle signed hex or bitwise operations correctly in Python.\n\n"
        "IMPROVEMENT STRATEGY:\n"
        "- Make the code extraction more robust (handle various markdown styles).\n"
        "- Make the Python script generation more explicit about printing ONLY the answer.\n"
        "- Add a more aggressive cleaning step for the output to remove 'The answer is...' prefixes.\n"
        "- In the solve loop, if the first attempt fails, try to explicitly tell the model what went wrong (stderr or incorrect output style).\n"
        "- For linguistic tasks (like reversing a list), if Python fails, ensure the direct answer prompt is extremely strict.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
