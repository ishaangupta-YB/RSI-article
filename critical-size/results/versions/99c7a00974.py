
"""Version 2. Improved solve() with a multi-step verification loop and robust code extraction."""

import re

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        # Fallback for cases where the model doesn't use the fence correctly
        if "def solve" in reply and "def improve" in reply:
            return reply.strip()
        raise ValueError("no file in the reply")
    
    # Try to find the block that contains both required functions
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            # Check if it's valid python and contains the necessary functions
            compile(b, "agent.py", "exec")
            if "def solve" in b and "def improve" in b:
                return b
        except (SyntaxError, ValueError):
            continue
    return blocks[0]

def solve(task, env):
    """
    A robust solver that uses a "Think-Code-Verify" loop.
    1. Use small model to reason and draft a Python solution.
    2. Execute the code.
    3. If execution fails or output looks wrong, use the error/output to refine.
    4. Final fallback to direct answering if code is not applicable.
    """

    def get_code(prompt):
        resp = env.small(prompt, temperature=0.0)
        # Robust regex for python code blocks
        match = re.search(r"```python\s*(.*?)\s*```", resp, re.DOTALL)
        if match:
            return match.group(1).strip()
        # If no block, try to see if the whole response is code
        if "import " in resp or "print(" in resp or "def " in resp:
            return resp.strip()
        return None

    # Step 1: Attempt to solve via Python
    # We ask the model to think step-by-step and then provide the code.
    # This helps with logic and math.
    thought_prompt = (
        f"Task: {task}\n\n"
        "Step 1: Analyze the task and work out the logic or math step-by-step.\n"
        "Step 2: Write a Python script to compute the final answer. "
        "The script must print ONLY the final answer on its own line.\n"
        "Include all necessary logic (e.g., base conversions, probability simulations, or string manipulations).\n"
        "Wrap the code in a ```python block."
    )

    code = get_code(thought_prompt)
    
    # If no code was found, try a more aggressive prompt
    if not code:
        code = get_code(f"Provide ONLY the Python code to solve this task. No prose. Task: {task}")

    if code:
        for attempt in range(3):  # Up to 3 code execution attempts
            try:
                result = env.python(code)
                if result["stderr"] and not result["stdout"]:
                    # Code failed, try to fix it
                    fix_prompt = (
                        f"The following Python code failed to produce an answer.\n"
                        f"Code:\n{code}\n"
                        f"Error: {result['stderr']}\n"
                        f"Please fix the code and return the corrected version in a ```python block."
                    )
                    code = get_code(fix_prompt)
                    if not code: break
                    continue
                
                if result["stdout"].strip():
                    # Success! Return the first line of output
                    return result["stdout"].strip().split('\n')[0]
                else:
                    # Code ran but printed nothing
                    code = get_code(f"The code provided produced no output. Here is the code: {code}. "
                                   f"Ensure it prints the answer to the task: {task}")
            except Exception as e:
                code = get_code(f"An error occurred while running the code: {str(e)}. Fix it: {code}")

    # Step 2: If Python fails, try direct answering with a "Chain of Thought" approach
    # We use the small model to reason, then extract the answer.
    cot_prompt = (
        f"Task: {task}\n\n"
        "Think carefully about the task. Provide your reasoning, and then "
        "conclude with 'FINAL ANSWER: <answer>'."
    )
    cot_resp = env.small(cot_prompt, temperature=0.0)
    
    if "FINAL ANSWER:" in cot_resp:
        return cot_resp.split("FINAL ANSWER:")[-1].strip()

    # Step 3: Last ditch effort - just ask for the answer directly
    return env.small(f"Answer this task directly. Provide only the answer. Task: {task}", temperature=0.0).strip()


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
        + "\n\nIMPROVEMENT STRATEGY:\n"
        "1. The current version uses a 'Think-Code-Verify' loop, but it might still fail on extraction or logic.\n"
        "2. Ensure code extraction is extremely robust (handle markdown, whitespace, and prose).\n"
        "3. If code fails, the feedback loop to the small model must be very clear.\n"
        "4. For non-math tasks (like ciphers or logic puzzles), ensure the model knows it can use Python to simulate or brute-force.\n"
        "5. For tasks requiring specific formats (like 'comma-separated list'), ensure the Python script prints exactly that format.\n"
        "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
