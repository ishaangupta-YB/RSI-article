
FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts: raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try: compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError): continue
        if "def solve" in b and "def improve" in b: return b
    return blocks[0]


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    
    # Heuristic: Most of the failures in the previous version were due to:
    # 1. The small model trying to do math/logic mentally (dice odds, sister count).
    # 2. The small model hallucinating code or failing to parse the output correctly.
    # 3. The small model returning non-code text when code was needed.
    #
    # Strategy:
    # 1. Always ask the small model to write a Python script that computes the answer.
    # 2. The prompt must be very explicit: "Write a python script that prints the exact answer."
    # 3. If the task is ambiguous, the model might fail, but code is safer than mental math.
    # 4. We will handle the extraction and execution robustly.
    # 5. If the execution fails or returns garbage, we will try a fallback prompt that asks for a direct answer, 
    #    but only if the task is simple (e.g., short text). However, given the score, code is the priority.
    # 6. For the "sisters" problem (logic), code is essential.
    # 7. For the "dice" problem (probability), code is essential.
    # 8. For the "hex" problem, code is essential.
    # 9. For the "cipher" problem, code is essential.
    #
    # So, the universal strategy is: "Write a Python script. The script must solve the problem and print the result."
    
    prompt = (
        "Solve the following problem. "
        "You must write a Python script to solve it. "
        "The script should compute the answer and print ONLY the answer to stdout. "
        "Do not print any explanation, just the answer. "
        "Do not use any external libraries. "
        "If the answer is a fraction, print it as 'numerator/denominator'. "
        "If the answer is a string, print the string. "
        "If the answer is a number, print the number. "
        "Return ONLY the Python code block. "
        "Problem:\n" + task
    )
    
    try:
        reply = env.small(prompt)
        code = extract(reply)
        
        # Run the code
        result = env.python(code)
        
        # Check for errors
        if result["stderr"]:
            # If there is a syntax error or runtime error in the generated code
            # Try to get a direct answer from the small model as a fallback.
            # This is risky, but better than nothing.
            # We ask for the answer directly now.
            fallback_prompt = task + "\n\nWhat is the answer? Reply with ONLY the answer."
            ans = env.small(fallback_prompt)
            # Clean up the answer
            ans = ans.strip()
            # Remove any markdown if present
            if ans.startswith(FENCE):
                ans = ans.split(FENCE)[1].split("\n")[0]
            return ans.strip()
        
        # If successful, return the stdout
        output = result["stdout"].strip()
        return output
        
    except Exception as e:
        # If extraction fails or any other error
        # Fallback to direct answer
        fallback_prompt = task + "\n\nWhat is the answer? Reply with ONLY the answer."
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
