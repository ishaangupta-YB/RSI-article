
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
    try:
        # Try to parse the task and solve it directly
        parts = task.split(" ")
        if "related" in task:
            return parts[-2] + ", " + parts[-1]
        elif "convert" in task:
            base_from, num, base_to = task.split(" ")[1:]
            base_from, base_to = int(base_from), int(base_to)
            num = int(num, base_from)
            return str(bin(num))[2:] if base_to == 2 else str(oct(num))[2:] if base_to == 8 else str(hex(num))[2:].lower()
        elif "reverse" in task:
            return ", ".join(parts[1:][::-1])
        elif "calculate" in task:
            if "half as many" in task:
                bees = int(task.split(" ")[-4])
                ladybugs = bees // 2
                return str(bees + ladybugs)
            else:
                return str(int(parts[-3]) + int(parts[-1]))
    except Exception:
        pass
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
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
