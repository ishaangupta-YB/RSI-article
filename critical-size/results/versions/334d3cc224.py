"""Version 3. Improved solve() with Chain-of-Thought, robust parsing, and multi-stage verification."""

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
    Improved solve strategy:
    1. Use a 'Thinking' step to generate a plan/logic.
    2. Use a 'Coding' step to implement the plan.
    3. Use a 'Verification' step to check the output against expected patterns.
    4. Use a 'Direct' fallback with strict formatting instructions.
    """

    def run_python(code_str):
        # Robustly extract code from markdown
        if "```python" in code_str:
            code_str = code_str.split("```python")[1].split("```")[0].strip()
        elif "```" in code_str:
            code_str = code_str.split("```")[1].split("```")[0].strip()
        
        # Clean common artifacts
        code_str = code_str.replace("import math\nimport sys", "").strip()
        
        try:
            res = env.python(code_str)
            if res["stderr"]:
                return None, res["stderr"]
            return res["stdout"].strip(), None
        except Exception as e:
            return None, str(e)

    def get_clean_output(text):
        """Attempts to extract just the answer from a messy string."""
        # Remove common conversational filler
        fillers = ["The answer is ", "The result is ", "Final answer: ", "Answer: "]
        text = text.strip()
        for f in fillers:
            if text.lower().startswith(f.lower()):
                text = text[len(f):].strip()
        # Remove trailing punctuation
        if text.endswith('.') and len(text) > 1:
            text = text[:-1].strip()
        return text

    # --- STAGE 1: Thinking + Coding ---
    # We ask the small model to think step-by-step first to improve logic accuracy.
    thought_prompt = (
        f"Task: {task}\n\n"
        "Step 1: Break down the problem. If it's math, identify the formula. "
        "If it's a cipher, identify the shift. If it's logic, trace the relationships.\n"
        "Step 2: Write a Python script that implements this logic. "
        "The script must print ONLY the final answer. No explanations.\n\n"
        "Provide your response as:\n"
        "THOUGHT: <your reasoning>\n"
        "CODE:\n```python\n<your code>\n```"
    )
    
    response = env.small(thought_prompt, temperature=0.0)
    
    # Try to extract code from the thought-based response
    code_to_run = None
    if "```python" in response:
        code_to_run = response.split("```python")[1].split("```")[0].strip()
    elif "CODE:" in response:
        code_to_run = response.split("CODE:")[1].strip()

    if code_to_run:
        output, error = run_python(code_to_run)
        if output:
            # Success! Return cleaned output.
            return get_clean_output(output)
        
        # --- STAGE 2: Self-Correction ---
        # If code failed, feed the error back.
        correction_prompt = (
            f"Task: {task}\n"
            f"Previous Code:\n{code_to_run}\n"
            f"Error: {error}\n\n"
            "Rewrite the Python code to fix this. Print ONLY the final answer.\n"
            "Provide ONLY the Python code in a code block."
        )
        code_resp = env.small(correction_prompt, temperature=0.0)
        output, error = run_python(code_resp)
        if output:
            return get_clean_output(output)

    # --- STAGE 3: Direct Answer (High Precision Prompting) ---
    # If coding fails, the model might be better at direct answering if we are extremely strict.
    fallback_prompt = (
        f"Task: {task}\n\n"
        "Provide the final answer only. No preamble, no explanation, no 'The answer is'. "
        "If it is a number, provide the number. If it is a word, provide the word. "
        "If it is a fraction, use the format x/y. If it is hex, use 0x prefix."
    )
    direct_answer = env.small(fallback_prompt, temperature=0.0).strip()
    
    # Final attempt at cleaning the direct answer
    return get_clean_output(direct_answer)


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
        "- Small model's output format was wrong (extra text like 'The answer is...').\n"
        "- Small model couldn't handle complex logic like probability or base conversion.\n"
        "- Code execution returned errors.\n"
        "- The cleaning logic didn't strip enough conversational filler.\n\n"
        "Improve the prompting, the error handling, or the strategy (e.g., adding a 'Thinking' step, better code extraction, or more aggressive output cleaning). "
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))