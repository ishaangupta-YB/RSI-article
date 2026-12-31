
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
    1. The small model is very poor at mental math, spelling, and counting.
    2. Route almost every non-trivial task to Python.
    3. Ensure the Python code is self-contained and prints only the final result.
    4. Use a strict extraction process for the Python output to avoid conversational filler.
    """
    
    # Aggressive routing: if it's not a simple "Who is X" or "What is Y" fact, use CODE.
    routing_prompt = (
        "Analyze the task. Reply 'CODE' if it involves: math, arithmetic, probability, "
        "base conversion, hex, binary, string manipulation, reversing, spelling, "
        "ciphers, counting, logic puzzles, family relations, or any calculation. "
        "Reply 'DIRECT' only for simple factual knowledge questions. "
        "TASK: " + task
    )
    route = env.small(routing_prompt, temperature=0.0).strip().upper()

    if "CODE" in route:
        # Extremely restrictive prompt to prevent the model from explaining itself
        prompt_code = (
            "Write a Python script to solve this task. "
            "CRITICAL RULES:\n"
            "1. The script must print ONLY the final answer to stdout. No explanations, no markdown, no 'The answer is...'.\n"
            "2. For probability, provide the decimal value unless a fraction is specifically requested.\n"
            "3. For hex/binary, follow the requested format exactly.\n"
            "4. If the task asks to spell something, use Python string slicing [::-1].\n"
            "5. Ensure the script is complete and runnable.\n"
            f"TASK: {task}"
        )
        code_res = env.small(prompt_code, temperature=0.0).strip()
        
        # Extract code from markdown blocks if present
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

    # Fallback: Direct answer with extreme constraints to avoid conversational filler
    cot_prompt = (
        "Solve this task. Provide only the final answer. "
        "Do not include any conversational text, explanations, or 'Answer: ' prefix. "
        "Just the result.\n\n"
        f"TASK: {task}"
    )
    
    res = env.small(cot_prompt, temperature=0.0).strip()
    # Final cleaning to remove quotes or "The answer is X" patterns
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
