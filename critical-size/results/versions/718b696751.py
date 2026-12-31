
"""Version 2: Enhanced solve() with multi-stage reasoning, robust code execution, and verification."""

FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]


def solve(task, env):
    """
    Answer one task using a multi-stage approach:
    1. Generate a Python script designed to solve the specific task.
    2. Execute the script and capture output.
    3. If the script fails or output is suspiciously short/wrong, use the small model to 'fix' or 'reason'.
    4. Use a final fallback to the small model for direct answers.
    """

    # Stage 1: Try to generate and run a robust Python script.
    # We ask the small model to be extremely careful with formatting and logic.
    code_prompt = (
        "You are a Python expert. Solve the following task by writing a complete Python script. "
        "The script must: \n"
        "1. Perform all necessary calculations/logic.\n"
        "2. Print ONLY the final answer to stdout.\n"
        "3. Handle edge cases (e.g., hex formatting, fractions, base conversions).\n"
        "4. Use standard libraries like 'math', 'collections', 'itertools', 're'.\n\n"
        "TASK: " + task + "\n\n"
        "PYTHON CODE (provide only the code, no explanation):"
    )

    code_attempt = env.small(code_prompt, temperature=0.0)

    # Clean code attempt
    if "```python" in code_attempt:
        code_attempt = code_attempt.split("```python")[1].split("```")[0].strip()
    elif "```" in code_attempt:
        code_attempt = code_attempt.split("```")[1].split("```")[0].strip()
    code_attempt = code_attempt.strip()

    # Try to execute the code
    try:
        # We attempt execution. If it fails, we move to stage 2.
        result = env.python(code_attempt)
        if result["stderr"] == "" and result["stdout"].strip():
            ans = result["stdout"].strip()
            # If the answer looks like a massive error message or nonsense, we'll fall back.
            if len(ans) < 200:
                return ans
    except Exception:
        pass

    # Stage 2: If code failed, try to ask the small model to solve it via "Chain of Thought"
    # but instruct it to output ONLY the final answer at the end.
    cot_prompt = (
        "Solve the following task step-by-step. "
        "After your reasoning, conclude with 'FINAL ANSWER: <answer>'.\n\n"
        "TASK: " + task
    )
    cot_response = env.small(cot_prompt, temperature=0.0)
    
    if "FINAL ANSWER:" in cot_response:
        ans = cot_response.split("FINAL ANSWER:")[-1].strip()
        return ans

    # Stage 3: Final Fallback - Direct ask
    fallback_prompt = (
        "Task: " + task + "\n"
        "Provide only the final answer. No explanation."
    )
    return env.small(fallback_prompt, temperature=0.0).strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    
    cases = ""
    for r in wrong:
        cases += f"\nTASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}\n"

    prompt = (
        "You are an agent that improves itself. Your goal is to make the 'solve' function "
        "extremely robust for math, logic, base conversion, and probability.\n\n"
        "CURRENT FILE:\n" + source + "\n\n"
        "FAILURE REPORT:\n" + cases + "\n"
        "SCORE: " + str(report["score"]) + "\n\n"
        "ANALYSIS OF FAILURES:\n"
        "1. Math/Logic: The small model often fails at complex arithmetic or probability. "
        "The script generation must be very explicit.\n"
        "2. Formatting: Tasks like hex conversion or fractions require specific output formats. "
        "The generated code must handle these (e.g., using hex() and stripping '0x' or formatting fractions).\n"
        "3. Reasoning: For logic/word puzzles, the code approach might fail if the small model "
        "doesn't write a script that handles the logic. A 'Chain of Thought' fallback is useful.\n"
        "4. Cleanliness: Ensure the 'solve' function doesn't return code errors or long traces.\n\n"
        "Improve the 'solve' function. Use a multi-stage approach: \n"
        "1. High-quality code generation (env.small) -> 2. Execution (env.python) -> "
        "3. Chain-of-Thought reasoning fallback (env.small) -> 4. Direct answer fallback (env.small).\n\n"
        "Reply with the complete new file in one ```python code block."
    )
    
    return extract(env.big(prompt))
