
FENCE = "`" * 3


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    try:
        # Try to use the small model for quick responses
        response = env.small(task + "\n\nReply with only the final answer.")
        if "TASK:" in response or "EXPECTED:" in response or "GOT:" in response:
            raise ValueError("Small model returned unexpected text.")
        return response.strip()
    except Exception:
        # If small model fails, use the big model for more complex tasks
        response = env.big(task + "\n\nReply with only the final answer.")
        if "TASK:" in response or "EXPECTED:" in response or "GOT:" in response:
            raise ValueError("Big model returned unexpected text.")
        return response.strip()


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
    return reply.split(FENCE + "python", 1)[1].rsplit(FENCE, 1)[0]
