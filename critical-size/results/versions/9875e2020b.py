
"""Version 2. Improved solve() with robust code generation, error-driven self-correction, and structured reasoning."""

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts: 
        # Fallback for cases where the model doesn't use the exact fence format
        if "```python" in reply:
            parts = reply.split("```python")[1:]
        else:
            raise ValueError("no python block in the reply")
    
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try: 
            compile(b, "agent.py", "exec")
            if "def solve" in b: return b
        except (SyntaxError, ValueError): continue
    return blocks[0]

def solve(task, env):
    """
    Solve tasks by iteratively generating, testing, and fixing Python code.
    Uses the small model's ability to write code to bypass its logic/math weaknesses.
    """
    
    def run_code(code):
        res = env.python(code)
        if res["stderr"]:
            return None, res["stderr"]
        return res["stdout"].strip(), None

    # Attempt 1: Standard Code Generation
    prompt = (
        f"Task: {task}\n\n"
        f"Write a Python script to solve this task. "
        f"The script must perform all necessary calculations and print only the final answer. "
        f"Use standard libraries. For probabilities, print as a decimal or a fraction string if requested. "
        f"Output only the code inside a {FENCE}python block."
    )
    
    code_attempts = []
    
    for i in range(3):
        resp = env.small(prompt)
        try:
            code = extract(resp)
            code_attempts.append(code)
            stdout, stderr = run_code(code)
            if stderr:
                # Attempt 2 & 3: Self-Correction Loop
                prompt = (
                    f"The previous Python code failed with error: {stderr}\n"
                    f"Original Task: {task}\n"
                    f"Failed Code:\n{code}\n"
                    f"Please fix the code and provide the corrected version in a {FENCE}python block."
                )
                continue
            if stdout:
                return stdout
        except Exception as e:
            prompt = f"The previous attempt failed to parse. Task: {task}. Please try again with valid Python code in a {FENCE}python block. Error: {str(e)}"
            continue

    # Attempt 4: If code fails, try a very simple "thought-to-code" prompt
    prompt_fallback = (
        f"Task: {task}\n"
        f"Think step by step. Then, write a Python script that calculates the result. "
        f"The script must print the final answer. Use {FENCE}python blocks."
    )
    resp = env.small(prompt_fallback)
    try:
        code = extract(resp)
        stdout, stderr = run_code(code)
        if stdout: return stdout
    except:
        pass

    # Final Fallback: Direct Answer
    return env.small(f"Task: {task}\nProvide only the final answer, no explanation.")

def improve(source, report, env):
    """Analyze failures and improve the agent's reasoning and code-generation strategy."""
    wrong = [r for r in report["results"] if not r["correct"]]
    
    # Categorize errors for the LLM
    error_summary = ""
    if wrong:
        error_summary = "\n".join([
            f"Task: {r['task']}\nExpected: {r['expected']}\nGot: {r['got']}\nError: {r.get('error', 'N/A')}"
            for r in wrong
        ])

    prompt = (
        "You are an expert AI engineer improving a self-improving agent. "
        "The agent's goal is to solve tasks using a small, weak model (env.small) by writing Python code (env.python).\n\n"
        "CURRENT PERFORMANCE:\n"
        f"Score: {report['score']}\n"
        f"Failed Tasks:\n{error_summary}\n\n"
        "CRITICAL OBSERVATIONS:\n"
        "- The small model is bad at math/logic but good at Python.\n"
        "- The current solve() fails when the small model produces incorrect logic or when the code has bugs.\n"
        "- Some tasks require specific formats (like fractions).\n"
        "- Some tasks involve complex counting or probability.\n\n"
        "GOAL:\n"
        "Improve the solve() function to be more robust. Implement a loop that:\n"
        "1. Generates code.\n"
        "2. If the code produces a stderr, feeds the error back to the small model to fix it.\n"
        "3. If the code produces a result that seems logically impossible (e.g., probability > 1), try to re-prompt.\n"
        "4. Ensure the prompt to the small model is extremely explicit about printing the result.\n\n"
        "INSTRUCTIONS:\n"
        "Return the entire improved source code in a single " + FENCE + "python block.\n\n"
        "ORIGINAL CODE:\n" + source
    )
    
    # Use the big model to generate the improved version
    return extract(env.big(prompt))
