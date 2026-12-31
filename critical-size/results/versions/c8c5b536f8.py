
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
    Strategy:
    1. Use a very strict system prompt to force the small model to write Python.
    2. Use a robust loop to execute, catch errors, and refine.
    3. Specifically instruct on common failure modes: fractions, base conversion, and string manipulation.
    4. Implement a 'last-ditch' attempt to get a direct answer if Python fails.
    """
    
    system_prompt = (
        "You are a Python expert. Solve the task by writing a script that prints the final answer.\n"
        "Strict Rules:\n"
        "1. Output ONLY the Python code. No explanation.\n"
        "2. For probability/odds, use the 'fractions' module to output a reduced fraction (e.g., '1/60').\n"
        "3. For base conversion, use int(s, base) and a custom function for target bases > 10 (a=10, b=11, etc.).\n"
        "4. For string tasks (reversing, ciphers), handle case sensitivity and whitespace carefully.\n"
        "5. For math, avoid float precision issues; use fractions or integers where possible.\n"
        "6. The script must print exactly the answer and nothing else."
    )
    
    user_prompt = f"TASK: {task}\n\nWrite a Python script to solve this. Print only the result."
    
    def clean_code(text):
        if "```python" in text:
            return text.split("```python")[1].split("```")[0]
        if "```" in text:
            return text.split("```")[1].split("```")[0]
        return text.strip()

    # Attempt 1: Generate code
    code_reply = env.small(user_prompt, system=system_prompt, temperature=0.0)
    code = clean_code(code_reply)
    
    # Execution and Error Recovery Loop
    # We have up to 6 runs per task.
    for attempt in range(5): 
        res = env.python(code)
        stdout = res.get("stdout", "").strip()
        stderr = res.get("stderr", "").strip()
        
        # Success condition: stdout is present and no runtime error
        if stdout and not stderr:
            # Clean up float representations of integers (e.g., 201.0 -> 201)
            if "." in stdout:
                try:
                    val = float(stdout)
                    if val == int(val):
                        return str(int(val))
                except: pass
            return stdout
        
        # Error Recovery: Feed stderr back to the model
        fix_prompt = (
            f"The previous Python code failed or produced no output.\n"
            f"CODE:\n{code}\n"
            f"STDOUT: {stdout}\n"
            f"STDERR: {stderr}\n\n"
            "Fix the code. Ensure it prints only the final answer. Print ONLY the code block."
        )
        code = clean_code(env.small(fix_prompt, system=system_prompt, temperature=0.0))

    # Final Fallback: Direct answer for tasks where Python might be overkill or failing
    fallback_prompt = (
        f"TASK: {task}\n\n"
        "Provide only the final answer. No explanation. No units. Just the result."
    )
    return env.small(fallback_prompt, temperature=0.0).strip()

def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The strategy is to use the small model to write Python code.\n"
        "To improve, consider:\n"
        "1. Refining system prompts to handle edge cases (fractions, bases, string manipulation).\n"
        "2. Improving the loop that handles stderr to help the small model debug itself.\n"
        "3. Ensuring the final answer is cleaned of trailing zeros or units.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
