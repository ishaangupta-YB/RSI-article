
"""Version 2: Better prompting, answer extraction, and task routing."""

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
    t = task.strip()
    tl = t.lower()
    
    # Strong signals for computation
    if any(x in tl for x in ["convert", "base-", "reverse this", "calculate", "total number", "how many", "minimum number", "count"]):
        return _compute(t, env)
    
    # Default to reasoning
    return _reason(t, env)


def _compute(task, env):
    """Use Python to compute answers."""
    prompt = (
        task + "\n\n"
        "Write a Python program that computes the answer. Print ONLY the final answer with no explanation, "
        "no labels, no units unless required. Make sure to extract the actual input from the task, "
        "not the examples."
    )
    code = env.small(prompt, max_tokens=400)
    
    # Extract and run code
    try:
        if "```" in code:
            parts = code.split("```")
            for i in range(1, len(parts), 2):
                c = parts[i]
                if c.startswith("python"): c = c[6:]
                if c.strip():
                    result = env.python(c)
                    out = result["stdout"].strip()
                    if out: return out.split("\n")[-1].strip()
        else:
            result = env.python(code)
            out = result["stdout"].strip()
            if out: return out.split("\n")[-1].strip()
    except:
        pass
    
    # Fallback
    return _reason(task, env)


def _reason(task, env):
    """Use LLM for reasoning tasks."""
    prompt = (
        task + "\n\n"
        "Give ONLY the final answer. No explanation, no reasoning, no punctuation unless part of the answer. "
        "Be precise and concise."
    )
    return env.small(prompt, max_tokens=150).strip()


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:6]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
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
