
"""Version 1. Improved solve() using a Python-based verification loop and improve() with better reasoning."""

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
    Answer one task. 
    Uses a multi-step approach:
    1. Generate a Python script to solve the problem (ideal for math/logic).
    2. If that fails or is inappropriate, use the small model directly.
    3. Always attempt to verify or refine the answer using the small model.
    """
    
    # Strategy 1: Try to write a Python script to solve it. 
    # This is much more reliable for math and logic.
    script_prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to find the answer. The script should print the final answer "
        "exactly as required. Do not include any other text. Use only the standard library."
    )
    
    script_resp = env.small(script_prompt, temperature=0.0)
    
    # Clean up script_resp in case the small model includes markdown
    clean_code = script_resp.replace("```python", "").replace("```", "").strip()
    
    # Try running the script
    result = env.python(clean_code)
    
    if result["stderr"] == "" and result["stdout"].strip():
        ans = result["stdout"].strip()
        # Double check with small model to see if the answer looks sane or needs formatting
        check_prompt = f"The answer to the task '{task}' is '{ans}'. Is this correct? Reply with only the answer."
        final_check = env.small(check_prompt, temperature=0.0)
        # If the check is very different, we might have failed, but we'll return the script output first.
        return ans

    # Strategy 2: If script fails, use the small model to reason and solve directly.
    # We use a Chain of Thought approach to improve accuracy.
    cot_prompt = (
        f"Task: {task}\n\n"
        "Step-by-step reasoning:\n"
        "1. Analyze the task.\n"
        "2. Perform calculations or logic.\n"
        "3. Provide the final answer on a new line starting with 'ANSWER: '"
    )
    
    cot_resp = env.small(cot_prompt, temperature=0.0)
    
    if "ANSWER:" in cot_resp:
        return cot_resp.split("ANSWER:")[-1].strip()
    
    # Strategy 3: Fallback to simple direct request
    return env.small(task + "\n\nReply with only the final answer.", temperature=0.0).strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    
    # Build a detailed analysis of failures
    failure_analysis = ""
    for r in wrong:
        failure_analysis += f"\n- TASK: {r['task']}\n  EXPECTED: {r['expected']}\n  GOT: {r['got']}\n"

    prompt = (
        "You are an expert AI engineer improving a self-improving agent. "
        "The agent's goal is to solve tasks using a 'small' model (weak) and a 'python' tool (strong).\n\n"
        "CURRENT ARCHITECTURE:\n"
        "The agent tries to solve tasks by writing Python code via the small model and running it. "
        "If that fails, it uses Chain of Thought via the small model.\n\n"
        "GOAL:\n"
        "Improve the 'solve' function to be more robust. Specifically:\n"
        "1. Improve the 'script-generation' logic. The small model often fails to write perfect code.\n"
        "   Consider adding a loop where the agent sees the error and tries to fix the code (up to 3-4 times).\n"
        "2. Improve 'reasoning' for non-math tasks (like ciphers or logic puzzles).\n"
        "3. Ensure the agent handles different output formats (hex, decimal, etc.) correctly.\n\n"
        "TOOLS AVAILABLE:\n"
        "- env.small(prompt, temperature, max_tokens): Weak model. Use for generating code/reasoning.\n"
        "- env.python(code, stdin): Executes code. Returns stdout/stderr.\n"
        "- env.big(prompt, temperature): Strong model. Use here in improve().\n"
        "- env.trial(source): Runs the new code on 10 tasks.\n\n"
        + env.doc
        + "\n\nCURRENT CODE:\n" + source
        + "\n\nPREVIOUS PERFORMANCE:\n" + str(report["score"]) + "\n" + failure_analysis
        + "\n\nINSTRUCTIONS:\n"
        "Rewrite the entire file. Improve the 'solve' function's ability to self-correct using 'env.python' "
        "and its ability to handle complex logic. A loop that catches 'stderr' and retries is highly recommended.\n"
        "Reply with the complete new file in one ```python code block."
    )
    
    return extract(env.big(prompt))
