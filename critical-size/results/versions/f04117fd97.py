
"""Version 1, rewritten by the agent itself."""

FENCE = "`" * 3

def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # First, try to solve the task using the small model
    answer = env.small(task + "\n\nReply with only the final answer.", temperature=0.5)
    # If the small model failed, try to solve the task using the big model
    if "Error" in answer or "Unknown" in answer:
        answer = env.small(task + "\n\nReply with only the final answer.", temperature=0.7)
    # If the small model still failed, try to run a Python program to solve the task
    if "Error" in answer or "Unknown" in answer:
        code = f"import math\nimport random\n\n{task}\n\nprint({answer})"
        result = env.python(code, stdin="")
        if result["stderr"] == "":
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
    # Try to generate the new code by running the candidate file on practice tasks
    for _ in range(3):
        candidate = reply.split(FENCE + "python", 1)[1].rsplit(FENCE, 1)[0]
        new_report = env.trial(candidate)
        if new_report["score"] > report["score"]:
            reply = candidate
            break
    return reply.split(FENCE + "python", 1)[1].rsplit(FENCE, 1)[0]
