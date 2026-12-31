"""Version 3. Improved solve() using a Chain-of-Thought reasoning step and robust verification."""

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
    Answer one task using a multi-stage strategy:
    1. Thought/Reasoning: Use the small model to reason about the task first.
    2. Code Generation: Write Python code based on the reasoning.
    3. Execution & Error Correction: Run code, fix errors if they occur.
    4. Fallback: Direct answer if code fails.
    """
    
    def run_code(code_str):
        # Clean markdown
        if "```python" in code_str:
            code_str = code_str.split("```python")[1].split("```")[0].strip()
        elif "```" in code_str:
            code_str = code_str.split("```")[1].split("```")[0].strip()
        
        # Strip any leading/trailing non-code characters that might exist
        code_str = code_str.strip()
        
        try:
            res = env.python(code_str)
            if res["stderr"] and len(res["stderr"].strip()) > 0:
                # Check if stderr is just a warning or a real error
                if "error" in res["stderr"].lower() or "exception" in res["stderr"].lower():
                    return None, res["stderr"]
            return res["stdout"].strip(), None
        except Exception as e:
            return None, str(e)

    # Stage 1: Chain-of-Thought Reasoning
    # We ask the small model to "think" first. This helps with logic and math.
    cot_prompt = (
        f"Task: {task}\n\n"
        "Break down this problem step-by-step. "
        "Identify the mathematical formulas, logic, or transformations needed. "
        "Be precise."
    )
    reasoning = env.small(cot_prompt, temperature=0.0)

    # Stage 2: Code Generation based on reasoning
    code_prompt = (
        f"Task: {task}\n\n"
        f"Reasoning: {reasoning}\n\n"
        "Based on the reasoning above, write a Python script to solve this task. "
        "The script MUST print the final answer as its ONLY output. "
        "Do not print any explanation, only the result. "
        "For math, use exact arithmetic. For strings, perform the exact transformation. "
        "Provide ONLY the Python code inside a code block."
    )
    
    code_resp = env.small(code_prompt, temperature=0.0)
    output, error = run_code(code_resp)
    
    # Stage 3: Self-Correction Loop (up to 2 attempts)
    if error:
        for _ in range(2):
            retry_prompt = (
                f"Task: {task}\n"
                f"Previous Code:\n{code_resp}\n"
                f"Error encountered: {error}\n\n"
                "Rewrite the Python code to fix this error. "
                "Ensure the final answer is printed as the ONLY output. "
                "Provide ONLY the Python code."
            )
            code_resp = env.small(retry_prompt, temperature=0.0)
            output, error = run_code(code_resp)
            if output:
                break

    if output:
        # Final cleanup of output: sometimes models print "The answer is 42" 
        # instead of just "42". We try to extract the last word/number if it looks like a mess.
        # But first, return it if it's clean.
        return output

    # Stage 4: Final Fallback - Direct Answer
    # If code fails, we use the reasoning to guide a direct answer.
    fallback_prompt = (
        f"Task: {task}\n"
        f"Reasoning: {reasoning}\n\n"
        "Based on the reasoning, provide only the final answer. "
        "No extra text, no explanations."
    )
    return env.small(fallback_prompt, temperature=0.0).strip()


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
        "Improve the prompting, the error handling, or the strategy (e.g., adding more reasoning steps or better code cleaning). "
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))