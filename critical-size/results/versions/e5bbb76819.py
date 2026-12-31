
"""Version 2. Improved solve() with specialized reasoning paths and strict output control."""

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
    Improved solve() using a prioritized strategy:
    1. Code-first for math/logic/sequence/counting.
    2. Direct reasoning with strict formatting for text/logic.
    3. Iterative error correction if the first attempt fails.
    """
    
    # Helper to clean model output
    def clean(text):
        return text.strip().strip('`').strip()

    # STRATEGY 1: Python Code Execution (Best for Math, Dice, Logic, Counting, String manipulation)
    # We use a very specific prompt to ensure the model writes a script that prints ONLY the answer.
    code_prompt = (
        f"Write a Python script to solve this task. "
        f"The script must print ONLY the final answer and nothing else. "
        f"No explanations, no preamble. Just the result.\n"
        f"TASK: {task}\n\n"
        f"Example: If the task is 'What is 2+2?', the script should be 'print(4)'.\n"
        f"Reply with the code in a {FENCE}python block."
    )
    
    try:
        code_reply = env.small(code_prompt)
        code = extract(code_reply)
        result = env.python(code)
        if result["stderr"] == "" and result["stdout"].strip():
            ans = result["stdout"].strip()
            # Check if the answer is likely valid (not a long explanation)
            if len(ans) < 50:
                return ans
    except Exception:
        pass

    # STRATEGY 2: Direct Answer with strict constraints (Best for relationships, short text)
    # If the task is likely a text relationship or simple logic, we ask for a single word/phrase.
    text_prompt = (
        f"Solve this task. Provide the answer as concisely as possible. "
        f"If it's a relationship, provide one word. If it's a list, follow the format. "
        f"Do not include any conversational filler or explanation.\n"
        f"TASK: {task}\n\n"
        f"Final Answer:"
    )
    
    try:
        # We try the small model directly
        ans = clean(env.small(text_prompt))
        # If the answer is too long, it's likely an explanation, not the answer.
        if len(ans) < 100:
            return ans
    except Exception:
        pass

    # STRATEGY 3: Fallback / Refinement
    # If we have calls left, try to force the model to be extremely brief.
    fallback_prompt = (
        f"Task: {task}\n"
        f"Provide only the exact answer requested. No sentences. No explanations.\n"
        f"Answer:"
    )
    return clean(env.small(fallback_prompt))


def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    
    error_analysis = ""
    if wrong:
        error_analysis = "\nDetailed Error Analysis:\n"
        for r in wrong:
            error_analysis += f"- TASK: {r['task']}\n  EXPECTED: {r['expected']}\n  GOT: {r['got']}\n"

    prompt = (
        "You are an expert AI engineer. You are improving a self-improving agent.\n"
        "The `solve` function is failing on specific patterns:\n"
        "1. Verbosity: The model gives explanations instead of the exact answer (e.g., 'Robert is related to...' instead of 'father').\n"
        "2. Math/Probability: The model fails to use Python for complex math (e.g., dice probabilities).\n"
        "3. Formatting: The model fails to follow specific output formats (e.g., comma-separated lists).\n\n"
        "GOAL: Improve the `solve` function to be more robust.\n"
        "- Use Python more aggressively for anything involving numbers, dice, or complex lists.\n"
        "- Use much stricter prompting to prevent the small model from being 'chatty'.\n"
        "- Implement a way to detect if the small model's answer is a long explanation and try to extract the answer or retry.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n" + error_analysis
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    
    return extract(env.big(prompt))
