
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
    1. The small model fails at spelling, math, and complex logic (e.g., Caesar ciphers, dice probability).
    2. We MUST use Python for:
       - String manipulation (reversing, alternating strings).
       - Math/Probability (dice, base conversion).
       - Ciphers (Caesar).
       - Counting/Logic puzzles.
    3. The routing must be extremely aggressive.
    """
    
    # Routing: Broaden the categories for CODE to capture spelling, ciphers, and complex logic.
    routing_prompt = (
        "Determine if the following task requires precise calculation, string manipulation, "
        "mathematical logic, or decoding. \n"
        "Reply 'CODE' if the task involves: math, numbers, bases, probability, counting, "
        "spelling, reversing text, ciphers, binary strings, or algorithmic steps.\n"
        "Reply 'DIRECT' only if it is a simple factual question or a basic relationship query.\n\n"
        f"TASK: {task}"
    )
    route = env.small(routing_prompt, temperature=0.0).strip().upper()

    if "CODE" in route:
        # Strict Python prompt to prevent conversational filler
        prompt_code = (
            "Write a Python script to solve this task. "
            "Requirements:\n"
            "1. Use only the standard library.\n"
            "2. The script must print ONLY the final answer to stdout.\n"
            "3. No explanations, no markdown, no 'The answer is...'.\n"
            "4. For probability, return the reduced fraction as a string (e.g., '331/816').\n"
            "5. For ciphers, implement the shift logic programmatically.\n"
            "6. For string tasks, use Python's slicing or methods for 100% accuracy.\n\n"
            f"TASK: {task}"
        )
        code_res = env.small(prompt_code, temperature=0.0).strip()
        
        # Clean markdown code blocks
        if "```python" in code_res:
            code = code_res.split("```python")[1].split("```")[0]
        elif "```" in code_res:
            code = code_res.split("```")[1].split("```")[0]
        else:
            code = code_res

        try:
            exec_res = env.python(code)
            stdout = exec_res.get("stdout", "").strip()
            stderr = exec_res.get("stderr", "").strip()
            # If it ran successfully and gave output, use it.
            if stdout:
                return stdout
        except Exception:
            pass

    # Fallback: Direct answer with strict formatting
    cot_prompt = (
        "Solve the following task. Think step-by-step, but provide the final answer "
        "on the very last line, prefixed with 'Answer: '.\n\n"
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
        "Analyze the failure cases to see if the routing failed (e.g., used DIRECT instead of CODE) "
        "or if the code generated was incorrect. Improve the prompts to be more restrictive "
        "and precise. Ensure the final answer is trimmed of quotes and extra text.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nFAILURE CASES:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))

