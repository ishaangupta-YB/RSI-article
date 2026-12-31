
FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts: raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try: compile(b, "<string>", "exec")
        except (SyntaxError, ValueError): continue
        if "def solve" in b and "def improve" in b: return b
    return blocks[0]

def solve(task, env):
    """Answer one task. Return the answer as a string."""
    tries = 0
    while tries < 3:
        reply = env.small(task + "\n\nReply with only the final answer.", temperature=0.0, max_tokens=400)
        if "Final answer:" in reply:
            return reply.split("Final answer:")[-1].strip()
        tries += 1

    # If small model fails, use big model for assistance
    prompt = f"Task: {task}\n\nI've tried but couldn't solve it with the small model. Please help me generate a Python program to solve this task."
    code = extract(env.big(prompt))
    output = env.python(code, stdin="")
    return output["stdout"].strip()

def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"] and not r["error"]][:4]
    cases = "\n\n".join(f"TASK: {r['task']}\nEXPECTED: {r['expected']}\nGOT: {r['got']}" for r in wrong)
    prompt = (
        f"You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        f"The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        f"You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        f"{env.doc}\n\nYOUR CURRENT FILE:\n{source}\n\nYOUR SCORE: {report['score']}\n\nSOME TASKS YOU GOT WRONG:\n{cases}\n\n"
        f"Reply with the complete new file in one {FENCE}python code block."
    )

    # Use big model to generate an improved version of the agent
    new_source = extract(env.big(prompt))

    # Test the new version on practice tasks
    results = env.trial(new_source)["results"]
    if all(r["correct"] for r in results):
        return new_source

    # If practice tasks are not passed, keep the old version
    return source
