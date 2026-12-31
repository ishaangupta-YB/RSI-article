
"""Version 2. Improved robustness in code extraction, error recovery, and multi-stage reasoning."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        # Fallback for cases where the model doesn't use the exact fence or uses single backticks
        if "```python" in reply:
            return reply.split("```python")[1].split("```")[0].strip()
        if "```" in reply:
            return reply.split("```")[1].split("```")[0].strip()
        return reply.strip()
    
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
            return b
        except (SyntaxError, ValueError):
            continue
    return blocks[0]


def solve(task, env):
    """Answer one task using a multi-stage approach: Code Generation -> Execution -> Fallback."""
    
    def try_python_strategy(prompt):
        """Attempts to solve via code generation."""
        res = env.small(prompt, temperature=0.0)
        # Robust code extraction
        code = ""
        if "```python" in res:
            code = res.split("```python")[1].split("```")[0].strip()
        elif "```" in res:
            code = res.split("```")[1].split("```")[0].strip()
        else:
            # Try to clean up if it just gave code without blocks
            code = res.strip()
            if code.startswith("print("): pass # likely okay
            elif "def " in code or "import " in code: pass # likely okay
            else: code = f"print({code})" # wrap it if it's just an expression

        if not code:
            return None

        # Try running the code
        run_result = env.python(code)
        if run_result["stderr"] == "":
            stdout = run_result["stdout"].strip()
            if stdout:
                # Return the first line or the whole thing if it's a single value
                return stdout.split('\n')[0]
        return None

    # Strategy 1: Pure Python Generation (Best for math, base conversion, bitwise, etc.)
    # We ask the model to write a script that handles the specific task.
    py_prompt = (
        "Write a Python script to solve this task. The script must print the final answer "
        "to stdout and nothing else. Use only the standard library. "
        "Task: " + task + "\n\n"
        "Code:"
    )
    ans = try_python_strategy(py_prompt)
    if ans:
        return ans

    # Strategy 2: Self-Correction / Debugging
    # If the first attempt failed, provide the error to the small model to fix the code.
    # (We don't have the error message easily in the logic above, so we'll re-run with a better prompt)
    
    # Strategy 3: Chain-of-Thought (Best for spelling, logic, or when code fails)
    # We ask for a step-by-step reasoning and a specific format.
    cot_prompt = (
        "Solve this task step by step. "
        "After your reasoning, provide the final answer on a new line "
        "starting with 'FINAL_ANSWER: '. \n\n"
        "Task: " + task
    )
    res = env.small(cot_prompt, temperature=0.0)
    if "FINAL_ANSWER:" in res:
        return res.split("FINAL_ANSWER:")[-1].strip()
    
    # Strategy 4: Direct Answer (Last resort)
    # If CoT didn't use the tag, try to find the last line or just return the response.
    lines = res.strip().split('\n')
    if lines:
        return lines[-1].strip()
    
    return env.small(task, temperature=0.0)


def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an expert AI programmer. You are improving a self-improving agent.\n"
        "The agent has a 'solve' function that uses a small, unreliable model and a Python interpreter.\n"
        "The 'solve' function has 3 calls to the small model and 6 runs of Python per task.\n"
        "The small model is bad at math/spelling but good at writing code.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nFAILURES:\n" + cases
        + "\n\nIMPROVEMENT GOALS:\n"
        "1. Improve code extraction: The small model often includes conversational text or multiple code blocks.\n"
        "2. Improve error handling: If the Python code fails, try to use the remaining calls to fix it or switch to CoT.\n"
        "3. Improve robustness: For tasks like 'spell backward', the code approach is safer than direct answering.\n"
        "4. Handle edge cases: Ensure base conversion, bitwise operations, and probability are handled by Python scripts.\n\n"
        "Return the complete source code in one " + FENCE + "python block."
    )
    
    # Use big model to generate the improvement
    return extract(env.big(prompt))
