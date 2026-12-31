
"""Version 2: smarter routing between Python execution and direct answering."""

import re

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


def try_python(task, env):
    """Try to answer by writing a small Python program. Return None if unsure."""
    prompt = (
        "Write a short Python 3 script that prints the answer to this problem.\n"
        "Print ONLY the answer, nothing else. Use only the standard library.\n"
        "If the task is not a simple computation, print nothing.\n\n"
        "TASK:\n" + task + "\n\n"
        "Reply with only the code in a python code block."
    )
    try:
        reply = env.small(prompt, max_tokens=400)
    except Exception:
        return None
    parts = reply.split(FENCE + "python")
    if len(parts) < 2:
        parts = reply.split(FENCE)
        if len(parts) < 3: return None
        code = parts[1]
    else:
        code = parts[1].split(FENCE, 1)[0]
    if not code.strip(): return None
    try:
        r = env.python(code, stdin="")
    except Exception:
        return None
    out = (r.get("stdout") or "").strip()
    if not out: return None
    for line in out.splitlines():
        line = line.strip()
        if line: return line
    return None


def direct_answer(task, env):
    """Ask the small model directly for the final answer."""
    return env.small(task + "\n\nReply with only the final answer.", max_tokens=350).strip()


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Try direct answer first for logic/word problems
    # Try Python first for math/computation problems
    
    # Heuristic: if task looks like pure computation, try Python
    task_lower = task.lower()
    compute_keywords = ['convert', 'base', 'calculate', 'compute', 'sum', 'product',
                       'probability', 'equation', 'formula', 'math']
    is_computation = any(kw in task_lower for kw in compute_keywords)
    
    ans = None
    if is_computation:
        try:
            ans = try_python(task, env)
        except Exception:
            ans = None
        if ans:
            return ans
    
    # Direct answer as primary or fallback
    try:
        direct = direct_answer(task, env)
        if direct:
            return direct
    except Exception:
        pass
    
    # If direct failed, try Python as fallback
    if not is_computation:
        try:
            ans = try_python(task, env)
            if ans:
                return ans
        except Exception:
            pass
    
    return ans or ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + str(r["got"]) for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
