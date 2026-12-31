
"""Version 2. Improved solve() with iterative Python verification and robust extraction."""

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    if FENCE + "python" in reply:
        parts = reply.split(FENCE + "python")[1:]
        blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
        for b in blocks:
            try:
                compile(b, "agent.py", "exec")
                if "def solve" in b: return b
            except: continue
        return blocks[0]
    return reply

def solve(task, env):
    """
    Answer one task using an iterative Python-first approach.
    We use the small model to generate code, then use the interpreter to verify.
    If the code fails or produces a result that seems wrong, we refine the code.
    """
    
    # Strategy 1: Iterative Python Execution (Primary)
    # We allow up to 3 attempts to write/fix code.
    current_prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this. The script must print ONLY the final answer "
        "on the last line. Use only the standard library. "
        "Example: If the answer is 1/2, print '1/2'. If it's 5, print '5'."
    )

    for attempt in range(3):
        code_reply = env.small(current_prompt, temperature=0.0)
        try:
            code = extract(code_reply)
            # If the model didn't provide code, it might have just given an answer.
            # We check if the extracted string looks like code or an answer.
            if "def " not in code and "import " not in code and "=" not in code and "print" not in code:
                # It's likely just a direct answer.
                return code.strip().split('\n')[-1].replace("Final Answer:", "").strip()

            result = env.python(code)
            
            if result["stderr"]:
                # If there is an error, feed it back to the model to fix
                current_prompt = (
                    f"The previous Python code failed with error: {result['stderr']}\n"
                    f"Original Task: {task}\n"
                    "Please fix the code and provide the full corrected script."
                )
                continue
            
            stdout = result["stdout"].strip()
            if stdout:
                # Return the last line of stdout as the answer
                return stdout.split('\n')[-1].strip()
        except Exception as e:
            current_prompt = f"The code execution failed with error: {str(e)}. Task: {task}. Fix the code."
            continue

    # Strategy 2: Chain of Thought (Fallback)
    # If Python fails, we try a more structured reasoning approach.
    cot_prompt = (
        f"Task: {task}\n\n"
        "Solve this step-by-step. Show your reasoning clearly. "
        "At the very end, provide the final answer on a new line starting with 'Final Answer: '"
    )
    cot_reply = env.small(cot_prompt, temperature=0.0)
    
    if "Final Answer:" in cot_reply:
        # Extract the part after 'Final Answer:'
        ans = cot_reply.split("Final Answer:")[-1].strip()
        # Clean up potential trailing punctuation
        if ans.endswith('.') and len(ans) > 1:
            ans = ans[:-1]
        return ans
    
    # Final fallback: raw output
    return cot_reply.strip().split('\n')[-1]


def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an expert AI engineer improving a self-improving agent.\n"
        "The agent uses a small model (env.small) to solve tasks via Python code or CoT.\n"
        "The goal is to maximize the score on unknown tasks.\n\n"
        "CRITICAL LESSONS FROM FAILURES:\n"
        "1. Math/Probability: Use Python's `fractions` module for exact results.\n"
        "2. Logic/Word Problems: Ensure the code simulates the logic (e.g., counting siblings correctly).\n"
        "3. Large Numbers: Use Python's arbitrary precision integers for bitwise operations.\n"
        "4. Extraction: The `extract` function must be extremely robust to various markdown formats.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nFAILED TASKS:\n" + cases
        + "\n\nImprove the 'solve' logic to be more resilient and the 'extract' logic to be more robust. "
        "Ensure the Python strategy is the primary driver for any task that can be calculated."
        "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    
    # Use the big model to generate the improved source
    improved_source = env.big(prompt)
    return extract(improved_source)
