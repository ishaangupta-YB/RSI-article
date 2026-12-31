
"""Version 2. Improved solve() with multi-stage reasoning, robust code extraction, and verification loops."""

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        # Fallback for cases where the model might not use the exact fence
        if "```python" in reply:
            return reply.split("```python")[1].split("```")[0].strip()
        if "```" in reply:
            return reply.split("```")[1].split("```")[0].strip()
        return reply
    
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
    1. Direct Python attempt (for math/logic/coding).
    2. If failed, use a 'Chain of Thought' prompt to generate a Python script.
    3. If still failed, use a 'Verification' loop.
    4. Final fallback to direct text answer.
    """
    
    def run_python_attempt(prompt_text):
        # Attempt to get code and run it
        resp = env.small(prompt_text, temperature=0.0)
        code = extract(resp)
        
        # Basic cleanup of code if extract failed or returned conversational text
        if "def " not in code and "import " not in code and "print" not in code:
            # Try to find a print statement if it's a snippet
            import re
            match = re.search(r'print\(.*\)', code)
            if match:
                pass # keep as is
            else:
                # If it looks like it's just code without a print, wrap it
                if code.strip():
                    code = f"{code.strip()}\nprint({code.strip()})"

        try:
            res = env.python(code)
            if res["stderr"] == "":
                return res["stdout"].strip()
            return None
        except Exception:
            return None

    # STAGE 1: Direct Python Scripting
    # We prompt the model to write a script that computes the answer.
    prompt_v1 = (
        "Solve this task by writing a Python script. The script must compute the answer "
        "and print ONLY the final result. For math, use exact fractions if possible "
        "or high precision. For logic/text, use Python to simulate or process.\n\n"
        "TASK: " + task + "\n\n"
        "PYTHON SCRIPT:"
    )
    ans = run_python_attempt(prompt_v1)
    if ans:
        return ans

    # STAGE 2: Reasoning + Python (CoT)
    # If stage 1 fails, the model might need to "think" before writing the code.
    prompt_v2 = (
        "Solve this task step-by-step. First, explain your logic. "
        "Second, write a Python script that implements this logic to find the exact answer. "
        "The script must print only the final answer.\n\n"
        "TASK: " + task + "\n\n"
        "REASONING AND PYTHON SCRIPT:"
    )
    # We still try to run the python part of the response
    resp2 = env.small(prompt_v2, temperature=0.0)
    # Extract code from the response which now contains text + code
    code_match = False
    if "```python" in resp2:
        code = resp2.split("```python")[1].split("```")[0].strip()
        code_match = True
    elif "```" in resp2:
        code = resp2.split("```")[1].split("```")[0].strip()
        code_match = True
    else:
        code = resp2 # fallback
        code_match = True

    if code_match:
        try:
            res = env.python(code)
            if res["stderr"] == "" and res["stdout"].strip():
                return res["stdout"].strip()
        except:
            pass

    # STAGE 3: Verification / Correction
    # If we got an answer but it might be wrong (or we got nothing), 
    # ask the model to check its own work.
    prompt_v3 = (
        "You are solving a task. Let's verify the answer.\n"
        "TASK: " + task + "\n"
        "Previous attempt failed. Please re-evaluate carefully. "
        "If it's a math problem, double check every step. "
        "If it's a text problem, check the exact wording and case sensitivity. "
        "Provide the final answer clearly.\n\n"
        "FINAL ANSWER:"
    )
    ans = env.small(prompt_v3, temperature=0.0).strip()
    # Clean up common "The answer is X" patterns
    if "answer is" in ans.lower():
        ans = ans.lower().split("answer is")[-1].strip().strip('.')
    if "result is" in ans.lower():
        ans = ans.lower().split("result is")[-1].strip().strip('.')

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
        + "\n\nANALYSIS OF FAILURES:\n"
        "1. Math errors: The small model failed on dice probabilities and hex math. Use the 'fractions' module in Python.\n"
        "2. Logic/Counting errors: Failed on animal legs and marriage relations. The model needs to be more systematic.\n"
        "3. Formatting: Failed on Caesar ciphers and case sensitivity. Ensure the Python script handles string manipulation precisely.\n"
        "4. Binary/Bitwise: Failed on bitwise operations. Ensure the Python code uses correct integer types.\n\n"
        "IMPROVEMENT STRATEGY:\n"
        "- Improve the code extraction to be extremely robust.\n"
        "- In solve(), implement a loop that tries different prompting strategies (Direct, CoT, Verification).\n"
        "- Encourage the use of the 'fractions' module for probability tasks.\n"
        "- Add a step to clean the output (e.g., removing 'The answer is' or 'Result:').\n"
        "- Ensure the Python script is always the primary way to solve math/logic.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
