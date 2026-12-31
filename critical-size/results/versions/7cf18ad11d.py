
"""Version 2. Improved code extraction, robust reasoning loop, and better fallback mechanisms."""

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        # Fallback for different markdown styles
        if "```python" in reply:
            parts = [reply.split("```python")[1].split("```")[0]]
        elif "```" in reply:
            parts = [reply.split("```")[1].split("```")[0]]
        else:
            return reply
    
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
            return b
        except:
            continue
    return blocks[0]

def solve(task, env):
    """Answer one task using a multi-stage approach: Python execution, then CoT fallback."""
    
    def try_python(prompt_text):
        """Helper to attempt solving via Python script generation."""
        res = env.small(prompt_text, temperature=0.0)
        # Robust code extraction
        code = ""
        if "```python" in res:
            code = res.split("```python")[1].split("```")[0].strip()
        elif "```" in res:
            code = res.split("```")[1].split("```")[0].strip()
        else:
            code = res.strip()
            # If it's just code without markers, try to clean it
            if not code.startswith("import") and not code.startswith("def") and not code.startswith("print"):
                code = "print(" + code + ")"
        
        if not code:
            return None
            
        try:
            # Run the code. We allow up to 6 runs per task total.
            result = env.python(code)
            if result["stderr"] == "":
                # Return the first non-empty line of stdout
                lines = [line.strip() for line in result["stdout"].split('\n') if line.strip()]
                if lines:
                    return lines[0]
        except:
            pass
        return None

    # Strategy 1: High-quality Python Scripting
    # We explicitly ask for a script that handles the logic.
    python_prompt = (
        "Write a Python script to solve this task. The script MUST print only the final answer to stdout. "
        "Use the standard library. Do not include explanations. "
        "Task: " + task
    )
    ans = try_python(python_prompt)
    if ans:
        return ans

    # Strategy 2: If Python fails, use a more structured CoT approach (The "Thinking" approach)
    # This is better for string manipulation or when the small model fails to write a script.
    cot_prompt = (
        "Solve the following task step by step. "
        "After your reasoning, provide the final answer on a new line starting with 'FINAL_ANSWER: '.\n\n"
        "Task: " + task
    )
    res = env.small(cot_prompt, temperature=0.0)
    if "FINAL_ANSWER:" in res:
        return res.split("FINAL_ANSWER:")[-1].strip()

    # Strategy 3: Direct Answer (Last Resort)
    # If everything else fails, try one last clean request.
    res = env.small("Provide only the exact answer to this task: " + task, temperature=0.0)
    return res.strip()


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
        + "\n\nANALYSIS OF FAILURES:\n"
        "1. Math/Probability: The previous version failed to calculate probabilities correctly. Ensure the Python script approach is robust.\n"
        "2. List Reversal/Strings: The model failed to reverse strings/lists. Python is much better at this than raw LLM text.\n"
        "3. Counting/Logic: The model failed to sum animal legs. Python's loop and dictionary capabilities are essential.\n"
        "4. Spelling/Reversal: The model gave a generic example instead of the specific answer. Use 'FINAL_ANSWER:' markers more strictly.\n\n"
        "IMPROVEMENT GOALS:\n"
        "- Make the code extraction more resilient (handle different markdown styles).\n"
        "- Improve the 'try_python' logic to be more aggressive in generating valid code.\n"
        "- Ensure the fallback (CoT) is distinct and uses a reliable marker.\n"
        "- The small model is weak at math but good at writing code; prioritize generating a script that computes the answer.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
