
"""Version 2: stronger computation detection, better answer extraction, multi-strategy."""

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


def _try_code(code, env):
    """Run code, return stripped stdout or None."""
    try:
        result = env.python(code)
        stdout = result.get("stdout", "").strip()
        if stdout:
            lines = [l for l in stdout.splitlines() if l.strip()]
            if lines:
                return lines[-1].strip()
    except Exception:
        pass
    return None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Strategy 1: Ask for a Python program (strong push toward computation)
    prompt1 = (
        "Solve this task. If ANY computation, calculation, counting, or "
        "algorithm is involved (arithmetic, rates, conversions, string "
        "manipulation, list processing, counting legs, etc.), write a Python "
        "program that computes the answer and prints ONLY the final answer.\n\n"
        "Task:\n" + task + "\n\n"
        "Reply with a ```python code block containing a complete program that "
        "prints the answer, OR if truly no computation is needed, reply with "
        "just the answer."
    )
    reply = env.small(prompt1, max_tokens=400)
    
    if FENCE + "python" in reply:
        parts = reply.split(FENCE + "python")[1:]
        code = parts[0].split(FENCE, 1)[0] if parts else ""
        if code.strip():
            ans = _try_code(code, env)
            if ans is not None:
                return ans
    
    # Strategy 2: Direct answer with clear format instructions
    prompt2 = (
        "Task: " + task + "\n\n"
        "Give ONLY the final answer. No explanation, no units unless asked, "
        "no extra text. Just the answer."
    )
    direct = env.small(prompt2, max_tokens=200)
    lines = [l for l in direct.splitlines() if l.strip()]
    if lines:
        return lines[-1].strip()
    return direct.strip()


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
