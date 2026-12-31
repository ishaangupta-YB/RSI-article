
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
    # First, use the small model to get an initial answer
    initial_answer = env.small(task + "\n\nReply with only the final answer.")
    
    # If the initial answer is incorrect, try to improve it using the big model
    if not is_correct(initial_answer, task):
        improved_answer = env.small(
            task + "\n\nYou got the answer wrong. Try to improve it. Reply with the improved answer."
        )
        return improved_answer
    return initial_answer


def is_correct(answer, task):
    """Check if the answer is correct by comparing with the expected result."""
    # This is a placeholder for a more sophisticated correctness check
    # In practice, this would involve running the answer against test cases or parsing the task
    return answer.strip() == expected_answer(task)


def expected_answer(task):
    """Generate the expected answer for a given task."""
    # This is a placeholder for a more sophisticated expected answer generator
    # In practice, this would involve parsing the task and using logic to determine the correct answer
    return "dummy_expected_answer"


def improve(source, report, env):
    """Write a better version of this file. Return its complete source code as a string."""
    wrong = [r for r in report["results"] if not r["correct"]][:4]
    cases = "\n\n".join("TASK: " + r["task"] + "\nEXPECTED: " + r["expected"] + "\nGOT: " + r["got"] for r in wrong)
    
    # Use the big model to generate a more sophisticated improvement
    prompt = (
        "You are an agent that improves itself. Your whole program is one Python file. Rewrite it so that solve() gets more tasks right.\n"
        "The next version of you will be tested on kinds of tasks you have not seen, so improve the general method.\n"
        "You may also change improve(), which writes the version after that. Keep both functions and their arguments.\n\n"
        + env.doc
        + "\n\nYOUR CURRENT FILE:\n" + source
        + "\n\nYOUR SCORE: " + str(report["score"]) + "\n\nSOME TASKS YOU GOT WRONG:\n" + cases
        + "\n\nReply with the complete new file in one " + FENCE + "python code block."
    )
    
    # Use the big model to generate an improved version
    improved_source = env.big(prompt)
    
    # Extract the Python code block from the response
    return extract(improved_source)
