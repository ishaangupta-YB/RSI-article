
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
    1. The small model is very weak at mental math, spelling, and complex logic.
    2. Use Python for ANY task that involves manipulation, counting, math, or systematic rules.
    3. Use a very aggressive routing prompt to ensure 'CODE' is selected for non-trivial tasks.
    4. Improve the Python generation prompt to be more restrictive about output.
    """
    
    # Routing: Force CODE for almost everything except very simple general knowledge.
    routing_prompt = (
        "Determine if this task requires computation, string manipulation, math, logic, or a systematic process. "
        "If it does (e.g., reversing a word, base conversion, probability, ciphers, binary strings, counting), reply 'CODE'. "
        "Only reply 'DIRECT' if it is a simple factual question or a basic relationship question.\n\n"
        f"TASK: {task}"
    )
    route = env.small(routing_prompt, temperature=0.0).strip().upper()

    if "CODE" in route:
        # High-precision Python prompt: emphasize that it must be a complete script that prints the result.
        prompt_code = (
            "Write a Python script to solve the task. "
            "The script must print the final answer to stdout and nothing else. "
            "Do not provide explanations. Do not use markdown. "
            "Example: If the answer is 5, the script should just be `print(5)`.\n\n"
            f"TASK: {task}"
        )
        code_res = env.small(prompt_code, temperature=0.0).strip()
        
        # Clean markdown formatting if the model ignored instructions
        if "```python" in code_res:
            code = code_res.split("```python")[1].split("```")[0]
        elif "```" in code_res:
            code = code_res.split("```")[1].split("```")[0]
        else:
            code = code_res

        try:
            exec_res = env.python(code)
            stdout = exec_res.get("stdout", "").strip()
            # If stdout is empty but there's no error, it might have failed silently.
            if stdout:
                return stdout
        except Exception:
            pass

    # Fallback/Direct: Use a very strict format to avoid CoT leakage into the answer.
    cot_prompt = (
        "Solve the following task. Think step-by-step, then provide the final answer on the last line "
        "prefixed exactly with 'Final Answer: '.\n\n"
        f"TASK: {task}"
    )
    
    res = env.small(cot_prompt, temperature=0.0)
    if "Final Answer:" in res:
        return res.split("Final Answer:")[-1].strip().strip('"').strip("'")
    
    return res.strip().split('\n')[-1].strip().strip('"').strip("'")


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
