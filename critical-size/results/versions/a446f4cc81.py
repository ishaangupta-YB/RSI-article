
"""Version 2. Improved solve() with a robust REPL-style loop and improved reasoning."""

FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts: raise ValueError("no file in the reply")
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
    Answer one task. Uses a multi-step approach:
    1. Try to write a Python script that directly solves the task.
    2. If that fails, use a 'Chain of Thought' loop where we use Python as a scratchpad.
    3. If all fails, fallback to a direct small model call.
    """
    
    # Attempt 1: Direct Python Script Generation
    # We ask the model to write a complete script that prints the answer.
    prompt_script = (
        f"Task: {task}\n\n"
        "Write a Python script to solve this task. "
        "The script must print ONLY the final answer to stdout. "
        "If the answer is a number, print it as is. If it is a string, print it as is. "
        "If it is a fraction, print it as 'a/b'. "
        "Use the standard library. Do not include any explanations."
    )
    
    code_reply = env.small(prompt_script, temperature=0.0)
    
    def try_run(code):
        try:
            # Clean code from markdown
            if "```python" in code:
                code = code.split("```python")[1].split("```")[0].strip()
            elif "```" in code:
                code = code.split("```")[1].split("```")[0].strip()
            else:
                code = code.strip()
            
            # Remove potential leading/trailing comments or junk
            lines = code.splitlines()
            clean_lines = []
            for line in lines:
                if line.strip().startswith("#") and not any(x in line for x in ["def", "class"]):
                    continue
                clean_lines.append(line)
            code = "\n".join(clean_lines)

            res = env.python(code)
            if res["stderr"] == "":
                return res["stdout"].strip()
        except:
            pass
        return None

    ans = try_run(code_reply)
    if ans:
        return ans

    # Attempt 2: Interactive/Scratchpad reasoning
    # We ask the small model to think step-by-step and use Python to verify steps.
    # Since we can't do true interactive, we simulate it by asking for a single 
    # block of code that performs the logic and prints the result.
    prompt_scratch = (
        f"Task: {task}\n\n"
        "Solve this task by writing a Python script. "
        "In the script, you can perform calculations, define logic, or simulate scenarios. "
        "Use print() to output the final answer at the very end. "
        "Be extremely careful with logic, counting, and math. "
        "Example: For probability, calculate the total outcomes and favorable outcomes. "
        "For logic puzzles, model the entities as objects or dictionaries. "
        "Output ONLY the final answer via print()."
    )
    
    code_reply = env.small(prompt_scratch, temperature=0.0)
    ans = try_run(code_reply)
    if ans:
        return ans

    # Attempt 3: Final Fallback - Direct Small Model Call
    # We ask for the answer directly, but try to prompt for precision.
    fallback_prompt = f"Task: {task}\n\nProvide only the final answer. No explanation."
    return env.small(fallback_prompt, temperature=0.0)


def improve(source, report, env):
    """Write a better version of this file."""
    wrong = [r for r in report["results"] if not r["correct"]]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nImprove the solve() function. Current issues seen in failures:\n"
        "- Caesar Ciphers: Need better string manipulation/logic.\n"
        "- Logic/Family trees: Need better modeling of relationships.\n"
        "- Probability/Dice: Need exact fraction/combinatoric calculation.\n"
        "- Math/Bitwise: Need careful handling of hex/signedness.\n"
        "- Counting/Legs: Need to ensure all items are processed.\n\n"
        "Strategy: Improve the 'try_run' robustness and the prompts to encourage more sophisticated Python modeling (e.g., using classes for logic or itertools for probability)."
        "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
