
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
    # Try to use the small model to get an answer
    for _ in range(3):
        try:
            return env.small(task + "\n\nReply with only the final answer.")
        except Exception:  # If the small model fails, try the big model
            pass
    # If both models fail, try to use the big model to get a hint and then use the small model to get an answer
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n"
        + extract(env.big(task + "\n\nReply with a hint."))
    )
    return env.small(prompt + "\n\nReply with only the final answer.")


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
    # Get a new version of the file from the big model
    new_source = extract(env.big(prompt))
    # Run the new version on the wrong tasks and get a new report
    results = []
    for r in wrong:
        try:
            result = env.python(new_source, stdin=r["task"])
            if result["stdout"] == r["expected"]:
                results.append({"task": r["task"], "expected": r["expected"], "got": result["stdout"], "correct": True, "error": ""})
            else:
                results.append({"task": r["task"], "expected": r["expected"], "got": result["stdout"], "correct": False, "error": result["stderr"]})
        except Exception as e:
            results.append({"task": r["task"], "expected": r["expected"], "got": "Error", "correct": False, "error": str(e)})
    # If the new version did not do better, do not change the file
    if report["score"] >= sum(1 for r in results if r["correct"])/len(results):
        return source
    # Otherwise, return the new version of the file
    return new_source
