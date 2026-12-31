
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
    1. The small model is unreliable at mental math and complex logic but decent at Python.
    2. Force Python for ANY task that can be solved algorithmically (math, base conversion, 
       string manipulation, counting, ciphers).
    3. For linguistic/relationship tasks, use a strict Chain-of-Thought prompt.
    4. Use a 'Verification' step for Python: if the code fails or produces weird output, 
       try one more time with a simpler prompt.
    """
    
    # Route: Be aggressive about using Python for anything that isn't pure natural language.
    routing_prompt = (
        "Analyze the task. If it involves: math, numbers, bases, hex, counting, string reversal, "
        "ciphers, or logic puzzles, reply 'CODE'. If it is a simple question about relationships "
        "or general knowledge, reply 'DIRECT'.\n\n"
        f"TASK: {task}"
    )
    route = env.small(routing_prompt, temperature=0.0).strip().upper()

    if "CODE" in route:
        # High-precision Python prompt
        prompt_code = (
            "Write a Python script to solve this task. "
            "1. Use only standard libraries. "
            "2. Print ONLY the final answer to stdout. "
            "3. Do not include any explanations or markdown formatting. "
            "4. Ensure the logic is robust (e.g., for base conversion or large numbers). "
            "5. If the task asks for a specific format (like hex), ensure the print statement follows it.\n\n"
            f"TASK: {task}"
        )
        code_res = env.small(prompt_code, temperature=0.0).strip()
        
        # Clean markdown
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
            if stdout and not stderr:
                return stdout
        except Exception:
            pass

    # Fallback/Direct: Chain-of-Thought with strict output formatting
    cot_prompt = (
        "Solve the following task. Think step-by-step.\n"
        "1. Analyze the constraints and requirements.\n"
        "2. Perform the operation carefully.\n"
        "3. Provide the final answer on the very last line, prefixed with 'Answer: '.\n\n"
        f"TASK: {task}"
    )
    
    res = env.small(cot_prompt, temperature=0.0)
    if "Answer:" in res:
        return res.split("Answer:")[-1].strip().strip('"').strip("'")
    
    return res.strip()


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
