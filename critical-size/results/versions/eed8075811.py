
"""Version 2: Improved solve() using an iterative reasoning loop and code interpreter."""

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
    Answer one task using an iterative approach:
    1. Attempt to solve via Python code generation (Code Interpreter pattern).
    2. If the code fails or the answer is obviously wrong (empty/short), try a reasoning-heavy prompt.
    3. Use a multi-step 'Chain of Thought' approach for the small model to improve its logic.
    """

    # Step 1: Attempt Code Interpreter approach
    # We ask the model to write a script that is robust and handles math/logic.
    code_prompt = (
        "You are a Python expert. Solve the following task by writing a complete Python script. "
        "The script should perform all necessary calculations or logic and print ONLY the final answer to stdout. "
        "For math, use precise calculations. For probability, use fractions or decimals as requested. "
        "For base conversions, use int(x, base) and custom logic if needed. "
        "Do not include explanations, only the code.\n\n"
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
                # If it looks like a valid answer (not a massive block of text)
                if len(ans) < 200:
                    return ans
        except Exception:
            pass

    # Step 2: Fallback to Chain of Thought prompting
    # If code fails, we ask the small model to think step-by-step.
    # This is better for logic/relationship/language tasks.
    cot_prompt = (
        "Solve the following task step-by-step. "
        "First, analyze the problem. Second, perform the necessary reasoning or calculations. "
        "Finally, provide the final answer clearly. "
        "At the very end, provide the final answer on a new line starting with 'ANSWER: '.\n\n"
        "TASK: " + task + "\n\n"
        "THOUGHT PROCESS:"
    )
    
    cot_reply = env.small(cot_prompt, temperature=0.0)
    
    if "ANSWER:" in cot_reply:
        ans = cot_reply.split("ANSWER:")[-1].strip()
        # Clean up potential trailing punctuation or quotes
        if ans.endswith('.'): ans = ans[:-1]
        if ans.startswith('"') and ans.endswith('"'): ans = ans[1:-1]
        return ans

    # Step 3: Final desperate fallback - direct answer
    return env.small(task + "\n\nReply with only the final answer.", temperature=0.0).strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    
    cases = ""
    for r in wrong:
        cases += f"\nTASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}\n"

    prompt = (
        "You are an agent that improves itself. Your goal is to improve the 'solve' function. "
        "Current failures show issues with: "
        "1. Math accuracy (base conversion, probability, arithmetic). "
        "2. Logic/Reasoning (relationships, counting legs, Caesar cipher). "
        "3. Formatting (hexadecimal signs, comma-separated lists). "
        "4. Following constraints (outputting only the answer).\n\n"
        "CURRENT FILE:\n" + source + "\n\n"
        "FAILURE REPORT:\n" + cases + "\n"
        "SCORE: " + str(report["score"]) + "\n\n"
        "IMPROVEMENT STRATEGY:\n"
        "- The Code Interpreter approach is good but the small model's code might be buggy.\n"
        "- Add a 'Chain of Thought' fallback that forces the model to reason before answering.\n"
        "- Improve the parsing of the final answer (e.g., handling 'ANSWER: ' prefix).\n"
        "- Ensure the 'solve' function is resilient to code that produces extra text.\n"
        "- For math/logic tasks, the Python script should be the priority. For language/logic tasks, CoT is better.\n\n"
        "Reply with the complete new file in one ```python code block."
    )
    
    return extract(env.big(prompt))
