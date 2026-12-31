
FENCE = "`" * 3

def extract(reply):
    """Find the file in a reply. Try the widest block first, then each block alone."""
    parts = reply.split(FENCE + "python")[1:]
    if not parts:
        raise ValueError("no file in the reply")
    blocks = [(FENCE + "python").join(parts).rsplit(FENCE, 1)[0]] + [p.split(FENCE, 1)[0] for p in parts]
    for b in blocks:
        try:
            compile(b, "agent.py", "exec")
        except (SyntaxError, ValueError):
            continue
        if "def solve" in b and "def improve" in b:
            return b
    return blocks[0]

def solve(task, env):
    """Answer one task. Return the answer as a string."""
    attempts = 0
    while attempts < 3:
        attempts += 1
        reply = env.small(task + "\n\nReply with only the final answer.", max_tokens=400)
        if "def solve" in reply:
            code = extract(reply)
            try:
                exec(code)
            except Exception as e:
                print(f"Error executing the code: {e}")
                continue
            try:
                answer = solve_task(task, env)
                return answer
            except Exception as e:
                print(f"Error in solve_task: {e}")
        else:
            return reply.strip()

def solve_task(task, env):
    """Actual task solving function. Override this in the new version."""
    raise NotImplementedError("solve_task function is not implemented")

def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)

    # Simple caching mechanism to prevent redundant large model calls
    cache_key = f"{source}--{report['score']}--{cases}"
    if cache_key in env.cache.get("improve", {}):
        return env.cache["improve"][cache_key]

    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    new_source = extract(env.big(prompt))

    # Cache the result
    env.cache["improve"] = env.cache.get("improve", {}) | {cache_key: new_source}

    return new_source
