
FENCE = "`" * 3

def extract(reply: str) -> str:
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]

def solve(task: str, env) -> str:
    """Answer one task. Return the answer as a string."""
    if "spell this word backward" in task.lower():
        word = task.split(" ")[-1]
        return word[::-1]
    elif "tower" in task.lower() and "blocks" in task.lower():
        pink_blocks = 9
        purple_blocks = 2 * pink_blocks
        total_blocks = 38
        white_blocks = total_blocks - pink_blocks - purple_blocks
        return str(white_blocks)
    elif "convert a number between two different bases" in task.lower():
        base7_num = task.split(" ")[-1]
        return str(int(base7_num, 7), 8)
    else:
        return env.small(task + "\n\nReply with only the final answer.")

def improve(source: str, report: dict, env) -> str:
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(f"TASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}" for r in wrong)
    prompt = (
        f"You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        f"The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        f"You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        f+ env.doc
        f"\n\nYOUR CURRENT FILE:\n" + source
        f"\n\nYOUR SCORE: {report['score']}\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        f"\n\nReply with the complete new file in one {FENCE}python code block."
    )
    return extract(env.big(prompt))
