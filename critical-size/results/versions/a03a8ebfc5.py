
"""Version 4. Improved solve() with robust Python generation and fallback handling."""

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
    """Answer one task using a multi-strategy approach."""
    
    # Strategy 1: Python Code Generation (Primary for Math, Logic, Counting, Ciphers, Conversions)
    # We use a very strict prompt to force the model to use Python for almost everything except pure semantic queries.
    code_prompt = (
        f"Task: {task}\n\n"
        "Instructions:\n"
        "1. You must solve this task by writing a Python script.\n"
        "2. For math/probability: Use exact arithmetic (fractions module) or exhaustive iteration (itertools).\n"
        "3. For base conversion: Use int(val, base) then convert to target base using a loop.\n"
        "4. For ciphers: Implement the shift logic (e.g., for Caesar, try all 26 shifts).\n"
        "5. For counting/logic: Explicitly define the objects (e.g., legs per animal) and sum them.\n"
        "6. For string manipulation (reverse/spell): Use Python string slicing or loops.\n"
        "7. For family logic: Define the relationships clearly in code.\n"
        "8. IMPORTANT: The script MUST print ONLY the final answer as its last line. No extra text.\n"
        "9. If the answer is a fraction, print it as 'numerator/denominator'.\n"
        "10. If the answer is a hex value, print it exactly as requested (e.g., -0x123).\n"
        "Return ONLY the python code inside a code block."
    )
    
    # We attempt Python for almost everything. Only if it's a very short semantic question 
    # (like "who is...") do we consider skipping it, but even then, Python is safer.
    semantic_only_indicators = ["who is", "what is the relationship between", "what relation is"]
    is_pure_semantic = all(ind in task.lower() for ind in semantic_only_indicators)

    if not is_pure_semantic:
        for attempt in range(3):
            code_reply = env.small(code_prompt, temperature=0.0)
            
            # Extraction logic
            code = ""
            if "```python" in code_reply:
                code = code_reply.split("```python")[1].split("```")[0].strip()
            elif "```" in code_reply:
                code = code_reply.split("```")[1].split("```")[0].strip()
            else:
                code = code_reply.strip()
                
            if not code:
                continue

            result = env.python(code)
            
            if not result["stderr"]:
                ans = result["stdout"].strip()
                if ans:
                    # Clean up common extra quotes or newlines
                    ans = ans.strip('"').strip("'").strip()
                    # If the code printed nothing, this loop continues
                    if ans: return ans
            
            # If code failed, update prompt with the error
            error_msg = result['stderr'] if result['stderr'] else result['stdout']
            code_prompt = (
                f"The previous Python code failed or produced incorrect output.\n"
                f"Task: {task}\n"
                f"Error/Output: {error_msg}\n"
                f"Please rewrite the Python script. Be more robust. Return ONLY the code block."
            )

    # Strategy 2: Fallback to Direct Reasoning (for pure semantic or if Python fails)
    # We use a more aggressive prompt to force brevity.
    reasoning_prompt = (
        f"Task: {task}\n\n"
        "Provide ONLY the final answer. No explanation. No preamble. No conversational filler. "
        "If it's a name, just the name. If it's a number, just the number. "
        "If it's a relationship, just one word if possible."
    )
    fallback_ans = env.small(reasoning_prompt, temperature=0.0)
    
    # Post-processing fallback
    fallback_ans = fallback_ans.strip().strip('"').strip("'")
    if len(fallback_ans.split()) > 10:
        # Try to extract the core answer if the model was chatty
        fallback_ans = env.small(f"Extract only the final answer from this text: '{fallback_ans}'", temperature=0.0).strip()

    return fallback_ans

def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join(f"TASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}" for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file.\n"
        "The goal is to maximize the score on various tasks including math, logic, and semantics.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nFAILED TASKS:\n" + cases
        + "\n\nANALYSIS OF FAILURES:\n"
        "- Python failed to execute correctly or the logic was flawed (e.g., dice, base conversion, counting legs).\n"
        "- The model failed to use the 'fractions' module for probability.\n"
        "- The model failed to handle hex/signed integers correctly.\n"
        "- The model failed to handle Caesar ciphers.\n"
        "- The model's fallback was too verbose or incorrect for semantic questions.\n\n"
        "IMPROVEMENT STRATEGY:\n"
        "1. The Python prompt is the most important. It must demand 'fractions' for probability, 'itertools' for combinations, and 'int(x, base)' for base conversions.\n"
        "2. Explicitly tell the model to use Python for string manipulation (reversing) and counting (legs).\n"
        "3. For the fallback (non-python) path, use an extremely strict prompt to prevent conversational filler.\n"
        "4. Ensure the extraction logic for code blocks is robust.\n"
        "5. Add a instruction to the Python prompt to handle 'signed hex' specifically if the task mentions it.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
