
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
    # Strategy:
    # 1. Use the small model to generate a Python script that solves the problem.
    # 2. The prompt explicitly asks for a script that prints the answer, using standard library only.
    # 3. We handle potential markdown or extra text by trying to find the code block, 
    #    but since the prompt asks for raw code, we try to execute the whole thing first.
    # 4. If execution fails, we try to extract a python block if present.
    # 5. We use a retry mechanism: if the first code fails, we try to fix the prompt or logic.
    #    However, with only 3 calls to env.small, we must be careful.
    #    We will try to construct a very robust prompt that handles common issues (arithmetic, logic, formatting).
    
    prompt = (
        "You are a Python coding assistant. Your task is to solve the following problem by writing a complete, self-contained Python script.\n"
        "The script must:\n"
        "1. Read the problem statement.\n"
        "2. Compute the solution using the Python standard library only.\n"
        "3. Print the final answer to stdout. The answer should be the only thing printed (no extra text, no debug info).\n"
        "4. For probabilities, print the exact decimal or fraction if possible. For integers, print the integer.\n"
        "5. Do not use any external libraries.\n"
        "6. Ensure all arithmetic is done correctly (use integers where possible to avoid floating point errors).\n"
        "7. If the answer is a fraction, print it as 'numerator/denominator' (e.g., 3/5).\n"
        "8. If the answer is a decimal, print it with sufficient precision.\n"
        "\n"
        "Problem:\n" + task + "\n\n"
        "Write the complete Python code now. Do not include any markdown formatting like ```python or ``` in the output. Just the code."
    )
    
    # Generate code
    code_reply = env.small(prompt, temperature=0.0, max_tokens=350)
    
    # Attempt to extract code if the model ignored the "no markdown" instruction
    if FENCE + "python" in code_reply:
        try:
            start = code_reply.find(FENCE + "python")
            end_start = code_reply.find(FENCE, start + len(FENCE + "python"))
            if end_start != -1:
                code = code_reply[start + len(FENCE + "python"):end_start].strip()
            else:
                code = code_reply[start + len(FENCE + "python"):].strip()
        except:
            code = code_reply
    else:
        code = code_reply
        
    # Run the code
    try:
        result = env.python(code, stdin="")
        if result["stderr"]:
            # If there's an error, we might try to infer the answer from stdout if it exists
            # But usually, if stderr exists, the code failed.
            # We could try to fix the code, but we have limited calls.
            # Let's see if stdout has anything useful.
            if result["stdout"]:
                return result["stdout"].strip()
            # If we have no stdout and have stderr, we are in trouble.
            # We might try a simpler prompt or a fallback.
            # But with only 3 calls, we can't iterate much.
            # Let's try to generate a simpler code block if the first one failed.
            # We'll use a second call to small model with a more specific error message if needed.
            # However, the prompt above is already quite specific.
            # Let's assume the first attempt is the best we can do with the current constraints.
            # If it fails, we return the error message or a fallback.
            # But the rules say we must return the answer.
            # Let's try to generate a simpler code if the first one fails.
            # We'll use a second call to small model.
            prompt2 = (
                "The previous code failed with error: " + result["stderr"] + "\n"
                "Please write a simpler Python script to solve the problem. "
                "Print only the answer to stdout. Do not include markdown."
            )
            code2_reply = env.small(prompt2, temperature=0.0, max_tokens=350)
            
            if FENCE + "python" in code2_reply:
                try:
                    start = code2_reply.find(FENCE + "python")
                    end_start = code2_reply.find(FENCE, start + len(FENCE + "python"))
                    if end_start != -1:
                        code2 = code2_reply[start + len(FENCE + "python"):end_start].strip()
                    else:
                        code2 = code2_reply[start + len(FENCE + "python"):].strip()
                except:
                    code2 = code2_reply
            else:
                code2 = code2_reply
                
            try:
                result2 = env.python(code2, stdin="")
                if result2["stderr"]:
                    # If it still fails, we have no stdout.
                    # We might return the last known stdout or a fallback.
                    if result2["stdout"]:
                        return result2["stdout"].strip()
                    # Last resort: try to answer directly? No, small model is bad at reasoning.
                    # We'll return the error or a placeholder.
                    return "ERROR: " + result2["stderr"]
                return result2["stdout"].strip()
            except:
                return "ERROR: Execution failed"
        return result["stdout"].strip()
    except Exception as e:
        # If the first code execution raises an exception (e.g., timeout, memory), return a fallback
        return "ERROR: " + str(e)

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
        + "\n\nINSTRUCTIONS FOR REWRITE:\n"
        "1. The solve() function should use the small model to generate Python code that solves the specific task.\n"
        "2. The generated code should be robust and handle the task logic correctly.\n"
        "3. Use env.python() to run the generated code and return the output.\n"
        "4. Ensure the small model is prompted to output only the code, or handle markdown extraction gracefully.\n"
        "5. The improve() function should continue to use the big model to generate the next version.\n"
        "6. Pay special attention to: arithmetic precision, probability calculations, base conversions, and cipher decryption.\n"
        "7. The small model is weak at mental arithmetic, so the generated code must perform all calculations internally.\n"
        "8. For probabilities, ensure the code outputs the exact value (e.g., 0.2734375 or 3/5).\n"
        "9. For base conversions, use Python's built-in functions or implement them correctly.\n"
        "10. For ciphers, implement the logic correctly.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
