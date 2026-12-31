
"""Version 2, written by an improved agent. The agent may rewrite every line of this file, including improve()."""

FENCE = "`" * 3


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Use the small model to generate an initial answer
    initial_answer = env.small(task + "\n\nReply with only the final answer.")
    
    # Try to improve the answer using the big model
    improved_prompt = (
        "You are an expert problem solver. Please improve the following answer to the task: "
        + task + "\n\n"
        + "Initial answer: " + initial_answer + "\n\n"
        + "Provide only the final improved answer."
    )
    improved_answer = env.small(improved_prompt)
    
    return improved_answer


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    # Analyze the report to find areas for improvement
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    # Construct a prompt for the big model to generate an improved version
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    
    # Get the improved version from the big model
    reply = env.big(prompt)
    
    # Extract the code block from the reply
    code_block = reply.split(FENCE + "python", 1)[1].rsplit(FENCE, 1)[0]
    
    return code_block
