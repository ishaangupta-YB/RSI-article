
"""Version 2. Improved robust code extraction, multi-stage reasoning, and error correction."""

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    if FENCE + "python" in reply:
        parts = reply.split(FENCE + "python")[1:]
        # Try to find the block that contains both required functions
        for p in parts:
            content = p.rsplit(FENCE, 1)[0]
            if "def solve" in content and "def improve" in content:
                return content
        # Fallback to the first block
        return parts[0].rsplit(FENCE, 1)[0]
    return reply

def solve(task, env):
    """Answer one task using a multi-stage approach: Python execution, CoT, and self-correction."""
    
    def try_python(prompt):
        """Attempts to solve a task by generating and running a Python script."""
        response = env.small(prompt, temperature=0.0)
        # Robust extraction of code
        code = ""
        if "```python" in response:
            code = response.split("```python")[1].split("```")[0].strip()
        elif "```" in response:
            code = response.split("```")[1].split("```")[0].strip()
        else:
            # Try to find anything that looks like code if no fences are present
            code = response.strip()
            if "def " not in code and "import " not in code and "print(" not in code:
                # If it's just a single line of logic, wrap it
                code = f"print({code})"

        if not code:
            return None

        try:
            # Clean up common LLM artifacts in code
            code = code.replace("`", "")
            result = env.python(code)
            if result["stderr"] == "":
                # Return the first non-empty line of stdout
                lines = [l.strip() for l in result["stdout"].split('\n') if l.strip()]
                if lines:
                    return lines[0]
        except Exception:
            pass
        return None

    # Strategy 1: Python-First (Best for math, logic, and complex transformations)
    python_prompt = (
        "Write a Python script to solve this task. The script MUST print the final answer "
        "to stdout and nothing else. Use only the standard library.\n"
        "Task: " + task + "\n\n"
        "Code:"
    )
    ans = try_python(python_prompt)
    if ans:
        return ans

    # Strategy 2: Chain-of-Thought (Best for riddles, relationships, and language)
    # We use a prompt that forces a structured format to make extraction easier.
    cot_prompt = (
        "Solve the following task step by step. "
        "At the end, provide your final answer on a new line starting with 'FINAL_ANSWER: '.\n\n"
        "Task: " + task
    )
    response = env.small(cot_prompt, temperature=0.0)
    if "FINAL_ANSWER:" in response:
        return response.split("FINAL_ANSWER:")[-1].strip()

    # Strategy 3: Self-Correction (If we have a guess but it might be wrong)
    # This is used if the first two attempts failed or produced nonsense.
    # Since we have a 3-call limit, we use the 3rd call to refine the small model's thought.
    refine_prompt = (
        "You are solving: " + task + "\n"
        "Your previous attempt was: " + response + "\n"
        "Is that correct? If not, provide the correct answer. "
        "Provide only the final answer."
    )
    ans = env.small(refine_prompt, temperature=0.0)
    return ans.strip()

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
        + "\n\nCRITICAL ANALYSIS:\n"
        "1. Math/Hex: The small model failed complex hex math. Ensure Python code generation is robust and handles large integers.\n"
        "2. Ciphers: The small model failed Caesar ciphers. Python is much better at this. Ensure the prompt strongly encourages code for any decryption.\n"
        "3. Spelling: The small model failed 'metacoele' backward. This is a simple string task that Python handles perfectly.\n"
        "4. Logic/Relationships: The model provided extra text instead of just the relationship. Ensure the output is strictly the answer.\n\n"
        "Improve the 'solve' function to be more resilient. Use a tiered strategy: \n"
        "- Try Python for anything that looks like math, code, or manipulation.\n"
        "- Use CoT for reasoning.\n"
        "- Implement better extraction for the 'FINAL_ANSWER:' pattern.\n"
        "- Ensure that if the small model is asked for code, we clean the output thoroughly.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
