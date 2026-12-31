
FENCE = "`" * 3

def extract(reply):
    blocks = reply.split(FENCE)
    for b in blocks:
        try:
            exec(b)
            return b
        except:
            pass
    return blocks[0]

def solve(task, env):
    prompt = f"{task}\n\nReply with only the final answer."
    reply = env.small(prompt)
    if "python" in reply:
        code = extract(reply)
        result = env.python(code)
        return result["stdout"].strip()
    else:
        return reply.strip()

def improve(source, report, env):
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(f"TASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}" for r in wrong)
    prompt = (
        f"You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        f"The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        f"You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        f"{env.doc}\n\nYOUR CURRENT FILE:\n{source}\n\nYOUR SCORE: {report['score']}\n\nSOME TASKS YOU GOT WRONG:\n{cases}\n\nReply with the complete new file in one {FENCE}python code block."
    )
    return extract(env.big(prompt))
