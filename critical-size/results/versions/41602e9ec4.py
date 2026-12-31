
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
    1. Route almost everything to Python. The small model fails at basic arithmetic, 
       counting, and logic.
    2. Use a very strict prompt for Python code to avoid conversational filler.
    3. Handle fraction requirements explicitly in the prompt.
    4. Clean the final output rigorously.
    """
    
    # Broad routing: if it's not a simple factual query, use Python.
    routing_prompt = (
        "Determine if this task requires computation, logic, string manipulation, "
        "math, base conversion, or relationship mapping. "
        "Reply 'CODE' if it does. Reply 'DIRECT' only for simple factual knowledge. "
        "TASK: " + task
    )
    route = env.small(routing_prompt, temperature=0.0).strip().upper()

    if "CODE" in route:
        prompt_code = (
            "Write a Python script to solve the task. "
            "CRITICAL RULES:\n"
            "1. The script must print ONLY the final answer to stdout. No explanations.\n"
            "2. If a reduced fraction is requested, use the `fractions.Fraction` class and print the result as 'num/den'.\n"
            "3. For base conversion, ensure digits > 9 are lowercase letters.\n"
            "4. For relationship questions, use logic or a dictionary to find the answer.\n"
            "5. Ensure the script is complete and runnable.\n"
            f"TASK: {task}"
        )
        code_res = env.small(prompt_code, temperature=0.0).strip()
        
        if "```python" in code_res:
            code = code_res.split("```python")[1].split("```")[0]
        elif "```" in code_res:
            code = code_res.split("```")[1].split("```")[0]
        else:
            code = code_res

        try:
            exec_res = env.python(code)
            stdout = exec_res.get("stdout", "").strip()
            if stdout:
                # Remove quotes and trailing punctuation
                return stdout.strip('"').strip("'").strip()
        except Exception:
            pass

    # Fallback: Direct answer
    cot_prompt = (
        "Solve this task. Provide only the final answer. "
        "No conversational text, no explanations, no 'Answer: ' prefix.\n\n"
        f"TASK: {task}"
    )
    
    res = env.small(cot_prompt, temperature=0.0).strip()
    if "The answer is" in res:
        res = res.split("The answer is")[-1].strip()
    return res.strip('"').strip("'").strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:5]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "The goal is to maximize the score on a set of diverse tasks. "
        "The small model is weak at mental math/spelling but okay at Python. "
        "Analyze failure cases: check if routing failed (should have used CODE) or if the generated code was wrong. "
        "Make prompts more restrictive and precise. Ensure the final answer is trimmed of quotes.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nFAILURE CASES:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
