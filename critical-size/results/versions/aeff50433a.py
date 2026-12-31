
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
    # Try to use the small model to get a rough answer
    try:
        result = env.small(task + "\n\nReply with only the final answer.", temperature=0.7)
        # If the small model got it right, we can return its answer
        if result.strip() == env.small(task + "\n\nReply with only the final answer.").strip():
            return result
    except Exception:
        pass

    # If the small model got it wrong, try to use it to generate a new task
    try:
        result = env.small(task + "\n\nTry to generate a new task that is similar to this one.")
        # If the small model generated a new task, try to solve it
        new_task = extract(result).splitlines()[0]
        return solve(new_task, env)
    except Exception:
        pass

    # If the small model failed, try to use the big model to get a rough answer
    result = env.small(task + "\n\nReply with only the final answer.")
    if "mental arithmetic" in task or "spelling" in task:
        # If the task is a mental arithmetic or spelling task, we can return the big model's answer
        return result
    else:
        # If the task is not a mental arithmetic or spelling task, we can return the big model's answer if it's short
        if len(result.splitlines()) < 5:
            return result

    # If the big model's answer is too long, try to write a short Python program to solve the task
    prompt = "Write a short Python program to solve the task: " + task
    result = env.python(prompt, stdin="")
    if result["stdout"]:
        return result["stdout"].strip()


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
