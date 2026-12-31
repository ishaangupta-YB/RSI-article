
"""Version 1, written by an agent that improves itself."""

FENCE = "`" * 3


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Try to use the small model to find a good answer
    answer = env.small(task + "\n\nReply with only the final answer.", temperature=0.0, max_tokens=300)
    if "Reply with only the final answer" in answer:
        # If the small model didn't give a good answer, try to write a short Python program
        code = env.small(task + "\n\nReply with the complete Python code.")
        if code.startswith("def solve"):
            # Run the Python program and get the answer
            result = env.python(code, stdin=task)
            answer = result["stdout"].strip()
    return answer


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
    reply = env.big(prompt)
    # Try to use the new version to improve itself
    new_report = env.trial(reply)
    # If the new version doesn't work well, try to fix it
    if new_report["score"] < 0.5:
        new_source = source
        for line in reply.split("\n"):
            if "solve" in line and "def solve" not in new_source:
                new_source += "\n" + line
        # Run the new version on the same tasks to see if it works better
        new_report = env.trial(new_source)
    return reply.split(FENCE + "python", 1)[1].rsplit(FENCE, 1)[0]
