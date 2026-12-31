
"""Version 2: Improved solve() using a multi-stage reasoning and verification loop."""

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
    Answer one task using a robust multi-step process:
    1. Generate a Python script via env.small to solve the problem.
    2. Execute script via env.python.
    3. If execution fails or output is suspicious, use a "Chain of Thought" prompting
       strategy to guide the small model through reasoning before the final answer.
    4. Final attempt: Direct question to small model.
    """

    # Attempt 1: Code Generation
    # We ask the small model to write a script that is self-contained.
    code_prompt = (
        "You are a Python expert. Solve the following task by writing a complete Python script. "
        "The script should perform all necessary calculations, logic, or transformations. "
        "The script MUST print ONLY the final answer to stdout. "
        "Do not include any explanations, markdown, or extra text in the output. "
        "If the answer is a fraction, print it as 'numerator/denominator'. "
        "If the answer is a hex value, include the '0x' prefix if required. "
        "If the answer is a list, follow the formatting requested in the task.\n\n"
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

    # Try to execute the code
    if code_attempt:
        try:
            result = env.python(code_attempt)
            if result["stderr"] == "" and result["stdout"].strip():
                ans = result["stdout"].strip()
                # Heuristic: If the answer is extremely long, it might be the code itself or an error
                if len(ans) < 500:
                    return ans
        except Exception:
            pass

    # Attempt 2: Chain of Thought (CoT) via small model
    # This is better for logic/riddles that are hard to script or where the script failed.
    cot_prompt = (
        "Solve the following task step-by-step. "
        "First, think through the problem carefully. "
        "Then, provide the final answer on a new line starting with 'FINAL ANSWER: '.\n\n"
        "TASK: " + task + "\n\n"
        "STEP-BY-STEP REASONING:"
    )
    
    cot_response = env.small(cot_prompt, temperature=0.0)
    if "FINAL ANSWER:" in cot_response:
        ans = cot_response.split("FINAL ANSWER:")[-1].strip()
        # Remove trailing punctuation if it looks like a sentence ender
        if ans.endswith('.') and len(ans) > 1:
            ans = ans[:-1]
        return ans

    # Attempt 3: Direct fallback
    fallback_prompt = task + "\n\nReply with ONLY the final answer. No explanation."
    return env.small(fallback_prompt, temperature=0.0).strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    
    cases = ""
    for r in wrong:
        cases += f"\nTASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}\n"

    prompt = (
        "You are an agent that improves itself. Your goal is to improve the 'solve' function. "
        "The current version fails on: math (wrong arithmetic), logic (riddles), "
        "base conversions, and complex probability. "
        "The small model is bad at math but can write Python. "
        "The current 'solve' fails because it doesn't handle the 'small' model's output well "
        "or doesn't provide enough guidance for reasoning when code fails.\n\n"
        "CURRENT FILE:\n" + source + "\n\n"
        "FAILURE REPORT:\n" + cases + "\n"
        "SCORE: " + str(report["score"]) + "\n\n"
        "IMPROVEMENT STRATEGY:\n"
        "1. Improve the code generation prompt to be more explicit about formatting (fractions, hex, etc.).\n"
        "2. Implement a 'Chain of Thought' fallback. If the code fails, ask the small model to 'think step by step' "
        "and extract the answer after a specific delimiter like 'FINAL ANSWER:'.\n"
        "3. Ensure the code extraction is robust.\n"
        "4. Add a verification step if possible (though hard in one pass).\n\n"
        "Reply with the complete new file in one ```python code block."
    )
    
    return extract(env.big(prompt))
