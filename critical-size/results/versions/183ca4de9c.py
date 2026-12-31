
"""Version 2. Improved solve() using iterative Python verification, robust extraction, and specialized prompting."""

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
    """
    Improved solve() using:
    1. Iterative Python verification (up to 3 attempts to fix code).
    2. Robust regex-free extraction.
    3. Specialized CoT for logic/relationships.
    """
    
    def run_python_attempt(prompt):
        # Attempt to get code and run it
        code_reply = env.small(prompt)
        # Extract code block
        code = ""
        if "```python" in code_reply:
            code = code_reply.split("```python")[1].split("```")[0].strip()
        elif "```" in code_reply:
            code = code_reply.split("```")[1].split("```")[0].strip()
        else:
            code = code_reply.strip()
        
        # Clean up code if it contains markdown-like artifacts
        code = code.replace("```python", "").replace("```", "").strip()
        
        if not code:
            return None, None

        # Try running it
        res = env.python(code)
        if res["stderr"] == "":
            stdout = res["stdout"].strip()
            if stdout:
                # Return the first non-empty line
                lines = [l for l in stdout.split('\n') if l.strip()]
                return lines[0].strip(), None
            else:
                return None, "No stdout"
        else:
            return None, res["stderr"]

    # Strategy 1: Python-first approach (Best for math, counting, base conversion)
    # We use a loop to allow the agent to "self-correct" if the first script fails.
    python_prompt = (
        f"Task: {task}\n"
        "Write a Python script to find the answer. "
        "The script MUST print the final answer as its only output (e.g., print(ans)). "
        "Use only the standard library. Ensure the logic is robust."
    )
    
    for _ in range(2):
        ans, err = run_python_attempt(python_prompt)
        if ans:
            return ans
        if err:
            # Try to provide error feedback to the model
            python_prompt = (
                f"Your previous Python code failed with error: {err}\n"
                f"Task: {task}\n"
                "Please rewrite the script to fix the error and print the final answer."
            )

    # Strategy 2: Chain-of-Thought for reasoning and relationships
    # Useful for the "Lucas to Patricia" type tasks.
    cot_prompt = (
        f"Task: {task}\n"
        "Analyze the task carefully. Step-by-step:\n"
        "1. Identify the core question.\n"
        "2. Perform reasoning or calculations.\n"
        "3. State the final answer clearly.\n"
        "Provide your final answer in the format: 'Final Answer: <answer>'"
    )
    
    cot_reply = env.small(cot_prompt)
    if "Final Answer:" in cot_reply:
        # Split and take the last occurrence to handle multiple "Final Answer" strings
        return cot_reply.split("Final Answer:")[-1].strip().strip('\"').strip("'")

    # Strategy 3: Direct fallback
    fallback_prompt = f"Task: {task}\nProvide only the direct answer without any explanation."
    return env.small(fallback_prompt).strip().strip('\"').strip("'")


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
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nTASKS YOU GOT WRONG:\n" + cases
        + "\n\nImprove the solve() function. Analyze why it failed:\n"
        "- Math/Counting: Did the Python code fail or was it not generated?\n"
        "- Reasoning/Relationships: Did the CoT fail to extract the correct relationship?\n"
        "- Base Conversion: Did it use wrong logic?\n"
        "Try to make the Python execution loop more resilient and the extraction more robust. "
        "Ensure the code is clean and handles edge cases like empty stdout or errors."
        "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
