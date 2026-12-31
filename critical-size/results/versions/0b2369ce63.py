
"""Version 2: better prompting, multiple attempts, and answer validation."""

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


def run_code(env, code, stdin=""):
    try:
        r = env.python(code, stdin)
        if r["stderr"]:
            return None
        out = r["stdout"].strip()
        return out if out else None
    except Exception:
        return None


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    best_answer = None
    
    # Strategy 1: Ask the small model to write a Python program
    prompt = (
        "Solve this task by writing a short Python program. Print ONLY the final answer.\n"
        "Be careful with the logic - think through each step.\n\n"
        "TASK:\n" + task + "\n\n"
        "Reply with only Python code in a ```python block."
    )
    reply = env.small(prompt, max_tokens=400)
    if FENCE + "python" in reply:
        code = reply.split(FENCE + "python", 1)[1].split(FENCE, 1)[0]
        out = run_code(env, code)
        if out and len(out) <= 200:
            return out
    
    # Strategy 2: Ask for the answer directly with reasoning
    prompt2 = (
        "TASK: " + task + "\n\n"
        "Think step by step, then give ONLY the final answer on the last line."
    )
    reply2 = env.small(prompt2, max_tokens=350)
    if reply2:
        # Get the last non-empty line
        lines = [l.strip() for l in reply2.strip().split("\n") if l.strip()]
        if lines:
            answer = lines[-1]
            # Clean up common prefixes
            for prefix in ["Answer:", "answer:", "The answer is", "final answer:", "Final answer:"]:
                if answer.startswith(prefix):
                    answer = answer[len(prefix):].strip()
            if answer and len(answer) <= 200:
                return answer
    
    return ""


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(
        "TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + (r.get("got") or "") +
        ("\nERROR: " + r["error"] if r.get("error") else "")
        for r in wrong
    )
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
