
FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply, handling multiple fence cases and returning the first valid code block."""
    parts = reply.split(FENCE + "python")
    for part in parts:
        if "def solve" in part and "def improve" in part:
            return part.split(FENCE, 1)[0]
    raise ValueError("no file in the reply")

def parse_answer(answer):
    """Parse the answer, handling cases with extra text or newlines."""
    try:
        return int(answer.strip().split('\n')[-1])
    except ValueError:
        return answer.strip()

def solve(task, env):
    """Answer one task. Return the answer as a string."""
    response = env.small(task + "\n\nReply with only the final answer.")
    return str(parse_answer(response))

def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join(f"TASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}" for r in wrong)
    prompt = (
        f"You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        f"The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        f"You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        f"\n\nYOUR CURRENT FILE:\n{source}"
        f"\n\nYOUR SCORE: {report['score']:.4f}\n\nSOME TASKS YOU GOT WRONG:\n{cases}"
        f"\n\nReply with the complete new file in one {FENCE}python code block."
    )
    return extract(env.big(prompt))
