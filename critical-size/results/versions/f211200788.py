
"""Version 1, written by an improved agent."""

FENCE = "`" * 3


def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Handle math and probability questions
    if "probability" in task.lower() or "probability of" in task.lower():
        # Use the small model for basic calculations
        answer = env.small(task + "\n\nReply with only the final answer.")
        return answer
    
    # Handle counting questions
    if "count" in task.lower() or "how many" in task.lower():
        # Use the small model for basic counting
        answer = env.small(task + "\n\nReply with only the final answer.")
        return answer
    
    # Handle binary string problems
    if "binary string" in task.lower() or "alternating" in task.lower():
        # Use the small model to generate code
        code = env.small(
            task + "\n\nWrite a Python function to solve this problem. Return only the code.",
            temperature=0.7
        )
        # Run the code to get the answer
        result = env.python(code)
        if result["stdout"]:
            return result["stdout"].strip()
        else:
            return "Error"
    
    # Handle general questions
    return env.small(task + "\n\nReply with only the final answer.")


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    # Extract the wrong tasks
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    # Prepare the prompt for the large model
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    
    # Get the large model's response
    reply = env.big(prompt)
    
    # Extract the code block from the response
    code_block = reply.split(FENCE + "python", 1)[1].rsplit(FENCE, 1)[0]
    
    # Return the improved source code
    return code_block
