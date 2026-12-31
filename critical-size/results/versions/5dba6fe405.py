
"""Version 1: adds tool use for computation and better prompting."""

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
    # First, try to get the model to write a Python program if it's computational
    prompt = (
        "You are solving a task. Here is the task:\n\n" + task + "\n\n"
        "If this task requires computation (arithmetic, base conversion, probability, "
        "list operations, etc.), write a Python program to solve it. "
        "Print only the final answer, nothing else.\n\n"
        "If it's a reasoning/knowledge task that doesn't need computation, "
        "just reply with the final answer directly.\n\n"
        "Reply with either just the answer, or a ```python code block containing "
        "a complete program that prints the answer."
    )
    reply = env.small(prompt, max_tokens=400)
    
    # Check if there's a code block
    if FENCE + "python" in reply:
        try:
            parts = reply.split(FENCE + "python")[1:]
            code = parts[0].split(FENCE, 1)[0] if parts else ""
            if code.strip():
                result = env.python(code)
                stdout = result.get("stdout", "").strip()
                if stdout:
                    # Return the last non-empty line
                    lines = [l for l in stdout.splitlines() if l.strip()]
                    if lines:
                        return lines[-1].strip()
        except Exception:
            pass
    
    # Fall back to direct answer
    direct = env.small(task + "\n\nReply with only the final answer, nothing else.", max_tokens=200)
    # Clean up - take last line, strip
    lines = [l for l in direct.splitlines() if l.strip()]
    return lines[-1].strip() if lines else direct.strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + str(r["got"]) 
        + ("\nERROR: " + str(r["error"]) if r.get("error") else "")
        for r in wrong
    )
    history = report.get("history", [])
    hist_str = "\n".join(f"Attempt {i}: score={h.get('score','?')}, accepted={h.get('accepted',False)}" 
                         for i, h in enumerate(history)) if history else "None"
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. "
        "Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) 
        + "\n\nHISTORY:\n" + hist_str
        + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nAnalyze the failure patterns and improve the general approach. "
        "Consider: better prompting, when to use env.python for computation, "
        "how to extract answers reliably, handling edge cases in instructions.\n\n"
        "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt, temperature=0.7))
