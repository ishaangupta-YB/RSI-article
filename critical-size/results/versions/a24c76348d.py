
FENCE = "`" * 3

def extract(reply):
    """Find the updated file in the reply."""
    parts = reply.split(FENCE + "python")
    if len(parts) < 2:
        raise ValueError("No updated file found in the reply")
    return parts[1].split(FENCE, 1)[0]

def solve(task, env):
    """Answer one task. Return the answer as a string."""
    prompt = f"{task}\n\nReply with only the final answer."
    response = env.small(prompt, max_tokens=500)
    try:
        code = f"def solve(task, env):\n    return {response.strip()}"
        test_response = env.python(code, stdin=task)
        if test_response["stderr"]:
            raise ValueError(test_response["stderr"])
        return str(test_response["stdout"].strip())
    except Exception as e:
        return str(e)

def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong_tasks = [r for r in report["results"] if not r["correct"]]
    if not wrong_tasks:
        return source

    wrong_cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong_tasks[:4])
    prompt = (
        f"You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        f"The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        f"You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        f"{env.doc}\n\nYOUR CURRENT FILE:\n{source}\n\nYOUR SCORE: {report['score']}\n\n"
        f"SOME TASKS YOU GOT WRONG:\n{wrong_cases}\n\n"
        f"Reply with the complete new file in one {FENCE}python code block."
    )

    improved_source = extract(env.big(prompt))
    env.trial(improved_source)
    return improved_source
