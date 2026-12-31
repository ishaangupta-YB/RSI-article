
"""Version 2. Improved solve() with iterative debugging, better prompting, and a more robust execution loop."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts: 
        # Fallback for cases where the model doesn't use the exact fence pattern
        import re
        blocks = re.findall(r"```python\s+(.*?)\s+```", reply, re.DOTALL)
        if not blocks: raise ValueError("no file in the reply")
        return blocks[0]
    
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
    Answer one task using an iterative 'Think-Code-Verify' loop.
    1. Attempt to write a Python script to solve the problem.
    2. If the script fails or produces wrong output, use the error to refine the script.
    3. If coding fails repeatedly, use the small model for a direct reasoning attempt.
    """
    
    # Stage 1: Coding Attempt
    # We prompt the model to be extremely precise about the output format.
    code_prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task. "
        "The script must print ONLY the final answer to stdout. "
        "Do not print explanations, labels, or units. "
        "If the answer is a number, print just the number. "
        "If it is a word, print just the word. "
        "If it is hex, print the hex value (e.g., 0x1a). "
        "Use the standard library. Ensure all logic is self-contained."
    )

    last_error = ""
    for attempt in range(2):  # Up to 2 attempts at coding
        try:
            if attempt == 0:
                reply = env.small(code_prompt)
            else:
                reply = env.small(
                    f"{code_prompt}\n\nYour previous code failed with error: {last_error}. "
                    "Please fix the code and provide the corrected version."
                )
            
            code = extract(reply)
            result = env.python(code)
            
            if result["stderr"] == "":
                ans = result["stdout"].strip()
                if ans:
                    return ans
            else:
                last_error = result["stderr"]
        except Exception as e:
            last_error = str(e)

    # Stage 2: Direct Reasoning Attempt
    # If coding fails, the task might be linguistic or logic-based rather than math-based.
    reasoning_prompt = (
        f"Task: {task}\n\n"
        "Analyze the task carefully. Provide only the final answer. "
        "Do not include any preamble, explanation, or punctuation unless it is part of the answer."
    )
    
    try:
        # We use the small model for one last attempt at a direct answer.
        # We'll try a more structured prompt if the first direct attempt fails.
        ans = env.small(reasoning_prompt).strip()
        # Clean common artifacts like "The answer is: "
        for prefix in ["The answer is ", "Answer: ", "Result: ", "Final answer: "]:
            if ans.startswith(prefix):
                ans = ans[len(prefix):].strip()
        
        # Final check: if the answer is too long, it's likely not a direct answer.
        # We'll try one more time with a very strict constraint.
        if len(ans) > 50:
            ans = env.small(f"Task: {task}\nReply with ONLY the answer word or value. No sentences.").strip()
            
        return ans
    except:
        return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nCRITICAL ANALYSIS:\n"
        "1. Math/Logic errors: The small model might be failing to write correct code or the code is failing. "
        "Improve the 'coding loop' to handle errors better.\n"
        "2. Linguistic/Relationship errors: The small model might be trying to explain instead of just answering. "
        "Improve the 'direct answer' fallback to be more restrictive.\n"
        "3. Formatting errors: The small model often includes extra text. Use more aggressive cleaning or better prompting.\n"
        "4. Hex/Bitwise errors: Ensure the prompt explicitly tells the model to use Python's integer capabilities for bitwise ops.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
