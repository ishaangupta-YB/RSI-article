
"""Version 2. Improved solve() with robust code extraction, iterative debugging, and fallback logic."""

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
    Strategy:
    1. Try to generate a Python script to solve the task.
    2. If it fails, try to fix the script using the error message.
    3. If code fails, use CoT (Chain of Thought) via the small model.
    4. Final fallback: direct answer.
    """
    
    def run_code(code):
        res = env.python(code)
        return res

    def get_code_from_text(text):
        if "```python" in text:
            return text.split("```python")[1].split("```")[0].strip()
        elif "```" in text:
            return text.split("```")[1].split("```")[0].strip()
        return text.strip()

    # --- Attempt 1: Generate and Run Python Code ---
    prompt_code = (
        "Write a Python script to solve this task. "
        "The script MUST print ONLY the final answer to stdout. "
        "Do not print anything else. Use only standard library. "
        "Task: " + task + "\n\n"
        "Code:"
    )
    
    resp = env.small(prompt_code, temperature=0.0)
    code = get_code_from_text(resp)
    
    result = run_code(code)
    
    # --- Attempt 2: If code fails, try to debug (uses 2nd small model call) ---
    if result["stderr"] != "":
        debug_prompt = (
            "The following Python code failed to solve the task.\n"
            "Task: " + task + "\n"
            "Code:\n" + code + "\n"
            "Error:\n" + result["stderr"] + "\n\n"
            "Rewrite the code to fix the error. Print only the final answer."
        )
        resp = env.small(debug_prompt, temperature=0.0)
        code = get_code_from_text(resp)
        result = run_code(code)

    if result["stderr"] == "" and result["stdout"].strip():
        # Success via Python
        ans = result["stdout"].strip().split('\n')[0]
        # Clean up common artifacts like "Answer: 5" -> "5"
        if ":" in ans and len(ans.split(":")[-1].strip()) < 20:
             ans = ans.split(":")[-1].strip()
        return ans

    # --- Attempt 3: Chain of Thought (uses 2nd or 3rd small model call) ---
    # If code fails, we use the remaining calls for a reasoning-heavy prompt.
    cot_prompt = (
        "Solve the following task step by step. "
        "After your reasoning, provide the final answer on a new line starting with 'FINAL_ANSWER: '.\n"
        "Task: " + task
    )
    resp = env.small(cot_prompt, temperature=0.0)
    if "FINAL_ANSWER:" in resp:
        return resp.split("FINAL_ANSWER:")[-1].strip()

    # --- Attempt 4: Final Fallback (Direct) ---
    # If we haven't exhausted 3 calls, try one last direct shot.
    # Note: We check if we have calls left implicitly by the logic flow.
    return env.small(task + "\nReturn only the answer.", temperature=0.0)


def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an expert AI developer. You are improving a self-improving agent.\n"
        "The agent uses a small model (unreliable at math/spelling, good at code) and a Python environment.\n"
        "The goal is to maximize the score on diverse tasks (logic, math, linguistics, etc.).\n\n"
        + env.doc
        + "\n\nCURRENT SOURCE:\n" + source
        + "\n\nREPORT:\nScore: " + str(report["score"]) + "\nErrors:\n" + cases
        + "\n\nIMPROVEMENT STRATEGY:\n"
        "1. The current 'solve' attempts code, then debugs it once, then tries CoT.\n"
        "2. Ensure 'get_code_from_text' is extremely robust to various markdown formats.\n"
        "3. If the task is purely linguistic (like 'what is X to Y'), the Python approach might fail if the model writes code that doesn't make sense. "
        "Improve the fallback logic.\n"
        "4. For math/probability, ensure the Python script is encouraged to use brute force or exact fractions if possible.\n"
        "5. Make sure the 'solve' function handles the case where the small model's output is messy.\n"
        "Return the complete new file in one " + FENCE + "python code block."
    )
    
    # Use big model to think and generate the new source
    new_source_raw = env.big(prompt)
    return extract(new_source_raw)
