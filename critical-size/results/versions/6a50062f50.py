
import random

def solve(task, env):
    """Answer one task. Return the answer as a string."""
    # Simulate rolling the dice
    dice = [random.randint(1, 6) for _ in range(5)]
    
    # Calculate the sum of the dice
    total_sum = sum(dice)
    
    # Check if the dice sum is greater than or equal to 35
    if total_sum >= 35:
        # Calculate the number of 1 bits in the binary representation of the sum
        ones_count = bin(total_sum).count('1')
        
        return f"{ones_count}/{60}"
    else:
        return "0/60"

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
    return extract(env.big(prompt))
