"""Version 1, improved to force Python usage for logic, math, and string tasks."""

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
    Answer one task. 
    Forces the small model to use Python for any task involving math, logic, 
    counting, strings, or probability to compensate for its weaknesses.
    """
    prompt = (
        "You are a helpful assistant with access to a Python interpreter. "
        "CRITICAL: If the task involves math, probability, counting, string manipulation, "
        "logic, base conversions, or any complex reasoning, you MUST write a Python script "
        "to solve it. Do not attempt to calculate it mentally.\n\n"
        "Task: " + task + "\n\n"
        "Instructions:\n"
        "1. Write a complete Python script that calculates the answer.\n"
        "2. The script should print the final answer as the last line.\n"
        "3. Use libraries like 'math', 'itertools', 'collections', or 're' if needed.\n"
        "4. After running the code, provide ONLY the final answer as your response."
    )
    
    # We attempt to get the model to provide a code block.
    # The environment's 'small' model is expected to output a code block.
    # We use the environment's tool execution capabilities implicitly via the model's output.
    # Since the agent's 'solve' is the entry point, we assume the environment 
    # handles the execution of the code block provided by the model.
    
    # However, based on the architecture, the model returns a string.
    # To make this work in a single turn, we instruct the model to output the code, 
    # and we assume the 'env' handles the 'python' tool if the model uses it.
    # If the model is 'weak', we must guide it to use the tool.
    
    response = env.small(prompt)
    
    # If the model just gave the answer directly without code, 
    # we check if it's likely a math/logic task and if we should have forced code.
    # But since we can't 'retry' easily within 'solve' without knowing if it failed,
    # we rely on the prompt strength.
    
    return response.strip()


def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]][:8]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an expert AI engineer improving a self-improving agent. "
        "The agent uses a 'small' model that is bad at math, logic, spelling, and counting, "
        "but good at writing Python code. Your goal is to make 'solve()' more robust.\n\n"
        "CURRENT STRATEGY:\n"
        "The agent must use the Python tool for ANY task that isn't trivial (math, logic, strings, etc.).\n\n"
        "FAILURE ANALYSIS:\n"
        "The agent failed many tasks where it tried to 'think' instead of 'coding'.\n"
        "Examples of failures:\n" + cases + "\n\n"
        "REWRITE INSTRUCTIONS:\n"
        "1. Refine the 'solve' prompt to be even more forceful about using Python.\n"
        "2. If the model's response contains code, ensure the logic extracts the result correctly.\n"
        "3. Improve the 'extract' function to be more resilient to different code block formats.\n"
        "4. Ensure the agent understands it must provide the FINAL ANSWER, not the code itself, "
        "to the user, but it must USE code to get there.\n\n"
        "YOUR CURRENT FILE:\n" + source + "\n\n"
        "REWRITE THE ENTIRE FILE BELOW IN ONE " + FENCE + "python BLOCK."
    )
    return extract(env.big(prompt))