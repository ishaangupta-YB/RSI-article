
"""Version 2: Robust solve() using iterative Python execution, self-correction, and multi-modal fallback."""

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
    Answer one task using a multi-step reasoning and execution process.
    1. Attempt to solve via Python code generation (best for math/logic/base).
    2. If code fails or output is suspicious, attempt self-correction (fix code).
    3. If code-based approach fails multiple times, fallback to direct small model reasoning.
    4. For text-based/logic tasks that might be tricky for code, use a specific prompt.
    """

    def try_python_approach(prompt_template, task_content):
        prompt = prompt_template.format(task=task_content)
        
        # Attempt 1: Generate and run code
        for attempt in range(2):
            code_attempt = env.small(prompt, temperature=0.0)
            
            # Clean code attempt
            if "```python" in code_attempt:
                code_attempt = code_attempt.split("```python")[1].split("```")[0].strip()
            elif "```" in code_attempt:
                code_attempt = code_attempt.split("```")[1].split("```")[0].strip()
            code_attempt = code_attempt.strip()
            
            # Remove common conversational filler if small model fails to be pure code
            if "import" not in code_attempt and "def" not in code_attempt and "print" not in code_attempt:
                # If it's just a single line of math, wrap it
                if attempt == 0:
                    code_attempt = f"print({code_attempt})"

            try:
                result = env.python(code_attempt)
                if result["stderr"] == "" and result["stdout"].strip():
                    ans = result["stdout"].strip()
                    # Heuristic: if the answer is too long or looks like code, it's probably wrong
                    if len(ans) < 200:
                        return ans
            except Exception:
                pass
            
            # Attempt 2: If first attempt failed, try to ask small model to fix its own code
            prompt = (
                "The following Python code failed to solve the task correctly or produced an error. "
                "Please provide a corrected, complete Python script that prints only the final answer.\n\n"
                "TASK: " + task_content + "\n"
                "FAILED CODE:\n" + code_attempt + "\n\n"
                "CORRECTED PYTHON CODE:"
            )
        return None

    # Strategy A: Python-first (for Math, Logic, Base Conversion, Probability, Counting)
    python_prompt = (
        "You are a Python expert. Solve the following task by writing a complete Python script. "
        "The script should perform all necessary calculations and print ONLY the final answer to stdout. "
        "For probability, output the fraction (e.g., 1/60). For hex, include '0x'. "
        "For base conversion, ensure digits > 9 are lowercase. "
        "Do not include explanations, only the code.\n\n"
        "TASK: {task}\n\n"
        "PYTHON CODE:"
    )
    
    python_result = try_python_approach(python_prompt, task)
    if python_result:
        return python_result

    # Strategy B: Direct Small Model (for text manipulation, simple word tasks, or if code failed)
    # We use a more structured prompt to minimize conversational filler.
    fallback_prompt = (
        "Task: " + task + "\n"
        "Instruction: Provide only the final answer. No explanation, no preamble, no conversational text."
    )
    
    ans = env.small(fallback_prompt, temperature=0.0).strip()
    
    # Final cleanup for common small model artifacts
    if ans.startswith("The answer is "):
        ans = ans.replace("The answer is ", "").replace("is ", "")
    if ans.startswith("\"") and ans.endswith("\""):
        ans = ans[1:-1]
    if ans.startswith("'") and ans.endswith("'"):
        ans = ans[1:-1]
        
    return ans


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]]
    
    cases = ""
    for r in wrong:
        cases += f"\nTASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}\n"

    prompt = (
        "You are an agent that improves itself. Your goal is to improve the 'solve' function. "
        "The current version uses a single-pass Python execution attempt. "
        "The failures show that: \n"
        "1. Small model often provides wrong logic or incorrect math (e.g., base conversion errors, probability errors).\n"
        "2. Small model sometimes fails to output pure code.\n"
        "3. Small model sometimes provides conversational answers instead of the direct answer.\n"
        "4. String manipulation tasks (like reversing words) are being failed.\n\n"
        "IMPROVEMENT STRATEGY:\n"
        "- Implement a retry mechanism for the Python code generation.\n"
        "- If Python code fails, try to prompt the small model to fix the code.\n"
        "- Ensure the Python code specifically handles edge cases (hex, base conversion, probability fractions).\n"
        "- Improve the fallback mechanism to be more aggressive in stripping conversational filler.\n"
        "- For word-based tasks, the Python approach is actually safer if the model can write a script to manipulate strings.\n\n"
        "CURRENT FILE:\n" + source + "\n\n"
        "FAILURE REPORT:\n" + cases + "\n"
        "SCORE: " + str(report["score"]) + "\n\n"
        "Reply with the complete new file in one ```python code block."
    )
    
    return extract(env.big(prompt))
