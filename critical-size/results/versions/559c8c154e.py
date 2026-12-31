
"""Version 1. Improved solve() with a Python-based reasoning loop and improved improve() with error analysis."""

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
    Answer one task using a multi-step approach:
    1. Attempt to write a Python script to solve the problem (best for math/logic).
    2. If that fails or is unsuitable, use the small model to reason.
    3. Use the small model to verify or format the answer.
    """
    
    # Strategy 1: Try to solve via Python code (highly effective for math/logic/bits)
    # We ask the small model to write a script that prints the result.
    code_prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task. "
        "The script must print the final answer and nothing else. "
        "Use only the standard library. Output only the code, no explanation."
    )
    
    code_reply = env.small(code_prompt, temperature=0.0)
    
    # Clean the code reply in case the small model includes markdown
    clean_code = code_reply.replace("```python", "").replace("```", "").strip()
    
    try:
        # Attempt to run the code
        res = env.python(clean_code)
        if not res["stderr"] and res["stdout"].strip():
            ans = res["stdout"].strip().split('\n')[0].strip()
            # Verify with a quick check if possible, or just return
            return ans
    except Exception:
        pass

    # Strategy 2: If code fails, use a Chain-of-Thought approach with the small model
    # We allow up to 3 calls.
    
    # Call 1: Reasoning
    thought_prompt = (
        f"Task: {task}\n\n"
        "Think step by step to solve this. Show your work. "
        "Finally, provide the answer on the last line starting with 'ANSWER: '"
    )
    thought_reply = env.small(thought_prompt, temperature=0.0)
    
    if "ANSWER:" in thought_reply:
        ans = thought_reply.split("ANSWER:")[-1].strip().split('\n')[0].strip()
        return ans

    # Call 2: Direct answer if CoT failed to format
    return env.small(task + "\n\nReply with only the final answer.", temperature=0.0)


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    
    # Analyze failures
    wrong = [r for r in report["results"] if not r["correct"]]
    
    analysis = ""
    if wrong:
        analysis = "\nDetailed Failure Analysis:\n"
        for r in wrong:
            analysis += f"TASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}\n"

    prompt = (
        "You are an expert AI engineer improving a self-improving agent. "
        "The agent consists of a `solve(task, env)` function and an `improve(source, report, env)` function.\n"
        "The `solve` function uses `env.small` (weak model), `env.python` (executor), and `env.big` (not available in solve).\n"
        "The goal is to maximize the score on unseen tasks.\n\n"
        + env.doc
        + "\n\n"
        "CURRENT SOURCE:\n" + source
        + "\n\n"
        "REPORT:\n"
        "Score: " + str(report["score"]) + "\n"
        analysis
        + "\n\n"
        "INSTRUCTIONS:\n"
        "1. Improve the `solve` function. It should be robust to different task types (math, logic, coding, extraction).\n"
        "2. The current `solve` is too simple. Implement a 'Plan-Code-Verify' loop or a more sophisticated 'Reasoning' loop.\n"
        "3. Ensure `solve` handles cases where the small model outputs markdown or extra text.\n"
        "4. Improve `improve` to better analyze failures and suggest architectural changes.\n"
        "5. Return the complete new file in one " + FENCE + "python code block."
    )
    
    # Use the big model to generate the new version
    return extract(env.big(prompt))
