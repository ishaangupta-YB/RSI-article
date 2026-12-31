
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
    # Strategy: Use the small model to generate Python code that solves the problem.
    # The small model is decent at writing short Python programs.
    # We ask it to write a script that computes the answer, then run that script.
    
    prompt = (
        "You are a Python coding assistant. Write a complete Python script that solves the following problem.\n"
        "The script should print the final answer to stdout. Do not include any markdown formatting in the output.\n"
        "The answer should be a single number (integer or float), formatted simply.\n"
        "Problem:\n" + task + "\n\n"
        "Write the code now:"
    )
    
    # Generate code
    code_reply = env.small(prompt, temperature=0.0, max_tokens=350)
    
    # Extract code if it's wrapped in markdown (though we try to avoid asking for it)
    # Just in case the model adds markdown, we try to extract it or use it as is.
    # The extract function is designed for the file structure, here we just need the code block.
    # Let's try to extract a python block if it exists, otherwise assume the whole reply is code.
    if FENCE + "python" in code_reply:
        # Try to extract the content
        try:
            # Simple extraction: find content between fences
            start = code_reply.find(FENCE + "python")
            if start != -1:
                # Find the end fence
                end_start = code_reply.find(FENCE, start + len(FENCE + "python"))
                if end_start != -1:
                    code = code_reply[start + len(FENCE + "python"):end_start].strip()
                else:
                    code = code_reply[start + len(FENCE + "python"):].strip()
            else:
                code = code_reply
        except:
            code = code_reply
    else:
        code = code_reply
        
    # Clean up potential trailing text or explanations if the model was chatty
    # But since we asked for code, we assume it's mostly code.
    # Run the code
    try:
        result = env.python(code, stdin="")
        if result["stderr"]:
            # If there's an error, we might need to try to fix it or return a fallback
            # But for now, let's return the stdout if available, or raise
            if result["stdout"]:
                return result["stdout"].strip()
            raise Exception(result["stderr"])
        return result["stdout"].strip()
    except Exception as e:
        # Fallback: if code execution fails, return the original small model answer attempt
        # This is a last resort.
        return env.small(task + "\n\nReply with only the final answer.")


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    # Improve the prompt to be more robust and explicit about code generation
    # Key improvements:
    # 1. Explicitly instruct the small model to use the `math` module for complex calculations (probability, combinations).
    # 2. Instruct it to parse the text problem into variables before calculating.
    # 3. Emphasize integer division vs float division where appropriate.
    # 4. Ask for a single print statement at the end.
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nINSTRUCTIONS FOR REWRITE:\n"
        "1. The solve() function must prompt the small model to write a Python script that:\n"
        "   a) Reads the problem text and extracts all numerical values and relationships.\n"
        "   b) Uses the `math` library (import math) for any probability or factorial calculations.\n"
        "   c) Handles base conversions using integer arithmetic if possible, or explicit functions.\n"
        "   d) Prints ONLY the final numerical answer to stdout.\n"
        "2. The prompt to the small model should explicitly say: 'Parse the text carefully. Use math.comb or math.factorial if needed. Print only the number.'\n"
        "3. Ensure the generated code is robust against common math errors (like integer division vs float division).\n"
        "4. The improve() function should continue to use the big model to generate the next version.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
