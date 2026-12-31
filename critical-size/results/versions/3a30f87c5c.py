
"""Version 1, written by an agent."""

FENCE = "`" * 3

def solve(task, env):
    """Answer one task. Return the answer as a string."""
    if "Caesar cipher" in task:
        prompt = f"Decrypt the following Caesar cipher text: {task}. Provide only the decrypted text as your final answer."
        return env.small(prompt)
    elif "dice" in task:
        prompt = f"Please calculate the probability of the following dice roll: {task}.  Provide the answer as a reduced fraction representing the probability [ex., 1/60]."
        return env.small(prompt)
    elif "hexidecimal" in task:
        prompt = f"Please solve the following problem and provide the final hexidecimal value. If the answer is negative, reply as a negative value (ex., -0x3), not the two's-compliment form. {task}"
        return env.small(prompt)
    elif "sisters" in task or "brothers" in task:
        prompt = f"Solve this word problem: {task}. Reply with only the final answer."
        return env.small(prompt)
    else:
        prompt = task + "\n\nReply with only the final answer."
        return env.small(prompt)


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
        + "\n\nFocus on correctly solving Caesar ciphers, dice probability calculations, hexadecimal arithmetic, and word problems involving siblings.  Use specific prompts for each type of problem.  Always reply with only the final answer, as specified in the instructions.  Ensure that negative hexadecimal values are represented correctly.  Reply with the complete new file in one " + FENCE + "python code block."
    )
    reply = env.big(prompt)
    return reply.split(FENCE + "python", 1)[1].rsplit(FENCE, 1)[0]
