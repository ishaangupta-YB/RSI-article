
import re

# ... (other code remains the same)

def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Use env.small() to generate code to solve the task
    # and then run it using env.python() to get the result
    # If the result is not correct, try again up to 3 times
    result = None
    for _ in range(3):
        try:
            code = env.small(task + "\n\nReply with only the final answer.")
            result = env.python(code)
            break
        except Exception:
            pass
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
        + "\n\nReply with the complete new file in one ```python code block."
    )
    # Use env.big() to generate code to improve the model
    # and then run it using env.trial() to get feedback
    for _ in range(3):
        new_source = env.improve(source, prompt, env)
        report = env.trial(new_source)
        source = new_source
    return source
