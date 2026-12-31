
FENCE = "`" * 3


def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts: 
        # Fallback if no python fence found, try raw text if it looks like code
        if "def solve" in reply:
            return reply
        raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try: compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError): continue
        if "def solve" in b and "def improve" in b: return b
    return blocks[0]


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Strategy:
    # 1. Analyze the task type.
    # 2. If it requires logic, calculation, or specific formatting, use the python tool.
    # 3. If it's a simple fact or text generation, use the small model.
    # 4. Use the python tool to perform the actual computation or reasoning to avoid model hallucination on logic/math.
    
    # Heuristic: If the task asks to "count", "reverse", "calculate", "determine", "solve", or involves lists/numbers, use python.
    # Also, if the expected answer is a specific format (comma separated, single word, number), python is safer.
    
    prompt = task + "\n\nWrite a Python script to solve this problem. Print only the final answer (no extra text). If the answer is a list, print it as a comma-separated string. If the answer is a word, print the word."
    
    # Try to solve using python tool first if it looks computational
    # We'll construct a prompt that asks the small model to generate the code, then run it.
    # But wait, the constraint says solve() must use env.small(). 
    # We can use env.small() to generate code, then env.python() to run it.
    
    code_prompt = (
        "You are a code generator. Read the following problem and write a Python script to solve it.\n"
        "The script should print ONLY the final answer to stdout.\n"
        "Problem:\n" + task + "\n\nCode:"
    )
    
    # Generate code
    raw_code = env.small(code_prompt, temperature=0.0, max_tokens=400)
    
    # Clean up the code if it has markdown
    code = raw_code.strip()
    if code.startswith("```python"):
        code = code[len("```python"):]
    if code.startswith("```\n"):
        code = code[4:]
    elif code.startswith("```\n"):
        code = code[3:]
    if code.endswith("```"):
        code = code[:-3]
    
    # Run the code
    try:
        result = env.python(code)
        if result["stderr"]:
            # If python failed, maybe the model hallucinated syntax or logic
            # Fallback: try to extract the answer from the small model's direct text if it's simple
            # But for now, let's try to fix common issues or just return the error if we can't fix it.
            # Actually, if python fails, we should probably try to reason with the model again or just return a guess.
            # However, for this specific "improve" scenario, we want robust logic.
            # Let's try a simpler direct query if code fails?
            # No, let's try to make the code generation more robust.
            pass
        else:
            return result["stdout"].strip()
    except Exception as e:
        pass
        
    # Fallback to direct small model if code generation fails
    # We need to be careful not to loop too much or exceed limits.
    # Direct answer prompt
    direct_prompt = task + "\n\nProvide the final answer only."
    return env.small(direct_prompt, temperature=0.0, max_tokens=350)


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    # Analyze failures
    wrong = [r for r in report["results"] if not r["correct"]]
    # Group by error type if possible, but for now just show the worst ones
    
    # Construct a prompt that teaches the agent to use Python for logic
    cases = "\n\n---\n".join([
        f"TASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}\nERROR: {r.get('error', 'None')}"
        for r in wrong[:3]
    ])
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nANALYSIS:\n"
        + "You are failing on tasks that require logic, counting, reversing, or string manipulation.\n"
        "The small model is unreliable at mental arithmetic and spelling.\n"
        "IMPROVEMENT STRATEGY:\n"
        "1. In solve(), detect if the task requires computation or logic.\n"
        "2. If so, ask the small model to generate a Python script to solve the problem.\n"
        "3. Run the generated script using env.python() to get the correct answer.\n"
        "4. Only use the small model for direct answers if code generation fails.\n"
        "5. Ensure the code generation prompt is clear about printing ONLY the answer.\n\n"
        "SOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    
    return extract(env.big(prompt))
