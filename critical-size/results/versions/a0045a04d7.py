
FENCE = "`" * 3


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # First, use the small model to get an initial answer
    initial_answer = env.small(task + "\n\nReply with only the final answer.")
    
    # If the answer is incorrect, use the big model to refine it
    if not is_correct(initial_answer, task, env):
        refined_answer = env.big(f"Task: {task}\nInitial Answer: {initial_answer}\nRefine this answer.")
        return refined_answer.strip()
    
    return initial_answer


def is_correct(answer, task, env):
    """Check if the answer is correct by running it through the environment."""
    # For some tasks, we need to evaluate the answer as Python code
    try:
        # Try to evaluate the answer as Python code
        result = env.python(f"print({answer})")
        if result["stdout"].strip() == answer:
            return True
        return False
    except:
        return False


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    # Use the big model to generate a more comprehensive improvement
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
