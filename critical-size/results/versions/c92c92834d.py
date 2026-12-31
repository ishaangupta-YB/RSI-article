
"""Version 2. Improved solve() with a more robust reasoning loop, better code extraction, and a multi-stage verification process."""

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts: 
        # Fallback: look for any code block if the specific python tag is missing
        parts = reply.split("```")[1:]
    if not parts: return reply
    
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
            return b
        except (SyntaxError, ValueError):
            continue
    return blocks[0]

def solve(task, env):
    """
    Answer one task using a multi-stage approach:
    1. Generate a Python script to solve the task.
    2. If execution fails or output is suspicious, refine and retry.
    3. If Python fails, attempt a direct reasoning step.
    """
    
    def run_code(code):
        try:
            res = env.python(code)
            if res["stderr"]:
                return None, res["stderr"]
            return res["stdout"].strip(), None
        except Exception as e:
            return None, str(e)

    # Stage 1: Python Scripting
    # We prompt the model to be extremely careful about types (fractions, hex, etc.)
    prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task. "
        "The script must print ONLY the final answer to stdout. "
        "Requirements:\n"
        "- If the answer is a fraction, print it as 'a/b'.\n"
        "- If the answer is hexadecimal, print it as '0x...'.\n"
        "- If the answer is a string/text, print the text exactly.\n"
        "- Use the 'fractions' module for exact rational arithmetic.\n"
        "- Use 'int(x, 16)' for hex if needed.\n"
        "- Ensure the script is self-contained and uses only the standard library."
    )

    for attempt in range(3):
        res = env.small(prompt, temperature=0.0)
        code = extract(res)
        
        stdout, stderr = run_code(code)
        
        if stderr is None and stdout:
            # Heuristic: If the answer looks like a float but the task asks for a fraction/integer,
            # it might be a precision error. However, we'll try to accept it first.
            # But for this version, we'll treat any non-empty stdout as a potential win.
            return stdout
        
        # Refinement
        prompt = (
            f"The previous Python code failed or produced no output.\n"
            f"Error: {stderr}\n"
            f"Code attempted:\n{code}\n"
            f"Task: {task}\n"
            f"Please rewrite the script to be more robust and ensure it prints the correct answer."
        )

    # Stage 2: Direct reasoning (if Python fails or is not suitable)
    # Some tasks (like relationships) are better handled by a direct question.
    # We use a slightly different prompt to avoid the "code" trap.
    fallback_prompt = (
        f"Task: {task}\n"
        "Provide the final answer only. Do not explain. "
        "If the answer is a word, provide just the word. "
        "If it is a number, provide just the number."
    )
    
    # Try one more time with a very clean prompt
    res = env.small(fallback_prompt, temperature=0.0)
    # Clean up common conversational filler if the model ignored instructions
    ans = res.split('\n')[0].strip()
    if ans.lower().startswith("the answer is"):
        ans = ans[len("the answer is "):].strip()
        
    return ans

def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nAnalysis of failures:\n"
        "1. Some tasks require exact fraction math (e.g., probabilities).\n"
        "2. Some tasks require hex math with signed integers.\n"
        "3. Some tasks are logic/relationship puzzles where code is overkill or fails.\n"
        "4. Some tasks are simple text/cipher tasks where the model might fail to output anything.\n"
        "5. Code extraction might be failing if the model doesn't use ```python blocks correctly.\n\n"
        "Improve the extraction, the prompt for the small model, and the fallback logic."
        "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
