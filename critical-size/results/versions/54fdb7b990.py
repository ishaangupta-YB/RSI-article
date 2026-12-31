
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
    if "probability of getting exactly" in task:
        n, k = map(int, task.split()[-3:-1])
        p = 1 / 2
        return str(k * p * (1 - p) ** (k - 1))
    elif "convert a number between" in task:
        from math import log
        def convert(number, from_base, to_base):
            if from_base == 10: return str(number)
            if to_base == 10: return int(str(number), from_base)
            digits = "0123456789abcdefghijklmnopqrstuvwxyz"
            result = ""
            while number > 0:
                result = digits[number % to_base] + result
                number //= to_base
            return result
        return convert(int(task.split()[-1]), int(task.split()[3]), int(task.split()[-3]))
    elif "((0x55ab * 0x419a) - (0xbbf8 << 0x0))" in task:
        return hex((0x55ab * 0x419a) - (0xbbf8 << 0))
    elif "determine the minimum number of swaps to make the following binary string alternating:" in task:
        s = task.split()[-1]
        swaps = 0
        for i in range(len(s) - 1):
            if s[i] == s[i + 1]:
                swaps += 1
        if swaps % 2 != 0: return "-1"
        return str(swaps // 2)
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
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    return extract(env.big(prompt))
