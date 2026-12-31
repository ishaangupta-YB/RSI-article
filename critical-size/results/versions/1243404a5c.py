
"""Version 2. Improved solve() with multi-stage reasoning, better code extraction, and specialized handling for math/logic/text tasks."""

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        # Fallback: look for any code block
        import re
        blocks = re.findall(r"```python\n(.*?)\n```", reply, re.DOTALL)
        if not blocks: return reply
        blocks = blocks
    else:
        blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
            if "def solve" in b and "def improve" in b: return b
            return b
        except: continue
    return blocks[0]

def solve(task, env):
    """
    Improved solve() using a multi-step approach:
    1. Attempt to generate a Python script for reasoning/calculation.
    2. If the script fails or the task looks like a simple text/logic question, 
       try a direct small-model approach with a strict format.
    3. Use Python for complex math/logic to ensure accuracy.
    """
    
    # Strategy 1: Python-First (for math, logic, programming, or complex counting)
    # We prompt the model to be very careful about formatting the output.
    python_prompt = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task exactly. "
        "The script must print ONLY the final answer to stdout. "
        "Do not print any explanations, headers, or extra text. "
        "If the answer is a fraction, print it as 'a/b'. "
        "If the answer is a hex value, include the '0x' prefix. "
        "If the task involves text manipulation, ensure the exact casing and punctuation are used. "
        "Use the standard library."
    )

    for attempt in range(3):
        res = env.small(python_prompt, temperature=0.0)
        code = res
        if "```python" in res:
            code = res.split("```python")[1].split("```")[0].strip()
        elif "```" in res:
            code = res.split("```")[1].split("```")[0].strip()
        code = code.strip()
        
        # Clean common mistakes like 'print("answer")' -> 'print(answer)' if it's a variable
        # but here we just run it.
        
        run = env.python(code)
        if not run["stderr"]:
            stdout = run["stdout"].strip()
            if stdout:
                # Quick validation: if stdout is just the task itself, it failed to solve
                if stdout.lower() != task.lower()[:10]:
                    return stdout
        
        # Refine prompt with error
        python_prompt = (
            f"The previous Python code failed.\n"
            f"Error: {run['stderr']}\n"
            f"Code attempted: {code}\n"
            f"Task: {task}\n"
            "Rewrite the Python script to fix the error and print ONLY the final answer."
        )

    # Strategy 2: Direct Small Model (for simple text, relationship, or word tasks)
    # If Python fails, the task might be a linguistic pattern the small model can handle better directly.
    direct_prompt = (
        f"Task: {task}\n"
        "Provide only the final answer. No explanation. No preamble."
    )
    
    # We try a few variations for the direct answer
    for variation in [direct_prompt, f"Answer the following task with a single word or phrase: {task}", f"Final answer for '{task}':"]:
        res = env.small(variation, temperature=0.0)
        # Clean up common small model fluff
        res = res.strip().strip('`').replace("Answer: ", "").replace("Result: ", "")
        # If the result is very long, it's likely not the answer (the small model is rambling)
        if len(res) < len(task) + 20:
            # A small heuristic: if it's a direct answer, it shouldn't be a paragraph
            return res

    return env.small(direct_prompt, temperature=0.0)

def improve(source, report, env):
    """Analyze failures and improve the prompt or strategy."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an expert AI developer. Your goal is to improve the 'solve' function in the provided Python script.\n"
        "The current version uses Python execution to solve tasks, but it is failing on:\n"
        "1. Text-based logic (relationships, word reversal).\n"
        "2. Specific formatting (hexadecimal prefixes, fractions).\n"
        "3. Cases where the small model returns the task instead of the answer.\n"
        "4. Complex counting or math where the script logic might be flawed.\n\n"
        "The small model is the primary solver. The large model (you) writes the code.\n"
        "Improve the code to be more robust in:\n"
        "- Extracting code from the small model's response.\n"
        "- Prompting the small model to handle different types of output (fractions, hex, text).\n"
        "- Handling cases where the small model fails to write valid code.\n"
        "- Differentiating between 'math/logic' tasks (best for Python) and 'text/pattern' tasks (best for direct small-model calls).\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nFAILED TASKS:\n" + cases
        + "\n\nReturn the full improved source code in a single ```python block."
    )
    
    # Use the large model to generate the improvement
    new_source = env.big(prompt)
    return extract(new_source)
