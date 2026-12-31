
"""Version 1, improved by itself."""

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
        reply = env.small(task + "\n\nReply with only the final answer.")
        if "0x" in reply.lower():
            # Handle hexadecimal values
            return reply.strip()
        elif "0b" in reply.lower():
            # Handle binary values
            return bin(int(reply, 2)).replace("0b", "").strip()
        elif "/" in reply:
            # Handle fractions
            num, denom = map(int, reply.split("/"))
            return f"{num}/{denom}"
        elif "1d" in reply:
            # Handle dice rolls
            num_dice, num_sides = map(int, reply.split("d"))
            total = sum(env.small(f"Roll a {num_sides}-sided dice").strip() for _ in range(num_dice))
            return str(total)
        else:
            # Default to returning the raw reply
            return reply.strip()
    except Exception as e:
        # Print error and return empty string if an exception occurs
        print(f"Error in solve: {e}")
        return ""

def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(f"TASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}" for r in wrong)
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
