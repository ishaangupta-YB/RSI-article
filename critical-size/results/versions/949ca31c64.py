
"""Version 2: Enhanced solve() with iterative reasoning, code verification, and multi-strategy fallback."""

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
    Advanced multi-step solver:
    1. Attempt to generate a Python script via env.small and run it via env.python.
    2. If code fails or output is suspicious, use a "Chain of Thought" prompting strategy 
       to ask the small model to reason before providing the final answer.
    3. Use a final attempt to clean the output or extract the answer.
    """

    # --- Strategy 1: Code Interpreter ---
    # We ask the small model to write a script that is robust.
    code_prompt = (
        "You are a Python expert. Solve the following task by writing a complete Python script. "
        "The script should perform all necessary calculations, logic, or transformations. "
        "The script MUST print ONLY the final answer to stdout. "
        "Do not include explanations, markdown, or extra text in the output. "
        "If the task involves math, use precise float or integer arithmetic. "
        "If it involves hex, ensure it's formatted correctly. "
        "If it involves probability, return the decimal or the requested fraction.\n\n"
        "TASK: " + task + "\n\n"
        "PYTHON CODE:"
    )
    
    code_attempt = env.small(code_prompt, temperature=0.0)
    
    # Clean code attempt
    if "```python" in code_attempt:
        code_attempt = code_attempt.split("```python")[1].split("```")[0].strip()
    elif "```" in code_attempt:
        code_attempt = code_attempt.split("```")[1].split("```")[0].strip()
    code_attempt = code_attempt.strip()

    try:
        # Try to execute the code
        result = env.python(code_attempt)
        if result["stderr"] == "" and result["stdout"].strip():
            ans = result["stdout"].strip()
            # Basic sanity check: if it's just a tiny fragment of the task, it might be bad code
            if len(ans) < len(task) // 2 or len(ans) > 0:
                return ans
    except Exception:
        pass

    # --- Strategy 2: Chain of Thought (Reasoning) ---
    # If code fails, the small model might be better at reasoning if guided.
    # We ask it to think step-by-step and then provide the answer.
    cot_prompt = (
        "Solve the following task. "
        "First, think step-by-step about the logic, math, or transformation required. "
        "Then, provide the final answer on a new line starting with 'ANSWER: '. "
        "Task: " + task
    )
    
    cot_response = env.small(cot_prompt, temperature=0.0)
    
    if "ANSWER:" in cot_response:
        ans = cot_response.split("ANSWER:")[-1].strip()
        # Clean potential trailing punctuation or quotes
        return ans.strip('."\'')

    # --- Strategy 3: Direct Prompting (Last Resort) ---
    # Simple direct instruction.
    fallback_prompt = f"Task: {task}\nProvide only the final answer."
    return env.small(fallback_prompt, temperature=0.0).strip().strip('."\'')


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    
    cases = ""
    for r in wrong:
        cases += f"\nTASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}\n"

    prompt = (
        "You are an agent that improves itself. Your goal is to improve the 'solve' function. "
        "The previous version failed on: Math (probability, hex, large numbers), Logic (relationships, counting), "
        "and String Manipulation (reversing, ciphers).\n\n"
        "CURRENT FILE:\n" + source + "\n\n"
        "FAILURE REPORT:\n" + cases + "\n"
        "SCORE: " + str(report["score"]) + "\n\n"
        "IMPROVEMENT STRATEGY:\n"
        "1. The Code Interpreter strategy is good, but the small model often fails to write correct code. "
        "We should add a 'Chain of Thought' fallback where the model is explicitly told to reason step-by-step "
        "before outputting the answer.\n"
        "2. Ensure the 'ANSWER:' delimiter is used so we can reliably extract the result.\n"
        "3. For math/probability, suggest the model use the 'fractions' module or decimal precision in its code.\n"
        "4. For string tasks, ensure the code handles case sensitivity and exact formatting.\n\n"
        "Reply with the complete new file in one ```python code block."
    )
    
    return extract(env.big(prompt))

