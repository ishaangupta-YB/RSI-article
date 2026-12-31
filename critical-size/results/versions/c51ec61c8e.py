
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
    1. Use a robust system prompt that encourages Python for logic, math, and decryption.
    2. Use a loop that captures stdout/stderr and feeds it back to the model for debugging.
    3. Implement a cleaning phase that handles common small-model formatting errors.
    4. Use a fallback to the small model if code execution fails repeatedly.
    """
    
    system_prompt = (
        "You are a Python coding assistant. Solve the task by writing a script that prints the final answer.\n"
        "Guidelines:\n"
        "- Output ONLY the Python code inside a code block. No explanation.\n"
        "- For math/probability: Use the 'fractions' module or high precision. Print the decimal or fraction as requested.\n"
        "- For Caesar ciphers/strings: Write a function to iterate through all 26 shifts and pick the one that looks like English, or implement the shift logic.\n"
        "- For kinship/logic: Use a dictionary or a small graph to represent relationships.\n"
        "- The script must print ONLY the final result to stdout. No 'The answer is...'.\n"
        "- Ensure no trailing units (like '$' or 'years') are printed."
    )
    
    user_prompt = f"TASK: {task}\n\nWrite a Python script to solve this. Print only the result."
    
    def clean_code(text):
        if "```python" in text:
            return text.split("```python")[1].split("```")[0]
        if "```" in text:
            return text.split("```")[1].split("```")[0]
        return text.strip()

    def clean_answer(text):
        text = text.strip()
        # Remove surrounding quotes
        if len(text) >= 2 and ((text[0] == "'" and text[-1] == "'") or (text[0] == '"' and text[-1] == '"')):
            text = text[1:-1].strip()
        # Remove common trailing units/labels
        if text.lower().endswith(" units"): text = text[:-6].strip()
        return text

    # Attempt 1: Generate code
    code_reply = env.small(user_prompt, system=system_prompt, temperature=0.0)
    code = clean_code(code_reply)
    
    # Execution loop (up to 6 runs)
    for attempt in range(6): 
        res = env.python(code)
        stdout = res.get("stdout", "").strip()
        stderr = res.get("stderr", "").strip()
        
        if stdout and not stderr:
            final_ans = clean_answer(stdout)
            # Convert float-ints (201.0 -> 201) but be careful not to touch fractions
            if "." in final_ans and "/" not in final_ans:
                try:
                    f_val = float(final_ans)
                    if f_val == int(f_val):
                        return str(int(f_val))
                except: pass
            return final_ans
        
        # If we have stderr, or stdout is empty, ask the model to fix it
        fix_prompt = (
            f"The previous Python code failed or produced no output.\n"
            f"CODE:\n{code}\n"
            f"STDOUT: {stdout}\n"
            f"STDERR: {stderr}\n\n"
            "Fix the code. Ensure it prints ONLY the final result to stdout. No explanations. Print ONLY the code block."
        )
        code_reply = env.small(fix_prompt, system=system_prompt, temperature=0.0)
        code = clean_code(code_reply)

    # Final Fallback: Direct answer from small model
    fallback_prompt = (
        f"TASK: {task}\n\n"
        "Provide only the final answer. No explanation. No units. Just the result."
    )
    return clean_answer(env.small(fallback_prompt, temperature=0.0))

def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The strategy is to use the small model to write Python code.\n"
        "To improve, consider:\n"
        "1. Refining system prompts to handle edge cases (fractions, bases, string manipulation, kinship).\n"
        "2. Improving the loop that handles stderr to help the small model debug itself.\n"
        "3. Ensuring the final answer is cleaned of trailing zeros or units without destroying valid fractions.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
