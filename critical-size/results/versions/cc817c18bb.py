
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
    1. Use a highly structured system prompt for the small model to generate Python.
    2. Implement a robust execution loop that feeds stderr back for debugging.
    3. Use a 'cleaning' phase to remove common noise (units, trailing zeros, quotes).
    4. Use a fallback direct answer if the Python approach fails.
    """
    
    system_prompt = (
        "You are a Python coding assistant. Solve the task by writing a script that prints the final answer.\n"
        "Guidelines:\n"
        "- Output ONLY the Python code. No explanation, no markdown except the code block.\n"
        "- For probability/fractions: use the 'fractions' module and print the result as 'a/b'.\n"
        "- For base conversion: use int(s, base) and custom logic for bases > 10.\n"
        "- For string manipulation: be precise with case, whitespace, and indices.\n"
        "- For math: avoid floating point errors; use integers or fractions.\n"
        "- The script must print ONLY the final result to stdout."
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
        # Remove quotes if the model wrapped the output in them
        if (text.startswith("'") and text.endswith("'")) or (text.startswith('"') and text.endswith('"')):
            text = text[1:-1].strip()
        # Remove trailing units (e.g., "723 points" -> "723")
        import re
        match = re.search(r'^([-+]?\d*\.?\d+)', text)
        if match and len(match.group(0)) < len(text):
            # Only strip if the rest is non-numeric (like units)
            remainder = text[len(match.group(0)):].strip()
            if not any(char.isdigit() for char in remainder):
                return match.group(0)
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
            # Convert float-ints (201.0 -> 201)
            try:
                if "." in final_ans:
                    f_val = float(final_ans)
                    if f_val == int(f_val):
                        return str(int(f_val))
            except: pass
            return final_ans
        
        # If we have stderr or no stdout, ask the model to fix it
        fix_prompt = (
            f"The previous Python code failed.\n"
            f"CODE:\n{code}\n"
            f"STDOUT: {stdout}\n"
            f"STDERR: {stderr}\n\n"
            "Fix the code. Ensure it prints only the final answer. Print ONLY the code block."
        )
        code = clean_code(env.small(fix_prompt, system=system_prompt, temperature=0.0))

    # Final Fallback: Direct answer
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
        "1. Refining system prompts to handle edge cases (fractions, bases, string manipulation).\n"
        "2. Improving the loop that handles stderr to help the small model debug itself.\n"
        "3. Ensuring the final answer is cleaned of trailing zeros or units.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
