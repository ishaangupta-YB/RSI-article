"""Version 3. Improved solve() using a systematic "Think-Code-Verify" loop and robust parsing."""

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts: 
        if "```" in reply:
            parts = [reply.split("```")[1].split("```")[0]]
        else:
            raise ValueError("no file in the reply")
            
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        b = b.strip()
        try: 
            compile(b, "agent.py", "exec")
            if "def solve" in b: return b
        except (SyntaxError, ValueError): 
            continue
    return blocks[0]

def solve(task, env):
    """
    Improved solve() strategy:
    1. Attempt to solve via a Python script that includes internal verification/reasoning.
    2. If the script fails, use the error to iterate once.
    3. If code fails, use a "Reasoning-then-Answer" prompt to force the small model to think step-by-step.
    4. Final fallback is a direct answer request.
    """

    def run_code(code_str):
        # Robust code cleaning
        if "```python" in code_str:
            code_str = code_str.split("```python")[1].split("```")[0].strip()
        elif "```" in code_str:
            code_str = code_str.split("```")[1].split("```")[0].strip()
        
        # Remove potential leading/trailing text before the code block
        if "import" not in code_str and "def" not in code_str:
             # If it's just a snippet, try to wrap it or find the start
             pass

        try:
            res = env.python(code_str)
            if res["stderr"] and len(res["stderr"].strip()) > 0:
                # Some stderr is fine (warnings), but usually it's an error
                if "Error" in res["stderr"] or "Exception" in res["stderr"]:
                    return None, res["stderr"]
            return res["stdout"].strip(), None
        except Exception as e:
            return None, str(e)

    # Stage 1: Code Generation with explicit instructions for precision
    # We ask the model to perform calculations using high precision or specific logic.
    code_prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task. "
        "Rules:\n"
        "1. Use the 'fractions' module for probability to get exact results.\n"
        "2. Use 'math' or 'decimal' for high-precision math.\n"
        "3. For base conversions, use int(val, base) and custom logic if needed.\n"
        "4. The script MUST print ONLY the final answer as its final line of output.\n"
        "5. If the answer is a string, print it exactly.\n"
        "6. If the answer is a hex value, ensure it includes the '0x' prefix if requested.\n"
        "Provide ONLY the Python code."
    )
    
    code_resp = env.small(code_prompt, temperature=0.0)
    output, error = run_code(code_resp)
    
    if output:
        return output

    # Stage 2: Self-Correction
    if error:
        retry_prompt = (
            f"The previous Python code failed.\n"
            f"Task: {task}\n"
            f"Code:\n{code_resp}\n"
            f"Error: {error}\n\n"
            "Fix the code. Ensure it handles edge cases and prints only the final answer. "
            "Provide ONLY the Python code."
        )
        code_resp = env.small(retry_prompt, temperature=0.0)
        output, error = run_code(code_resp)
        if output:
            return output

    # Stage 3: Chain-of-Thought / Reasoning Prompt
    # If code fails, the problem might be better suited for linguistic/logical reasoning.
    # We ask the model to "Think step by step" then provide the answer.
    reasoning_prompt = (
        f"Task: {task}\n\n"
        "Solve this task step-by-step. First, show your reasoning clearly. "
        "Then, conclude with the final answer on a new line starting with 'ANSWER: '."
    )
    reasoning_resp = env.small(reasoning_prompt, temperature=0.0)
    
    if "ANSWER:" in reasoning_resp:
        # Extract the part after 'ANSWER:'
        final_ans = reasoning_resp.split("ANSWER:")[-1].strip()
        # Clean up common trailing punctuation from the model
        if final_ans.endswith('.') and not task.endswith('.'):
            # Only strip if the task doesn't end in a period, 
            # but be careful with hex/math.
            if not final_ans.endswith('0x') and not final_ans[-1].isdigit():
                final_ans = final_ans[:-1].strip()
        return final_ans

    # Stage 4: Final Fallback
    return env.small(f"Task: {task}\nAnswer with only the result:", temperature=0.0).strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nAnalyze why the previous version failed. Common reasons: \n"
        "- Small model failed to write correct code for math/logic.\n"
        "- Small model's output format was wrong (extra text).\n"
        "- Small model couldn't handle complex logic like probability or base conversion.\n"
        "- Code execution returned errors.\n\n"
        "Improve the prompting, the error handling, or the strategy. "
        "Specifically, look at how you extract the answer and how you prompt for reasoning. "
        "The 'ANSWER: ' delimiter is a good way to separate reasoning from the final result. "
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))