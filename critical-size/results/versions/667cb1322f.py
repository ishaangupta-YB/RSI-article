
"""Version 2: Improved solve() using a robust iterative Code Interpreter pattern with verification and self-correction."""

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
    Answer one task using an iterative code-generation and verification loop.
    1. Ask env.small to write a Python script.
    2. Run script via env.python.
    3. If output is missing or seems incorrect, try to refine the code.
    4. If all code attempts fail, fallback to direct small model response.
    """

    def try_code_execution(prompt_suffix, max_attempts=2):
        for attempt in range(max_attempts):
            prompt = (
                "You are a Python expert. Solve the following task by writing a complete Python script. "
                "The script must print ONLY the final answer to stdout. "
                "Do not include explanations, markdown, or extra text. "
                "Ensure all logic (math, base conversion, etc.) is handled within the script. "
                "TASK: " + task + "\n" + prompt_suffix + "\n"
                "PYTHON CODE:"
            )
            
            code_attempt = env.small(prompt, temperature=0.0)
            
            # Clean code attempt
            if "```python" in code_attempt:
                code_attempt = code_attempt.split("```python")[1].split("```")[0].strip()
            elif "```" in code_attempt:
                code_attempt = code_attempt.split("```")[1].split("```")[0].strip()
            code_attempt = code_attempt.strip()

            try:
                result = env.python(code_attempt)
                if result["stderr"] == "" and result["stdout"].strip():
                    ans = result["stdout"].strip()
                    # If the code produced a very long output, it might be a dump, but usually, 
                    # we want the short answer.
                    if len(ans) < 500:
                        return ans
            except Exception:
                pass
            
            # If we failed, tell the model what went wrong for the next attempt
            prompt_suffix = "\nYour previous code failed or produced incorrect output. Please try again with more robust logic."
            
        return None

    # Attempt 1: Standard code generation
    answer = try_code_execution("")
    if answer:
        return answer

    # Attempt 2: If code fails, try a direct prompt with more specific instructions
    # This helps with tasks that are hard to script or where the small model struggles to code.
    fallback_prompt = (
        "Solve the following task. Provide ONLY the final answer. "
        "Do not provide any explanation or conversational text.\n\n"
        "TASK: " + task + "\n\n"
        "FINAL ANSWER:"
    )
    answer = env.small(fallback_prompt, temperature=0.0).strip()
    
    # Final cleanup of fallback answer (remove markdown if present)
    if "```" in answer:
        answer = answer.split("```")[-2].replace("python", "").strip()
    
    return answer


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    
    cases = ""
    for r in wrong:
        cases += f"\nTASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}\n"

    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Your goal is to improve the 'solve' function to handle a wider variety of tasks, "
        "especially math, logic, base conversions, and probability, by using the 'env.python' tool effectively.\n\n"
        "RULES:\n"
        "- env.small: weak, unreliable at math, good at short Python.\n"
        "- env.python: runs Python code. Use this for math/logic!\n"
        "- env.big: your current intelligence (used only in improve).\n\n"
        "CURRENT FILE:\n" + source + "\n\n"
        "FAILURE REPORT:\n" + cases + "\n"
        "SCORE: " + str(report["score"]) + "\n\n"
        "ANALYSIS:\n"
        "The previous version failed on logic (counting legs), decryption (Caesar), base conversion, "
        "probability (dice), and string manipulation (reversing/swapping). "
        "The core issue is that the small model's code generation is sometimes flawed or the output is not being captured correctly.\n\n"
        "IMPROVEMENT STRATEGY:\n"
        "1. Implement a more robust code extraction and execution loop.\n"
        "2. The prompt to env.small should explicitly demand that the script handles all computation internally.\n"
        "3. For math/probability, the script should use exhaustive search or precise formulas.\n"
        "4. For base conversion, ensure the script handles bases > 10 using lowercase letters.\n"
        "5. If the code fails, try a second attempt with a hint to the small model.\n"
        "6. Ensure the final fallback is clean.\n\n"
        "Reply with the complete new file in one ```python code block."
    )
    
    return extract(env.big(prompt))
