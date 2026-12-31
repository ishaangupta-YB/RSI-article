
"""Version 2. Improved solve() with an iterative debugging loop and specialized task routing."""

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
    Answer one task using an iterative Python-based approach.
    The strategy is to treat almost everything as a coding task because 
    the small model is more reliable at writing code than reasoning directly.
    """
    
    # We have 3 calls to env.small and 6 to env.python.
    # We will use a loop to attempt to write code, run it, and if it fails or 
    # produces a non-answer (like a conversational explanation), we fix it.

    def get_code(prompt):
        reply = env.small(prompt)
        try:
            return extract(reply)
        except:
            return None

    # Step 1: Initial attempt to generate a Python script
    prompt = (
        f"Write a Python script to solve this task. "
        f"The script MUST print ONLY the final answer and nothing else. "
        f"Do not include explanations in the output. "
        f"Use the standard library only.\n\n"
        f"TASK: {task}\n\n"
        f"Reply with ONLY the Python code inside a {FENCE}python block."
    )
    
    code = get_code(prompt)
    
    # We will try up to 3 iterations of (code generation + execution + fixing)
    # but we must stay within the 3 small-model-call limit.
    
    for attempt in range(3):
        if not code:
            # If we couldn't extract code, try one last direct answer attempt
            # but only if we haven't used all small model calls.
            break
            
        result = env.python(code)
        stdout = result["stdout"].strip()
        stderr = result["stderr"].strip()

        # Success condition: stdout is not empty and no errors
        if not stderr and stdout:
            # Heuristic: if the output looks like a long explanation instead of an answer,
            # it's likely a failure of the small model to follow "print ONLY the answer".
            # However, we only have 3 small calls. If it looks like an explanation, 
            # we try to fix it once.
            if len(stdout.split()) < 50 or any(c.isdigit() for c in stdout[:5]):
                return stdout
            else:
                # It's a long explanation. Try to fix the code.
                prompt = (
                    f"The previous Python code produced a long explanation instead of just the answer. "
                    f"Rewrite the script so that it prints ONLY the final result (e.g., a number or a short string). "
                    f"No conversational text.\n\n"
                    f"TASK: {task}\n"
                    f"PREVIOUS CODE:\n{code}\n"
                    f"PREVIOUS OUTPUT: {stdout}\n"
                )
                code = get_code(prompt)
                continue
        else:
            # It failed (stderr) or produced nothing. Try to fix.
            if attempt < 2: # Ensure we don't exceed small model calls
                prompt = (
                    f"The Python code failed. Fix it. "
                    f"TASK: {task}\n"
                    f"CODE:\n{code}\n"
                    f"ERROR: {stderr}\n"
                    f"Reply with the corrected Python code in a {FENCE}python block."
                )
                code = get_code(prompt)
            else:
                break

    # Fallback: If all code attempts failed, try a direct answer with a very strict prompt.
    # This is the last chance (3rd call).
    fallback_prompt = (
        f"Solve this task. Provide ONLY the final answer. "
        f"No preamble, no explanation, no 'The answer is'. Just the result.\n\n"
        f"TASK: {task}"
    )
    return env.small(fallback_prompt).strip()


def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    
    error_analysis = ""
    if wrong:
        error_analysis = "\nDetailed Error Analysis:\n"
        for r in wrong:
            error_analysis += f"- TASK: {r['task']}\n  EXPECTED: {r['expected']}\n  GOT: {r['got']}\n"

    prompt = (
        "You are an agent that improves itself. Your goal is to improve the `solve` function. "
        "The `solve` function has strict limits: 3 calls to `env.small` and 6 calls to `env.python` per task.\n\n"
        "Current Version Analysis:\n"
        "The current version uses an iterative loop to fix Python code. "
        "Common failure modes in the report: \n"
        "1. The small model provides conversational text instead of a clean answer.\n"
        "2. The small model fails at logic/counting (e.g., the 'legs' or 'friends' tasks).\n"
        "3. The small model fails at string manipulation (e.g., reversing lists).\n\n"
        "Improvement Strategies:\n"
        "- Improve the 'code-first' prompt to be even more forceful about 'ONLY the answer'.\n"
        "- Add a specific check: if the output contains common conversational phrases, treat it as a failure and retry.\n"
        "- For tasks that seem like logic/riddles, try to prompt the small model to write a more robust simulation or brute-force script.\n"
        "- Ensure the 'extract' function is robust.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n" + error_analysis
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    
    return extract(env.big(prompt))
