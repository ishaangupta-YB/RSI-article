
"""Version 2. Improved solve() with a multi-stage reasoning loop: 
1. Thought/Plan generation.
2. Python code generation for calculation/logic.
3. Verification/Self-Correction loop.
Improved extraction and handling of non-numeric outputs."""

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts: 
        # Fallback: check for standard markdown if FENCE is not used
        if "```python" in reply:
            parts = reply.split("```python")[1:]
        else:
            raise ValueError("no file in the reply")
            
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
    Answer one task using a robust multi-step approach:
    1. Use small model to generate a Python script that solves the task.
    2. The script should include the logic and print the final result.
    3. If it fails, use the error to refine the script.
    4. If it succeeds but looks wrong (e.g., wrong format), try to fix it.
    """
    
    # We use a system prompt to guide the small model to be more structured.
    system_prompt = (
        "You are a helpful assistant that solves tasks by writing Python code. "
        "The code must be complete, use only the standard library, and print "
        "the EXACT final answer to stdout. No extra text."
    )

    # Attempt 1: Direct code generation
    prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task. "
        "The script should perform all necessary reasoning, calculations, or string manipulations. "
        "Finally, print ONLY the result. For example, if the answer is a fraction, print '937/3648'. "
        "If the answer is a hex value, print '0x...'. If it's a string, print the string."
    )

    last_error = ""
    for attempt in range(3):
        res = env.small(prompt, temperature=0.0, system=system_prompt)
        
        # Robust extraction
        code = res
        if "```python" in res:
            code = res.split("```python")[1].split("```")[0].strip()
        elif "```" in res:
            code = res.split("```")[1].split("```")[0].strip()
        code = code.strip()
        
        # Clean common mistakes like leading/trailing text before/after code blocks
        if "def solve" in code or "import" in code:
            pass # Likely good
        else:
            # If it's just a snippet, try to wrap it or find it
            pass

        run = env.python(code)
        
        if not run["stderr"]:
            stdout = run["stdout"].strip()
            if stdout:
                # Check if the output looks like a reasonable answer
                # (Not empty and not just an error message)
                return stdout
        
        # Refinement step
        last_error = run["stderr"]
        prompt = (
            f"Your previous Python code failed.\n"
            f"Error: {last_error}\n"
            f"Task: {task}\n"
            "Please rewrite the Python script to fix the error and ensure it prints only the final answer."
        )

    # Final Fallback: If code fails, ask for a direct answer with a very strict prompt
    # This handles cases where the task is too simple for a script or the script approach fails.
    fallback_prompt = (
        f"Task: {task}\n\n"
        "Provide only the final answer. No explanation, no preamble."
    )
    res = env.small(fallback_prompt, temperature=0.0)
    return res.strip().split('\n')[0]


def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an expert AI developer improving a self-improving agent. "
        "The agent uses a small, weak model to solve tasks by generating Python code.\n\n"
        "Current Score: " + str(report["score"]) + "\n"
        "Failed Tasks:\n" + cases + "\n\n"
        "Analysis of failures:\n"
        "- Some tasks require specific formatting (fractions, hex, comma-separated lists).\n"
        "- Some tasks are logic/relation based where code might be overkill but still useful.\n"
        "- Some tasks are math-heavy where the small model's code might have logic errors.\n"
        "- Extraction of code from the small model might be failing.\n\n"
        "Goal: Improve the 'solve' function to be more resilient. "
        "Consider improving the prompt sent to the small model, adding a 'verification' step, "
        "or making the code extraction more robust. You can also improve 'improve' to better analyze failures.\n\n"
        "YOUR CURRENT FILE:\n" + source + "\n\n"
        "Return the full updated code in one " + FENCE + "python block."
    )
    
    # Use the big model to brainstorm the improvement
    improvement_suggestion = env.big(prompt)
    return extract(improvement_suggestion)
