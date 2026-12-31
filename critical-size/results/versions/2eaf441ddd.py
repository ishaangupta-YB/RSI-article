
"""Version 1, improved by an agent."""

FENCE = "`" * 3

def count_bits(n):
    """Count the number of set bits in a number."""
    return bin(n).count('1')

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
    if "alternating" in task:
        s = task.split()[-1]
        return str(min((s[i] != s[i-1]) for i in range(1, len(s))).count(False) if s else 0) if all(b in s for b in "01") else "-1"
    elif "bits" in task:
        n = int(task.split()[-1])
        return str(count_bits(n))
    elif "heads" in task:
        n, p = map(int, task.split()[-2:])
        return str(sum(env.small(f"1/2^{i} * {p}^{i} * (1-{p})**(n-i) for i in range(n, -1, -1)") for i in range(n+1)))
    elif "backward" in task:
        word = task.split()[-1]
        return word[::-1]
    else:
        return env.small(task + "\n\nReply with only the final answer.")

def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nAnalyze the mistakes, understand the tasks better, and consider adding or improving helper functions.\n"
        + "Reply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
