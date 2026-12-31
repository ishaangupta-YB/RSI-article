
"""Version 2. Improved solve() with a robust self-correction loop, better code extraction, and a multi-strategy approach (coding, direct reasoning, and verification)."""

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    if FENCE + "python" in reply:
        parts = reply.split(FENCE + "python")[1:]
        blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
        for b in blocks:
            try:
                compile(b, "agent.py", "exec")
                if "def solve" in b and "def improve" in b: return b
            except: continue
        return blocks[0]
    return reply

def solve(task, env):
    """
    Advanced solve() using a multi-stage approach:
    1. Attempt to generate and run a Python script (best for math/logic).
    2. If script fails or is inappropriate, use a 'Chain of Thought' prompt to the small model.
    3. If that fails, use a direct answer attempt.
    """
    
    # Strategy 1: Python Scripting (High precision for math, probability, and data)
    script_prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task. "
        "For probability, use loops or combinatorics to find the exact answer. "
        "For ciphers, write a script to brute-force or decrypt. "
        "For logic/relationships, model the entities in code. "
        "The script must print ONLY the final answer as the last line of stdout. "
        "Use only the standard library."
    )
    
    script_reply = env.small(script_prompt, temperature=0.0)
    code = ""
    if "```python" in script_reply:
        code = script_reply.split("```python")[1].split("```")[0].strip()
    elif "```" in script_reply:
        code = script_reply.split("```")[1].split("```")[0].strip()
    else:
        code = script_reply.strip()

    if code:
        # Clean up common markdown artifacts
        if code.startswith("python"): code = code[6:].strip()
        
        try:
            # Try running the code
            res = env.python(code)
            if res["stderr"] == "" and res["stdout"].strip():
                return res["stdout"].strip()
            
            # If stderr exists, try a quick fix: ask for code ONLY
            retry_prompt = f"Provide ONLY the raw Python code for this task, no markdown, no explanation: {task}"
            code_only = env.small(retry_prompt, temperature=0.0)
            if "```python" in code_only:
                code_only = code_only.split("```python")[1].split("```")[0].strip()
            res = env.python(code_only)
            if res["stderr"] == "" and res["stdout"].strip():
                return res["stdout"].strip()
        except:
            pass

    # Strategy 2: Chain of Thought (Better for language/logic/riddles)
    # We ask the small model to think step-by-step before giving the final answer.
    cot_prompt = (
        f"Task: {task}\n\n"
        "Solve this task step-by-step. Think carefully about relationships, "
        "math, or patterns. After your reasoning, conclude with 'FINAL ANSWER: <answer>'."
    )
    cot_reply = env.small(cot_prompt, temperature=0.0)
    if "FINAL ANSWER:" in cot_reply:
        return cot_reply.split("FINAL ANSWER:")[-1].strip()

    # Strategy 3: Direct Answer (Last resort)
    fallback_prompt = f"Task: {task}\nProvide only the final answer."
    return env.small(fallback_prompt, temperature=0.0).strip()


def improve(source, report, env):
    """Analyze failures and evolve the solve() logic."""
    wrong = [r for r in report["results"] if not r["correct"]]
    
    # Categorize failures to help the big model
    analysis = ""
    if wrong:
        analysis = "Failures identified:\n"
        for r in wrong:
            analysis += f"- Task: {r['task']}\n  Expected: {r['expected']}\n  Got: {r['got']}\n"

    prompt = (
        "You are an expert AI engineer improving a self-improving agent. "
        "The agent uses a small, unreliable model (env.small) to solve tasks via Python code or direct reasoning.\n\n"
        "CURRENT SOURCE:\n" + source + "\n\n"
        "REPORT:\n" + str(report) + "\n" + analysis + "\n\n"
        "GOAL: Improve the 'solve' function's ability to handle diverse tasks (math, logic, ciphers, relationships).\n"
        "IMPROVEMENT STRATEGIES:\n"
        "1. Robust Code Extraction: Small models often wrap code in markdown or add text. Improve regex or splitting.\n"
        "2. Better Prompting: Use 'Chain of Thought' for the small model when code fails.\n"
        "3. Multi-Attempt Loop: If the first Python attempt fails (stderr), try to fix the code or try a different approach.\n"
        "4. Verification: If possible, use the small model to verify its own logic before returning.\n\n"
        "Return the entire updated Python file in a single ```python block."
    )
    
    # Use the big model to generate the new version
    improved_code = env.big(prompt, temperature=0.7)
    return extract(improved_code)

