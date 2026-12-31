
"""Version 2. Improved solve() with a multi-step reasoning loop, code execution, and self-correction."""

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts: 
        # Fallback: look for any markdown block if the specific fence failed
        import re
        blocks = re.findall(r"```python\s+(.*?)\s+```", reply, re.DOTALL)
        if blocks: return blocks[0]
        raise ValueError("no file in the reply")
    
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try: 
            compile(b, "agent.py", "exec")
            if "def solve" in b and "def improve" in b: return b
        except (SyntaxError, ValueError): continue
    return blocks[0]

def solve(task, env):
    """
    Improved solve() using a "Plan-Code-Verify" loop.
    1. Generate a plan and a Python script.
    2. Run the script.
    3. If error or wrong format, analyze the error and retry.
    4. Use a fallback for non-computational tasks.
    """
    
    def try_python_approach(prompt_override=None):
        prompt = prompt_override or (
            f"Task: {task}\n\n"
            "Write a Python script to solve this task. "
            "The script must: \n"
            "1. Perform all necessary logic (math, counting, string manipulation, etc.).\n"
            "2. Print ONLY the final answer as the very last line of output.\n"
            "3. If the answer is a fraction, print it as 'a/b'.\n"
            "4. If the answer is hex, handle signs correctly (e.g., '-0x1').\n"
            "Use only the standard library."
        )
        
        reply = env.small(prompt, temperature=0.0)
        
        # Extract code
        code = ""
        if "```python" in reply:
            code = reply.split("```python")[1].split("```")[0].strip()
        elif "```" in reply:
            code = reply.split("```")[1].split("```")[0].strip()
        else:
            code = reply.strip()

        # Clean common mistakes (like model adding text before code)
        if "import" not in code and "def" not in code and "print" not in code:
            # If it looks like just code without markers, try to wrap it or find it
            pass 

        try:
            res = env.python(code)
            if res["stderr"]:
                return None, res["stderr"]
            
            # Clean stdout: take the last non-empty line
            lines = [l.strip() for l in res["stdout"].splitlines() if l.strip()]
            if lines:
                return lines[-1], None
            return None, "No output"
        except Exception as e:
            return None, str(e)

    # Attempt 1: Standard Python approach
    answer, error = try_python_approach()
    if answer:
        return answer

    # Attempt 2: If error, try to fix the code by providing the error to the model
    if error:
        fix_prompt = (
            f"The previous Python script failed for the task: {task}\n"
            f"Error: {error}\n"
            "Please provide a corrected Python script. Print ONLY the final answer at the end."
        )
        answer, error = try_python_approach(fix_prompt)
        if answer:
            return answer

    # Attempt 3: Direct reasoning (for tasks where code is overkill or small model struggles to code)
    # We ask the small model to think step-by-step and then give the answer.
    reasoning_prompt = (
        f"Task: {task}\n\n"
        "Think step by step. Then, provide the final answer on a new line starting with 'ANSWER: '"
    )
    reasoning_reply = env.small(reasoning_prompt, temperature=0.0)
    if "ANSWER:" in reasoning_reply:
        return reasoning_reply.split("ANSWER:")[-1].strip()

    # Final Fallback: Just try to get the answer directly
    return env.small(f"Task: {task}\nFinal answer only:", temperature=0.0).strip()

def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join(f"TASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}" for r in wrong)
    
    prompt = (
        "You are an expert AI programmer. You are improving a self-improving agent.\n"
        "The agent's `solve` function is failing on several types of tasks:\n"
        "1. Logic/Relational: (e.g., family trees, 'how many sisters does the brother have').\n"
        "2. Format issues: (e.g., hex signs, fraction formats, extra text in output).\n"
        "3. Math/Probability: (e.g., coin flips, dice odds).\n"
        "4. String manipulation/Ciphers: (e.g., Caesar ciphers, reversing lists).\n"
        "5. Complex Counting: (e.g., leg counting with different animals).\n\n"
        "CURRENT CODE:\n" + source + "\n\n"
        "FAILURES:\n" + cases + "\n\n"
        "GOAL: Improve `solve` to be more robust. \n"
        "Suggestions:\n"
        "- Improve the extraction of code from the small model.\n"
        "- Implement a more robust 'retry' mechanism that passes the error back to the model.\n"
        "- Ensure the small model is instructed to handle specific formats (fractions, hex, etc.).\n"
        "- Add a way to handle tasks that are better solved by 'reasoning' than 'coding'.\n"
        "- The small model's output is often messy; use regex or better splitting to find the code.\n\n"
        "Return the complete new file in one " + FENCE + "python code block."
    )
    
    return extract(env.big(prompt))
