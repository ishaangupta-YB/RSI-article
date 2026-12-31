
def count_set_bits(n):
    return bin(n).count('1')

def solve(task, env):
    if "binary string" in task:
        s = task.split()[-1]
        swaps = 0
        prev = None
        for c in s:
            if prev is not None and prev == c:
                swaps += 1
            prev = c
        if swaps % 2 != 0:
            return -1
        return swaps // 2
    elif "binary representation" in task:
        n = int(task.split()[-1])
        return count_set_bits(n)
    elif "fair coin flips" in task:
        n = int(task.split()[-2])
        p = (1 / 2) ** n
        return 1 - sum(p * (1 / 2) ** i for i in range(9))
    elif "word backward" in task:
        word = task.split()[-1]
        return word[::-1]
    else:
        return env.small(task + "\n\nReply with only the final answer.")

def improve(source, report, env):
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    prompt = (
        f"You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one ```python code block."
    )
    return extract(env.big(prompt))
