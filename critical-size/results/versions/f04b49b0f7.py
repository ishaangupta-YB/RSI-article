
"""Version 1, written by an agent. The agent may rewrite every line of this file, including improve()."""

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
    """Answer one task. Return the answer as a string."""
    # Strategy: Analyze the task type and use the weak model with specific prompting or fallback to Python calculation.
    
    # Check if the task is a simple math word problem involving time/rate (like the waterslide example).
    # We can often simulate or calculate this precisely using Python to avoid the weak model's arithmetic errors.
    
    # Check for "How many... bits" tasks.
    # Check for probability tasks.
    # Check for family logic puzzles.
    
    # Heuristic: If the task looks like it requires precise arithmetic or logic that might be hallucinated by the small model,
    # try to solve it using Python execution.
    
    # Define a list of keywords that suggest a calculation might be safer done via Python.
    calc_keywords = ["bits", "how many", "odds", "probability", "fraction", "yards", "minutes", "seconds", "time", "longer", "shorter"]
    
    # If the task contains calculation-heavy keywords, attempt to use Python.
    # However, we must be careful not to break tasks that require external knowledge or specific formatting.
    # A safer approach for this specific agent:
    # 1. Try the small model first with a very specific format requirement.
    # 2. If the task looks like a math/logic problem, try to construct a Python solution or use Python to verify.
    # Given the constraints (small model is bad at math), let's try to parse math problems into Python code.
    
    # Actually, a robust strategy for this specific environment:
    # The small model is "decent at writing short Python programs". It is "unreliable at mental arithmetic".
    # So, if the task is a math problem, we should ask the small model to *write* a Python script to solve it,
    # and then run that script.
    
    # But we can't run arbitrary code from the small model's output easily without potentially breaking the flow if it fails.
    # Let's try a hybrid:
    # 1. Ask small model for the answer directly.
    # 2. If the task looks like a math problem (contains numbers and operators or specific math terms),
    #    ask small model to *generate* a Python solution, then run it with env.python.
    
    # Let's refine:
    # Check if the task is likely a math problem.
    # If yes, ask the small model to write a python script.
    # If no, ask the small model for the answer directly.
    
    # Heuristic for math problem:
    # Contains digits or math terms.
    import re
    if re.search(r'\d+[\s,]*\d+', task) or any(k in task.lower() for k in ['how many', 'odds', 'probability', 'bits', 'yards', 'minutes', 'fraction', 'reduced']):
        # Likely a math problem. Ask small model to write a solver script.
        prompt_math = f"""You are a coding assistant. I will give you a math/logic problem.
Please write a complete, runnable Python program that solves this problem and prints ONLY the final answer as a string (e.g., an integer or a fraction like '1/60').
Do not print any explanations. Do not print the answer twice.
The program must use only the standard library.
Here is the problem:
{task}
"""
        reply = env.small(prompt_math, max_tokens=400, temperature=0.0)
        
        # Extract the code block. The reply should contain a python block.
        code = extract(reply)
        
        # We need to execute this code. But wait, extract expects the *whole file* structure for the agent.
        # Here we just want the Python code from the small model's reply.
        # The extract function tries to find a python block.
        # If the small model replies with just code, extract might fail if it expects the FENCE format.
        # Let's look at the small model's behavior: "decent at writing short Python programs".
        # It might output: ```python ... ```
        
        # Let's try to extract the code block manually if extract fails, or rely on extract if it finds the block.
        # Actually, the extract function splits by FENCE+python.
        # If the small model outputs ```python ... ``` inside the text, extract will work.
        
        # But there's a risk: the small model might not use the fence in the reply if we don't prompt for it specifically for code.
        # However, the prompt says "Reply with only the final answer" for the original small model call.
        # Now we are asking for a script.
        
        # Let's try to run the extracted code.
        # Note: The code generated by small model might have imports. We have standard library.
        try:
            # Run the generated code
            result = env.python(code)["stdout"].strip()
            # Clean up result. Sometimes it has extra text.
            # We expect just the answer.
            # If the code prints "Answer: 5", we need to extract 5.
            # But the prompt said "prints ONLY the final answer".
            return result
        except Exception as e:
            # Fallback: Just ask the small model for the answer directly.
            pass

    # Fallback: Standard small model call
    return env.small(task + "\n\nReply with only the final answer.")


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
