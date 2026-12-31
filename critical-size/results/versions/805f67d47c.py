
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
    1. Small model is unreliable for math, spelling, and logic.
    2. Route aggressively to Python for anything involving manipulation or calculation.
    3. Use a multi-step process for code: Generate -> Clean -> Execute.
    4. Ensure formatting (like 0x prefix for hex) is handled in Python.
    """
    
    # Aggressive routing: If it's not a simple "What is X" question, use CODE.
    routing_prompt = (
        "Analyze the task. Reply 'CODE' if it involves: math, base conversion, hex, binary, "
        "string reversal, spelling, ciphers, counting, probability, or any algorithmic logic. "
        "Reply 'DIRECT' only if it is a simple factual question. "
        "TASK: " + task
    )
    route = env.small(routing_prompt, temperature=0.0).strip().upper()

    if "CODE" in route:
        # Precise instructions to ensure the code prints exactly the expected format.
        prompt_code = (
            "Write a Python script to solve this task. "
            "Rules:\n"
            "1. Print ONLY the final answer to stdout. No explanations or markdown.\n"
            "2. If the answer is a hexadecimal number and the task asks for hex, include the '0x' prefix.\n"
            "3. For base conversion, follow the target base rules strictly.\n"
            "4. For string manipulation (reversing, alternating), use Python methods.\n"
            "5. For Caesar ciphers, implement the shift logic (try all 26 shifts if the shift is unknown, "
            "but usually, you can deduce it). Ensure the output is exactly the decrypted text.\n"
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
                # Remove surrounding quotes if the code printed them
                return stdout.strip('"').strip("'")
        except Exception:
            pass

    # Fallback: Direct answer with strict formatting
    cot_prompt = (
        "Solve this task. Provide the final answer on the last line, prefixed with 'Answer: '.\n\n"
        f"TASK: {task}"
    )
    
    res = env.small(cot_prompt, temperature=0.0)
    if "Answer:" in res:
        return res.split("Answer:")[-1].strip().strip('"').strip("'")
    
    return res.strip().strip('"').strip("'")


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
