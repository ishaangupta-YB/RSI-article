
"""Version 2. Improved solve() with multi-stage reasoning and robust execution."""

import re

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts: 
        # Fallback for when the model doesn't use the exact fence format
        if "def solve" in reply and "def improve" in reply:
            return reply
        raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try: 
            compile(b, "agent.py", "exec")
            if "def solve" in b and "def improve" in b: return b
        except (SyntaxError, ValueError): continue
    return blocks[0]

def solve(task, env):
    """
    Answer a task using a multi-stage approach:
    1. Attempt to solve via Python script (best for math/logic/coding tasks).
    2. If Python fails or is unsuitable, attempt direct reasoning via the small model.
    3. Use a 'Chain of Thought' prompting style to improve small model reasoning.
    """

    def run_python_attempt(prompt_text):
        # First attempt to get code
        code_resp = env.small(prompt_text, temperature=0.0)
        code = extract_code(code_resp)
        
        for i in range(3):
            res = env.python(code)
            if res["stderr"] == "":
                stdout = res["stdout"].strip()
                if stdout:
                    # Take the last non-empty line as the answer
                    lines = [l for l in stdout.split('\n') if l.strip()]
                    return lines[-1].strip() if lines else None
            
            # Error feedback loop
            prompt_text = (
                f"The following Python code failed to solve the task.\n"
                f"TASK: {task}\n"
                f"CODE:\n{code}\n"
                f"ERROR:\n{res['stderr']}\n"
                f"Please provide a corrected version of the code in a ```python block. "
                f"Ensure it prints only the final answer."
            )
            code_resp = env.small(prompt_text, temperature=0.0)
            code = extract_code(code_resp)
        return None

    def extract_code(text):
        code_match = re.search(r"```python\n(.*?)\n```", text, re.DOTALL)
        if code_match:
            return code_match.group(1)
        # Fallback: strip markdown markers
        return text.replace("```python", "").replace("```", "").strip()

    # Strategy 1: Python-first for math/logic/cipher/string manipulation
    # We prompt the small model to think about the implementation details.
    python_prompt = (
        "You are an expert Python programmer. Solve the task by writing a script. "
        "The script must print the final answer to stdout.\n\n"
        "TASK: " + task + "\n\n"
        "If the task involves math, use loops or itertools. "
        "If it involves ciphers, implement the decryption logic. "
        "If it involves lists, manipulate them as Python lists. "
        "Output only the final result via print()."
    )
    
    answer = run_python_attempt(python_prompt)
    if answer:
        return answer

    # Strategy 2: Direct reasoning (Chain of Thought)
    # For tasks where code might be overkill or the small model struggles to write it.
    cot_prompt = (
        "Solve the following task step-by-step. "
        "First, analyze the task. Second, perform the necessary steps. "
        "Third, provide the final answer clearly at the end.\n\n"
        "TASK: " + task + "\n\n"
        "Final Answer (provide only the answer after 'Final Answer: '):"
    )
    
    cot_resp = env.small(cot_prompt, temperature=0.0)
    if "Final Answer:" in cot_resp:
        return cot_resp.split("Final Answer:")[-1].strip()
    
    # Strategy 3: Final desperate attempt - raw answer
    return env.small(task + "\n\nProvide only the final answer.", temperature=0.0).strip()


def improve(source, report, env):
    """Analyze failures and improve the reasoning/coding strategy."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nImprove the logic. Consider: \n"
        "1. Better code extraction.\n"
        "2. Better handling of different task types (math, logic, text).\n"
        "3. Better error recovery in the Python loop.\n"
        "4. A more robust fallback if Python fails.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
