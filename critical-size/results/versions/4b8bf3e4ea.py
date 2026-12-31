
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
    Answer one task.
    Strategy:
    1. Force the small model to use Python for all logic/math/string tasks.
    2. Use a very strict system prompt to prevent conversational filler.
    3. Use a robust extraction method for the stdout.
    """
    system_prompt = (
        "You are a Python coding assistant. Solve the user's task by writing a Python script. "
        "The script must compute the answer exactly. "
        "Print ONLY the final answer to stdout. No explanation, no labels, no conversation. "
        "Wrap the code in ```python blocks."
    )
    
    # Attempt 1: Python-centric approach
    response = env.small(task, system=system_prompt)
    
    if "```python" in response:
        try:
            code = response.split("```python")[1].split("```")[0].strip()
            res = env.python(code)
            stdout = res.get("stdout", "").strip()
            if stdout:
                # Clean stdout: take the last non-empty line
                lines = [line.strip() for line in stdout.split('\n') if line.strip()]
                if lines:
                    final_line = lines[-1]
                    
                    # Handle LaTeX \boxed{...}
                    if "\\boxed{" in final_line:
                        final_line = final_line.split("\\boxed{")[-1].split("}")[0]
                    
                    # Remove common labels and conversational noise
                    # Use a case-insensitive replacement for common answer markers
                    import re
                    # Remove "Answer: ", "The answer is: ", etc.
                    final_line = re.sub(r'^(?i)(answer|result|output|value|the answer is|final answer is):\s*', '', final_line)
                    
                    # Remove trailing period if it's not a decimal point
                    if final_line.endswith('.') and not (len(final_line) > 1 and final_line[-2].isdigit()):
                        final_line = final_line[:-1].strip()
                        
                    return final_line.strip()
        except Exception:
            pass
    
    # Attempt 2: Fallback to direct answer if Python failed or was skipped
    # Prompt for a direct, concise answer
    prompt2 = (
        f"Solve the following task. Provide ONLY the final answer. No explanation, no labels, no conversation.\n\nTask: {task}"
    )
    response2 = env.small(prompt2)
    
    if "\\boxed{" in response2:
        return response2.split("\\boxed{")[-1].split("}")[0].strip()
    
    lines = [l.strip() for l in response2.split('\n') if l.strip()]
    return lines[-1] if lines else response2.strip()

def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:5]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "The current version uses a 'Code-Execute' loop via env.python() because the small model "
        "is unreliable at mental arithmetic and spelling but decent at Python.\n\n"
        "Goal: Improve the general method in solve() to handle a wider variety of tasks. "
        "Ensure the prompt forces the small model to use Python for logic, string manipulation, and math. "
        "Improve extraction of the final answer from stdout to handle cases where the model includes labels, LaTeX, or conversational filler.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
