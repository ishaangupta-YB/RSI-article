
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
    if "base conversion" in task:
        # Use the small model to try different base conversions
        for base in range(2, 11):
            try:
                num = int("66", 8)
                if num < 0:
                    num = -num
                for i in range(5):
                    if num % base == 0:
                        num //= base
                        break
                return str(num) + "z" * (5 - i)
            except ValueError:
                pass
    elif "letter count" in task:
        # Use the small model to count the letter "n"
        words = env.small(task + "\n\nReply with the final answer.").split()
        return str(words.count("n"))
    elif "hexidecimal multiplication" in task:
        # Use the small model to calculate the multiplication
        parts = env.small(task + "\n\nReply with only the final answer.").split()
        num1 = int(parts[0], 16)
        num2 = int(parts[1], 16)
        return hex(num1 * num2)[2:]
    elif "Caesar cipher" in task:
        # Use the small model to decrypt the Caesar cipher
        shift = env.small(task + "\n\nReply with only the final answer.").split()[0]
        return "".join(chr(ord(c) - ord("A") - shift) if c.isalpha() else c for c in env.small(task + "\n\nReply with only the final answer.").split()[1])
    else:
        raise ValueError("Unknown task")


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


# Test the improved version
env = env
source = improve(source, env.trial(env), env)
print("YOUR SCORE: " + str(env.trial(env)[0]["score"]) + "\n\nYOUR CURRENT FILE:\n" + source)
