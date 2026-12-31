
"""Version 2. Improved solve() with multi-stage reasoning, robust code extraction, and error correction."""

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts: 
        # Fallback: try to find any code block
        import re
        blocks = re.findall(r"```(?:python)?\s*(.*?)\s*```", reply, re.DOTALL)
        if not blocks: return reply
        parts = blocks
    else:
        parts = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    
    for b in parts:
        try: 
            compile(b, "agent.py", "exec")
            if "def solve" in b and "def improve" in b: return b
            return b
        except: continue
    return parts[0]

def solve(task, env):
    """
    Improved solve() using a multi-step approach:
    1. Generate a Python script to solve the task.
    2. If it fails, analyze the error and retry.
    3. If it still fails, use a 'Chain of Thought' prompt for the small model.
    4. Final attempt: Direct answer.
    """
    
    def run_code(code):
        # Clean code from markdown fences if present
        if "```" in code:
            code = code.split("```")[1]
            if code.startswith("python"):
                code = code[6:]
            code = code.strip("` \n")
        
        try:
            res = env.python(code)
            if res["stderr"] == "":
                return res["stdout"].strip(), True
            return res["stderr"], False
        except Exception as e:
            return str(e), False

    # Strategy 1: Pythonic Reasoning
    # We instruct the model to be extremely careful with logic and math.
    prompt = (
        "Task: " + task + "\n\n"
        "Write a Python script to solve this. The script must:\n"
        "1. Calculate the answer precisely.\n"
        "2. Print ONLY the final answer as its only output.\n"
        "3. Use logic or math to handle the task requirements.\n"
        "Example: If the task is about probability, use the 'fractions' or 'decimal' module.\n"
        "If the task is about base conversion, use int(s, base) and custom logic.\n"
        "Python script:"
    )
    
    code = env.small(prompt, temperature=0.0)
    output, success = run_code(code)
    
    if success and output:
        return output

    # Strategy 2: Debugging/Refinement
    # If the first attempt failed, we feed the error back.
    if not success:
        retry_prompt = (
            "The previous Python script failed.\n"
            "TASK: " + task + "\n"
            "ERROR: " + output + "\n"
            "PREVIOUS CODE:\n" + code + "\n\n"
            "Please provide a corrected Python script that prints ONLY the final answer."
        )
        code = env.small(retry_prompt, temperature=0.0)
        output, success = run_code(code)
        if success and output:
            return output

    # Strategy 3: Chain of Thought (No Code)
    # If Python fails, the task might be linguistic or logic-heavy in a way the small model struggles to code.
    # We ask for a step-by-step thought process and then the answer.
    cot_prompt = (
        "Solve the following task step by step. "
        "After your reasoning, write 'FINAL ANSWER: ' followed by the result.\n\n"
        "TASK: " + task
    )
    cot_response = env.small(cot_prompt, temperature=0.0)
    if "FINAL ANSWER:" in cot_response:
        return cot_response.split("FINAL ANSWER:")[-1].strip()

    # Strategy 4: Direct fallback
    return env.small(task + "\n\nReply with only the final answer.", temperature=0.0).strip()


def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nIMPROVEMENT STRATEGIES:\n"
        "1. Robustness: The current 'run_code' is simple. Improve extraction and error handling.\n"
        "2. Math/Logic: The small model fails at probability and base conversion. Encourage it to use 'fractions', 'decimal', or 'math' modules.\n"
        "3. Linguistic/Logic: For tasks like 'how many sisters does Barbara's brother have', the model needs to simulate the family tree or reason more deeply.\n"
        "4. Multi-pass: If the Python script fails, try to reason via text (Chain of Thought) or try a different coding approach.\n"
        "5. Formatting: Ensure the small model understands it must print ONLY the final answer.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
