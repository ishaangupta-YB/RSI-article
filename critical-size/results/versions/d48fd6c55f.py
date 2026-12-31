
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
    Answer one task. Use a robust loop: 
    1. Small model generates a Python script.
    2. Execute and check for errors.
    3. If error or no output, use the error to prompt for a fix.
    4. Fallback to direct answer if code fails.
    """
    # Prompt the small model to write a robust Python script.
    # We explicitly tell it to print ONLY the final answer to avoid noise.
    prompt = (
        f"Solve the following task by writing a Python script:\n{task}\n\n"
        "Requirements:\n"
        "1. The script must print only the final answer to stdout.\n"
        "2. Use only the Python standard library.\n"
        "3. Ensure the output format matches the request (e.g., comma-separated if asked).\n"
        "4. Do not include any explanation, only the code."
    )
    
    code = env.small(prompt, temperature=0.0)
    
    # Clean markdown
    if "```python" in code:
        code = code.split("```python")[1].split("```")[0]
    elif "```" in code:
        code = code.split("```")[1].split("```")[0]
    
    # Try to execute the code up to 2 times (original + 1 fix)
    for attempt in range(2):
        try:
            res = env.python(code)
            if res["stdout"]:
                return res["stdout"].strip()
            
            if res["stderr"]:
                # Feed the error back to the small model for a fix
                fix_prompt = (
                    f"The previous code failed with this error:\n{res['stderr']}\n\n"
                    f"Original code:\n{code}\n\n"
                    "Please provide the corrected Python code. Print only the final answer."
                )
                code = env.small(fix_prompt, temperature=0.0)
                if "```python" in code:
                    code = code.split("```python")[1].split("```")[0]
                elif "```" in code:
                    code = code.split("```")[1].split("```")[0]
                continue
        except Exception:
            pass
        break

    # Final Fallback: Direct answer from the small model
    return env.small(task + "\n\nProvide only the final answer. No explanation.", temperature=0.0).strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    # Analyze failures to identify patterns
    wrong = [r for r in report["results"] if not r["correct"]][:5]
    cases = "\n\n".join(
        f"TASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}\nERROR: {r.get('error', 'None')}" 
        for r in wrong
    )
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file.\n"
        "Your goal is to increase the accuracy of solve() across diverse, unseen tasks.\n"
        "Current strategy: Use a small model to write Python code, execute it, and fix errors.\n\n"
        "Analyze the failures. If the small model is hallucinating logic or failing at simple tasks, "
        "consider improving the prompting strategy or the error-correction loop.\n\n"
        + env.doc + 
        "\n\nYOUR CURRENT FILE:\n" + source + 
        "\n\nYOUR SCORE: " + str(report["score"]) + 
        "\n\nFAILED CASES:\n" + cases + 
        "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    
    return extract(env.big(prompt))
